"""🔗 데이터 연결 · 구글시트 내보내기 · 설정 백업"""
import json

import pandas as pd
import streamlit as st

from .. import ai
from .. import config as C
from .. import data as D
from .. import datasets as DS
from .. import store, ui


def render(ctx):
    ui.hero("🔗 데이터 연결", "원본 시트를 바꾸고, 분석 결과를 원하는 구글시트 서식으로 내보내요.")
    status_box()
    t1, t2, t3 = st.tabs(["📥 원본 데이터 연결", "📤 구글시트로 내보내기", "💾 설정 백업 · 복원"])
    with t1:
        sources_ui()
    with t2:
        if ctx["sales"].empty:
            st.info("원본 매출 데이터를 먼저 연결해 주세요.")
        else:
            export_ui(ctx)
    with t3:
        backup_ui()


def status_box():
    c = st.columns(3)
    sa = store.has_service_account()
    c[0].markdown(f"**구글시트 쓰기** {'✅ 연결됨' if sa else '⚪ 미설정'}")
    if sa:
        c[0].caption(f"쓸 시트를 이 주소에 '편집자'로 공유하세요: `{store.service_account_email()}`")
    else:
        c[0].caption("목표 영구 저장·내보내기·리스트 추가에 필요 (README 참고)")
    c[1].markdown(f"**Claude** {'✅ 연결됨' if ai.available() else '⚪ 미설정'}")
    c[1].caption("자동 열 매칭 · 보고서 초안 작성에 사용")
    c[2].markdown(f"**설정 저장 위치** {'구글시트' if store.backend() == 'gsheet' else '임시(재시작 시 초기화)'}")


# ── 원본 연결 ──────────────────────────────────────────────────
def letter_preview(raw, n=5):
    if raw is None or raw.empty:
        return raw
    p = raw.head(n).copy()
    p.columns = [f"{D.col_letter(i)} · {c}" for i, c in enumerate(raw.columns)]
    return p


def source_block(key, title, fields, src, help_text):
    st.markdown(f"##### {title}")
    st.caption(help_text)
    a, b = st.columns([3, 2])
    sid = a.text_input("구글시트 주소 또는 ID", src["sheet_id"], key=f"src_{key}_id")
    tabs = b.text_input("읽을 탭 이름 (쉼표로 구분)", ", ".join(src["tabs"]), key=f"src_{key}_tabs")
    mp = pd.DataFrame([{"변수": f, "설명": desc, "열 (A, B … 또는 헤더 이름)": src["map"].get(f, "")}
                       for f, desc in fields.items()])
    ed = st.data_editor(mp, hide_index=True, disabled=["변수", "설명"], key=f"src_{key}_map",
                        width="stretch")
    tab_list = [t.strip() for t in tabs.split(",") if t.strip()]
    if st.button("👀 첫 번째 탭 미리보기", key=f"src_{key}_pv") and tab_list:
        try:
            raw = D.read_tab(store.sheet_id_from(sid), tab_list[-1])
            st.dataframe(letter_preview(raw), hide_index=True)
            missing = [r["변수"] for _, r in ed.iterrows()
                       if r["열 (A, B … 또는 헤더 이름)"] and D.pick(raw, r["열 (A, B … 또는 헤더 이름)"]) is None]
            if missing:
                st.warning("이 탭에서 찾지 못한 변수: " + ", ".join(missing))
            else:
                st.success("모든 변수를 찾았어요.")
        except Exception as e:
            st.error(f"읽지 못했어요: {e}")
    return {"sheet_id": store.sheet_id_from(sid), "tabs": tab_list,
            "map": {r["변수"]: str(r["열 (A, B … 또는 헤더 이름)"] or "").strip() for _, r in ed.iterrows()}}


def list_preview(sheet_id, tabs, market_tab, team_h, attr_h):
    """팀 리스트 탭을 실제로 읽어서 헤더를 찾았는지, 몇 팀이 들어왔는지 보여 줌"""
    cols = st.columns(3)
    for col, (label, tab) in zip(cols, tabs.items()):
        with col:
            st.markdown(f"**{label}리스트** · `{tab}` 탭")
            if not tab.strip():
                st.caption("탭 이름이 비어 있어요.")
                continue
            try:
                body, header = D._list_from_raw(D.read_tab(sheet_id, tab.strip()), team_h)
            except Exception as e:
                st.error(f"읽지 못했어요: {e}")
                continue
            if header is None:
                st.error(f"'{team_h}' 헤더를 찾지 못했어요.")
                continue
            st.success(f"{len(body)}팀 읽음")
            found = []
            for a in C.TEAM_ATTRS:
                hname = (attr_h.get(a) or a).strip()
                ok = hname in body.columns
                n = int((body[hname].astype(str).str.strip() != "").sum()) if ok else 0
                found.append(f"{'✅' if ok else '❌'} {a} (`{hname}`){f' · 값 있는 팀 {n}' if ok else ' · 헤더 없음'}")
            st.markdown("<br>".join(found), unsafe_allow_html=True)
            show = ["팀명"] + [(attr_h.get(a) or a).strip() for a in C.TEAM_ATTRS
                              if (attr_h.get(a) or a).strip() in body.columns]
            st.dataframe(body[show].head(10), hide_index=True)
            if len(body) > 10:
                st.caption(f"처음 10팀만 보여요 (전체 {len(body)}팀)")
    if market_tab.strip():
        try:
            mdf = D.read_tab(sheet_id, market_tab.strip())
            names = [str(mdf.columns[0])] + mdf.iloc[:, 0].astype(str).tolist() if not mdf.empty else []
            names = [n.strip() for n in names if n.strip() and n.strip() not in ("nan", "시장명")]
            st.markdown(f"**정규시장** · `{market_tab}` 탭 — {len(names)}개: " + ", ".join(names))
        except Exception as e:
            st.error(f"정규시장 탭을 읽지 못했어요: {e}")


def sources_ui():
    src = store.sources()
    st.caption("시트 구조가 바뀌거나 다른 시트를 쓰게 되면 여기서 바꾸고 저장하세요. 열은 'A' 같은 열 문자나 "
               "'매출총액' 같은 헤더 이름 둘 다 쓸 수 있어요. 열을 지우거나 순서를 바꿀 수 있으니 "
               "헤더 이름을 쓰는 걸 권해요. 시트는 '링크가 있는 모든 사용자 보기'로 공개돼 있거나 "
               "서비스 계정에 공유돼 있어야 해요.")
    new_sales = source_block("sales", "① 출점팀 매출", C.SALES_FIELDS, src["sales"],
                             "탭마다 같은 열 구조여야 해요. 새 연도 탭이 생기면 탭 이름에 추가하세요 (예: 2027).")
    st.divider()
    new_weather = source_block("weather", "② 시장 날씨 · 유동인구", C.WEATHER_FIELDS, src["weather"],
                               "날짜 + 시장명으로 매출과 연결해요.")
    st.divider()
    st.markdown("##### ③ 팀 리스트 · 정규시장")
    l = src["lists"]
    a, b = st.columns([3, 2])
    lid = a.text_input("구글시트 주소 또는 ID", l["sheet_id"], key="src_lists_id")
    c = st.columns(4)
    reg = c[0].text_input("정규팀리스트 탭", l["regular_tab"])
    pil = c[1].text_input("파일럿리스트 탭", l["pilot_tab"])
    gue = c[2].text_input("게스트리스트 탭", l["guest_tab"])
    mkt = c[3].text_input("정규시장 탭", l["market_tab"])
    st.caption("팀 리스트 탭에서 찾을 헤더 이름 — 위쪽 제목 행은 건너뛰고, 팀명 헤더가 있는 행부터 읽어요. "
               "소속팀·카테고리는 분석 페이지의 '분류 기준'으로 쓰여요.")
    ah = l.get("attr_headers") or {}
    h = st.columns(5)
    team_h = h[0].text_input("팀명 헤더", l.get("team_header") or "팀명")
    attr_h = {a: h[i + 1].text_input(f"{a} 헤더", ah.get(a, a), key=f"src_attr_{a}") for i, a in enumerate(C.TEAM_ATTRS)}
    if st.button("👀 팀 리스트 미리보기", key="src_lists_pv"):
        list_preview(store.sheet_id_from(lid), {"정규": reg, "파일럿": pil, "게스트": gue}, mkt,
                     team_h.strip() or "팀명", attr_h)
    x, y, _ = st.columns([1, 1, 3])
    if x.button("💾 연결 설정 저장", type="primary"):
        store.put("sources", {"sales": new_sales, "weather": new_weather,
                              "lists": {"sheet_id": store.sheet_id_from(lid), "regular_tab": reg.strip(),
                                        "team_header": team_h.strip() or "팀명",
                                        "attr_headers": {k: v.strip() for k, v in attr_h.items()},
                                        "pilot_tab": pil.strip(), "guest_tab": gue.strip(), "market_tab": mkt.strip()}})
        D.clear_cache()
        st.success("저장했어요. 데이터를 다시 불러옵니다.")
        st.rerun()
    if y.button("↩️ 기본값으로"):
        store.put("sources", {})
        D.clear_cache()
        st.rerun()


# ── 내보내기 ──────────────────────────────────────────────────
def target_rows(sheet_id, tab, n=12):
    gc = store.gclient()
    if gc is None and not D.SAMPLE_MODE:
        raise RuntimeError("구글시트 쓰기(서비스 계정)가 설정돼 있지 않아요.")
    if D.SAMPLE_MODE and gc is None:
        raw = D.read_tab(sheet_id, tab)
        return [list(raw.columns)] + raw.astype(str).values.tolist()[:n - 1]
    ws = gc.open_by_key(sheet_id).worksheet(tab)
    return ws.get_values(f"A1:Z{n}")


def auto_match(rows, df):
    """Claude 가 대상 시트 서식을 보고 변수 → 열 매칭을 제안"""
    sample = df.head(3).astype(str).to_dict("records")
    prompt = (
        "구글시트 '대상 서식'에 아래 '데이터'를 써 넣으려고 합니다.\n"
        f"[대상 서식: 위에서부터 행 단위, 각 행은 A열부터]\n{json.dumps(rows, ensure_ascii=False)}\n\n"
        f"[데이터 변수 목록]\n{json.dumps(list(df.columns), ensure_ascii=False)}\n"
        f"[데이터 예시]\n{json.dumps(sample, ensure_ascii=False)}\n\n"
        "각 변수를 어느 열에 넣으면 되는지 서식의 헤더 의미로 판단하세요. 맞는 열이 없는 변수는 빼세요. "
        "헤더가 있는 행 번호(header_row, 1부터)와 데이터를 쓰기 시작할 행(start_row, 보통 헤더 바로 아래이고 "
        "이미 값이 있으면 그 아래 첫 빈 행)도 정하세요.\n"
        '형식: {"mapping": {"변수": "열문자"}, "header_row": 1, "start_row": 2, "notes": "판단 근거를 짧게"}')
    return ai.ask_json("당신은 스프레드시트 서식을 분석해 열을 매칭하는 도우미입니다.", prompt, 1500)


def export_ui(ctx):
    presets = store.get("exports", []) or []
    names = ["(새로 만들기)"] + [p["name"] for p in presets]
    a, b = st.columns([2, 3])
    pname = a.selectbox("저장된 내보내기 설정", names, key="ex_preset")
    p = next((x for x in presets if x["name"] == pname), {}) if pname != names[0] else {}
    b.caption("자주 쓰는 내보내기(예: 구청 월간 보고 양식)는 저장해 두면 다음에 열 매칭 없이 바로 쓸 수 있어요.")

    st.markdown("##### ① 보낼 데이터")
    c = st.columns([3, 3, 2, 2])
    ds_names = list(DS.DATASETS)
    ds = c[0].selectbox("데이터 종류", ds_names, index=ds_names.index(p["dataset"]) if p.get("dataset") in ds_names else 0,
                        key=f"ex_ds_{pname}")
    c[0].caption(DS.DATASETS[ds])
    mks = sorted(ctx["md"]["시장명"].unique())
    sel_mk = c[1].multiselect("시장", mks, default=[m for m in p.get("markets", []) if m in mks], placeholder="전체",
                              key=f"ex_mk_{pname}")
    last = ctx["md"]["날짜"].max()
    start = c[2].date_input("시작일", pd.Timestamp(f"{last.year}-01-01"), key=f"ex_s_{pname}")
    end = c[3].date_input("종료일", last, key=f"ex_e_{pname}")
    df = DS.build(ctx, ds, sel_mk, start, end)
    if df.empty:
        st.info("조건에 맞는 데이터가 없어요.")
        return
    st.caption(f"{len(df):,}행 · {len(df.columns)}개 변수")

    st.markdown("##### ② 보낼 곳 (구글시트)")
    pend = st.session_state.pop(f"ex_pending_{pname}", None)
    if pend:
        st.session_state[f"ex_hr_{pname}"], st.session_state[f"ex_sr_{pname}"] = pend
    c = st.columns([4, 2, 1, 1, 2])
    url = c[0].text_input("구글시트 주소", p.get("sheet", ""), key=f"ex_url_{pname}",
                          placeholder="https://docs.google.com/spreadsheets/d/…")
    tab = c[1].text_input("탭 이름", p.get("tab", "시트1"), key=f"ex_tab_{pname}")
    header_row = c[2].number_input("헤더 행", 0, 50, int(p.get("header_row", 1)), key=f"ex_hr_{pname}",
                                   help="0이면 헤더를 쓰지 않아요")
    start_row = c[3].number_input("시작 행", 1, 100000, int(p.get("start_row", 2)), key=f"ex_sr_{pname}")
    mode = c[4].radio("쓰기 방식", ["지정 행부터 덮어쓰기", "아래 빈 행에 이어쓰기"],
                      index=0 if p.get("mode", "덮어쓰기").startswith("지정") or p.get("mode") == "덮어쓰기" else 1,
                      key=f"ex_mode_{pname}")

    st.markdown("##### ③ 변수 → 열 매칭")
    mkey = f"ex_map_{pname}_{ds}"
    if mkey not in st.session_state:
        saved = p.get("map") if p.get("dataset") == ds else None
        st.session_state[mkey] = saved or {col: D.col_letter(i) for i, col in enumerate(df.columns)}
    m1, m2, _ = st.columns([2, 2, 3])
    if m1.button("🤖 클로드 자동 매칭", help="대상 시트의 위쪽 행(서식)을 읽고 Claude 가 열을 맞춰 줘요"):
        if not ai.available():
            ai.missing_notice("자동 매칭")
        elif not url.strip():
            st.warning("구글시트 주소를 먼저 넣어 주세요.")
        else:
            try:
                with st.spinner("Claude 가 서식을 읽는 중…"):
                    rows = target_rows(store.sheet_id_from(url), tab)
                    res = auto_match(rows, df)
                st.session_state[mkey] = {k: v for k, v in res.get("mapping", {}).items() if k in df.columns}
                st.session_state[f"{mkey}_note"] = res.get("notes", "")
                st.session_state[f"ex_pending_{pname}"] = (int(res.get("header_row", header_row)),
                                                           int(res.get("start_row", start_row)))
                st.session_state.pop(f"{mkey}_ed", None)
                st.rerun()
            except Exception as e:
                st.error(f"자동 매칭 실패: {e}")
    if m2.button("↺ 순서대로 (A, B, C…)"):
        st.session_state[mkey] = {col: D.col_letter(i) for i, col in enumerate(df.columns)}
        st.session_state.pop(f"{mkey}_ed", None)
        st.rerun()
    if st.session_state.get(f"{mkey}_note"):
        st.info("🤖 Claude 제안 — 아래 매칭을 확인하고 필요하면 고쳐 주세요.\n\n" + st.session_state[f"{mkey}_note"])
    cur = st.session_state[mkey]
    letters = [""] + [D.col_letter(i) for i in range(40)]
    medit = st.data_editor(
        pd.DataFrame([{"변수": col, "예시 값": str(df[col].iloc[0]), "열": cur.get(col, "")} for col in df.columns]),
        hide_index=True, disabled=["변수", "예시 값"], key=f"{mkey}_ed",
        column_config={"열": st.column_config.SelectboxColumn("보낼 열 (비우면 안 보냄)", options=letters)})
    mapping = {r["변수"]: r["열"] for _, r in medit.iterrows() if r["열"]}
    dup = pd.Series(list(mapping.values())).duplicated()
    if dup.any():
        st.error("같은 열에 두 변수가 매칭돼 있어요: " + ", ".join(sorted(set(pd.Series(list(mapping.values()))[dup]))))
        return

    st.markdown("##### ④ 미리보기 → 확인 후 내보내기")
    if not mapping:
        st.info("매칭된 변수가 없어요.")
        return
    cols_sorted = sorted(mapping.items(), key=lambda kv: D.letter_index(kv[1]))
    pv = pd.DataFrame({f"{L}열 · {v}": DS.to_cells(df[v].head(12)) for v, L in cols_sorted})
    pv.index = [f"{start_row + i}행" if mode.startswith("지정") else f"+{i+1}" for i in range(len(pv))]
    st.dataframe(pv)
    st.caption(f"총 {len(df):,}행을 '{tab}' 탭의 " + (f"{start_row}행부터" if mode.startswith("지정") else "마지막 값 아래부터")
               + " 씁니다. 매칭되지 않은 열은 건드리지 않아요.")
    write_header = header_row > 0 and st.checkbox("헤더 행에 변수 이름도 쓰기", value=False, key=f"ex_wh_{pname}")
    ok = st.checkbox("미리보기를 확인했어요. 이대로 보내 주세요.", key=f"ex_ok_{pname}")
    e1, e2, _ = st.columns([1.2, 1.5, 3])
    if e1.button("📤 내보내기", type="primary", disabled=not ok):
        do_export(url, tab, df, mapping, header_row, start_row, mode, write_header)
    with e2.popover("💾 이 설정 저장"):
        nm = st.text_input("설정 이름", p.get("name", ""), key=f"ex_pn_{pname}")
        if st.button("저장", key=f"ex_save_{pname}") and nm.strip():
            new = {"name": nm.strip(), "dataset": ds, "markets": sel_mk, "sheet": url, "tab": tab,
                   "header_row": int(header_row), "start_row": int(start_row), "mode": mode, "map": mapping}
            store.put("exports", [x for x in presets if x["name"] != nm.strip()] + [new])
            st.success("저장했어요.")


def do_export(url, tab, df, mapping, header_row, start_row, mode, write_header):
    gc = store.gclient()
    if gc is None:
        st.error("구글시트 쓰기(서비스 계정)가 설정돼 있지 않아 보낼 수 없어요. 대신 아래 엑셀로 내려받아 붙여 넣으세요.")
        return
    try:
        sh = gc.open_by_key(store.sheet_id_from(url))
        try:
            ws = sh.worksheet(tab)
        except Exception:
            ws = sh.add_worksheet(tab, rows=max(len(df) + start_row + 10, 100), cols=26)
        if not mode.startswith("지정"):
            used = max(len(ws.col_values(D.letter_index(L) + 1)) for L in mapping.values())
            start_row = max(used + 1, header_row + 1)
        end_row = start_row + len(df) - 1
        if ws.row_count < end_row:
            ws.add_rows(end_row - ws.row_count + 10)
        body = []
        for v, L in mapping.items():
            body.append({"range": f"{L}{start_row}:{L}{end_row}", "values": [[x] for x in DS.to_cells(df[v])]})
            if write_header:
                body.append({"range": f"{L}{header_row}", "values": [[v]]})
        ws.batch_update(body, value_input_option="USER_ENTERED")
        st.success(f"✅ {len(df):,}행을 '{tab}' 탭 {start_row}~{end_row}행에 보냈어요.")
    except Exception as e:
        msg = str(e)
        if "403" in msg or "PERMISSION" in msg.upper():
            msg += f"\n\n→ 그 시트를 `{store.service_account_email()}` 에 편집자로 공유했는지 확인해 주세요."
        st.error(f"내보내기 실패: {msg}")


# ── 백업 ──────────────────────────────────────────────────────
def backup_ui():
    st.caption("목표(KPI)·연결 설정·팀명 정리·내보내기 설정을 JSON 파일로 백업하거나 되살려요. "
               "구글 서비스 계정을 연결하지 않았다면 앱이 재시작될 때 설정이 사라지니 꼭 백업해 두세요.")
    st.download_button("⬇️ 설정 백업 내려받기", store.export_json(), "마르쉐_대시보드_설정.json", "application/json")
    up = st.file_uploader("백업 파일로 되살리기", type=["json"])
    if up is not None and st.button("되살리기", type="primary"):
        try:
            store.import_json(up.read().decode("utf-8"))
            D.clear_cache()
            st.success("되살렸어요.")
            st.rerun()
        except Exception as e:
            st.error(f"실패: {e}")
