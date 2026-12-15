"""내보내기·보고서에 쓰는 표준 데이터셋 (모든 숫자는 숫자형)"""
import pandas as pd

from . import config as C
from . import data as D
from .pages import market as M

DATASETS = {
    "출점팀 매출 (시장일 × 팀)": "날짜·시장명·팀분류·출점팀·매출·직전 같은 시장 비교",
    "시장일 요약": "시장일 1행: 매출·출점팀 수·날씨·방문객",
    "시장 연간 데이터 (팀분류별 포함)": "시장일 1행 + 팀분류별 팀수·총매출·평균매출",
    "팀분류별 요약": "기간 전체 팀분류별 출점·총매출·평균",
    "소속팀별 요약": "기간 전체 소속팀별 출점·총매출·평균 (팀 리스트 기준)",
    "카테고리1별 요약": "기간 전체 카테고리1별 출점·총매출·평균",
    "카테고리2별 요약": "기간 전체 카테고리2별 출점·총매출·평균",
    "카테고리3별 요약": "기간 전체 카테고리3별 출점·총매출·평균",
    "팀별 기간 요약": "팀별 출점 횟수·총매출·평균·최고·최저",
}


def filter_scope(ctx, markets=None, start=None, end=None):
    td, md = ctx["td"], ctx["md"]
    if markets:
        td, md = td[td["시장명"].isin(markets)], md[md["시장명"].isin(markets)]
    if start is not None:
        td, md = td[td["날짜"] >= pd.Timestamp(start)], md[md["날짜"] >= pd.Timestamp(start)]
    if end is not None:
        td, md = td[td["날짜"] <= pd.Timestamp(end)], md[md["날짜"] <= pd.Timestamp(end)]
    return td, md


def build(ctx, name, markets=None, start=None, end=None):
    td_all = ctx["td"]
    td, md = filter_scope(ctx, markets, start, end)
    if td.empty:
        return pd.DataFrame()
    if name.startswith("출점팀 매출"):
        frames = []
        for (d, mk), _ in td.groupby(["날짜", "시장명"]):
            day = td[(td["날짜"] == d) & (td["시장명"] == mk)]
            p = D.previous_for_day(td_all, d, mk)
            frames.append(day.merge(p[["출점팀", "직전같은시장 매출", "직전시장 매출"]], on="출점팀", how="left"))
        out = pd.concat(frames, ignore_index=True)
        out["직전같은시장 대비(%)"] = D.pct(out["매출"], out["직전같은시장 매출"]).round(1)
        out["순위"] = out.groupby(["날짜", "시장명"])["매출"].rank(ascending=False, method="min").astype(int)
        attrs = [a for a in C.TEAM_ATTRS if a in out.columns]
        return out[["날짜", "시장명", "순위", "팀분류", "출점팀", "리스트"] + attrs + ["매출", "지속가능기금",
                    "직전같은시장 매출", "직전같은시장 대비(%)", "직전시장 매출"]].sort_values(["날짜", "시장명", "순위"])
    if name == "시장일 요약":
        return md[["날짜", "시장명", "날씨", "최고기온", "총방문객", "매출", "출점팀수", "팀당평균매출",
                   "방문객당매출", "지속가능기금"]].sort_values("날짜")
    if name.startswith("시장 연간 데이터"):
        return M.annual_table(md, td)
    if name == "팀분류별 요약":
        g = (td.groupby("팀분류").agg(출점=("출점팀", "count"), 팀수=("출점팀", "nunique"), 총매출=("매출", "sum"),
                                    평균매출=("매출", "mean")).reset_index().sort_values("총매출", ascending=False))
        g["매출 비중(%)"] = (g["총매출"] / g["총매출"].sum() * 100).round(1)
        return g
    if name.endswith("별 요약") and name[:-5] in C.TEAM_ATTRS:
        from .catx import summary
        g = summary(td, name[:-5]).rename(columns={"분류": name[:-5]})
        g["매출 비중(%)"] = g["매출 비중(%)"].round(1)
        return g
    if name == "팀별 기간 요약":
        extra = {a: (a, "first") for a in C.TEAM_ATTRS if a in td.columns}
        return (td.groupby(["출점팀"]).agg(팀분류=("팀분류", "first"), 리스트=("리스트", "first"), **extra,
                                         출점=("날짜", "count"),
                                         총매출=("매출", "sum"), 평균매출=("매출", "mean"), 최고매출=("매출", "max"),
                                         최저매출=("매출", "min"), 마지막출점=("날짜", "max"))
                  .reset_index().sort_values("총매출", ascending=False))
    return pd.DataFrame()


def to_cells(series):
    """시트에 쓸 값: 숫자는 숫자, 날짜는 YYYY-MM-DD, 빈값은 ''"""
    out = []
    for v in series:
        if v is None or (isinstance(v, float) and pd.isna(v)) or v is pd.NaT:
            out.append("")
        elif isinstance(v, pd.Timestamp):
            out.append(v.strftime("%Y-%m-%d"))
        elif hasattr(v, "item"):
            x = v.item()
            out.append(round(x, 2) if isinstance(x, float) else x)
        else:
            out.append(v)
    return out
