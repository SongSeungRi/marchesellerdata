"""📅 날짜별 분석 — 시장 하루(예: 11/8 농부시장@목동)의 출점팀 매출"""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from .. import config as C
from .. import data as D
from .. import ui

SORTS = {
    "매출": "매출",
    "직전 같은 시장 대비(%)": "직전같은시장 대비(%)",
    "직전 시장 대비(%)": "직전시장 대비(%)",
    "최근 1년 평균 대비(%)": "1년평균 대비(%)",
    "직전 같은 시장 대비(원)": "직전같은시장 대비(원)",
    "팀명": "출점팀",
    "팀분류": "팀분류",
}


def pick_day(md, key):
    latest = md.iloc[0]
    mk_order = md.drop_duplicates("시장명")["시장명"].tolist()     # 최근 개최 순
    c1, c2, c3 = st.columns([2, 2, 3])
    mk = c1.selectbox("시장", mk_order, index=mk_order.index(latest["시장명"]), key=f"{key}_mk")
    dates = md[md["시장명"] == mk]["날짜"].tolist()
    d = c2.selectbox("날짜", dates, format_func=lambda x: f"{x:%Y-%m-%d (%a)}".replace("Sat", "토")
                     .replace("Sun", "일").replace("Mon", "월").replace("Tue", "화").replace("Wed", "수")
                     .replace("Thu", "목").replace("Fri", "금"), key=f"{key}_d_{mk}")
    c3.caption("기본값은 가장 최근 시장이에요.")
    return mk, d


def build_list(td, mk, d):
    day = td[(td["날짜"] == d) & (td["시장명"] == mk)].copy()
    prev = D.previous_for_day(td, d, mk)
    t = day.merge(prev, on="출점팀", how="left")
    t["직전같은시장 대비(원)"] = t["매출"] - t["직전같은시장 매출"]
    t["직전같은시장 대비(%)"] = D.pct(t["매출"], t["직전같은시장 매출"])
    t["직전시장 대비(%)"] = D.pct(t["매출"], t["직전시장 매출"])
    t["1년평균 대비(%)"] = D.pct(t["매출"], t["최근1년 평균"])
    t["순위"] = t["매출"].rank(ascending=False, method="min").astype(int)
    t["분류내 순위"] = t.groupby("팀분류")["매출"].rank(ascending=False, method="min").astype(int)
    t["매출 비중(%)"] = t["매출"] / t["매출"].sum() * 100
    return t


LIST_COLS = ["순위", "분류내 순위", "팀분류", "출점팀", "리스트", "매출", "매출 비중(%)",
             "직전같은시장일", "직전같은시장 매출", "직전같은시장 대비(원)", "직전같은시장 대비(%)",
             "직전시장일", "직전시장명", "직전시장 매출", "직전시장 대비(%)",
             "최근1년 평균", "최근1년 출점", "1년평균 대비(%)", "지속가능기금"]


def render(ctx):
    td, md = ctx["td"], ctx["md"]
    ui.hero("📅 날짜별 분석", "시장 하루의 출점팀 매출 — 누가 잘 됐고 누가 놓치면 안 되는지")
    mk, d = pick_day(md, "daily")
    row = md[(md["시장명"] == mk) & (md["날짜"] == d)].iloc[0]
    prev_md = md[(md["시장명"] == mk) & (md["날짜"] < d)].sort_values("날짜")
    pr = prev_md.iloc[-1] if not prev_md.empty else None
    t = build_list(td, mk, d)

    # ── 헤드라인 ─────────────────────────────────────────
    cmp_txt = "" if pr is None else f" · 비교: 직전 같은 시장 {pr['날짜']:%Y-%m-%d}"
    st.markdown(f"#### {mk} · {d:%Y년 %m월 %d일}  <span class='muted'>{ui.weather_label(row['날씨'], row.get('대표기온'))}"
                f"{cmp_txt}</span>",
                unsafe_allow_html=True)
    k = st.columns(6)

    def delta(cur, col):
        if pr is None or pd.isna(pr[col]) or pd.isna(cur) or not pr[col]:
            return None
        return f"{(cur - pr[col]) / pr[col] * 100:+.1f}%"
    k[0].metric("총 매출", D.fmt_val(row["매출"], "총매출"), delta(row["매출"], "매출"))
    k[1].metric("출점팀", f"{row['출점팀수']:,}팀", None if pr is None else f"{row['출점팀수'] - pr['출점팀수']:+,}팀")
    k[2].metric("팀당 평균", D.fmt_val(row["팀당평균매출"], "총매출"), delta(row["팀당평균매출"], "팀당평균매출"))
    k[3].metric("방문객", D.fmt_val(row["총방문객"], "총방문객"), delta(row["총방문객"], "총방문객"))
    k[4].metric("방문객당 매출", D.won(row["방문객당매출"]), delta(row["방문객당매출"], "방문객당매출"))
    k[5].metric("지속가능기금", D.fmt_val(row["지속가능기금"], "총매출"), delta(row["지속가능기금"], "지속가능기금"))

    # ── 조치 필요 ─────────────────────────────────────────
    with st.container(border=True):
        a, b, c = st.columns([2, 2, 3])
        base = a.radio("비교 기준", ["직전 같은 시장", "최근 1년 평균"], horizontal=True, key="daily_alert_base")
        thr = b.slider("하락 기준", -80, -10, -30, step=5, format="%d%%", key="daily_alert_thr")
        col = "직전같은시장 대비(%)" if base == "직전 같은 시장" else "1년평균 대비(%)"
        down = t[t[col] <= thr].sort_values(col)
        up = t[t[col] >= abs(thr)].sort_values(col, ascending=False)
        new = t[t["최근1년 출점"].isna()]
        c.markdown(f"**🔔 놓치지 말 팀** — 하락 {len(down)}팀 · 급상승 {len(up)}팀 · 최근 1년 첫 출점 {len(new)}팀")
        x1, x2, x3 = st.columns(3)
        for colw, title, df_, cls in [(x1, "🔻 크게 떨어진 팀", down, "down"), (x2, "🔺 크게 오른 팀", up, "up"),
                                      (x3, "🌱 새로 나온 팀", new, "flat")]:
            with colw:
                st.markdown(f"**{title}**")
                if df_.empty:
                    st.caption("없음")
                for _, r in df_.head(8).iterrows():
                    v = r[col]
                    tail = ui.pill(v) if pd.notna(v) else ""
                    st.markdown(f"<div style='font-size:13px;margin:2px 0'>{r['출점팀']} <span class='muted'>"
                                f"{r['팀분류']} · {r['매출']:,.0f}원</span> {tail}</div>", unsafe_allow_html=True)
                if len(df_) > 8:
                    st.caption(f"외 {len(df_) - 8}팀 — 아래 표에서 정렬해 보세요")

    # ── 팀분류별 요약 ─────────────────────────────────────
    st.markdown("##### 팀분류별 요약")
    cat = (t.groupby("팀분류").agg(팀수=("출점팀", "nunique"), 총매출=("매출", "sum"), 평균매출=("매출", "mean"),
                                 최고매출=("매출", "max"), 최저매출=("매출", "min")).reset_index())
    if pr is not None:
        p = td[(td["날짜"] == pr["날짜"]) & (td["시장명"] == mk)]
        pc = p.groupby("팀분류").agg(직전팀수=("출점팀", "nunique"), 직전총매출=("매출", "sum"),
                                  직전평균매출=("매출", "mean")).reset_index()
        cat = cat.merge(pc, on="팀분류", how="outer")
        cat["평균매출 증감(%)"] = D.pct(cat["평균매출"], cat["직전평균매출"])
    cat["매출 비중(%)"] = cat["총매출"] / cat["총매출"].sum() * 100
    cat = cat.sort_values("총매출", ascending=False)
    cmap = ui.cat_colors(td["팀분류"].unique())
    left, right = st.columns([3, 2])
    with left:
        ui.table(cat, "daily_cat", money=["총매출", "평균매출", "최고매출", "최저매출", "직전총매출", "직전평균매출"],
                 count=["팀수", "직전팀수"], pct=["평균매출 증감(%)"], dec=["매출 비중(%)"],
                 download_name=f"{d:%Y%m%d}_{mk}_팀분류요약")
    with right:
        fig = go.Figure()
        fig.add_trace(go.Bar(x=cat["팀분류"], y=cat["평균매출"], name="이번 시장", showlegend=False,
                             marker_color=[cmap.get(c, C.MUTED) for c in cat["팀분류"]],
                             hovertemplate="%{x}<br>팀당 평균 %{y:,.0f}원<extra>이번</extra>"))
        if pr is not None:
            fig.add_trace(go.Scatter(x=cat["팀분류"], y=cat["직전평균매출"], mode="markers", name="직전 같은 시장",
                                     marker=dict(symbol="diamond", size=12, color="#333"),
                                     hovertemplate="%{x}<br>직전 %{y:,.0f}원<extra></extra>"))
        ui.base_layout(fig, height=300, title=dict(text="팀분류별 팀당 평균 매출", font=dict(size=13)))
        ui.chart(fig, key="daily_cat_chart")

    # ── 출점팀 순위 ───────────────────────────────────────
    st.markdown("##### 출점팀 매출 순위")
    s1, s2, s3, s4 = st.columns([2, 1.3, 2, 2])
    sort_label = s1.selectbox("정렬 기준", list(SORTS), key="daily_sort")
    order = s2.radio("순서", ["높은순", "낮은순"], horizontal=True, key="daily_order")
    lists = sorted(t["리스트"].unique().tolist())
    lf = s3.multiselect("리스트 구분", lists, placeholder="전체", key="daily_list_f")
    topn = len(t) if len(t) <= 10 else s4.slider("그래프에 보일 팀 수", 10, len(t), min(40, len(t)), key="daily_topn")
    cats = ["전체"] + cat["팀분류"].tolist()
    tabs = st.tabs([f"{c} ({len(t) if c == '전체' else int((t['팀분류'] == c).sum())})" for c in cats])
    picked_team = None
    for tab, c in zip(tabs, cats):
        with tab:
            v = t if c == "전체" else t[t["팀분류"] == c]
            if lf:
                v = v[v["리스트"].isin(lf)]
            asc = order == "낮은순"
            if SORTS[sort_label] in ("출점팀", "팀분류"):
                asc = not asc
            v = v.sort_values(SORTS[sort_label], ascending=asc, na_position="last")
            chosen = team_bar(v.head(topn), cmap, f"daily_bar_{c}")
            st.caption("표의 열 제목을 눌러도 정렬돼요. 행을 선택하거나 그래프 막대를 누르면 아래에 그 팀의 매출 흐름이 나와요.")
            idx = ui.table(v[LIST_COLS], f"daily_list_{c}",
                           money=["매출", "직전같은시장 매출", "직전같은시장 대비(원)", "직전시장 매출", "최근1년 평균", "지속가능기금"],
                           count=["순위", "분류내 순위", "최근1년 출점"],
                           pct=["직전같은시장 대비(%)", "직전시장 대비(%)", "1년평균 대비(%)"], dec=["매출 비중(%)"],
                           dates=["직전같은시장일", "직전시장일"], hidden=["분류내 순위", "매출 비중(%)", "직전시장명", "최근1년 출점", "지속가능기금"],
                           select=True, pinned=["출점팀"], download_name=f"{d:%Y%m%d}_{mk}_{c}_출점팀매출")
            if idx is not None:
                picked_team = v.loc[idx, "출점팀"]
            elif chosen:
                picked_team = chosen

    if picked_team:
        team_detail(td, picked_team, mk, d)


def team_bar(v, cmap, key):
    if v.empty:
        return None
    v = v.iloc[::-1]
    fig = go.Figure()
    fig.add_trace(go.Bar(
        y=v["출점팀"], x=v["매출"], orientation="h", name="이번 매출", showlegend=False,
        marker_color=[cmap.get(c, C.MUTED) for c in v["팀분류"]],
        customdata=np.stack([v["출점팀"], v["팀분류"], v["직전같은시장 매출"].fillna(-1),
                             v["직전같은시장 대비(%)"].fillna(0)], axis=1),
        hovertemplate="%{customdata[0]} (%{customdata[1]})<br>매출 %{x:,.0f}원<br>"
                      "직전 같은 시장 %{customdata[2]:,.0f}원 (%{customdata[3]:+.1f}%)<extra></extra>"))
    fig.add_trace(go.Scatter(
        y=v["출점팀"], x=v["직전같은시장 매출"], mode="markers", name="직전 같은 시장",
        marker=dict(symbol="diamond", size=9, color="#333"), hoverinfo="skip"))
    ui.base_layout(fig, height=max(260, 22 * len(v) + 90))
    fig.update_yaxes(type="category", tickfont=dict(size=11))
    pts = ui.chart(fig, key=key, select=True)
    if pts:
        try:
            return pts[0]["customdata"][0]
        except Exception:
            return None
    return None


def team_detail(td, team, mk, d):
    h = td[td["출점팀"] == team].sort_values("날짜")
    st.markdown(f"##### 🔎 {team} 매출 흐름")
    a, b, c, e = st.columns(4)
    a.metric("전체 출점", f"{len(h)}회")
    b.metric("평균 매출", D.won(h["매출"].mean()))
    c.metric(f"{mk} 평균", D.won(h[h["시장명"] == mk]["매출"].mean()))
    e.metric("최고 매출", D.won(h["매출"].max()))
    fig = go.Figure()
    other = h[h["시장명"] != mk]
    same = h[h["시장명"] == mk]
    fig.add_trace(go.Scatter(x=other["날짜"], y=other["매출"], mode="markers", name="다른 시장",
                             marker=dict(size=8, color=C.MUTED), text=other["시장명"],
                             hovertemplate="%{x|%Y-%m-%d} %{text}<br>%{y:,.0f}원<extra></extra>"))
    fig.add_trace(go.Scatter(x=same["날짜"], y=same["매출"], mode="lines+markers", name=mk,
                             line=dict(color=C.SERIES[0], width=2), marker=dict(size=8),
                             hovertemplate="%{x|%Y-%m-%d}<br>%{y:,.0f}원<extra></extra>"))
    fig.add_vline(x=d, line_dash="dot", line_color="#999")
    ui.base_layout(fig, height=320)
    ui.date_axis(fig)
    ui.chart(fig, key=f"team_detail_{team}")
    with st.expander("출점 내역 전체"):
        ui.table(h[["날짜", "시장명", "팀분류", "매출", "지속가능기금"]].sort_values("날짜", ascending=False),
                 f"team_hist_{team}", money=["매출", "지속가능기금"], dates=["날짜"], download_name=f"{team}_출점내역")
