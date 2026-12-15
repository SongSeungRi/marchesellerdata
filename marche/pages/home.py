"""🏠 홈 — 한눈에 보기"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from .. import config as C
from .. import data as D
from .. import nav, ui
from . import daily, kpi


def render(ctx):
    td, md, sales = ctx["td"], ctx["md"], ctx["sales"]
    year = int(md["연도"].max())
    ui.hero("🌿 마르쉐 시장 데이터", f"최근 시장 · {year}년 목표 달성 · 놓치지 말 팀을 한 화면에")

    # ── 최근 시장 ────────────────────────────────────────
    st.markdown("##### 최근 시장")
    recent = md.head(4)
    cols = st.columns(len(recent))
    for col, (_, r) in zip(cols, recent.iterrows()):
        prev = md[(md["시장명"] == r["시장명"]) & (md["날짜"] < r["날짜"])].sort_values("날짜")
        dv = D.pct(pd.Series([r["매출"]]), pd.Series([prev.iloc[-1]["매출"]]))[0] if not prev.empty else None
        with col:
            st.markdown(
                f"<div class='card'><div class='t'>{r['날짜']:%Y-%m-%d} · {ui.weather_label(r['날씨'], r.get('대표기온'))}</div>"
                f"<div style='font-weight:700'>{r['시장명']}</div>"
                f"<div class='v'>{D.fmt_val(r['매출'], '총매출')}</div>"
                f"<div class='s'>{r['출점팀수']}팀 · 방문객 {D.fmt_val(r['총방문객'], '총방문객')}</div>"
                f"<div class='s'>직전 같은 시장 대비 {ui.pill(dv)}</div></div>", unsafe_allow_html=True)
            if st.button("자세히 보기", key=f"home_go_{r['라벨']}", width="stretch"):
                nav.go_daily(r["시장명"], r["날짜"])

    left, right = st.columns([3, 2])
    # ── 목표 달성 ────────────────────────────────────────
    with left:
        st.markdown(f"##### {year}년 목표 달성")
        k = kpi.load_kpi(year)
        if not k["quant"]:
            st.info("올해 목표가 아직 없어요. [KPI · 목표 달성률] 페이지에서 정해 주세요.")
        else:
            ev, asof = kpi.evaluate(ctx, year, k, k["markets"])
            show = ev[["시장", "지표", "목표", "실적(누계)", "달성률(%)", "기대 진도(%)", "상태"]]
            ui.table(show, "home_kpi", money=["목표", "실적(누계)"], dec=["달성률(%)", "기대 진도(%)"],
                     download_name=f"{year}_KPI")
            st.caption(f"기준일 {asof:%Y-%m-%d} · 기대 진도 = 작년 이맘때까지 쌓인 비율")
        st.markdown("##### 월별 매출 — 올해 vs 작년")
        mm = md[md["연도"].isin([year - 1, year])].groupby(["연도", "월"])["매출"].sum().reset_index()
        fig = go.Figure()
        for y, color in [(year - 1, C.MUTED), (year, C.SERIES[0])]:
            s = mm[mm["연도"] == y]
            fig.add_trace(go.Bar(x=s["월"], y=s["매출"], name=f"{y}년", marker_color=color,
                                 hovertemplate=f"{y}년 %{{x}}월<br>%{{y:,.0f}}원<extra></extra>"))
        ui.base_layout(fig, height=300, barmode="group", bargap=0.25, bargroupgap=0.08)
        fig.update_xaxes(tickmode="array", tickvals=list(range(1, 13)), ticktext=[f"{m}월" for m in range(1, 13)])
        ui.chart(fig, key="home_month")

    # ── 놓치지 말 팀 ─────────────────────────────────────
    with right:
        last = md.iloc[0]
        t = daily.build_list(td, last["시장명"], last["날짜"])
        st.markdown(f"##### 🔔 놓치지 말 팀 <span class='muted'>({last['날짜']:%m/%d} {last['시장명']})</span>",
                    unsafe_allow_html=True)
        down = t[t["직전같은시장 대비(%)"] <= -30].sort_values("직전같은시장 대비(%)")
        low = t.sort_values("매출").head(5)
        st.caption("직전 같은 시장보다 30% 이상 떨어진 팀")
        if down.empty:
            st.caption("없음 👍")
        for _, r in down.head(6).iterrows():
            st.markdown(f"<div style='font-size:13px'>{r['출점팀']} <span class='muted'>{r['소속팀']} · "
                        f"{r['매출']:,.0f}원 (직전 {r['직전같은시장 매출']:,.0f}원)</span> {ui.pill(r['직전같은시장 대비(%)'])}</div>",
                        unsafe_allow_html=True)
        st.caption("이번 시장 매출 하위 5팀")
        for _, r in low.iterrows():
            st.markdown(f"<div style='font-size:13px'>{r['출점팀']} <span class='muted'>{r['소속팀']} · "
                        f"{r['매출']:,.0f}원</span></div>", unsafe_allow_html=True)

        st.markdown(f"##### {year}년 시장별")
        cur = md[md["연도"] == year].groupby("시장명").agg(개최=("날짜", "count"), 총매출=("매출", "sum"),
                                                        시장일평균=("매출", "mean")).reset_index()
        prev = md[md["연도"] == year - 1].groupby("시장명")["매출"].mean()
        cur["시장일평균 전년대비(%)"] = D.pct(cur["시장일평균"], cur["시장명"].map(prev))
        ui.table(cur.sort_values("총매출", ascending=False), "home_mk", money=["총매출", "시장일평균"], count=["개최"],
                 pct=["시장일평균 전년대비(%)"], download_name=f"{year}_시장별")

        unreg = sales[sales["리스트"] == "미등록"]["출점팀"].nunique() if "리스트" in sales else 0
        if unreg:
            st.warning(f"팀 리스트에 없는 팀 이름이 {unreg}개 있어요 → [팀명 · 리스트 대조] 페이지에서 정리해 주세요.")
