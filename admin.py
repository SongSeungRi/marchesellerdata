"""
마르쉐 시장 데이터 대시보드 (관리자용 PC 페이지)

Streamlit Cloud: 이 저장소로 만든 앱(marchesellerdata-test1)의 Main file 을 admin.py 로 지정합니다.
출점팀용 조회 페이지(app.py)와 같은 구글 시트를 읽습니다.

선택 설정 (.streamlit/secrets.toml, 자세한 내용은 README_대시보드.md):
  admin_password       관리자 비밀번호
  anthropic_api_key    Claude 기능(자동 열 매칭, 보고서 작성)
  [gcp_service_account] 구글시트 쓰기(목표 저장, 내보내기, 팀 리스트 추가)
"""
import pandas as pd
import streamlit as st

from marche import data, nav, store, ui
from marche.pages import connect, daily, home, kpi, market, report, teams

st.set_page_config(page_title="마르쉐 시장 데이터", page_icon="🌿", layout="wide")
st.markdown(ui.CSS, unsafe_allow_html=True)


def login():
    ui.hero("🌿 마르쉐 시장 데이터", "시장기획팀 · 마르쉐 직원용 데이터 대시보드")
    c, _ = st.columns([1, 2])
    with c:
        with st.form("login"):
            pw = st.text_input("비밀번호", type="password")
            if st.form_submit_button("들어가기", type="primary", width="stretch"):
                if pw.strip() == store.admin_password():
                    st.session_state["admin_ok"] = True
                    st.rerun()
                else:
                    st.error("비밀번호가 맞지 않아요.")


def sidebar(ctx):
    sales = ctx["sales"]
    with st.sidebar:
        st.markdown("### 🌿 마르쉐 시장 데이터")
        if not sales.empty:
            st.caption(f"매출 데이터 {sales['날짜'].min():%Y.%m.%d} ~ {sales['날짜'].max():%Y.%m.%d} · "
                       f"{len(sales):,}건")
        if st.button("🔄 데이터 새로고침", width="stretch",
                     help="구글시트를 고친 뒤 누르면 바로 반영돼요 (평소에는 하루 1번 자동 갱신)"):
            data.clear_cache()
            st.rerun()
        if store.backend() == "gsheet":
            st.caption("💾 설정 저장: 구글시트 연결됨")
        else:
            st.caption("💾 설정 저장: 임시 (앱 재시작 시 초기화) — [데이터 연결] 페이지에서 백업하세요")
        if data.SAMPLE_MODE:
            st.warning("샘플 데이터로 보는 중")
        if ctx["errors"]:
            with st.expander(f"⚠️ 불러오기 경고 {len(ctx['errors'])}건"):
                for e in ctx["errors"]:
                    st.caption(e)
        if st.button("로그아웃", width="stretch"):
            st.session_state["admin_ok"] = False
            st.rerun()


def main():
    if not st.session_state.get("admin_ok"):
        login()
        return

    with st.spinner("데이터 불러오는 중..."):
        sales, weather, lists, reg_markets, errors = data.load_all()
    td = data.team_day(sales) if not sales.empty else pd.DataFrame()
    md = data.market_day(td, weather) if not td.empty else pd.DataFrame()
    ctx = dict(sales=sales, weather=weather, lists=lists, regular_markets=reg_markets,
               errors=errors, td=td, md=md)

    def wrap(fn, need=True):
        def _page():
            if need and sales.empty:
                st.error("매출 데이터를 불러오지 못했어요. [데이터 연결] 페이지에서 원본 시트 설정을 확인해 주세요.")
                for e in errors:
                    st.caption(e)
                return
            fn(ctx)
        _page.__name__ = fn.__module__.split(".")[-1]
        return _page

    daily_page = st.Page(wrap(daily.render), title="날짜별 분석 (시장 하루)", icon="📅", url_path="daily")
    nav.PAGES["daily"] = daily_page
    pages = {
        "한눈에": [st.Page(wrap(home.render), title="홈", icon="🏠", url_path="home", default=True)],
        "분석": [
            st.Page(wrap(kpi.render), title="KPI · 목표 달성률", icon="🎯", url_path="kpi"),
            daily_page,
            st.Page(wrap(market.render), title="시장별 분석 (기간)", icon="📍", url_path="market"),
        ],
        "데이터 관리": [
            st.Page(wrap(connect.render, need=False), title="데이터 연결 · 내보내기", icon="🔗", url_path="connect"),
            st.Page(wrap(report.render), title="보고서 작성", icon="📝", url_path="report"),
            st.Page(wrap(teams.render), title="팀명 · 리스트 대조", icon="🧹", url_path="teams"),
        ],
    }
    navigation = st.navigation(pages)
    sidebar(ctx)
    navigation.run()


main()
