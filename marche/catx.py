"""출점팀 카테고리별 분석 (날짜별·시장별 페이지 공용)

분류 기준: 팀분류(매출 원본) / 소속팀 / 카테고리1 / 카테고리2 / 카테고리3 / 카테고리 전체(1~3 합침)
"""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from . import config as C
from . import data as D
from . import ui

MAX_LINES = 7   # 추이 그래프에 색으로 구분할 최대 분류 수 (나머지는 '그 외')


def dim_picker(df, key, label="분류 기준", default=None):
    opts = D.dims(df)
    if default not in opts:
        default = "카테고리1" if "카테고리1" in opts else opts[0]
    dim = st.segmented_control(label, opts, default=default, key=key, selection_mode="single")
    dim = dim or default
    if dim == C.CAT_ALL:
        st.caption("카테고리 전체: 팀이 가진 카테고리1~3 각각에 한 번씩 들어가요. 그래서 분류별 합계를 더하면 전체 매출보다 커요.")
    elif dim != "팀분류":
        st.caption(f"'{dim}'은 팀 리스트(정규·파일럿·게스트)에서 가져와요. 리스트에 값이 없는 팀은 '{C.UNSET}'으로 묶여요.")
    return dim


def colors(names):
    return ui.cat_colors(names)


def summary(t, dim):
    """분류별 요약 표 (t: team_day 일부)"""
    x = D.by_dim(t, dim)
    g = (x.groupby("분류").agg(출점=("출점팀", "count"), 팀수=("출점팀", "nunique"), 총매출=("매출", "sum"),
                             평균매출=("매출", "mean"), 중앙값=("매출", "median"),
                             최고매출=("매출", "max"), 최저매출=("매출", "min")).reset_index())
    top = x.sort_values("매출", ascending=False).drop_duplicates("분류").set_index("분류")["출점팀"]
    g["최고 매출 팀"] = g["분류"].map(top)
    base = t["매출"].sum()
    g["매출 비중(%)"] = g["총매출"] / base * 100 if base else np.nan
    return g.sort_values("총매출", ascending=False).reset_index(drop=True)


# ════════════════════════════════════════════════════════════════
# 시장 하루
# ════════════════════════════════════════════════════════════════
def day_section(td, mk, d, prev_date, key):
    day = td[(td["날짜"] == d) & (td["시장명"] == mk)]
    st.markdown("##### 🏷️ 카테고리별 분석")
    dim = dim_picker(td, f"{key}_dim")
    g = summary(day, dim)
    if prev_date is not None:
        p = td[(td["날짜"] == prev_date) & (td["시장명"] == mk)]
        pg = summary(p, dim)[["분류", "팀수", "총매출", "평균매출"]].rename(
            columns={"팀수": "직전 팀수", "총매출": "직전 총매출", "평균매출": "직전 평균매출"})
        g = g.merge(pg, on="분류", how="outer")
        g["평균매출 증감(%)"] = D.pct(g["평균매출"], g["직전 평균매출"])
        g["총매출 증감(%)"] = D.pct(g["총매출"], g["직전 총매출"])
    g = g.sort_values("총매출", ascending=False, na_position="last")
    left, right = st.columns([3, 2])
    with right:
        gg = g.dropna(subset=["평균매출"]).sort_values("평균매출")
        fig = go.Figure()
        fig.add_trace(go.Bar(y=gg["분류"], x=gg["평균매출"], orientation="h", marker_color=C.SERIES[0],
                             showlegend=False, customdata=np.stack([gg["팀수"], gg["총매출"]], axis=1),
                             hovertemplate="%{y}<br>팀당 평균 %{x:,.0f}원<br>%{customdata[0]}팀 · 총 %{customdata[1]:,.0f}원<extra></extra>"))
        if prev_date is not None:
            fig.add_trace(go.Scatter(y=gg["분류"], x=gg["직전 평균매출"], mode="markers", name="직전 같은 시장",
                                     marker=dict(symbol="diamond", size=10, color="#333"),
                                     hovertemplate="%{y}<br>직전 %{x:,.0f}원<extra></extra>"))
        ui.base_layout(fig, height=max(260, 28 * len(gg) + 90),
                       title=dict(text=f"{dim}별 팀당 평균 매출", font=dict(size=13)))
        fig.update_yaxes(type="category")
        ui.chart(fig, key=f"{key}_bar_{dim}")
    with left:
        ui.table(g, f"{key}_tbl_{dim}",
                 money=["총매출", "평균매출", "중앙값", "최고매출", "최저매출", "직전 총매출", "직전 평균매출"],
                 count=["출점", "팀수", "직전 팀수"], pct=["평균매출 증감(%)", "총매출 증감(%)"], dec=["매출 비중(%)"],
                 hidden=["출점", "중앙값", "최저매출", "직전 총매출"], pinned=["분류"],
                 download_name=f"{d:%Y%m%d}_{mk}_{dim}별")
    return dim


# ════════════════════════════════════════════════════════════════
# 시장 기간
# ════════════════════════════════════════════════════════════════
def period_section(t, m, td_all, key):
    """t: 기간·시장으로 거른 team_day, m: 같은 범위 market_day, td_all: 전체 (전년 비교용)"""
    if t.empty:
        st.info("데이터가 없어요.")
        return
    dim = dim_picker(t, f"{key}_dim")
    x = D.by_dim(t, dim)

    # ── 요약 + 전년 같은 기간 ──
    g = summary(t, dim)
    s, e = t["날짜"].min(), t["날짜"].max()
    prev = td_all[(td_all["날짜"] >= s - pd.DateOffset(years=1)) & (td_all["날짜"] <= e - pd.DateOffset(years=1))
                  & (td_all["시장명"].isin(t["시장명"].unique()))]
    if not prev.empty:
        pg = summary(prev, dim)[["분류", "출점", "평균매출"]].rename(columns={"출점": "전년 출점", "평균매출": "전년 평균매출"})
        g = g.merge(pg, on="분류", how="left")
        g["평균매출 전년대비(%)"] = D.pct(g["평균매출"], g["전년 평균매출"])
    st.markdown(f"**{dim}별 요약** <span class='muted'>({s:%Y-%m-%d} ~ {e:%Y-%m-%d}"
                f"{', 전년 같은 기간과 비교' if not prev.empty else ''})</span>", unsafe_allow_html=True)
    ui.table(g, f"{key}_sum_{dim}", money=["총매출", "평균매출", "중앙값", "최고매출", "최저매출", "전년 평균매출"],
             count=["출점", "팀수", "전년 출점"], pct=["평균매출 전년대비(%)"], dec=["매출 비중(%)"],
             hidden=["중앙값", "최저매출"], pinned=["분류"], download_name=f"{dim}별_요약")

    a, b = st.columns(2)
    with a:   # 팀당 평균 매출 (막대)
        gg = g.sort_values("평균매출")
        fig = go.Figure(go.Bar(y=gg["분류"], x=gg["평균매출"], orientation="h", marker_color=C.SERIES[0],
                               customdata=np.stack([gg["출점"], gg["매출 비중(%)"].fillna(0)], axis=1),
                               hovertemplate="%{y}<br>팀당 평균 %{x:,.0f}원<br>출점 %{customdata[0]}회 · "
                                             "매출 비중 %{customdata[1]:.1f}%<extra></extra>"))
        ui.base_layout(fig, height=max(280, 26 * len(gg) + 90), legend=False,
                       title=dict(text="팀당 평균 매출", font=dict(size=13)))
        fig.update_yaxes(type="category")
        ui.chart(fig, key=f"{key}_avg_{dim}")
    with b:   # 매출 비중 (막대)
        gg = g.sort_values("총매출")
        fig = go.Figure(go.Bar(y=gg["분류"], x=gg["총매출"], orientation="h", marker_color=C.SERIES[2],
                               text=[f"{v:.1f}%" for v in gg["매출 비중(%)"].fillna(0)], textposition="outside",
                               hovertemplate="%{y}<br>총매출 %{x:,.0f}원<extra></extra>"))
        ui.base_layout(fig, height=max(280, 26 * len(gg) + 90), legend=False,
                       title=dict(text="총매출과 비중", font=dict(size=13)))
        fig.update_yaxes(type="category")
        ui.chart(fig, key=f"{key}_tot_{dim}")

    # ── 시장일별 추이 ──
    st.markdown(f"**{dim}별 추이**")
    c1, c2 = st.columns([2, 3])
    metric = c1.radio("지표", ["팀당 평균매출", "총매출", "출점 팀 수"], horizontal=True, key=f"{key}_trend_m")
    order = g.sort_values("총매출", ascending=False)["분류"].tolist()
    pick = c2.multiselect("보일 분류 (최대 7개)", order, default=[o for o in order if o != C.UNSET][:min(5, MAX_LINES)],
                          max_selections=MAX_LINES, key=f"{key}_trend_pick_{dim}")
    unit = "월" if t["날짜"].nunique() > 24 else "시장일"
    xx = x.assign(기간=x["날짜"].dt.to_period("M").dt.to_timestamp() if unit == "월" else x["날짜"])
    tr = (xx.groupby(["기간", "분류"]).agg(총매출=("매출", "sum"), 팀수=("출점팀", "nunique"), 출점=("출점팀", "count"))
            .reset_index())
    tr["팀당 평균매출"] = tr["총매출"] / tr["출점"]
    col = {"팀당 평균매출": "팀당 평균매출", "총매출": "총매출", "출점 팀 수": "팀수"}[metric]
    cmap = colors(pick)
    fig = go.Figure()
    for c in pick:
        d_ = tr[tr["분류"] == c].sort_values("기간")
        fig.add_trace(go.Scatter(x=d_["기간"], y=d_[col], mode="lines+markers", name=c,
                                 line=dict(color=cmap.get(c, C.OTHER_GRAY), width=2), marker=dict(size=7),
                                 hovertemplate=f"{c}<br>%{{x|%Y-%m-%d}}<br>{metric} %{{y:,.0f}}<extra></extra>"))
    ui.base_layout(fig, height=360)
    ui.date_axis(fig)
    ui.chart(fig, key=f"{key}_trend_{dim}_{metric}")
    st.caption(f"{unit} 단위 · 범례를 누르면 그 분류를 숨길 수 있어요.")

    # ── 외부요인 × 카테고리 ──
    st.markdown(f"**날씨 · 기온에 따른 {dim}별 팀당 평균 매출**")
    st.caption("같은 분류 안에서 '맑음' 대비 몇 % 다른지 보여 줘요. 비 오는 날 유독 떨어지는 분류, 더운 날 오르는 분류를 찾을 수 있어요.")
    from .pages.market import wgroup, WG_ORDER
    w = m[["날짜", "시장명", "날씨", "대표기온", "총방문객"]]
    xw = x.merge(w, on=["날짜", "시장명"], how="left")
    xw["날씨구분"] = xw["날씨"].map(wgroup)
    xw["기온구간"] = pd.cut(xw["대표기온"], [-50, 10, 20, 28, 60], right=False,
                         labels=["10°C 미만", "10~20°C", "20~28°C", "28°C 이상"]).astype(str)
    w1, w2 = st.columns(2)
    for colw, field, cols_order, base_col in [(w1, "날씨구분", WG_ORDER, "맑음"),
                                              (w2, "기온구간", ["10°C 미만", "10~20°C", "20~28°C", "28°C 이상"], "20~28°C")]:
        pv = xw.pivot_table(index="분류", columns=field, values="매출", aggfunc="mean")
        cnt = xw.pivot_table(index="분류", columns=field, values="매출", aggfunc="count")
        pv = pv[[c for c in cols_order if c in pv.columns]]
        if pv.empty:
            colw.info("날씨 데이터가 없어요.")
            continue
        pv = pv.reindex([o for o in order if o in pv.index])
        rel = pv.div(pv[base_col], axis=0).sub(1).mul(100) if base_col in pv.columns else None
        with colw:
            if rel is not None:
                z = rel.drop(columns=base_col)
                txt = [[f"{v:+.0f}%<br>({int(cnt.loc[i, c]) if pd.notna(cnt.loc[i, c]) else 0}회)" if pd.notna(v) else ""
                        for c, v in zip(z.columns, row)] for i, row in zip(z.index, z.values)]
                lim = float(np.nanmax(np.abs(z.values))) if np.isfinite(z.values).any() else 10
                fig = go.Figure(go.Heatmap(
                    z=z.values, x=list(z.columns), y=list(z.index), text=txt, texttemplate="%{text}",
                    colorscale=[[0, "#c8372d"], [0.5, "#f2f2f2"], [1, "#257de0"]], zmid=0, zmin=-lim, zmax=lim,
                    colorbar=dict(title="%", thickness=10), xgap=2, ygap=2,
                    hovertemplate="%{y} · %{x}<br>" + base_col + " 대비 %{z:+.1f}%<extra></extra>"))
                ui.base_layout(fig, height=max(240, 30 * len(z) + 80), legend=False,
                               title=dict(text=f"'{base_col}' 대비 팀당 평균 매출", font=dict(size=12)))
                fig.update_yaxes(type="category", autorange="reversed")
                ui.chart(fig, key=f"{key}_heat_{field}_{dim}")
            tbl = pv.reset_index()
            ui.table(tbl, f"{key}_wtbl_{field}_{dim}", money=[c for c in tbl.columns if c != "분류"], pinned=["분류"],
                     download_name=f"{dim}별_{field}_평균매출")
    st.caption("표본(출점 횟수)이 적은 칸은 우연일 수 있으니 괄호 속 횟수를 같이 보세요.")

    # ── 시장일별 구성 (쌓은 막대) ──
    with st.expander(f"시장일별 {dim} 매출 구성 (쌓은 막대)"):
        top = [o for o in order if o != C.UNSET][:MAX_LINES]
        comp = x.assign(분류=x["분류"].where(x["분류"].isin(top), "그 외"))
        cd = comp.groupby(["날짜", "분류"])["매출"].sum().reset_index()
        cm = colors(top)
        cm["그 외"] = C.OTHER_GRAY
        fig = go.Figure()
        for c in top + ["그 외"]:
            s_ = cd[cd["분류"] == c]
            if s_.empty:
                continue
            fig.add_trace(go.Bar(x=s_["날짜"], y=s_["매출"], name=c, marker_color=cm[c],
                                 marker_line=dict(color="white", width=1),
                                 hovertemplate=f"{c}<br>%{{x|%Y-%m-%d}}<br>%{{y:,.0f}}원<extra></extra>"))
        ui.base_layout(fig, height=380, barmode="stack")
        ui.date_axis(fig)
        ui.chart(fig, key=f"{key}_stack_{dim}")
    return dim
