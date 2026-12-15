"""원본 데이터 읽기 + 분석용 표 만들기.

숫자 열(매출, 방문객 등)은 항상 숫자형(float)으로 유지합니다. 화면 표시용 '1,234원' 같은 문자열은 만들지 않고
표의 column_config 로 서식만 입힙니다 → 정렬이 문자열 순서로 깨지지 않습니다.
"""
import json
import os
import re
from urllib.parse import quote

import numpy as np
import pandas as pd
import streamlit as st

from . import config as C
from . import store

SAMPLE_MODE = os.environ.get("MARCHE_SAMPLE") == "1"


# ════════════════════════════════════════════════════════════════
# 원본 읽기
# ════════════════════════════════════════════════════════════════
def col_letter(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def letter_index(s):
    n = 0
    for ch in s:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def is_letter(spec):
    return bool(re.fullmatch(r"[A-Z]{1,2}", str(spec or "").strip()))


def read_tab(sheet_id, tab):
    """탭 전체를 문자열 표로. 서비스 계정이 있으면 API(정확), 없으면 공개 CSV(gviz)."""
    if SAMPLE_MODE:
        from . import sample
        return sample.tab(sheet_id, tab)
    gc = store.gclient()
    if gc is not None:
        try:
            vals = gc.open_by_key(sheet_id).worksheet(tab).get_all_values()
            if not vals:
                return pd.DataFrame()
            width = max(len(r) for r in vals)
            vals = [r + [""] * (width - len(r)) for r in vals]
            return pd.DataFrame(vals[1:], columns=[str(c).strip() for c in vals[0]])
        except Exception:
            pass   # 권한이 없으면 공개 CSV 로 재시도
    url = (f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv&sheet="
           + quote(str(tab)))
    df = pd.read_csv(url, header=0, dtype=str)
    df.columns = [str(c).strip() for c in df.columns]
    return df


def pick(df, spec):
    """열 문자(A, B …) 또는 헤더 이름으로 열 하나 꺼내기. '시장일|A' 처럼 쓰면 앞에서부터 차례로 시도"""
    spec = str(spec or "").strip()
    if not spec:
        return None
    if "|" in spec:
        for part in spec.split("|"):
            got = pick(df, part)
            if got is not None:
                return got
        return None
    if is_letter(spec):
        i = letter_index(spec)
        return df.iloc[:, i] if i < df.shape[1] else None
    for c in df.columns:
        if str(c).strip() == spec:
            return df[c]
    for c in df.columns:     # 부분 일치 (예: '총방문객(명)')
        if spec in str(c):
            return df[c]
    return None


def to_num(s):
    return pd.to_numeric(
        s.astype(str).str.replace(",", "", regex=False).str.replace("원", "", regex=False)
         .str.replace("명", "", regex=False).str.replace("%", "", regex=False).str.strip()
         .replace({"": None, "nan": None, "-": None}),
        errors="coerce")


def clean_text(s):
    return s.astype(str).str.strip().replace({"nan": "", "None": "", "NaN": "", "<NA>": ""})


def mkey(s):
    """시장명 비교용 키 (공백 무시)"""
    return s.astype(str).str.replace(" ", "", regex=False)


@st.cache_data(ttl=86400, show_spinner=False)
def _load_sales(src_json, fix_json):
    src = json.loads(src_json)
    fix = json.loads(fix_json)
    frames, errors = [], []
    for tab in src["tabs"]:
        try:
            raw = read_tab(src["sheet_id"], tab)
        except Exception as e:
            errors.append(f"매출 '{tab}' 탭: {e}")
            continue
        if raw.empty:
            continue
        df = pd.DataFrame({f: pick(raw, spec) for f, spec in src["map"].items()
                           if pick(raw, spec) is not None})
        for a in C.TEAM_ATTRS:                      # 매출 시트에 같은 헤더가 있으면 그 값을 우선 사용
            if a in [str(c).strip() for c in raw.columns]:
                df["_시트_" + a] = raw[[c for c in raw.columns if str(c).strip() == a][0]].values
        df["원본탭"] = str(tab)
        df["원본행"] = np.arange(len(raw)) + 2   # 시트 행 번호 (헤더=1행)
        frames.append(df)
    if not frames:
        return pd.DataFrame(), errors
    df = pd.concat(frames, ignore_index=True)
    for c in C.SALES_FIELDS:
        if c not in df.columns:
            df[c] = None
    df["날짜"] = pd.to_datetime(df["날짜"], errors="coerce")
    df["매출"] = to_num(df["매출"])
    df["지속가능기금"] = to_num(df["지속가능기금"])
    for c in ["시장명", "팀분류", "정규", "출점팀"]:
        df[c] = clean_text(df[c])
    df["원본팀명"] = df["출점팀"]
    if fix:
        df["출점팀"] = df["출점팀"].map(lambda x: fix.get(x, x))
    df = df.dropna(subset=["날짜", "매출"])
    df = df[df["매출"] > 0]
    df = df[~df["출점팀"].isin(["", "출점팀", "출점팀명", "NA"])]
    df["팀분류"] = df["팀분류"].replace("", "미분류")
    df["연도"] = df["날짜"].dt.year.astype(int)
    df["월"] = df["날짜"].dt.month.astype(int)
    return df.reset_index(drop=True), errors


@st.cache_data(ttl=86400, show_spinner=False)
def _load_weather(src_json):
    src = json.loads(src_json)
    frames, errors = [], []
    for tab in src["tabs"]:
        try:
            raw = read_tab(src["sheet_id"], tab)
        except Exception as e:
            errors.append(f"날씨·유동인구 '{tab}' 탭: {e}")
            continue
        if raw.empty:
            continue
        df = pd.DataFrame({f: pick(raw, spec) for f, spec in src["map"].items()
                           if pick(raw, spec) is not None})
        frames.append(df)
    if not frames:
        return pd.DataFrame(columns=list(C.WEATHER_FIELDS)), errors
    df = pd.concat(frames, ignore_index=True)
    for c in C.WEATHER_FIELDS:
        if c not in df.columns:
            df[c] = None
    df["날짜"] = pd.to_datetime(df["날짜"], errors="coerce")
    df["시장명"] = clean_text(df["시장명"])
    df["날씨"] = clean_text(df["날씨"])
    for c in ["기온", "최저기온", "최고기온", "총방문객"]:
        df[c] = to_num(df[c])
    df = df.dropna(subset=["날짜"])
    df = df[df["시장명"] != ""]
    df["_mk"] = mkey(df["시장명"])
    df = df.drop_duplicates(["날짜", "_mk"], keep="last")
    return df.reset_index(drop=True), errors


def _list_from_raw(raw, team_header="팀명"):
    """팀명 헤더가 있는 행을 찾아 표로. (_row = 시트 행 번호, 팀명 열은 항상 '팀명'으로 통일)"""
    if raw is None or raw.empty:
        return pd.DataFrame(columns=["팀명", "_row"]), None
    rows = [list(raw.columns)] + raw.astype(str).values.tolist()
    hdr = None
    for i, r in enumerate(rows):
        if any(str(v).strip() == team_header for v in r):
            hdr = i
            break
    if hdr is None:
        return pd.DataFrame(columns=["팀명", "_row"]), None
    header = [str(v).strip() for v in rows[hdr]]
    body = pd.DataFrame(rows[hdr + 1:], columns=["팀명" if h == team_header else h for h in header])
    body = body.loc[:, ~pd.Index(header).duplicated()]
    body["_row"] = np.arange(len(body)) + hdr + 2
    body["팀명"] = clean_text(body["팀명"])
    body = body[~body["팀명"].isin(["", "팀명"])]
    return body.reset_index(drop=True), header


@st.cache_data(ttl=86400, show_spinner=False)
def _load_lists(src_json):
    src = json.loads(src_json)
    out, errors = {}, []
    for label, key in [("정규", "regular_tab"), ("파일럿", "pilot_tab"), ("게스트", "guest_tab")]:
        tab = src.get(key)
        if not tab:
            continue
        try:
            body, header = _list_from_raw(read_tab(src["sheet_id"], tab), src.get("team_header") or "팀명")
            out[label] = {"df": body, "header": header, "tab": tab}
        except Exception as e:
            errors.append(f"{label}리스트 '{tab}' 탭: {e}")
    markets = []
    if src.get("market_tab"):
        try:
            mdf = read_tab(src["sheet_id"], src["market_tab"])
            if not mdf.empty:
                col = [mdf.columns[0]] + mdf.iloc[:, 0].tolist()
                markets = [m.strip() for m in col if str(m).strip() not in ("", "nan", "시장명")]
        except Exception as e:
            errors.append(f"정규시장 '{src['market_tab']}' 탭: {e}")
    return out, markets, errors


def load_all():
    """(sales, weather, lists, regular_markets, errors)"""
    src = store.sources()
    fix = store.team_fix()
    sales, e1 = _load_sales(json.dumps(src["sales"], ensure_ascii=False, sort_keys=True),
                            json.dumps(fix, ensure_ascii=False, sort_keys=True))
    weather, e2 = _load_weather(json.dumps(src["weather"], ensure_ascii=False, sort_keys=True))
    lists, markets, e3 = _load_lists(json.dumps(src["lists"], ensure_ascii=False, sort_keys=True))
    if not sales.empty:
        sales = sales.copy()
        status = {}
        for label in ["게스트", "파일럿", "정규"]:      # 정규가 최종 우선
            for t in lists.get(label, {}).get("df", pd.DataFrame(columns=["팀명"]))["팀명"]:
                status[t] = label
        sales["리스트"] = sales["출점팀"].map(status).fillna("미등록")
        sales = attach_team_attrs(sales, lists, src["lists"].get("attr_headers") or {})
    return sales, weather, lists, markets, e1 + e2 + e3


def team_attr_table(lists, attr_headers):
    """팀 리스트들에서 팀명 → 소속팀·카테고리1~3 (정규 > 파일럿 > 게스트 순으로 우선)"""
    frames = []
    for label in ["정규", "파일럿", "게스트"]:
        if label not in lists:
            continue
        df = lists[label]["df"]
        out = pd.DataFrame({"출점팀": df["팀명"]})
        for a in C.TEAM_ATTRS:
            h = (attr_headers.get(a) or a).strip()
            out[a] = clean_text(df[h]) if h in df.columns else ""
        frames.append(out)
    if not frames:
        return pd.DataFrame(columns=["출점팀"] + C.TEAM_ATTRS)
    return pd.concat(frames).drop_duplicates("출점팀", keep="first")


def attach_team_attrs(sales, lists, attr_headers):
    attrs = team_attr_table(lists, attr_headers)
    sales = sales.merge(attrs, on="출점팀", how="left")
    for a in C.TEAM_ATTRS:
        col = sales[a].fillna("") if a in sales else pd.Series("", index=sales.index)
        if "_시트_" + a in sales.columns:
            sheet = clean_text(sales["_시트_" + a])
            col = sheet.where(sheet != "", col)
            sales = sales.drop(columns="_시트_" + a)
        sales[a] = col.replace("", C.UNSET)
    return sales


# ── 분류 기준 (팀분류 / 소속팀 / 카테고리1~3 / 카테고리 전체) ──
def dims(df):
    """값이 실제로 있는 분류 기준 목록"""
    out = ["팀분류"]
    for a in C.TEAM_ATTRS:
        if a in df.columns and (df[a] != C.UNSET).any():
            out.append(a)
    if sum(1 for a in ["카테고리1", "카테고리2", "카테고리3"] if a in out) >= 2:
        out.append(C.CAT_ALL)
    return out


def by_dim(df, dim):
    """'분류' 열을 붙인 표. '카테고리 전체'는 팀이 가진 카테고리마다 한 행씩 (합계가 전체보다 커질 수 있음)"""
    if dim != C.CAT_ALL:
        return df.assign(분류=df[dim].replace("", C.UNSET) if dim in df.columns else C.UNSET)
    parts = []
    for a in ["카테고리1", "카테고리2", "카테고리3"]:
        if a in df.columns:
            parts.append(df[df[a] != C.UNSET].assign(분류=lambda d, a=a: d[a]))
    if not parts:
        return df.assign(분류=C.UNSET)
    out = pd.concat(parts)
    key = [c for c in ["날짜", "시장명", "출점팀"] if c in out.columns] + ["분류"]
    out = out.drop_duplicates(key)
    rest = df[~df.index.isin(out.index)].assign(분류=C.UNSET)   # 카테고리가 하나도 없는 팀
    return pd.concat([out, rest])


def clear_cache():
    st.cache_data.clear()
    store.reload()


# ════════════════════════════════════════════════════════════════
# 분석용 표
# ════════════════════════════════════════════════════════════════
def team_day(sales):
    """팀 × 시장일 1행 (같은 팀이 한 시장에 여러 줄이면 합산)"""
    if sales.empty:
        return sales
    extra = {a: (a, "first") for a in C.TEAM_ATTRS if a in sales.columns}
    return (sales.groupby(["날짜", "시장명", "출점팀"], as_index=False)
                 .agg(팀분류=("팀분류", "first"), 정규=("정규", "first"), 리스트=("리스트", "first"), **extra,
                      매출=("매출", "sum"), 지속가능기금=("지속가능기금", "sum"),
                      연도=("연도", "first"), 월=("월", "first")))


def attach_weather(md, weather):
    """시장일 표에 날씨·방문객 붙이기. 방문객은 같은 시장만, 날씨는 같은 날 다른 시장 값으로 보충"""
    md = md.copy()
    md["_mk"] = mkey(md["시장명"])
    if weather is None or weather.empty:
        for c in ["날씨", "기온", "최저기온", "최고기온", "총방문객"]:
            md[c] = np.nan if c != "날씨" else ""
        return md.drop(columns="_mk")
    w = weather[["날짜", "_mk", "날씨", "기온", "최저기온", "최고기온", "총방문객"]]
    md = md.merge(w, on=["날짜", "_mk"], how="left")
    day_w = weather.groupby("날짜")[["날씨", "기온", "최저기온", "최고기온"]].first()
    for c in ["날씨", "기온", "최저기온", "최고기온"]:
        fill = md["날짜"].map(day_w[c])
        if c == "날씨":
            md[c] = md[c].where(md[c].fillna("") != "", fill).fillna("")
        else:
            md[c] = md[c].fillna(fill)
    md["대표기온"] = md["최고기온"].fillna(md["기온"])
    return md.drop(columns="_mk")


def market_day(td, weather=None):
    """시장일(날짜 × 시장) 1행 요약"""
    if td.empty:
        return pd.DataFrame()
    md = (td.groupby(["날짜", "시장명"], as_index=False)
            .agg(매출=("매출", "sum"), 출점팀수=("출점팀", "nunique"),
                 지속가능기금=("지속가능기금", "sum"), 연도=("연도", "first"), 월=("월", "first")))
    md["팀당평균매출"] = md["매출"] / md["출점팀수"]
    md = attach_weather(md, weather)
    md["방문객당매출"] = md["매출"] / md["총방문객"].where(md["총방문객"] > 0)
    md["라벨"] = md["날짜"].dt.strftime("%Y-%m-%d") + " · " + md["시장명"]
    return md.sort_values(["날짜", "시장명"], ascending=[False, True]).reset_index(drop=True)


def category_by_day(td):
    """시장일 × 팀분류: 팀수, 총매출, 평균매출"""
    return (td.groupby(["날짜", "시장명", "팀분류"], as_index=False)
              .agg(팀수=("출점팀", "nunique"), 총매출=("매출", "sum"))
              .assign(평균매출=lambda d: d["총매출"] / d["팀수"]))


def previous_for_day(td, date, market):
    """이번 시장일 팀별: 직전 시장(어느 시장이든) / 직전 같은 시장 매출"""
    hist = td[td["날짜"] < date].sort_values("날짜")
    teams = td[(td["날짜"] == date) & (td["시장명"] == market)][["출점팀"]]
    a = hist.groupby("출점팀").tail(1)[["출점팀", "날짜", "시장명", "매출"]].rename(
        columns={"날짜": "직전시장일", "시장명": "직전시장명", "매출": "직전시장 매출"})
    b = hist[hist["시장명"] == market].groupby("출점팀").tail(1)[["출점팀", "날짜", "매출"]].rename(
        columns={"날짜": "직전같은시장일", "매출": "직전같은시장 매출"})
    one_year = hist[hist["날짜"] >= date - pd.Timedelta(days=365)]
    c = one_year.groupby("출점팀")["매출"].agg(**{"최근1년 평균": "mean", "최근1년 출점": "count"}).reset_index()
    return teams.merge(a, on="출점팀", how="left").merge(b, on="출점팀", how="left").merge(c, on="출점팀", how="left")


def pct(new, old):
    """증감률(%) — 숫자로 반환 (예: 12.5 = +12.5%)"""
    old = pd.to_numeric(old, errors="coerce")
    return (pd.to_numeric(new, errors="coerce") - old) / old.where(old != 0) * 100


# ════════════════════════════════════════════════════════════════
# KPI 지표 계산
# ════════════════════════════════════════════════════════════════
def metric_value(td, md, metric, market, year, until=None):
    """한 시장(또는 '전체')의 연도 지표 값. until(Timestamp) 이 있으면 그 날짜까지 누계(동기 비교용)"""
    t = td[td["연도"] == year]
    m = md[md["연도"] == year]
    if market != "전체":
        t = t[t["시장명"] == market]
        m = m[m["시장명"] == market]
    if until is not None:
        t = t[t["날짜"] <= until]
        m = m[m["날짜"] <= until]
    if m.empty:
        return np.nan
    if metric == "총매출":
        return float(m["매출"].sum())
    if metric == "개최횟수":
        return float(len(m))
    if metric == "출점팀수(연인원)":
        return float(m["출점팀수"].sum())
    if metric == "팀당 평균매출":
        return float(t["매출"].mean()) if not t.empty else np.nan
    if metric == "총방문객":
        v = m["총방문객"].sum(min_count=1)
        return float(v) if pd.notna(v) else np.nan
    if metric == "지속가능기금":
        return float(m["지속가능기금"].sum())
    return np.nan


METRIC_UNIT = {"총매출": "원", "개최횟수": "회", "출점팀수(연인원)": "팀", "팀당 평균매출": "원",
               "총방문객": "명", "지속가능기금": "원"}


def fmt_val(v, metric):
    if v is None or pd.isna(v):
        return "-"
    u = METRIC_UNIT.get(metric, "")
    if u == "원" and abs(v) >= 1e8:
        return f"{v/1e8:,.2f}억원"
    if u == "원" and abs(v) >= 1e4:
        return f"{v/1e4:,.0f}만원"
    return f"{v:,.0f}{u}"


def won(v):
    if v is None or pd.isna(v):
        return "-"
    return f"{v:,.0f}원"
