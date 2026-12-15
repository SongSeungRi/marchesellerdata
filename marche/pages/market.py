"""📍 시장별 분석 — 한 시장의 기간 전체 (예: 2023~2026 농부시장@목동)"""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from .. import config as C
from .. import data as D
from .. import nav, ui

PANELS = ["매출", "방문객", "기온", "출점팀 수", "방문객당 매출", "팀당 평균 매출"]


def wgroup(w):
    w = str(w or "")
    if w in ("비", "눈", "소나기") or "비" in w or "눈" in w:
        return "비·눈"
    if w in ("맑음",):
        return "맑음"
    if w:
        return "흐림·구름"
    return "정보 없음"


WG_ORDER = ["맑음", "흐림·구름", "비·눈"]


def annual_table(md, td):
    """시장 연간 데이터: 시장일별 + 팀분류별 팀수/총매출/평균매출"""
    base = md[["날짜", "시장명", "날씨", "최고기온", "총방문객", "매출", "출점팀수", "팀당평균매출",
               "방문객당매출", "지속가능기금"]].copy()
    cd = D.category_by_day(td)
    cd = cd[cd.set_index(["날짜", "시장명"]).index.isin(base.set_index(["날짜", "시장명"]).index)]
    if not cd.empty:
        wide = cd.pivot_table(index=["날짜", "시장명"], columns="팀분류", values=["팀수", "총매출", "평균매출"])
        cats = sorted(cd["팀분류"].unique())
        wide.columns = [f"{c}·{v}" for v, c in wide.columns]
        wide = wide[[f"{c}·{v}" for c in cats for v in ["팀수", "총매출", "평균매출"] if f"{c}·{v}" in wide.columns]]
        base = base.merge(wide.reset_index(), on=["날짜", "시장명"], how="left")
    return base.sort_values("날짜")


def render(ctx):
    td, md = ctx["td"], ctx["md"]
    ui.hero("📍 시장별 분석", "날씨·유동인구 같은 외부 요인과 출점팀 매출이 어떻게 함께 움직이는지")
    years = sorted(md["연도"].unique().tolist())
    mk_order = md.drop_duplicates("시장명")["시장명"].tolist()
    c1, c2, c3 = st.columns([2, 2, 2])
    mk = c1.selectbox("시장", ["전체 시장"] + mk_order, index=1 if mk_order else 0, key="mk_market")
    have = sorted(md[md["시장명"] == mk]["연도"].unique().tolist()) if mk != "전체 시장" else years
    lo, hi = (min(have), max(have)) if have else (min(years), max(years))
    if lo == hi:
        y0 = y1 = c2.selectbox("연도", [lo], key=f"mk_year1_{mk}")
    else:
        y0, y1 = c2.slider("기간(연도)", lo, hi, (hi, hi), key=f"mk_years_{mk}")
    months = c3.multiselect("월 (비우면 전체)", list(range(1, 13)), format_func=lambda m: f"{m}월",
                            placeholder="전체", key="mk_months")

    m = md[(md["연도"] >= y0) & (md["연도"] <= y1)]
    t = td[(td["연도"] >= y0) & (td["연도"] <= y1)]
    if mk != "전체 시장":
        m, t = m[m["시장명"] == mk], t[t["시장명"] == mk]
    if months:
        m, t = m[m["월"].isin(months)], t[t["월"].isin(months)]
    if not ui.need_data(m):
        return
    period = f"{y0}년" if y0 == y1 else f"{y0}~{y1}년"
    st.markdown(f"#### {mk} · {period}{' · ' + ','.join(f'{x}월' for x in months) if months else ''}")

    k = st.columns(6)
    k[0].metric("개최", f"{len(m)}회")
    k[1].metric("총 매출", D.fmt_val(m["매출"].sum(), "총매출"))
    k[2].metric("시장일 평균 매출", D.fmt_val(m["매출"].mean(), "총매출"))
    k[3].metric("평균 출점팀", f"{m['출점팀수'].mean():.1f}팀")
    k[4].metric("평균 방문객", D.fmt_val(m["총방문객"].mean(), "총방문객"))
    k[5].metric("방문객당 매출", D.won(m["매출"].sum() / m.loc[m["총방문객"] > 0, "총방문객"].sum()
                                  if (m["총방문객"] > 0).any() else np.nan))

    if y0 != y1:
        yearly(m, t)

    t_flow, t_rel, t_cat, t_tbl = st.tabs(["📈 흐름 한눈에", "🔗 외부요인 관계", "🧺 팀분류 구성", "📋 연간 데이터 표"])
    with t_flow:
        flow(m, t, mk)
    with t_rel:
        relation(m)
    with t_cat:
        composition(t)
    with t_tbl:
        tbl = annual_table(m, t)
        money = [c for c in tbl.columns if c in ("매출", "팀당평균매출", "방문객당매출", "지속가능기금")
                 or c.endswith("총매출") or c.endswith("평균매출")]
        count = ["총방문객", "출점팀수"] + [c for c in tbl.columns if c.endswith("팀수")]
        st.caption("시장일 1행 = 날짜 · 시장명 · 날씨 · 유동인구 · 매출 · 출점팀 수 + 팀분류별(팀수·총매출·평균매출). "
                   "행을 선택하면 그날의 출점팀 순위를 볼 수 있어요.")
        idx = ui.table(tbl, f"mk_tbl_{mk}_{y0}_{y1}", money=money, count=count, dec=["최고기온"], dates=["날짜"],
                       hidden=["지속가능기금"], select=True, pinned=["날짜"],
                       download_name=f"{mk}_{period}_연간데이터")
        if idx is not None:
            day_peek(td, tbl.loc[idx, "시장명"], tbl.loc[idx, "날짜"])


def yearly(m, t):
    y = (m.groupby("연도").agg(개최=("날짜", "count"), 총매출=("매출", "sum"), 시장일평균=("매출", "mean"),
                              평균출점팀=("출점팀수", "mean"), 총방문객=("총방문객", "sum"),
                              평균방문객=("총방문객", "mean")).reset_index())
    y["팀당 평균매출"] = y["연도"].map(t.groupby("연도")["매출"].mean())
    y["총매출 증감(%)"] = D.pct(y["총매출"], y["총매출"].shift())
    y["시장일평균 증감(%)"] = D.pct(y["시장일평균"], y["시장일평균"].shift())
    st.markdown("##### 연도별 비교")
    a, b = st.columns([3, 2])
    with a:
        ui.table(y, "mk_yearly", money=["총매출", "시장일평균", "팀당 평균매출"], count=["개최", "총방문객", "평균방문객"],
                 dec=["평균출점팀"], pct=["총매출 증감(%)", "시장일평균 증감(%)"], download_name="연도별비교")
    with b:
        fig = go.Figure(go.Bar(x=y["연도"].astype(str), y=y["시장일평균"], marker_color=C.SERIES[0],
                               text=[D.fmt_val(v, "총매출") for v in y["시장일평균"]], textposition="outside",
                               hovertemplate="%{x}년<br>시장일 평균 %{y:,.0f}원<extra></extra>"))
        ui.base_layout(fig, height=260, legend=False, title=dict(text="시장일 평균 매출", font=dict(size=13)))
        ui.chart(fig, key="mk_yearly_chart")


def flow(m, t, mk):
    a, b = st.columns([3, 2])
    panels = a.multiselect("보일 그래프 (위아래로 같은 날짜 축)", PANELS, default=PANELS[:4], key="mk_panels")
    years = sorted(m["연도"].unique())
    view = b.radio("보기", ["시간순", "연도 겹쳐 보기"] if len(years) > 1 else ["시간순"], horizontal=True,
                   key="mk_view")
    if not panels:
        return
    col = {"매출": ("매출", "원"), "방문객": ("총방문객", "명"), "기온": ("대표기온", "°C"),
           "출점팀 수": ("출점팀수", "팀"), "방문객당 매출": ("방문객당매출", "원"), "팀당 평균 매출": ("팀당평균매출", "원")}
    d = m.sort_values("날짜").copy()
    d["아이콘"] = d["날씨"].map(lambda w: C.WEATHER_ICONS.get(str(w), ""))
    fig = make_subplots(rows=len(panels), cols=1, shared_xaxes=True, vertical_spacing=0.04,
                        subplot_titles=[f"{p} ({col[p][1]})" for p in panels])
    ycolors = ui.series_colors([str(y) for y in years])
    for i, p in enumerate(panels, start=1):
        c, unit = col[p]
        if view == "시간순":
            groups = [("", d)]
        else:
            groups = [(str(y), d[d["연도"] == y]) for y in years]
        for gname, g in groups:
            x = g["날짜"] if view == "시간순" else g["날짜"].map(lambda v: v.replace(year=2000))
            color = C.SERIES[0] if view == "시간순" else ycolors[gname]
            cd = np.stack([g["시장명"], g["날씨"].fillna(""), g["날짜"].dt.strftime("%Y-%m-%d")], axis=1)
            hover = f"%{{customdata[2]}} %{{customdata[0]}}<br>{p} %{{y:,.0f}}{unit}<br>%{{customdata[1]}}<extra>{gname}</extra>"
            if p in ("매출", "출점팀 수") and view == "시간순":
                fig.add_trace(go.Bar(x=x, y=g[c], marker_color=color, customdata=cd, hovertemplate=hover,
                                     text=g["아이콘"] if p == "매출" else None, textposition="outside",
                                     showlegend=False, name=p), row=i, col=1)
            else:
                fig.add_trace(go.Scatter(x=x, y=g[c], mode="lines+markers", line=dict(color=color, width=2),
                                         marker=dict(size=7), customdata=cd, hovertemplate=hover,
                                         name=gname or p, legendgroup=gname,
                                         showlegend=(view != "시간순" and i == 1)), row=i, col=1)
    ui.base_layout(fig, height=170 * len(panels) + 80, legend=view != "시간순")
    fig.update_annotations(font_size=12, x=0, xanchor="left")
    if view != "시간순":
        fig.update_xaxes(tickformat="%m월")
    else:
        ui.date_axis(fig)
    pts = ui.chart(fig, key=f"mk_flow_{mk}_{view}", select=True)
    st.caption("점이나 막대를 누르면 그날의 출점팀 순위가 아래에 나와요. 범례를 누르면 그 연도를 숨길 수 있어요.")
    if pts:
        try:
            cd = pts[0]["customdata"]
            day_peek(t, cd[0], pd.Timestamp(cd[2]))
        except Exception:
            pass


def relation(m):
    d = m.copy()
    d["날씨구분"] = d["날씨"].map(wgroup)
    ok = d.dropna(subset=["총방문객"])
    ok = ok[ok["총방문객"] > 0]
    a, b = st.columns([3, 2])
    with a:
        st.markdown("**방문객 수와 매출**")
        if len(ok) >= 3:
            fig = go.Figure()
            gcol = dict(zip(WG_ORDER, C.SERIES[:3]))
            for g in WG_ORDER + ["정보 없음"]:
                s = ok[ok["날씨구분"] == g]
                if s.empty:
                    continue
                fig.add_trace(go.Scatter(
                    x=s["총방문객"], y=s["매출"], mode="markers", name=g,
                    marker=dict(size=10, color=gcol.get(g, C.OTHER_GRAY), line=dict(width=2, color="white")),
                    customdata=np.stack([s["날짜"].dt.strftime("%Y-%m-%d"), s["시장명"], s["날씨"]], axis=1),
                    hovertemplate="%{customdata[0]} %{customdata[1]}<br>방문객 %{x:,.0f}명<br>매출 %{y:,.0f}원"
                                  "<br>%{customdata[2]}<extra></extra>"))
            slope, icpt = np.polyfit(ok["총방문객"], ok["매출"], 1)
            xs = np.linspace(ok["총방문객"].min(), ok["총방문객"].max(), 20)
            fig.add_trace(go.Scatter(x=xs, y=slope * xs + icpt, mode="lines", name="추세선",
                                     line=dict(color="#555", dash="dash", width=2), hoverinfo="skip"))
            ui.base_layout(fig, height=360)
            fig.update_xaxes(title="방문객(명)", tickformat=",")
            fig.update_yaxes(title="매출(원)")
            ui.chart(fig, key="mk_scatter")
            r = ok["총방문객"].corr(ok["매출"])
            st.markdown(f"상관계수 **r = {r:.2f}** ({'강한' if abs(r) >= .7 else '보통' if abs(r) >= .4 else '약한'} 관계) · "
                        f"방문객 1,000명 늘 때 매출 약 **{slope*1000:,.0f}원** 변화 (추세선 기준, 시장일 {len(ok)}개)")
        else:
            st.info("방문객 데이터가 3개 이상 있어야 관계를 볼 수 있어요.")
    with b:
        st.markdown("**요인별 상관계수 (매출과)**")
        rows = []
        for lab, c in [("방문객", "총방문객"), ("기온(최고)", "대표기온"), ("출점팀 수", "출점팀수")]:
            s = d[[c, "매출"]].dropna()
            rows.append({"요인": lab, "상관계수 r": s[c].corr(s["매출"]) if len(s) >= 3 else np.nan, "표본": len(s)})
        ui.table(pd.DataFrame(rows), "mk_corr", dec=["상관계수 r"], count=["표본"])
        st.caption("r 이 1에 가까우면 함께 오르고, -1에 가까우면 반대로 움직여요. 0 근처는 관계가 약해요.")

    c1, c2 = st.columns(2)
    wg = (d.groupby("날씨구분").agg(시장일=("매출", "count"), 평균매출=("매출", "mean"),
                                 평균방문객=("총방문객", "mean"), 팀당평균=("팀당평균매출", "mean")).reset_index())
    wg["_o"] = wg["날씨구분"].map({g: i for i, g in enumerate(WG_ORDER + ["정보 없음"])})
    wg = wg.sort_values("_o").drop(columns="_o")
    with c1:
        st.markdown("**날씨별 평균**")
        fig = go.Figure(go.Bar(x=wg["날씨구분"], y=wg["평균매출"], marker_color=C.SERIES[0],
                               text=[f"{n}회" for n in wg["시장일"]], textposition="outside",
                               hovertemplate="%{x}<br>시장일 평균 매출 %{y:,.0f}원<extra></extra>"))
        ui.base_layout(fig, height=260, legend=False, title=dict(text="시장일 평균 매출", font=dict(size=12)))
        ui.chart(fig, key="mk_wbar")
        ui.table(wg, "mk_wtable", money=["평균매출", "팀당평균"], count=["시장일", "평균방문객"])
    with c2:
        st.markdown("**기온 구간별 평균**")
        bins = [-50, 10, 20, 28, 60]
        labels = ["10°C 미만", "10~20°C", "20~28°C", "28°C 이상"]
        d["기온구간"] = pd.cut(d["대표기온"], bins=bins, labels=labels, right=False)
        tg = (d.dropna(subset=["기온구간"]).groupby("기온구간", observed=True)
                .agg(시장일=("매출", "count"), 평균매출=("매출", "mean"), 평균방문객=("총방문객", "mean")).reset_index())
        if tg.empty:
            st.info("기온 데이터가 없어요.")
        else:
            fig = go.Figure(go.Bar(x=tg["기온구간"].astype(str), y=tg["평균매출"], marker_color=C.SERIES[0],
                                   text=[f"{n}회" for n in tg["시장일"]], textposition="outside",
                                   hovertemplate="%{x}<br>시장일 평균 매출 %{y:,.0f}원<extra></extra>"))
            ui.base_layout(fig, height=260, legend=False, title=dict(text="시장일 평균 매출", font=dict(size=12)))
            ui.chart(fig, key="mk_tbar")
            ui.table(tg.assign(기온구간=tg["기온구간"].astype(str)), "mk_ttable", money=["평균매출"],
                     count=["시장일", "평균방문객"])


def composition(t):
    if t.empty:
        return
    cd = t.groupby(["날짜", "팀분류"]).agg(총매출=("매출", "sum"), 팀수=("출점팀", "nunique")).reset_index()
    cd["평균매출"] = cd["총매출"] / cd["팀수"]
    cmap = ui.cat_colors(t["팀분류"].unique())
    order = cd.groupby("팀분류")["총매출"].sum().sort_values(ascending=False).index.tolist()
    metric = st.radio("지표", ["총매출", "팀당 평균매출", "팀 수"], horizontal=True, key="mk_comp_metric")
    col = {"총매출": "총매출", "팀당 평균매출": "평균매출", "팀 수": "팀수"}[metric]
    fig = go.Figure()
    for c in order:
        s = cd[cd["팀분류"] == c]
        if metric == "팀당 평균매출":
            fig.add_trace(go.Scatter(x=s["날짜"], y=s[col], mode="lines+markers", name=c,
                                     line=dict(color=cmap[c], width=2), marker=dict(size=7),
                                     hovertemplate=f"{c}<br>%{{x|%Y-%m-%d}}<br>%{{y:,.0f}}<extra></extra>"))
        else:
            fig.add_trace(go.Bar(x=s["날짜"], y=s[col], name=c, marker_color=cmap[c],
                                 marker_line=dict(color="white", width=1),
                                 hovertemplate=f"{c}<br>%{{x|%Y-%m-%d}}<br>%{{y:,.0f}}<extra></extra>"))
    ui.base_layout(fig, height=400, barmode="stack")
    ui.date_axis(fig)
    ui.chart(fig, key=f"mk_comp_{metric}")
    st.caption("범례를 누르면 그 분류를 숨기거나 보일 수 있어요.")
    summ = (t.groupby("팀분류").agg(출점=("출점팀", "count"), 팀수=("출점팀", "nunique"), 총매출=("매출", "sum"),
                                  평균매출=("매출", "mean"), 중앙값=("매출", "median")).reset_index()
              .sort_values("총매출", ascending=False))
    summ["매출 비중(%)"] = summ["총매출"] / summ["총매출"].sum() * 100
    ui.table(summ, "mk_comp_tbl", money=["총매출", "평균매출", "중앙값"], count=["출점", "팀수"], dec=["매출 비중(%)"],
             download_name="팀분류별요약")


def day_peek(td, mk, d):
    day = td[(td["날짜"] == d) & (td["시장명"] == mk)].sort_values("매출", ascending=False)
    if day.empty:
        return
    with st.container(border=True):
        h1, h2 = st.columns([4, 1])
        h1.markdown(f"**🔎 {d:%Y-%m-%d} {mk}** · {len(day)}팀 · 총 {day['매출'].sum():,.0f}원")
        if h2.button("날짜별 분석에서 자세히 →", key=f"peek_go_{mk}_{d:%Y%m%d}"):
            nav.go_daily(mk, d)
        a, b = st.columns(2)
        cols = ["팀분류", "출점팀", "매출"]
        with a:
            st.caption("매출 상위 5")
            ui.table(day.head(5)[cols], f"peek_top_{mk}_{d:%Y%m%d}", money=["매출"])
        with b:
            st.caption("매출 하위 5")
            ui.table(day.tail(5).iloc[::-1][cols], f"peek_bot_{mk}_{d:%Y%m%d}", money=["매출"])
