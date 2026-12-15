"""설정 저장소 + 구글시트 쓰기 연결.

- secrets 에 [gcp_service_account] 가 있으면: 설정 시트의 '대시보드_저장소' 탭에 JSON 으로 영구 저장
- 없으면: 앱이 켜져 있는 동안만 임시 저장 (/tmp 파일) → 백업 JSON 다운로드/업로드로 보관
"""
import json
import os
import re
from datetime import datetime

import streamlit as st

from . import config as C

LOCAL_PATH = "/tmp/marche_dashboard_store.json"


# ── secrets ─────────────────────────────────────────────────────
def secret(key, default=None):
    try:
        return st.secrets.get(key, default)
    except Exception:
        return default


def admin_password():
    return secret("admin_password") or C.LEGACY_ADMIN_PASSWORD


def has_service_account():
    try:
        return "gcp_service_account" in st.secrets
    except Exception:
        return False


def service_account_email():
    try:
        return st.secrets["gcp_service_account"].get("client_email", "")
    except Exception:
        return ""


@st.cache_resource(show_spinner=False)
def gclient():
    """gspread 클라이언트 (서비스 계정). 없으면 None"""
    if not has_service_account():
        return None
    try:
        import gspread
        return gspread.service_account_from_dict(dict(st.secrets["gcp_service_account"]))
    except Exception as e:
        st.warning(f"구글 서비스 계정 연결 실패: {e}")
        return None


def sheet_id_from(text):
    """구글시트 URL 또는 ID → ID"""
    text = (text or "").strip()
    m = re.search(r"/d/([a-zA-Z0-9-_]+)", text)
    return m.group(1) if m else text


# ── 저장소 ──────────────────────────────────────────────────────
def _store_sheet_id():
    return secret("settings_sheet_id") or C.CONFIG_SHEET_ID


def backend():
    return "gsheet" if gclient() is not None else "local"


def _open_store_ws():
    gc = gclient()
    sh = gc.open_by_key(_store_sheet_id())
    try:
        return sh.worksheet(C.STORE_TAB)
    except Exception:
        ws = sh.add_worksheet(C.STORE_TAB, rows=100, cols=3)
        ws.update([["key", "value(JSON)", "updated_at"]], "A1")
        return ws


def _load_all():
    if "_store" in st.session_state:
        return st.session_state["_store"]
    data = {}
    if backend() == "gsheet":
        try:
            rows = _open_store_ws().get_all_values()[1:]
            for r in rows:
                if r and r[0]:
                    try:
                        data[r[0]] = json.loads(r[1])
                    except Exception:
                        pass
        except Exception as e:
            st.warning(f"설정 시트를 읽지 못해 임시 저장으로 동작해요: {e}")
    elif os.path.exists(LOCAL_PATH):
        try:
            with open(LOCAL_PATH, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = {}
    st.session_state["_store"] = data
    return data


def get(key, default=None):
    v = _load_all().get(key)
    return default if v is None else v


def put(key, value):
    """저장. 성공하면 True"""
    data = _load_all()
    data[key] = value
    st.session_state["_store"] = data
    if backend() == "gsheet":
        try:
            ws = _open_store_ws()
            keys = ws.col_values(1)
            row = [key, json.dumps(value, ensure_ascii=False, default=str),
                   datetime.now().strftime("%Y-%m-%d %H:%M")]
            if key in keys:
                ws.update([row], f"A{keys.index(key) + 1}")
            else:
                ws.append_row(row, value_input_option="RAW")
            return True
        except Exception as e:
            st.error(f"구글시트에 저장하지 못했어요: {e}")
            return False
    try:
        with open(LOCAL_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, default=str)
    except Exception:
        pass
    return True


def export_json():
    return json.dumps(_load_all(), ensure_ascii=False, indent=2, default=str)


def import_json(text):
    data = json.loads(text)
    for k, v in data.items():
        put(k, v)


def reload():
    st.session_state.pop("_store", None)


# ── 자주 쓰는 설정 ──────────────────────────────────────────────
def sources():
    s = C.default_sources()
    saved = get("sources", {}) or {}
    for k, v in saved.items():
        if isinstance(v, dict) and k in s:
            s[k].update(v)
    return s


def team_fix():
    """원본 팀명 → 정리된 팀명"""
    return get("team_fix", {}) or {}
