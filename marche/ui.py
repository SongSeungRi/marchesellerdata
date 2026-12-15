"""화면 공통 요소: 표(숫자형 유지·열 숨기기·다운로드), 색, 그래프 기본값"""
import io

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from . import config as C

CSS = """
<style>
  .block-container { padding-top: 1.6rem; max-width: 1500px; }
  .hero { background:#EAF3DE;border-radius:14px;padding:14px 20px;border:0.5px solid #C0DD97;margin-bottom:14px }
  .hero h2 { color:#27500A;margin:0;font-size:21px }
  .hero p  { color:#3B6D11;margin:3px 0 0;font-size:13px }
  .card { border:1px solid #E3E8DA;border-radius:12px;padding:12px 16px;background:#FCFDF9;margin-bottom:8px }
  .card .t { font-size:12px;color:#5F5E5A }
  .card .v { font-size:22px;font-weight:700;color:#1d1d1d }
  .card .s { font-size:12px;color:#5F5E5A;margin-top:2px }
  .pill { display:inline-block;padding:1px 8px;border-radius:20px;font-size:12px;font-weight:600 }
  .up { background:#E3F3E8;color:#0b7a3e } .down { background:#FBE6E3;color:#c8372d } .flat { background:#EEE;color:#555 }
  [data-testid="stMetricValue"] { font-size:22px }
  .muted { color:#6b6b6b;font-size:13px }
</style>
"""


def hero(title, sub=""):
    st.markdown(f'<div class="hero"><h2>{title}</h2><p>{sub}</p></div>', unsafe_allow_html=True)


def pill(v, suffix="%"):
    if v is None or pd.isna(v):
        return '<span class="pill flat">-</span>'
    cls = "up" if v > 0.5 else ("down" if v < -0.5 else "flat")
    arrow = "▲" if v > 0.5 else ("▼" if v < -0.5 else "")
    return f'<span class="pill {cls}">{arrow}{abs(v):,.1f}{suffix}</span>'


# ── 색 ──────────────────────────────────────────────────────────
def cat_colors(cats):
    """소속팀 → 색. 알려진 분류는 고정 슬롯, 나머지는 남은 슬롯 순서, 8개 초과는 회색"""
    cats = [c for c in dict.fromkeys(cats)]
    out, used = {}, set()
    for c in cats:
        for i, k in enumerate(C.KNOWN_CATS):
            if k in str(c) and i < len(C.SERIES) and i not in used:
                out[c] = C.SERIES[i]
                used.add(i)
                break
    free = [i for i in range(len(C.SERIES)) if i not in used]
    for c in sorted(cats):
        if c not in out:
            out[c] = C.SERIES[free.pop(0)] if free else C.OTHER_GRAY
    return out


def series_colors(names):
    names = list(dict.fromkeys(names))
    return {n: (C.SERIES[i] if i < len(C.SERIES) else C.OTHER_GRAY) for i, n in enumerate(names)}


def base_layout(fig, height=380, legend=True, **kw):
    fig.update_layout(
        height=height, margin=dict(l=8, r=8, t=36, b=8), plot_bgcolor="white", paper_bgcolor="white",
        font=dict(size=12), hoverlabel=dict(font_size=12),
        legend=dict(orientation="h", y=1.08, x=0, title=None) if legend else None,
        showlegend=legend, **kw)
    if legend and "title" in kw:     # 제목이 있으면 범례는 아래로 (겹침 방지)
        fig.update_layout(legend=dict(orientation="h", y=-0.08, yanchor="top", x=0, title=None),
                          margin=dict(l=8, r=8, t=44, b=8))
    fig.update_xaxes(showgrid=False, linecolor="#CCC")
    fig.update_yaxes(gridcolor="#EFEFEF", zeroline=False, tickformat=",")
    return fig


def date_axis(fig):
    fig.update_xaxes(tickformat="%Y.%m")
    return fig


def chart(fig, key=None, select=False):
    """plotly 출력. select=True 면 클릭한 점 정보를 돌려줌 (세부 확인용)"""
    cfg = {"displaylogo": False, "modeBarButtonsToRemove": ["lasso2d", "select2d"],
           "toImageButtonOptions": {"format": "png", "scale": 2}}
    if select:
        ev = st.plotly_chart(fig, key=key, on_select="rerun", selection_mode="points", config=cfg)
        try:
            return ev.selection.points
        except Exception:
            return []
    st.plotly_chart(fig, key=key, config=cfg)
    return []


# ── 표 ──────────────────────────────────────────────────────────
def table(df, key, money=(), pct=(), count=(), dec=(), dates=(), hidden=(), height=None,
          select=False, download_name=None, help_text=None, pinned=()):
    """숫자형 그대로 표시(정렬 정확) + 열 숨기기 + CSV/엑셀 다운로드.
    select=True 면 선택한 행의 원본 index 를 돌려줌."""
    if df is None or df.empty:
        st.info("표시할 데이터가 없어요.")
        return None
    df = df.copy()
    for c in list(money) + list(count):
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce").round(0)
    cols = list(df.columns)
    vis_key = f"{key}__cols"
    if vis_key not in st.session_state:
        st.session_state[vis_key] = [c for c in cols if c not in hidden]
    cur = [c for c in st.session_state[vis_key] if c in cols]
    name = download_name or key

    def _xlsx():
        buf = io.BytesIO()
        out = df.copy()
        for c in out.columns:
            if pd.api.types.is_datetime64_any_dtype(out[c]):
                out[c] = out[c].dt.strftime("%Y-%m-%d")
        out.to_excel(buf, index=False)
        return buf.getvalue()

    with st.container(horizontal=True, gap="small", vertical_alignment="center"):
        n_hidden = len(cols) - len(cur)
        with st.popover(f"열 표시{f' (숨김 {n_hidden})' if n_hidden else ''}", icon="👁", type="tertiary"):
            st.caption("보고 싶지 않은 열은 빼 주세요.")
            cur = st.multiselect("표시할 열", cols, default=cur, key=f"{key}__ms", label_visibility="collapsed")
            st.session_state[vis_key] = cur
        st.download_button("CSV", lambda: df.to_csv(index=False, encoding="utf-8-sig"), f"{name}.csv", "text/csv",
                           key=f"{key}__csv", icon="⬇️", type="tertiary", on_click="ignore")
        st.download_button("엑셀", _xlsx, f"{name}.xlsx", key=f"{key}__xlsx", icon="⬇️", type="tertiary",
                           on_click="ignore")
        if help_text:
            st.caption(help_text)

    cfg = {}
    for c in money:
        cfg[c] = st.column_config.NumberColumn(c, format="localized")
    for c in count:
        cfg[c] = st.column_config.NumberColumn(c, format="localized")
    for c in dec:
        cfg[c] = st.column_config.NumberColumn(c, format="%.1f")
    for c in pct:
        cfg[c] = st.column_config.NumberColumn(c, format="%+.1f%%")
    for c in dates:
        cfg[c] = st.column_config.DateColumn(c, format="YYYY-MM-DD")
    for c in pinned:
        if c in cfg:
            cfg[c]["pinned"] = True
        else:
            cfg[c] = st.column_config.Column(c, pinned=True)
    h = height or min(38 + 35 * len(df), 620)
    if select:
        ev = st.dataframe(df, column_order=cur, column_config=cfg, hide_index=True, height=h, placeholder="-",
                          key=f"{key}__df", on_select="rerun", selection_mode="single-row")
        rows = ev.selection.rows if ev else []
        return df.index[rows[0]] if rows else None
    st.dataframe(df, column_order=cur, column_config=cfg, hide_index=True, height=h, placeholder="-", key=f"{key}__df")
    return None


def weather_label(w, t=None):
    w = "" if w is None or (isinstance(w, float) and pd.isna(w)) else str(w)
    icon = C.WEATHER_ICONS.get(w, "")
    temp = "" if t is None or pd.isna(t) else f" {t:.0f}°"
    return f"{icon} {w}{temp}".strip()


def need_data(df, msg="선택한 조건에 데이터가 없어요."):
    if df is None or df.empty:
        st.info(msg)
        return False
    return True
