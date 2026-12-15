"""🎯 KPI · 목표 달성률"""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from .. import config as C
from .. import data as D
from .. import store, ui

CUMULATIVE = {"총매출", "개최횟수", "출점팀수(연인원)", "총방문객", "지속가능기금"}


def kpi_key(year):
    return f"kpi_{year}"


def load_kpi(year):
    k = store.get(kpi_key(year), {}) or {}
    return {"markets": k.get("markets", []), "quant": k.get("quant", []), "qual": k.get("qual", [])}


def today():
    return pd.Timestamp.now(tz="Asia/Seoul").tz_localize(None).normalize()


def as_of_date(md, year):
    """달성률 기준일: 그 해 데이터의 마지막 시장일 (지난 해면 12/31)"""
    if year < today().year:
        return pd.Timestamp(f"{year}-12-31")
    d = md[md["연도"] == year]["날짜"]
    return d.max() if not d.empty else today()


def same_day_last_year(d):
    try:
        return d.replace(year=d.year - 1)
    except ValueError:      # 2/29
        return d.replace(year=d.year - 1, day=28)


def evaluate(ctx, year, kpi, markets_sel):
    """정량 목표 표 계산"""
    td, md = ctx["td"], ctx["md"]
    asof = as_of_date(md, year)
    asof_prev = same_day_last_year(asof)
    rows = []
    for r in kpi["quant"]:
        mk, metric, mode = r.get("시장"), r.get("지표"), r.get("방식")
        val = r.get("값")
        if not mk or not metric or val is None or (isinstance(val, float) and np.isnan(val)):
            continue
        if mk != "전체" and markets_sel and mk not in markets_sel:
            continue
        # 전체: 올해 실적 = 목표에 등록한 운영 시장 합계 / 전년 기준 = 전년에 열린 모든 시장 합계
        def mv(y, until=None):
            if mk != "전체":
                return D.metric_value(td, md, metric, mk, y, until)
            if y == year:
                sel = kpi["markets"]
                return D.metric_value(td[td["시장명"].isin(sel)], md[md["시장명"].isin(sel)], metric, "전체", y, until)
            return D.metric_value(td, md, metric, "전체", y, until)
        base = mv(year - 1)
        if mode == C.KPI_MODES[0]:
            target = base * (1 + float(val) / 100) if pd.notna(base) else np.nan
            target_note = f"전년 {D.fmt_val(base, metric)} × {1 + float(val)/100:.2f}" if pd.notna(base) \
                else "전년 실적 없음 → '목표값 직접 입력'으로 바꿔 주세요"
        else:
            target = float(val)
            target_note = "직접 입력"
        actual = mv(year)
        prev_same = mv(year - 1, asof_prev)
        if metric in CUMULATIVE:
            if pd.notna(base) and base > 0 and pd.notna(prev_same):
                expected = prev_same / base           # 작년 이맘때까지 쌓인 비율
            else:
                expected = min(max((asof.dayofyear) / 365, 0), 1)
        else:
            expected = 1.0
        rate = actual / target * 100 if pd.notna(actual) and pd.notna(target) and target else np.nan
        exp_rate = expected * 100
        if pd.isna(rate):
            status = "실적 없음" if pd.isna(actual) else "목표 확인"
        elif rate >= 100:
            status = "✅ 달성"
        elif year < today().year:
            status = "❌ 미달"
        elif rate >= exp_rate * 0.95:
            status = "🟢 순항"
        elif rate >= exp_rate * 0.85:
            status = "🟡 주의"
        else:
            status = "🔴 미달 위험"
        rows.append({
            "시장": mk, "지표": metric, "방식": "전년 대비 " + f"{float(val):+g}%" if mode == C.KPI_MODES[0] else "직접 입력",
            "전년 실적": base, "목표": target, "실적(누계)": actual, "달성률(%)": rate,
            "기대 진도(%)": exp_rate if metric in CUMULATIVE else np.nan,
            "전년 동기": prev_same, "전년 동기 대비(%)": D.pct(pd.Series([actual]), pd.Series([prev_same]))[0],
            "남은 목표": max(target - actual, 0) if metric in CUMULATIVE and pd.notna(target) and pd.notna(actual) else np.nan,
            "상태": status, "목표 산식": target_note, "메모": r.get("메모", ""),
        })
    return pd.DataFrame(rows), asof


# ════════════════════════════════════════════════════════════════
def render(ctx):
    md = ctx["md"]
    years = sorted(md["연도"].unique().tolist())
    this_year = today().year
    opts = sorted(set(years + [this_year, this_year + 1]), reverse=True)
    ui.hero("🎯 KPI · 목표 달성률", "연간 시장 목표(정량·정성)를 정하고 달성률을 한 눈에 확인해요.")
    c1, c2 = st.columns([1, 4])
    year = c1.selectbox("연도", opts, index=opts.index(this_year) if this_year in opts else 0)
    kpi = load_kpi(year)

    t_status, t_set = st.tabs(["📊 달성 현황", "⚙️ 목표 설정"])
    with t_set:
        settings(ctx, year, kpi)
    with t_status:
        status(ctx, year, load_kpi(year))


# ── 목표 설정 ──────────────────────────────────────────────────
def settings(ctx, year, kpi):
    md = ctx["md"]
    data_markets = sorted(md[md["연도"].isin([year - 1, year])]["시장명"].unique().tolist())
    all_markets = sorted(set(data_markets) | set(ctx["regular_markets"]) | set(kpi["markets"]))

    st.markdown(f"##### ① {year}년 운영 시장 선택")
    st.caption("작년에 있던 시장이 올해 없거나, 새 시장이 생길 수 있어요. 올해 목표를 관리할 시장만 고르세요.")
    default = kpi["markets"] or sorted(md[md["연도"] == year]["시장명"].unique().tolist()) or \
        [m for m in ctx["regular_markets"] if m in all_markets]
    a, b = st.columns([3, 1])
    extra = b.text_input("새 시장 이름 추가", placeholder="예: 농부시장@새장소", key=f"kpi_new_{year}")
    if extra.strip() and extra.strip() not in all_markets:
        all_markets.append(extra.strip())
        default = default + [extra.strip()]
    markets = a.multiselect("운영 시장", all_markets, default=[m for m in default if m in all_markets],
                            key=f"kpi_markets_{year}_{len(all_markets)}")

    # 참고: 전년 실적
    with st.expander(f"참고: {year - 1}년 시장별 실적 (성장률 목표의 기준이 돼요)", expanded=False):
        rows = []
        for m in markets + ["전체"]:
            sel = md[md["연도"] == year - 1]["시장명"].unique().tolist() if m == "전체" else [m]
            t2 = ctx["td"][ctx["td"]["시장명"].isin(sel)]
            m2 = md[md["시장명"].isin(sel)]
            rows.append({"시장": m, **{k: D.metric_value(t2, m2, k, "전체", year - 1) for k in C.KPI_METRICS}})
        ui.table(pd.DataFrame(rows), f"kpi_prev_{year}", money=["총매출", "팀당 평균매출", "지속가능기금"],
                 count=["개최횟수", "출점팀수(연인원)", "총방문객"], download_name=f"{year-1}_시장별실적")

    st.markdown("##### ② 정량 목표")
    st.caption("'전년 대비 성장률(%)'을 고르면 값에 10 → 전년 실적의 110%가 목표가 돼요. "
               "새 시장처럼 전년 실적이 없으면 '목표값 직접 입력'을 쓰세요. 시장 '전체' = 마르쉐 전체 (전년 모든 시장 합계 기준).")
    q = pd.DataFrame(kpi["quant"])
    if q.empty:
        had = set(md[md["연도"] == year - 1]["시장명"])
        q = pd.DataFrame([{"시장": "전체", "지표": "총매출", "방식": C.KPI_MODES[0], "값": 10.0, "메모": ""}] +
                         [{"시장": m, "지표": "총매출", "방식": C.KPI_MODES[0], "값": 10.0, "메모": ""} if m in had else
                          {"시장": m, "지표": "총매출", "방식": C.KPI_MODES[1], "값": None, "메모": "새 시장 — 목표값 입력"}
                          for m in markets])
    for col in ["시장", "지표", "방식", "값", "메모"]:
        if col not in q.columns:
            q[col] = None
    q["값"] = pd.to_numeric(q["값"], errors="coerce")
    q = q[["시장", "지표", "방식", "값", "메모"]]
    q_edit = st.data_editor(
        q, num_rows="dynamic", hide_index=True, key=f"kpi_q_{year}",
        column_config={
            "시장": st.column_config.SelectboxColumn("시장", options=["전체"] + markets, required=True),
            "지표": st.column_config.SelectboxColumn("지표", options=C.KPI_METRICS, required=True),
            "방식": st.column_config.SelectboxColumn("방식", options=C.KPI_MODES, required=True, width="medium"),
            "값": st.column_config.NumberColumn("값 (% 또는 목표값)", format="localized", required=True),
            "메모": st.column_config.TextColumn("메모", width="large"),
        })

    st.markdown("##### ③ 정성 목표")
    st.caption("숫자로 재기 어려운 목표 (예: 신규 농부팀 발굴, 지역 협업 확대). 상태를 바꿔 가며 관리하세요.")
    ql = pd.DataFrame(kpi["qual"])
    if ql.empty:
        ql = pd.DataFrame([{"시장": "전체", "목표": "", "판단 기준": "", "상태": "준비", "진행 메모": ""}])
    for col in ["시장", "목표", "판단 기준", "상태", "진행 메모"]:
        if col not in ql.columns:
            ql[col] = ""
    ql_edit = st.data_editor(
        ql[["시장", "목표", "판단 기준", "상태", "진행 메모"]], num_rows="dynamic", hide_index=True,
        key=f"kpi_ql_{year}",
        column_config={
            "시장": st.column_config.SelectboxColumn("시장", options=["전체"] + markets),
            "목표": st.column_config.TextColumn("목표", width="large"),
            "판단 기준": st.column_config.TextColumn("판단 기준", width="medium"),
            "상태": st.column_config.SelectboxColumn("상태", options=C.QUAL_STATUS),
            "진행 메모": st.column_config.TextColumn("진행 메모", width="large"),
        })

    if st.button(f"💾 {year}년 목표 저장", type="primary"):
        qe = q_edit.dropna(subset=["시장", "지표", "방식", "값"])
        qle = ql_edit[ql_edit["목표"].fillna("").str.strip() != ""]
        ok = store.put(kpi_key(year), {
            "markets": markets,
            "quant": qe.replace({np.nan: None}).to_dict("records"),
            "qual": qle.replace({np.nan: None}).to_dict("records"),
        })
        if ok:
            st.success("저장했어요. [달성 현황] 탭에서 확인하세요.")
            st.rerun()


# ── 달성 현황 ──────────────────────────────────────────────────
def status(ctx, year, kpi):
    md = ctx["md"]
    if not kpi["quant"] and not kpi["qual"]:
        st.info(f"{year}년 목표가 아직 없어요. [⚙️ 목표 설정] 탭에서 먼저 정해 주세요.")
        return
    markets = kpi["markets"]
    st.caption("달성률을 볼 시장을 고르세요. '전체'는 항상 올해 운영 시장 합계 vs 전년 전체 시장 합계로 계산해요.")
    sel = st.multiselect("확인할 시장", markets, default=markets, key=f"kpi_sel_{year}")
    ev, asof = evaluate(ctx, year, kpi, sel)
    unset = sorted(set(md[md["연도"] == year]["시장명"]) - set(markets))
    st.markdown(f"<span class='muted'>기준일 {asof:%Y-%m-%d} (그 해 마지막 시장일) · 전년 동기 = "
                f"{same_day_last_year(asof):%Y-%m-%d}까지</span>", unsafe_allow_html=True)
    if unset:
        st.caption("ℹ️ 데이터는 있지만 목표 시장에 없는 시장: " + ", ".join(unset))

    if not ev.empty:
        # 헤드라인 카드: '전체' 총매출 우선
        head = ev[ev["시장"] == "전체"]
        head = head if not head.empty else ev
        cols = st.columns(min(len(head), 4))
        for col, (_, r) in zip(cols, head.head(4).iterrows()):
            rate_txt = "-" if pd.isna(r["달성률(%)"]) else f"{r['달성률(%)']:.1f}%"
            col.markdown(
                f"<div class='card'><div class='t'>{r['시장']} · {r['지표']}</div>"
                f"<div class='v'>{rate_txt}</div>"
                f"<div class='s'>실적 {D.fmt_val(r['실적(누계)'], r['지표'])} / 목표 {D.fmt_val(r['목표'], r['지표'])}</div>"
                f"<div class='s'>{r['상태']} · 전년 동기 대비 {ui.pill(r['전년 동기 대비(%)'])}</div></div>",
                unsafe_allow_html=True)

        # 달성률 막대 (단일 축: %)
        st.markdown("##### 시장 · 지표별 달성률")
        st.caption("막대 = 달성률, ◆ = 기대 진도(작년 이맘때까지의 비율). 막대가 ◆보다 짧으면 작년보다 느린 거예요. "
                   "막대를 누르면 아래에 그 시장의 누계 추이가 보여요.")
        e2 = ev.copy()
        e2["이름"] = e2["시장"] + " · " + e2["지표"]
        e2 = e2.iloc[::-1]
        colors = [C.GOOD if s.startswith(("✅", "🟢")) else (C.SERIES[3] if s.startswith("🟡") else
                  (C.BAD if s.startswith(("🔴", "❌")) else C.MUTED)) for s in e2["상태"]]
        fig = go.Figure()
        fig.add_trace(go.Bar(
            y=e2["이름"], x=e2["달성률(%)"], orientation="h", name="달성률", marker_color=colors, showlegend=False,
            text=[f"{v:.0f}%" if pd.notna(v) else "-" for v in e2["달성률(%)"]], textposition="outside",
            customdata=np.stack([e2["시장"], e2["상태"], e2["실적(누계)"].fillna(0), e2["목표"].fillna(0)], axis=1),
            hovertemplate="%{y}<br>달성률 %{x:.1f}%<br>%{customdata[1]}<br>실적 %{customdata[2]:,.0f} / 목표 %{customdata[3]:,.0f}<extra></extra>"))
        fig.add_trace(go.Scatter(
            y=e2["이름"], x=e2["기대 진도(%)"], mode="markers", name="기대 진도",
            marker=dict(symbol="diamond", size=11, color="#333"),
            hovertemplate="기대 진도 %{x:.0f}%<extra></extra>"))
        fig.add_vline(x=100, line_dash="dot", line_color="#999")
        ui.base_layout(fig, height=max(220, 44 * len(e2) + 80))
        fig.update_xaxes(ticksuffix="%", tickformat=None, range=[0, max(110, np.nanmax(e2["달성률(%)"].fillna(0)) * 1.15)])
        pts = ui.chart(fig, key=f"kpi_bar_{year}", select=True)
        picked = None
        if pts:
            try:
                picked = pts[0]["customdata"][0]
            except Exception:
                picked = None

        st.markdown("##### 달성 현황 표")
        ui.table(ev, f"kpi_eval_{year}", money=["전년 실적", "목표", "실적(누계)", "전년 동기", "남은 목표"],
                 pct=["전년 동기 대비(%)"], dec=["달성률(%)", "기대 진도(%)"],
                 hidden=["목표 산식", "메모"], download_name=f"{year}_KPI달성현황")

        # 누계 추이
        st.markdown("##### 누계 매출 추이 — 올해 vs 작년 vs 목표 경로")
        mk_opts = ["전체"] + sel
        default_i = mk_opts.index(picked) if picked in mk_opts else 0
        mk = st.selectbox("시장", mk_opts, index=default_i, key=f"kpi_cum_mk_{year}_{picked}")
        cumulative_chart(ctx, year, kpi, mk, sel, ev)

    # 정성 목표
    if kpi["qual"]:
        st.markdown("##### 정성 목표")
        ql = pd.DataFrame(kpi["qual"])
        ql = ql[ql["시장"].isin(["전체"] + sel) | ql["시장"].isna()]
        done = (ql["상태"] == "달성").sum()
        st.progress(done / max(len(ql), 1), text=f"달성 {done} / {len(ql)}")
        ui.table(ql, f"kpi_qual_{year}", download_name=f"{year}_정성목표")


def cumulative_chart(ctx, year, kpi, mk, sel, ev):
    md = ctx["md"]
    scope = md[md["시장명"].isin(sel if mk == "전체" else [mk])]
    fig = go.Figure()
    names = []
    for y, nm, dash in [(year - 1, f"{year-1}년 실적", "dot"), (year, f"{year}년 실적", "solid")]:
        d = scope[scope["연도"] == y].groupby("날짜")["매출"].sum().sort_index().cumsum()
        if d.empty:
            continue
        x = d.index.map(lambda t: t.replace(year=2000))          # 월-일만 맞춰 겹쳐 보기
        fig.add_trace(go.Scatter(x=x, y=d.values, mode="lines+markers", name=nm, line=dict(width=2, dash=dash,
                                 color=C.SERIES[0] if y == year else C.MUTED), marker=dict(size=6),
                                 hovertemplate=f"{nm}<br>%{{x|%m월 %d일}}<br>누계 %{{y:,.0f}}원<extra></extra>"))
        names.append(nm)
    row = ev[(ev["시장"] == mk) & (ev["지표"] == "총매출")]
    if not row.empty and pd.notna(row.iloc[0]["목표"]):
        target = row.iloc[0]["목표"]
        prev = scope[scope["연도"] == year - 1].groupby("날짜")["매출"].sum().sort_index().cumsum()
        if not prev.empty and prev.iloc[-1] > 0:
            path = prev / prev.iloc[-1] * target
            x = path.index.map(lambda t: t.replace(year=2000))
            fig.add_trace(go.Scatter(x=x, y=path.values, mode="lines", name="목표 경로",
                                     line=dict(width=2, color=C.SERIES[1]),
                                     hovertemplate="목표 경로<br>%{x|%m월 %d일}<br>%{y:,.0f}원<extra></extra>"))
        fig.add_hline(y=target, line_dash="dash", line_color=C.SERIES[1],
                      annotation_text=f"연간 목표 {D.fmt_val(target, '총매출')}", annotation_position="top left")
    ui.base_layout(fig, height=380)
    fig.update_xaxes(tickformat="%m월", dtick="M1")
    fig.update_yaxes(title=None)
    ui.chart(fig, key=f"kpi_cum_{year}_{mk}")
    st.caption("목표 경로 = 작년의 월별 매출 흐름을 그대로 따라가면서 연간 목표에 닿는 선이에요.")
