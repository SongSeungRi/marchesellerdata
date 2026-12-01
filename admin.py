"""
마르쉐 관리자용 매출 분석 페이지 (PC 버전, 초안)

- 탭1 최근 시장: 가장 최근 시장의 출점팀 매출 리스트(직전시장·최고·최저 매출 포함) + 팀분류별 매출 추이
- 탭2 시장별 분석: 기간 누적 매출/평균매출, 매출·날씨·유동인구 통합 그래프, 날짜별 출점팀 매출 리스트

데이터는 출점팀용 app.py와 같은 구글 시트를 읽습니다.
Streamlit Cloud에서 같은 저장소로 앱을 하나 더 만들고 Main file을 admin.py로 지정하면 됩니다.
"""
import streamlit as st
from urllib.parse import quote
import pandas as pd
import plotly.graph_objects as go

# ── 설정 (app.py와 동일) ─────────────────────────────────────────
SALES_SHEET_ID   = "1-ATlZN-VmstKUkuee83nJhW-tAaEmojk0uPuC329ELY"
WEATHER_SHEET_ID = "1TfQTCPs8W14Pb5Nn_KG4WtthtTa4k0XrfXSM_jedqIk"
YEARS = [2023, 2024, 2025, 2026]
ADMIN_PASSWORD = "farmers24@#$%"

GREEN_DARK = "#27500A"
GREEN      = "#3B6D11"
GREEN_SOFT = "#EAF3DE"
ORANGE     = "#D9822B"
BLUE       = "#2152A3"
# 팀분류 색 (순서대로 배정)
CAT_COLORS = ["#3B6D11", "#D9822B", "#2152A3", "#A23B72", "#7A6A00", "#4B8C8C", "#8C4B2F", "#6B6B6B"]
WEATHER_ICONS = {"맑음": "☀️", "구름많음": "⛅", "흐림": "☁️", "비": "🌧️", "눈": "❄️", "소나기": "🌦️"}

st.set_page_config(page_title="마르쉐 관리자 · 매출 분석", page_icon="🌿", layout="wide")

st.markdown("""
<style>
  .block-container { padding-top: 2rem; max-width: 1500px; }
  .hero {
    background:#EAF3DE;border-radius:14px;padding:16px 22px;
    border:0.5px solid #C0DD97;margin-bottom:16px
  }
  .hero h2 { color:#27500A;margin:0;font-size:22px }
  .hero p  { color:#3B6D11;margin:4px 0 0;font-size:13px }
  .market-head {
    border:1px solid #C0DD97;border-radius:12px;padding:12px 18px;margin:4px 0 14px;
    background:#FBFDF7
  }
  .market-head .title { font-size:20px;font-weight:700;color:#27500A }
  .market-head .sub   { font-size:13px;color:#5F5E5A;margin-top:2px }
  [data-testid="stMetricValue"] { font-size:22px }
</style>
""", unsafe_allow_html=True)


# ════════════════════════════════════════════════════════════════
# 데이터 로드
# ════════════════════════════════════════════════════════════════
def _to_num(s):
    return pd.to_numeric(
        s.astype(str).str.replace(",", "", regex=False)
         .str.replace("원", "", regex=False).str.replace("명", "", regex=False).str.strip(),
        errors="coerce",
    )


def _clean_text(s):
    return s.astype(str).str.strip().replace({"nan": "", "None": "", "NaN": ""})


@st.cache_data(ttl=86400)
def load_sales():
    """매출 시트: 시장일(0)|시장명(1)|팀분류(2)|정규(3)|성격(4)|속성(5)|출점팀명(6)|매출총액(7)|지속가능기금(8)"""
    COL = {"날짜": 0, "시장명": 1, "팀분류": 2, "정규": 3, "성격": 4, "속성": 5,
           "출점팀": 6, "매출": 7, "지속가능기금": 8}
    dfs = []
    for year in YEARS:
        url = f"https://docs.google.com/spreadsheets/d/{SALES_SHEET_ID}/gviz/tq?tqx=out:csv&sheet={year}"
        try:
            df = pd.read_csv(url, header=0)
            if df.empty:
                continue
            cols = df.columns.tolist()
            df = df.rename(columns={cols[i]: name for name, i in COL.items() if i < len(cols)})
            df["연도"] = year
            dfs.append(df[[c for c in list(COL) + ["연도"] if c in df.columns]])
        except Exception as e:
            st.warning(f"{year}년 매출 데이터 로드 실패: {e}")
    if not dfs:
        return pd.DataFrame()
    df = pd.concat(dfs, ignore_index=True)
    df["날짜"] = pd.to_datetime(df["날짜"], errors="coerce")
    for c in ["매출", "지속가능기금"]:
        if c in df.columns:
            df[c] = _to_num(df[c])
    for c in ["시장명", "팀분류", "정규", "성격", "속성", "출점팀"]:
        if c not in df.columns:
            df[c] = ""
        df[c] = _clean_text(df[c])
    df = df.dropna(subset=["날짜", "매출"])
    df = df[df["매출"] > 0]
    df = df[~df["출점팀"].isin(["", "출점팀", "출점팀명", "NA"])]
    df["팀분류"] = df["팀분류"].replace("", "미분류")
    return df.reset_index(drop=True)


@st.cache_data(ttl=86400)
def load_weather():
    """시장 날씨/유동인구 시트"""
    dfs = []
    for year in YEARS:
        url = f"https://docs.google.com/spreadsheets/d/{WEATHER_SHEET_ID}/gviz/tq?tqx=out:csv&sheet={year}"
        try:
            df = pd.read_csv(url, header=0)
            if df.empty:
                continue
            df.columns = [str(c).strip() for c in df.columns]
            dfs.append(df)
        except Exception as e:
            st.warning(f"{year}년 시장(날씨) 데이터 로드 실패: {e}")
    if not dfs:
        return pd.DataFrame()
    df = pd.concat(dfs, ignore_index=True)
    df["날짜"] = pd.to_datetime(df["날짜"], errors="coerce")
    df = df.dropna(subset=["날짜", "시장명"])
    df["시장명"] = _clean_text(df["시장명"])
    for c in ["기온", "최저기온", "최고기온", "총방문객"]:
        if c in df.columns:
            df[c] = _to_num(df[c])
    if "날씨" in df.columns:
        df["날씨"] = _clean_text(df["날씨"])
    return df.reset_index(drop=True)


# ════════════════════════════════════════════════════════════════
# 유틸
# ════════════════════════════════════════════════════════════════
def won(x):
    return "-" if pd.isna(x) else f"{x:,.0f}원"


def weather_row(w_df, date, market):
    """날짜+시장명으로 날씨 행 찾기 (시장명 공백 무시, 없으면 같은 날짜 아무 행)"""
    if w_df.empty:
        return None
    d = pd.Timestamp(date).normalize()
    same_day = w_df[w_df["날짜"].dt.normalize() == d]
    if same_day.empty:
        return None
    key = market.replace(" ", "")
    m = same_day[same_day["시장명"].str.replace(" ", "", regex=False) == key]
    return (m if not m.empty else same_day).iloc[0].to_dict()


def weather_text(w):
    if not w:
        return "날씨 정보 없음"
    label = str(w.get("날씨", "") or "")
    icon = WEATHER_ICONS.get(label, "🌡️")
    hi, lo, avg = w.get("최고기온"), w.get("최저기온"), w.get("기온")
    if pd.notna(hi) and pd.notna(lo):
        t = f"최고 {hi:.0f}° / 최저 {lo:.0f}°"
    elif pd.notna(avg):
        t = f"{avg:.0f}°C"
    else:
        t = ""
    return f"{icon} {label} {t}".strip()


def cat_color_map(cats):
    return {c: CAT_COLORS[i % len(CAT_COLORS)] for i, c in enumerate(sorted(cats))}


def market_days(df):
    """(날짜, 시장명) 단위 시장 목록, 최신순"""
    days = (df.groupby(["날짜", "시장명"])
              .agg(팀수=("출점팀", "nunique"), 매출=("매출", "sum"))
              .reset_index()
              .sort_values(["날짜", "시장명"], ascending=[False, True]))
    days["라벨"] = days["날짜"].dt.strftime("%Y-%m-%d") + " · " + days["시장명"]
    return days.reset_index(drop=True)


def team_table(df_day):
    """한 시장일의 출점팀 기본 리스트 (같은 팀이 여러 행이면 합산)"""
    return (df_day.groupby("출점팀", as_index=False)
                  .agg(팀분류=("팀분류", "first"), 정규=("정규", "first"),
                       성격=("성격", "first"), 속성=("속성", "first"),
                       매출=("매출", "sum"), 지속가능기금=("지속가능기금", "sum")))


MONEY_FMT = "{:,.0f}"


# ════════════════════════════════════════════════════════════════
# 로그인
# ════════════════════════════════════════════════════════════════
def show_login():
    st.markdown('<div class="hero"><h2>🌿 마르쉐 관리자 · 매출 분석</h2>'
                '<p>관리자 전용 PC 페이지입니다.</p></div>', unsafe_allow_html=True)
    c, _ = st.columns([1, 2])
    with c:
        pw = st.text_input("관리자 비밀번호", type="password", key="admin_pw")
        if st.button("로그인", type="primary", use_container_width=True):
            if pw.strip() == ADMIN_PASSWORD:
                st.session_state["admin_ok"] = True
                st.rerun()
            else:
                st.error("비밀번호가 맞지 않아요.")


# ════════════════════════════════════════════════════════════════
# 탭1: 최근 시장
# ════════════════════════════════════════════════════════════════
def tab_latest(sales, weather):
    days = market_days(sales)
    if days.empty:
        st.info("시장 데이터가 없어요.")
        return

    c1, c2 = st.columns([2, 3])
    with c1:
        label = st.selectbox("분석할 시장 (기본값: 가장 최근 시장)", days["라벨"].tolist(), index=0)
    sel = days[days["라벨"] == label].iloc[0]
    m_date, m_name = sel["날짜"], sel["시장명"]
    day_df = sales[(sales["날짜"] == m_date) & (sales["시장명"] == m_name)]

    w = weather_row(weather, m_date, m_name)
    visitors = w.get("총방문객") if w else None
    st.markdown(
        f'<div class="market-head"><div class="title">{m_name}</div>'
        f'<div class="sub">{m_date:%Y년 %m월 %d일} · {weather_text(w)}</div></div>',
        unsafe_allow_html=True)

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("출점팀", f"{day_df['출점팀'].nunique()}팀")
    k2.metric("총 매출", won(day_df["매출"].sum()))
    k3.metric("팀당 평균 매출", won(day_df.groupby("출점팀")["매출"].sum().mean()))
    k4.metric("지속가능기금", won(day_df["지속가능기금"].sum()))
    k5.metric("총 방문객", "-" if visitors is None or pd.isna(visitors) else f"{visitors:,.0f}명")

    # ── 출점팀 매출 리스트 ───────────────────────────────────
    st.markdown("#### 출점팀 매출 리스트")
    o1, o2, o3, o4 = st.columns([1.3, 1.3, 1.6, 2])
    with o1:
        scope = st.radio("최고·최저 매출 기준", ["전체 기간", "연도 선택"], horizontal=True)
    with o2:
        years = sorted(sales["연도"].unique().tolist())
        sel_year = st.selectbox("연도", years, index=len(years) - 1, disabled=(scope == "전체 기간"))
    with o3:
        sort_by = st.selectbox("정렬", ["매출 높은순", "매출 낮은순", "팀명순", "팀분류순",
                                        "직전시장 대비 증감 큰순"])
    with o4:
        cats = sorted(day_df["팀분류"].unique().tolist())
        cat_f = st.multiselect("팀분류 필터", cats, placeholder="전체")

    tbl = team_table(day_df)

    # 직전 출점시장 매출: 이 시장일 이전에 해당 팀이 가장 최근에 출점한 시장
    prev_src = sales[sales["날짜"] < m_date]
    prev_src = (prev_src.groupby(["출점팀", "날짜", "시장명"], as_index=False)["매출"].sum()
                        .sort_values("날짜").groupby("출점팀").tail(1))
    prev_src = prev_src.rename(columns={"날짜": "직전날짜", "시장명": "직전시장명", "매출": "직전시장 매출"})
    tbl = tbl.merge(prev_src, on="출점팀", how="left")
    tbl["직전시장"] = tbl.apply(
        lambda r: f"{r['직전날짜']:%y.%m.%d} {r['직전시장명']}" if pd.notna(r["직전날짜"]) else "-", axis=1)
    tbl["직전 대비"] = (tbl["매출"] - tbl["직전시장 매출"]) / tbl["직전시장 매출"]

    # 최고/최저 매출 (팀·시장일 단위)
    hist = sales if scope == "전체 기간" else sales[sales["연도"] == sel_year]
    per_day = hist.groupby(["출점팀", "날짜", "시장명"], as_index=False)["매출"].sum()
    hi_lo = per_day.groupby("출점팀")["매출"].agg(최고매출="max", 최저매출="min").reset_index()
    tbl = tbl.merge(hi_lo, on="출점팀", how="left")

    if cat_f:
        tbl = tbl[tbl["팀분류"].isin(cat_f)]

    sort_map = {
        "매출 높은순": (["매출"], [False]),
        "매출 낮은순": (["매출"], [True]),
        "팀명순": (["출점팀"], [True]),
        "팀분류순": (["팀분류", "매출"], [True, False]),
        "직전시장 대비 증감 큰순": (["직전 대비"], [False]),
    }
    by, asc = sort_map[sort_by]
    tbl = tbl.sort_values(by, ascending=asc, na_position="last")

    show = tbl[["팀분류", "출점팀", "정규", "성격", "속성", "매출", "지속가능기금",
                "직전시장 매출", "직전 대비", "직전시장", "최고매출", "최저매출"]].rename(
        columns={"팀분류": "팀 구분", "출점팀": "팀명", "매출": "매출총액"})
    st.dataframe(
        show.style.format({
            "매출총액": MONEY_FMT, "지속가능기금": MONEY_FMT, "직전시장 매출": MONEY_FMT,
            "최고매출": MONEY_FMT, "최저매출": MONEY_FMT, "직전 대비": "{:+.0%}",
        }, na_rep="-"),
        use_container_width=True, hide_index=True, height=min(38 + 35 * len(show), 640),
    )
    st.caption(f"{len(show)}팀 · 최고/최저 매출 기준: "
               f"{'전체 기간' if scope == '전체 기간' else f'{sel_year}년'} · "
               "표의 열 제목을 눌러도 정렬할 수 있어요.")
    st.download_button("⬇️ 이 리스트 CSV 다운로드", show.to_csv(index=False, encoding="utf-8-sig"),
                       f"마르쉐_{m_date:%Y%m%d}_{m_name}_출점팀매출.csv", "text/csv")

    st.divider()
    section_category_trend(sales, day_df)


def section_category_trend(sales, day_df):
    st.markdown("#### 팀분류별 매출 비교")
    cmap = cat_color_map(sales["팀분류"].unique())

    left, right = st.columns([1, 2])

    # 이번 시장 팀분류별 매출
    with left:
        st.markdown("**이번 시장 팀분류별 매출**")
        by_cat = (day_df.groupby("팀분류")
                        .agg(매출=("매출", "sum"), 팀수=("출점팀", "nunique"))
                        .reset_index().sort_values("매출"))
        by_cat["팀당평균"] = by_cat["매출"] / by_cat["팀수"]
        fig = go.Figure(go.Bar(
            x=by_cat["매출"], y=by_cat["팀분류"], orientation="h",
            marker_color=[cmap[c] for c in by_cat["팀분류"]],
            text=[f"{v/10000:,.0f}만원 · {n}팀" for v, n in zip(by_cat["매출"], by_cat["팀수"])],
            textposition="auto",
            hovertemplate="%{y}<br>매출 %{x:,.0f}원<extra></extra>",
        ))
        fig.update_layout(height=360, margin=dict(l=10, r=10, t=10, b=10),
                          xaxis=dict(tickformat=",", title=None), yaxis=dict(title=None),
                          plot_bgcolor="white")
        st.plotly_chart(fig, use_container_width=True)

    # 팀분류별 추이
    with right:
        st.markdown("**팀분류별 매출 추이**")
        t1, t2, t3, t4 = st.columns(4)
        with t1:
            metric = st.selectbox("지표", ["팀당 평균 매출", "총 매출"], key="trend_metric")
        with t2:
            unit = st.selectbox("단위", ["월별", "시장일별"], key="trend_unit")
        with t3:
            years = sorted(sales["연도"].unique().tolist())
            yrs = st.multiselect("연도", years, default=[years[-1]], key="trend_years")
        with t4:
            markets = sorted(sales["시장명"].unique().tolist())
            mks = st.multiselect("시장", markets, placeholder="전체 시장", key="trend_markets")

        src = sales[sales["연도"].isin(yrs)] if yrs else sales
        if mks:
            src = src[src["시장명"].isin(mks)]
        if src.empty:
            st.info("선택한 조건에 데이터가 없어요.")
            return
        src = src.copy()
        src["기간"] = src["날짜"].dt.to_period("M").dt.to_timestamp() if unit == "월별" else src["날짜"]
        g = (src.groupby(["기간", "팀분류"])
                .agg(매출=("매출", "sum"), 출점=("출점팀", "count"))
                .reset_index())
        g["값"] = g["매출"] if metric == "총 매출" else g["매출"] / g["출점"]

        fig = go.Figure()
        for cat in sorted(g["팀분류"].unique()):
            d = g[g["팀분류"] == cat].sort_values("기간")
            fig.add_trace(go.Scatter(
                x=d["기간"], y=d["값"], mode="lines+markers", name=cat,
                line=dict(color=cmap.get(cat, "#888"), width=2), marker=dict(size=6),
                hovertemplate=f"{cat}<br>%{{x|%Y-%m-%d}}<br>%{{y:,.0f}}원<extra></extra>",
            ))
        fig.update_layout(height=360, margin=dict(l=10, r=10, t=10, b=10),
                          yaxis=dict(tickformat=",", title=None, gridcolor="#EEE"),
                          xaxis=dict(title=None, tickformat="%y.%m" if unit == "월별" else "%y.%m.%d"),
                          legend=dict(orientation="h", y=1.12), plot_bgcolor="white",
                          hovermode="x unified")
        st.plotly_chart(fig, use_container_width=True)
        st.caption("팀당 평균 매출 = 해당 기간 팀분류 매출 합계 ÷ 출점 건수")


# ════════════════════════════════════════════════════════════════
# 탭2: 시장별 분석
# ════════════════════════════════════════════════════════════════
def tab_market(sales, weather):
    years = sorted(sales["연도"].unique().tolist())
    lo_y, hi_y = min(min(years), 2023), max(max(years), 2026)
    this_year = pd.Timestamp.now(tz="Asia/Seoul").year
    default_y = min(max(this_year, lo_y), hi_y)

    c1, c2 = st.columns([2, 3])
    with c1:
        y_from, y_to = st.slider("분석 기간 (연도)", lo_y, hi_y, (default_y, default_y))
    period = sales[(sales["연도"] >= y_from) & (sales["연도"] <= y_to)]
    period_label = f"{y_from}년" if y_from == y_to else f"{y_from}~{y_to}년"
    if period.empty:
        st.info(f"{period_label}에 데이터가 없어요.")
        return

    # ── 시장별 누적 요약 ─────────────────────────────────────
    days = market_days(period)
    summary = (days.groupby("시장명")
                   .agg(개최횟수=("날짜", "count"), 누적매출=("매출", "sum"),
                        평균출점팀=("팀수", "mean"), 최근개최=("날짜", "max"))
                   .reset_index())
    summary["시장일 평균매출"] = summary["누적매출"] / summary["개최횟수"]
    if not weather.empty and "총방문객" in weather.columns:
        w = weather[(weather["날짜"].dt.year >= y_from) & (weather["날짜"].dt.year <= y_to)].copy()
        w["key"] = w["시장명"].str.replace(" ", "", regex=False)
        vis = w.groupby("key")["총방문객"].agg(["sum", "mean"]).reset_index()
        summary["key"] = summary["시장명"].str.replace(" ", "", regex=False)
        summary = summary.merge(vis, on="key", how="left").drop(columns="key")
        summary = summary.rename(columns={"sum": "누적방문객", "mean": "평균방문객"})
    summary = summary.sort_values("누적매출", ascending=False)

    st.markdown(f"#### 시장별 누적 요약 · {period_label}")
    show = summary.copy()
    show["최근개최"] = show["최근개최"].dt.strftime("%Y-%m-%d")
    fmt = {"누적매출": MONEY_FMT, "시장일 평균매출": MONEY_FMT, "평균출점팀": "{:.1f}"}
    if "누적방문객" in show.columns:
        fmt.update({"누적방문객": "{:,.0f}", "평균방문객": "{:,.0f}"})
    cols = ["시장명", "개최횟수", "누적매출", "시장일 평균매출", "평균출점팀"] + \
           [c for c in ["누적방문객", "평균방문객"] if c in show.columns] + ["최근개최"]
    st.dataframe(show[cols].style.format(fmt, na_rep="-"), use_container_width=True, hide_index=True)

    st.divider()

    # ── 시장 상세 ────────────────────────────────────────────
    with c2:
        market = st.selectbox("상세 분석할 시장", summary["시장명"].tolist())
    mdays = days[days["시장명"] == market].sort_values("날짜")
    m_sales = period[period["시장명"] == market]

    st.markdown(f"#### {market} · {period_label}")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("개최 횟수", f"{len(mdays)}회")
    k2.metric("누적 매출", won(mdays["매출"].sum()))
    k3.metric("시장일 평균 매출", won(mdays["매출"].mean()))
    k4.metric("팀당 평균 매출", won(m_sales.groupby(["날짜", "출점팀"])["매출"].sum().mean()))

    # 날씨·방문객 합치기
    rows = []
    for _, r in mdays.iterrows():
        wr = weather_row(weather, r["날짜"], market) or {}
        rows.append({
            "날짜": r["날짜"], "매출": r["매출"], "팀수": r["팀수"],
            "날씨": wr.get("날씨", ""), "총방문객": wr.get("총방문객"),
            "최고기온": wr.get("최고기온"), "최저기온": wr.get("최저기온"), "기온": wr.get("기온"),
        })
    md = pd.DataFrame(rows)
    md["누적매출"] = md["매출"].cumsum()
    md["누적평균매출"] = md["누적매출"] / range(1, len(md) + 1)
    md["아이콘"] = md["날씨"].map(lambda x: WEATHER_ICONS.get(str(x), ""))
    md["기온표시"] = md.apply(
        lambda r: f"{r['최고기온']:.0f}°/{r['최저기온']:.0f}°" if pd.notna(r["최고기온"]) and pd.notna(r["최저기온"])
        else (f"{r['기온']:.0f}°" if pd.notna(r["기온"]) else ""), axis=1)

    view = st.radio("그래프", ["매출 · 날씨 · 방문객", "누적 매출 · 누적 평균매출"], horizontal=True)
    fig = go.Figure()
    if view == "매출 · 날씨 · 방문객":
        fig.add_trace(go.Bar(
            x=md["날짜"], y=md["매출"], name="매출", marker_color=GREEN, opacity=0.85,
            text=md["아이콘"], textposition="outside", textfont=dict(size=16),
            customdata=md[["날씨", "기온표시", "팀수"]],
            hovertemplate="%{x|%Y-%m-%d}<br>매출 %{y:,.0f}원<br>%{customdata[0]} %{customdata[1]}"
                          "<br>출점 %{customdata[2]}팀<extra></extra>",
        ))
        if md["총방문객"].notna().any():
            fig.add_trace(go.Scatter(
                x=md["날짜"], y=md["총방문객"], name="총 방문객", yaxis="y2",
                mode="lines+markers", line=dict(color=ORANGE, width=2),
                hovertemplate="%{x|%Y-%m-%d}<br>방문객 %{y:,.0f}명<extra></extra>",
            ))
        fig.update_layout(
            yaxis=dict(title="매출(원)", tickformat=",", gridcolor="#EEE"),
            yaxis2=dict(title="방문객(명)", overlaying="y", side="right", tickformat=",", showgrid=False),
        )
    else:
        fig.add_trace(go.Bar(x=md["날짜"], y=md["누적매출"], name="누적 매출", marker_color=GREEN, opacity=0.8,
                             hovertemplate="%{x|%Y-%m-%d}<br>누적 매출 %{y:,.0f}원<extra></extra>"))
        fig.add_trace(go.Scatter(x=md["날짜"], y=md["누적평균매출"], name="누적 평균매출(시장일)", yaxis="y2",
                                 mode="lines+markers", line=dict(color=BLUE, width=2),
                                 hovertemplate="%{x|%Y-%m-%d}<br>누적 평균 %{y:,.0f}원<extra></extra>"))
        fig.update_layout(
            yaxis=dict(title="누적 매출(원)", tickformat=",", gridcolor="#EEE"),
            yaxis2=dict(title="평균 매출(원)", overlaying="y", side="right", tickformat=",", showgrid=False),
        )
    fig.update_layout(height=430, margin=dict(l=10, r=10, t=30, b=10), plot_bgcolor="white",
                      legend=dict(orientation="h", y=1.1), xaxis=dict(tickformat="%y.%m.%d"))
    st.plotly_chart(fig, use_container_width=True)

    # 날씨별 평균
    if md["날씨"].astype(str).str.len().gt(0).any():
        wg = (md[md["날씨"].astype(str) != ""].groupby("날씨")
                .agg(횟수=("매출", "count"), 평균매출=("매출", "mean"), 평균방문객=("총방문객", "mean"))
                .reset_index().sort_values("평균매출", ascending=False))
        wg["날씨"] = wg["날씨"].map(lambda x: f"{WEATHER_ICONS.get(x, '🌡️')} {x}")
        st.markdown("**날씨별 평균**")
        st.dataframe(wg.style.format({"평균매출": MONEY_FMT, "평균방문객": "{:,.0f}"}, na_rep="-"),
                     hide_index=True)

    st.divider()

    # ── 날짜별 출점팀 매출 리스트 ────────────────────────────
    st.markdown("#### 날짜별 출점팀 매출 리스트")
    date_opts = md.sort_values("날짜", ascending=False)["날짜"].tolist()
    d1, d2 = st.columns([1, 1])
    with d1:
        sel_date = st.selectbox(
            "날짜", date_opts,
            format_func=lambda d: f"{d:%Y-%m-%d}  ({WEATHER_ICONS.get(str(md.loc[md['날짜']==d,'날씨'].iloc[0]), '')})")
    with d2:
        sort_by = st.selectbox("정렬", ["매출 높은순", "매출 낮은순", "팀명순", "팀분류순"], key="mk_sort")
    dd = team_table(m_sales[m_sales["날짜"] == sel_date])
    sort_map = {"매출 높은순": (["매출"], [False]), "매출 낮은순": (["매출"], [True]),
                "팀명순": (["출점팀"], [True]), "팀분류순": (["팀분류", "매출"], [True, False])}
    by, asc = sort_map[sort_by]
    dd = dd.sort_values(by, ascending=asc)
    show = dd[["팀분류", "출점팀", "정규", "성격", "속성", "매출", "지속가능기금"]].rename(
        columns={"팀분류": "팀 구분", "출점팀": "팀명", "매출": "매출총액"})
    st.dataframe(show.style.format({"매출총액": MONEY_FMT, "지속가능기금": MONEY_FMT}, na_rep="-"),
                 use_container_width=True, hide_index=True, height=min(38 + 35 * len(show), 600))
    st.caption(f"{len(show)}팀 · 매출 합계 {won(show['매출총액'].sum())} · "
               f"지속가능기금 {won(show['지속가능기금'].sum())}")


# ════════════════════════════════════════════════════════════════
# 진입점
# ════════════════════════════════════════════════════════════════
def main():
    if not st.session_state.get("admin_ok"):
        show_login()
        return

    h1, h2 = st.columns([5, 1])
    with h1:
        st.markdown('<div class="hero"><h2>🌿 마르쉐 관리자 · 매출 분석</h2>'
                    '<p>최근 시장 현황과 시장별 누적 분석</p></div>', unsafe_allow_html=True)
    with h2:
        if st.button("🔄 데이터 새로고침", use_container_width=True):
            st.cache_data.clear()
            st.rerun()
        if st.button("로그아웃", use_container_width=True):
            st.session_state["admin_ok"] = False
            st.rerun()

    with st.spinner("데이터 불러오는 중..."):
        sales = load_sales()
        weather = load_weather()
    if sales.empty:
        st.error("매출 데이터를 불러올 수 없어요. 잠시 후 다시 시도해주세요.")
        return

    t1, t2 = st.tabs(["🏠 최근 시장", "📍 시장별 분석"])
    with t1:
        tab_latest(sales, weather)
    with t2:
        tab_market(sales, weather)


if __name__ == "__main__":
    main()
