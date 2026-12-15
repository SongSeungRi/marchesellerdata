"""📝 보고서 작성 — 기간·데이터를 고르고 목적을 쓰면 Claude 와 함께 초안 → 고정 양식으로 내보내기"""
import pandas as pd
import streamlit as st

from .. import ai
from .. import config as C
from .. import reports as R
from .. import ui
from . import kpi as K

FORMATS = {
    "Word (.docx)": ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    "한글에서 열기용 (.docx)": ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    "엑셀 (.xlsx)": ("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "PDF (.pdf)": ("pdf", "application/pdf"),
}
DEFAULT_BLOCKS = {
    "시장별 보고서": ["핵심 지표", "시장일별 표", "소속팀별 요약", "카테고리별 요약", "매출 상위·하위 팀", "날씨·방문객 영향", "전년 동기 대비"],
    "월별 보고서": ["핵심 지표", "시장별 비교", "시장일별 표", "소속팀별 요약", "카테고리별 요약", "매출 상위·하위 팀", "전년 동기 대비"],
    "연간 보고서": ["핵심 지표", "시장별 비교", "소속팀별 요약", "카테고리별 요약", "매출 상위·하위 팀", "날씨·방문객 영향",
                "전년 동기 대비", "KPI 달성 현황"],
}


def render(ctx):
    md = ctx["md"]
    ui.hero("📝 보고서 작성", "기간과 넣을 데이터를 고르고 목적을 쓰면, Claude 와 함께 초안을 만들어 문서로 내보내요.")
    st.markdown("##### ① 보고서 범위")
    c = st.columns([1.6, 2.4, 1.3, 1.3])
    rtype = c[0].selectbox("종류", C.REPORT_TYPES, key="rp_type")
    mk_all = md.drop_duplicates("시장명")["시장명"].tolist()
    last = md["날짜"].max()
    years = sorted(md["연도"].unique(), reverse=True)
    if rtype == "시장별 보고서":
        mk = c[1].selectbox("시장", mk_all, key="rp_mk1")
        markets = [mk]
        have = md[md["시장명"] == mk]["날짜"]
        start = c[2].date_input("시작일", pd.Timestamp(f"{have.max().year}-01-01"), key="rp_s")
        end = c[3].date_input("종료일", have.max(), key="rp_e")
    elif rtype == "월별 보고서":
        markets = c[1].multiselect("시장 (비우면 전체)", mk_all, placeholder="전체", key="rp_mks")
        y = c[2].selectbox("연도", years, key="rp_y")
        months = sorted(md[md["연도"] == y]["월"].unique())
        m = c[3].selectbox("월", months, index=len(months) - 1, format_func=lambda x: f"{x}월", key=f"rp_m_{y}")
        start = pd.Timestamp(year=y, month=m, day=1)
        end = start + pd.offsets.MonthEnd(0)
    else:
        markets = c[1].multiselect("시장 (비우면 전체)", mk_all, placeholder="전체", key="rp_mks_y")
        y = c[2].selectbox("연도", years, key="rp_y2")
        start, end = pd.Timestamp(f"{y}-01-01"), pd.Timestamp(f"{y}-12-31")
        c[3].caption(f"{y}년 1/1 ~ 12/31")

    blocks = st.multiselect("넣을 데이터", R.BLOCKS, default=DEFAULT_BLOCKS[rtype], key=f"rp_blocks_{rtype}")
    a, b = st.columns([3, 2])
    purpose = a.text_area("목적 · 요청사항", key="rp_purpose", height=110,
                          placeholder="예: 양천구 주무관에게 제출할 상반기 운영 결과. 방문객 증가와 지역 농부 참여를 강조해 주세요.")
    audience = b.text_input("보고 대상", "내부 공유", key="rp_aud")
    tone = b.radio("문체", ["~했음 (개조식)", "~했습니다 (서술식)"], horizontal=True, key="rp_tone")

    kpi_eval = None
    if "KPI 달성 현황" in blocks:
        k = K.load_kpi(pd.Timestamp(end).year)
        if k["quant"]:
            kpi_eval, _ = K.evaluate(ctx, pd.Timestamp(end).year, k, markets or k["markets"])
    pack = R.build_pack(ctx, rtype, markets, start, end, blocks, kpi_eval)
    if not pack["numbers"]:
        st.info("선택한 범위에 시장 데이터가 없어요.")
        return
    with st.expander(f"보고서에 들어갈 데이터 미리보기 ({len(pack['tables'])}개 표)"):
        st.write(pack["numbers"])
        for name, t in pack["tables"].items():
            st.markdown(f"**{name}**")
            st.dataframe(t, hide_index=True)

    st.markdown("##### ② 초안")
    sig = (rtype, tuple(markets), str(start), str(end), tuple(blocks))
    g1, g2, _ = st.columns([1.6, 1.6, 3])
    if g1.button("🤖 Claude 와 초안 쓰기", type="primary"):
        if not ai.available():
            ai.missing_notice("보고서 초안")
        else:
            try:
                with st.spinner("Claude 가 데이터를 읽고 초안을 쓰는 중… (30초 정도)"):
                    st.session_state["rp_draft"] = R.draft_with_claude(pack, purpose, audience, tone)
                    st.session_state["rp_sig"] = sig
                    st.session_state["rp_ver"] = st.session_state.get("rp_ver", 0) + 1
            except Exception as e:
                st.error(f"초안 작성 실패: {e}")
    if g2.button("📄 숫자로만 기본 초안"):
        st.session_state["rp_draft"] = R.draft_basic(pack, purpose)
        st.session_state["rp_sig"] = sig
        st.session_state["rp_ver"] = st.session_state.get("rp_ver", 0) + 1

    draft = st.session_state.get("rp_draft")
    if not draft:
        st.caption("초안을 만들면 여기서 고칠 수 있어요. Claude 없이도 '숫자로만 기본 초안'으로 시작할 수 있어요.")
        return
    if st.session_state.get("rp_sig") != sig:
        st.warning("범위나 데이터 선택이 바뀌었어요. 초안을 다시 만들면 새 숫자가 반영돼요.")
    v = st.session_state.get("rp_ver", 0)
    draft["title"] = st.text_input("제목", draft.get("title", ""), key=f"rp_t_{v}")
    draft["summary"] = st.text_area("요약", draft.get("summary", ""), height=120, key=f"rp_sum_{v}")
    secs = draft.get("sections", [])
    for i, s in enumerate(secs):
        with st.container(border=True):
            s["heading"] = st.text_input(f"소제목 {i + 1}", s.get("heading", ""), key=f"rp_h_{v}_{i}")
            s["body"] = st.text_area("본문", s.get("body", ""), height=150, key=f"rp_b_{v}_{i}",
                                     label_visibility="collapsed")
    sug = st.text_area("제언 및 후속 조치 (한 줄에 하나)", "\n".join(str(x) for x in draft.get("suggestions", []) if x),
                       key=f"rp_sg_{v}")
    draft["suggestions"] = [x for x in sug.split("\n") if x.strip()]
    st.session_state["rp_draft"] = draft

    if ai.available():
        req = st.chat_input("Claude 에게 수정 요청 (예: 요약을 3문장으로 줄이고 서교 시장 내용을 더 써 줘)")
        if req:
            try:
                with st.spinner("고치는 중…"):
                    st.session_state["rp_draft"] = R.revise_with_claude(pack, draft, req)
                    st.session_state["rp_ver"] = v + 1
                st.rerun()
            except Exception as e:
                st.error(f"수정 실패: {e}")

    st.markdown("##### ③ 내보내기")
    st.caption("문서 유형마다 양식은 하나로 고정돼 있어요: 머리말(마르쉐·시장기획팀) → 제목 → 보고 정보 표 → 요약 → "
               "핵심 지표 → 그래프 → 본문 → 제언 → 첨부 데이터. 한글(HWP)은 .docx 를 한글에서 열어 저장하면 돼요.")
    fmt = st.radio("형식", list(FORMATS), horizontal=True, key="rp_fmt")
    ext, mime = FORMATS[fmt]
    fname = f"{draft.get('title', '보고서')}.{ext}".replace("/", "·")
    if st.button("📦 파일 만들기"):
        try:
            with st.spinner("만드는 중…"):
                fn = {"docx": R.to_docx, "xlsx": R.to_xlsx, "pdf": R.to_pdf}[ext]
                st.session_state["rp_file"] = (fname, fn(pack, draft), mime)
        except Exception as e:
            st.error(f"파일 만들기 실패: {e}")
    if st.session_state.get("rp_file"):
        n, b, m = st.session_state["rp_file"]
        st.download_button(f"⬇️ {n} 내려받기", b, n, m, type="primary")
