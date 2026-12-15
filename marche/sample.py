"""테스트용 가짜 데이터 (환경변수 MARCHE_SAMPLE=1 일 때만 사용). 실제 운영에서는 쓰이지 않습니다."""
import functools

import numpy as np
import pandas as pd

from . import config as C

CATS = ["농부", "요리", "수공예", "바다", "이벤트"]
SUBCATS = {
    "농부": [("채소", ["잎채소", "뿌리채소", "토종채소"]), ("과일", ["사과·배", "베리류"]), ("곡물", ["쌀", "잡곡"]),
             ("버섯", ["표고", "느타리"]), ("허브", ["허브", "꽃"])],
    "요리": [("빵·디저트", ["빵", "과자", "케이크"]), ("음료", ["커피", "차", "주스"]), ("식사", ["도시락", "면", "전"]),
             ("발효·장", ["장류", "김치", "식초"])],
    "수공예": [("생활용품", ["그릇", "천", "비누"]), ("업사이클", ["가방", "소품"])],
    "바다": [("수산", ["건어물", "해조류"])],
    "이벤트": [("체험", ["워크숍", "놀이"])],
}
MARKETS = {
    "농부시장@목동": (range(2023, 2027), "sat2"),
    "채소시장@서교": (range(2023, 2027), "sun_bi"),
    "농부시장@국립극장": (range(2023, 2025), "sun4"),
    "농부시장@서울숲": (range(2024, 2026), "sat4"),
    "농부시장@DDP": (range(2026, 2027), "sat4"),
}


def _dates(year, rule):
    days = pd.date_range(f"{year}-03-01", f"{year}-12-13" if year == 2026 else f"{year}-11-30")
    out = []
    for m in range(3, 12 + (year == 2026)):
        md = days[days.month == m]
        sat = md[md.dayofweek == 5]
        sun = md[md.dayofweek == 6]
        if rule == "sat2" and len(sat) > 1:
            out.append(sat[1])
        elif rule == "sat4" and len(sat) > 3:
            out.append(sat[3])
        elif rule == "sun4" and len(sun) > 3:
            out.append(sun[3])
        elif rule == "sun_bi":
            out += list(sun[::2])
    return out


@functools.lru_cache(None)
def _build():
    rng = np.random.default_rng(7)
    teams = []
    for i in range(140):
        cat = CATS[min(int(rng.choice(5, p=[.45, .25, .18, .07, .05])), 4)]
        c1, subs = SUBCATS[cat][int(rng.integers(len(SUBCATS[cat])))]
        c2 = subs[int(rng.integers(len(subs)))]
        c3 = "" if rng.random() < .6 else SUBCATS[cat][int(rng.integers(len(SUBCATS[cat])))][0]
        eff = {"빵·디저트": 1.3, "음료": .8, "과일": 1.2, "허브": .6, "업사이클": .7}.get(c1, 1.0)
        teams.append({"팀명": f"{cat}팀{i+1:03d}", "팀분류": cat, "c1": c1, "c2": c2, "c3": c3 if c3 != c1 else "",
                      "base": rng.lognormal(13.1 if cat != "이벤트" else 12.4, 0.45) * eff})
    weather_rows, sales_rows = [], []
    for mk, (years, rule) in MARKETS.items():
        mk_eff = {"농부시장@목동": 1.0, "채소시장@서교": .7, "농부시장@국립극장": .9,
                  "농부시장@서울숲": 1.15, "농부시장@DDP": 1.25}[mk]
        for y in years:
            growth = 1 + 0.06 * (y - 2023)
            for d in _dates(y, rule):
                w = rng.choice(["맑음", "구름많음", "흐림", "비"], p=[.5, .25, .15, .1])
                hi = 8 + 20 * np.sin((d.month - 3) / 9 * np.pi) + rng.normal(0, 3)
                visitors = int(rng.normal(9000, 1500) * mk_eff * (0.55 if w == "비" else 1)
                               * (0.85 if hi > 31 or hi < 6 else 1))
                weather_rows.append({"날짜": d.strftime("%Y-%m-%d"), "시장명": mk, "날씨": w,
                                     "기온": round(hi - 3, 1), "최저기온": round(hi - 9, 1),
                                     "최고기온": round(hi, 1), "총방문객": f"{visitors:,}"})
                n = int(rng.integers(35, 60) * (0.5 if rule == "sun_bi" else 1))
                for t in rng.choice(len(teams), n, replace=False):
                    tm = teams[t]
                    wx = 1.0
                    if w == "비" and tm["c1"] in ("빵·디저트", "생활용품", "업사이클"):
                        wx = 0.75
                    if hi > 28 and tm["c1"] == "음료":
                        wx = 1.4
                    s = tm["base"] * growth * (visitors / 9000) * rng.lognormal(0, 0.3) * wx
                    name = tm["팀명"]
                    if rng.random() < 0.01:
                        name = name + " "                      # 공백 오류
                    if rng.random() < 0.004:
                        name = name.replace("팀", "  팀")
                    sales_rows.append([d.strftime("%Y-%m-%d"), mk, tm["팀분류"], "정규",
                                       name.strip() if rng.random() < .5 else name,
                                       f"{int(s/100)*100:,}", f"{int(s*0.01/10)*10:,}"])
    for d in ["2026-11-14", "2026-12-12"]:
        sales_rows.append([d, "농부시장@목동", "요리", "게스트", "새로운게스트팀",
                           "430,000", "4,300"])
    sales = pd.DataFrame(sales_rows, columns=["시장일", "시장명", "팀분류", "정규",
                                              "출점팀명", "매출총액", "지속가능기금"])
    weather = pd.DataFrame(weather_rows)
    reg = [t for t in teams[:120]]
    pilot = [t for t in teams[120:132]]
    guest = [t for t in teams[132:136]]
    return sales, weather, reg, pilot, guest


def _list_df(teams):
    rows = [["마르쉐 팀 리스트"] + [""] * 6, [""] * 7, [""] * 7,
            ["번호", "소속팀", "팀명", "카테고리1", "카테고리2", "카테고리3", "비밀번호"]]
    rows += [[str(i + 1), t["팀분류"] + "팀", t["팀명"], t["c1"], t["c2"], t["c3"] or None, t["팀명"] + "0000"]
             for i, t in enumerate(teams)]
    rows += [[None, None, None, None, None, None, None]]     # 실제 시트처럼 빈 행·빈 칸 포함
    return pd.DataFrame(rows[1:], columns=rows[0])


def tab(sheet_id, tab):
    sales, weather, reg, pilot, guest = _build()
    tab = str(tab)
    if sheet_id == C.SALES_SHEET_ID:
        return sales[sales["시장일"].str.startswith(tab)].reset_index(drop=True)
    if sheet_id == C.WEATHER_SHEET_ID:
        return weather[weather["날짜"].str.startswith(tab)].reset_index(drop=True)
    if tab == "정규팀리스트":
        return _list_df(reg)
    if tab == "파일럿리스트":
        return _list_df(pilot)
    if tab == "게스트리스트":
        return _list_df(guest)
    if tab == "정규시장":
        return pd.DataFrame({"시장명": ["농부시장@목동", "채소시장@서교", "농부시장@DDP"]})
    if tab == "목표양식":
        return pd.DataFrame([["날짜", "시장", "팀 이름", "팀 구분", "판매액", "비고"]],
                            columns=["A", "B", "C", "D", "E", "F"])
    raise ValueError(f"탭을 찾을 수 없어요: {tab}")
