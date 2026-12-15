"""🧹 팀명 · 리스트 대조 — 매출 원본의 출점팀명을 정규/파일럿/게스트 리스트와 맞춰 보기"""
import difflib
import re

import pandas as pd
import streamlit as st

from .. import data as D
from .. import store, ui

ACTIONS = ["보류", "이름 바로잡기", "정규리스트에 추가", "파일럿리스트에 추가", "게스트리스트에 추가"]


def norm(s):
    return re.sub(r"[\s·\.\-_()\[\]]", "", str(s)).lower()


def suggest(name, pool):
    """비슷한 리스트 팀명 + 유사도"""
    if not pool:
        return "", 0.0
    n = norm(name)
    exact = [p for p in pool if norm(p) == n]
    if exact:
        return exact[0], 1.0
    best = difflib.get_close_matches(n, [norm(p) for p in pool], n=1, cutoff=0.5)
    if not best:
        return "", 0.0
    match = next(p for p in pool if norm(p) == best[0])
    return match, difflib.SequenceMatcher(None, n, best[0]).ratio()


def render(ctx):
    sales, lists = ctx["sales"], ctx["lists"]
    ui.hero("🧹 팀명 · 리스트 대조", "매출 원본의 출점팀명이 정규·파일럿·게스트 리스트에 있는지 확인하고 바로잡아요.")
    log = st.session_state.pop("tm_log", None)
    if log:
        with st.container(border=True):
            st.success("적용했어요.")
            for line in log:
                st.caption(line)
    pool = sorted({str(t) for v in lists.values() for t in v["df"]["팀명"] if str(t).strip()})
    found = {k: len(v["df"]) for k, v in lists.items()}
    c = st.columns(5)
    c[0].metric("정규리스트", f"{found.get('정규', 0)}팀")
    c[1].metric("파일럿리스트", f"{found.get('파일럿', 0)}팀")
    c[2].metric("게스트리스트", f"{found.get('게스트', 0)}팀")
    years = sorted(sales["연도"].unique(), reverse=True)
    ys = c[3].multiselect("확인할 연도", years, default=years[:1], key="tm_years")
    s = sales[sales["연도"].isin(ys)] if ys else sales
    un = s[s["리스트"] == "미등록"]
    c[4].metric("리스트에 없는 팀명", f"{un['출점팀'].nunique()}개")
    missing_lists = [k for k in ["정규", "파일럿", "게스트"] if k not in lists]
    if missing_lists:
        st.warning(f"{', '.join(missing_lists)}리스트 탭을 읽지 못했어요. [데이터 연결] 페이지에서 탭 이름을 확인해 주세요.")

    t1, t2, t3 = st.tabs(["❗ 리스트에 없는 팀", "📋 리스트별 출점 현황", "🔧 이름 바로잡기 목록"])
    with t1:
        unmatched(un, pool, lists)
    with t2:
        coverage(s, lists)
    with t3:
        fixes()


def unmatched(un, pool, lists):
    if un.empty:
        st.success("모든 출점팀명이 리스트와 맞아요 👍")
        return
    g = (un.groupby("출점팀").agg(출점=("날짜", "count"), 첫출점=("날짜", "min"), 마지막출점=("날짜", "max"),
                               소속팀=("소속팀", lambda x: ""),   # 리스트에 없는 팀이라 비워 둠 (추가할 때 입력)
                               시장=("시장명", lambda x: ", ".join(sorted(set(x)))), 총매출=("매출", "sum"))
           .reset_index().sort_values("출점", ascending=False))
    sg = g["출점팀"].map(lambda n: suggest(n, pool))
    g["비슷한 리스트 팀명"] = sg.map(lambda x: x[0])
    g["유사도(%)"] = sg.map(lambda x: round(x[1] * 100))
    g["조치"] = g["유사도(%)"].map(lambda v: "이름 바로잡기" if v >= 100 else "보류")   # 띄어쓰기·기호만 다른 경우만 자동 제안
    g["바로잡을 이름"] = g["비슷한 리스트 팀명"]
    st.caption("유사도 100% = 띄어쓰기·기호만 다른 같은 이름이라 미리 '이름 바로잡기'로 골라 뒀어요. 그 외에는 직접 확인 후 고르세요. 조치를 고르고 [적용]을 누르세요. "
               "'이름 바로잡기'는 대시보드 안에서 이름을 합쳐 보여 주고, 원하면 원본 매출 시트의 칸도 고쳐요. "
               "'리스트에 추가'는 해당 리스트 탭 맨 아래에 새 행을 붙여요.")
    ed = st.data_editor(
        g[["출점팀", "출점", "첫출점", "마지막출점", "소속팀", "시장", "총매출", "비슷한 리스트 팀명", "유사도(%)",
           "조치", "바로잡을 이름"]],
        hide_index=True, key="tm_editor", height=min(40 + 35 * len(g), 560),
        disabled=["출점팀", "출점", "첫출점", "마지막출점", "시장", "총매출", "비슷한 리스트 팀명", "유사도(%)"],
        column_config={
            "출점": st.column_config.NumberColumn(format="localized"),
            "총매출": st.column_config.NumberColumn(format="localized"),
            "첫출점": st.column_config.DateColumn(format="YYYY-MM-DD"),
            "마지막출점": st.column_config.DateColumn(format="YYYY-MM-DD"),
            "조치": st.column_config.SelectboxColumn(options=ACTIONS, required=True),
            "바로잡을 이름": st.column_config.SelectboxColumn(options=pool, help="리스트에 있는 정확한 팀명"),
            "소속팀": st.column_config.TextColumn(help="리스트에 추가할 때 함께 적혀요"),
        })
    with st.expander("원본 행 보기 (어느 시트·몇 행인지)"):
        pick = st.selectbox("팀", g["출점팀"].tolist(), key="tm_rows_pick")
        rows = un[un["출점팀"] == pick][["날짜", "시장명", "원본탭", "원본행", "원본팀명", "매출"]]
        ui.table(rows, "tm_rows", money=["매출"], count=["원본행"], dates=["날짜"])

    todo = ed[ed["조치"] != "보류"]
    fix_sheet = st.checkbox("이름 바로잡기 할 때 원본 매출 시트의 팀명 칸도 고치기 (서비스 계정 필요)", value=False,
                            key="tm_fix_sheet")
    st.caption(f"적용할 조치 {len(todo)}건")
    if st.button("✅ 적용", type="primary", disabled=todo.empty):
        apply(todo, un, lists, fix_sheet)


def apply(todo, un, lists, fix_sheet):
    fix = dict(store.team_fix())
    log, manual = [], []
    for _, r in todo.iterrows():
        name, act = r["출점팀"], r["조치"]
        if act == "이름 바로잡기":
            target = r["바로잡을 이름"]
            if not target:
                log.append(f"⚠️ {name}: 바로잡을 이름이 비어 있어 건너뜀")
                continue
            for raw in un[un["출점팀"] == name]["원본팀명"].unique():
                fix[raw] = target
            log.append(f"✔ {name} → {target}")
            if fix_sheet:
                log += fix_source_cells(un[un["출점팀"] == name], target)
        else:
            label = act.replace("리스트에 추가", "")
            res = append_to_list(lists.get(label), name, r["소속팀"])
            (log if res.startswith("✔") else manual).append(res)
    store.put("team_fix", fix)
    D.clear_cache()
    st.session_state["tm_log"] = log + manual
    st.rerun()


def fix_source_cells(rows, target):
    gc = store.gclient()
    src = store.sources()["sales"]
    col = src["map"].get("출점팀", "")
    if gc is None or not D.is_letter(col):
        return ["⚠️ 원본 시트 수정은 서비스 계정 + 출점팀 열이 열 문자(예: G)로 설정돼 있어야 해요"]
    try:
        sh = gc.open_by_key(src["sheet_id"])
        out = []
        for tab, g in rows.groupby("원본탭"):
            ws = sh.worksheet(tab)
            ws.batch_update([{"range": f"{col}{int(r)}", "values": [[target]]} for r in g["원본행"]])
            out.append(f"  ↳ 매출 시트 '{tab}' 탭 {len(g)}칸 수정")
        return out
    except Exception as e:
        return [f"⚠️ 원본 시트 수정 실패: {e}"]


def append_to_list(info, name, cat):
    if not info or not info.get("header"):
        return f"⚠️ {name}: 리스트 탭을 찾지 못해 추가하지 못함"
    header = info["header"]
    team_h = store.sources()["lists"].get("team_header") or "팀명"
    row = []
    for h in header:
        if h == team_h:
            row.append(name)
        elif h == "소속팀":
            row.append(f"{cat}팀" if cat and not str(cat).endswith("팀") else (cat or ""))
        elif "분류" in h or "구분" in h:
            row.append(cat or "")
        elif "비밀번호" in h:
            row.append(f"{name}0000")    # 출점팀 조회 페이지 초기 비밀번호 규칙
        else:
            row.append("")
    gc = store.gclient()
    if gc is None:
        return f"📝 {name}: 서비스 계정이 없어 직접 추가해 주세요 → '{info['tab']}' 탭에 " + " | ".join(row)
    try:
        ws = gc.open_by_key(store.sources()["lists"]["sheet_id"]).worksheet(info["tab"])
        ws.append_row(row, value_input_option="USER_ENTERED")
        return f"✔ {name} → '{info['tab']}' 탭에 추가"
    except Exception as e:
        return f"⚠️ {name}: 추가 실패 ({e})"


def coverage(s, lists):
    g = s.groupby("리스트").agg(팀수=("출점팀", "nunique"), 출점=("출점팀", "count"), 총매출=("매출", "sum")).reset_index()
    ui.table(g, "tm_cov", money=["총매출"], count=["팀수", "출점"])
    active = set(s["출점팀"])
    rows = []
    for label, v in lists.items():
        for t in v["df"]["팀명"]:
            if t not in active:
                rows.append({"리스트": label, "팀명": t})
    st.markdown("**리스트에는 있지만 선택한 연도에 출점 기록이 없는 팀**")
    ui.table(pd.DataFrame(rows), "tm_inactive", download_name="출점기록없는팀")


def fixes():
    fix = store.team_fix()
    if not fix:
        st.caption("아직 바로잡은 이름이 없어요.")
        return
    df = pd.DataFrame([{"원본 팀명": k, "바로잡은 이름": v, "삭제": False} for k, v in fix.items()])
    ed = st.data_editor(df, hide_index=True, key="tm_fixes", disabled=["원본 팀명"])
    if st.button("💾 목록 저장"):
        store.put("team_fix", {r["원본 팀명"]: r["바로잡은 이름"] for _, r in ed.iterrows() if not r["삭제"]})
        D.clear_cache()
        st.rerun()
