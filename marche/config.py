"""기본 설정값. 화면의 [데이터 연결] 페이지에서 바꾼 값이 저장소에 있으면 그것이 우선합니다."""
import copy

SALES_SHEET_ID = "1-ATlZN-VmstKUkuee83nJhW-tAaEmojk0uPuC329ELY"
WEATHER_SHEET_ID = "1TfQTCPs8W14Pb5Nn_KG4WtthtTa4k0XrfXSM_jedqIk"
CONFIG_SHEET_ID = "11g3CLTwzsDObWPNUkpLB3iJ45UbMpGC49G6VICwW12k"
LEGACY_ADMIN_PASSWORD = "farmers24@#$%"   # secrets.toml 에 admin_password 가 없을 때만 사용

# 설정을 저장할 탭 이름 (설정 시트 안에 자동 생성)
STORE_TAB = "대시보드_저장소"

# 매출 원본에서 읽는 표준 변수 (열 문자 또는 헤더 이름으로 매칭)
SALES_FIELDS = {
    "날짜": "시장일",
    "시장명": "시장명",
    "팀분류": "팀분류 (농부/요리/수공예 …)",
    "정규": "정규 여부",
    "출점팀": "출점팀명",
    "매출": "매출총액",
    "지속가능기금": "지속가능기금",
}
WEATHER_FIELDS = {
    "날짜": "날짜",
    "시장명": "시장명",
    "날씨": "날씨",
    "기온": "기온(평균/11시)",
    "최저기온": "최저기온",
    "최고기온": "최고기온",
    "총방문객": "총방문객(유동인구)",
}

DEFAULT_SOURCES = {
    "sales": {
        "sheet_id": SALES_SHEET_ID,
        "tabs": ["2023", "2024", "2025", "2026"],
        # 헤더 이름으로 먼저 찾고, 없으면 '|' 뒤의 열 문자로 찾음 (열을 지우거나 옮겨도 안전)
        "map": {"날짜": "시장일|A", "시장명": "시장명|B", "팀분류": "팀분류|C", "정규": "정규|D",
                "출점팀": "출점팀명|출점팀|G", "매출": "매출총액|매출|H", "지속가능기금": "지속가능기금|I"},
    },
    "weather": {
        "sheet_id": WEATHER_SHEET_ID,
        "tabs": ["2023", "2024", "2025", "2026"],
        "map": {k: k for k in WEATHER_FIELDS},   # 헤더 이름으로 매칭
    },
    "lists": {
        "sheet_id": CONFIG_SHEET_ID,
        "team_header": "팀명",
        "attr_headers": {"소속팀": "소속팀", "카테고리1": "카테고리1", "카테고리2": "카테고리2", "카테고리3": "카테고리3"},
        "regular_tab": "정규팀리스트",
        "pilot_tab": "파일럿리스트",
        "guest_tab": "게스트리스트",
        "market_tab": "정규시장",
    },
}


def default_sources():
    return copy.deepcopy(DEFAULT_SOURCES)


# 팀 리스트에서 읽는 출점팀 속성 (분석의 '분류 기준'으로 쓰임)
TEAM_ATTRS = ["소속팀", "카테고리1", "카테고리2", "카테고리3"]
CAT_ALL = "카테고리 전체(1~3 합침)"
UNSET = "미지정"

# 차트 색: 검증된 기본 범주 팔레트 (순서 고정, 순환 금지)
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
OTHER_GRAY = "#9a9a9a"
GOOD = "#0b7a3e"
BAD = "#c8372d"
MUTED = "#8a8a8a"

# 팀분류 이름 → 고정 색 (알려진 분류는 항상 같은 색, 나머지는 남은 슬롯 순서대로)
KNOWN_CATS = ["농부", "요리", "수공예", "바다", "이벤트", "음료", "가공"]

WEATHER_ICONS = {"맑음": "☀️", "구름많음": "⛅", "흐림": "☁️", "비": "🌧️", "눈": "❄️", "소나기": "🌦️"}

# 정량 KPI 지표
KPI_METRICS = ["총매출", "개최횟수", "출점팀수(연인원)", "팀당 평균매출", "총방문객", "지속가능기금"]
KPI_MODES = ["전년 대비 성장률(%)", "목표값 직접 입력"]
QUAL_STATUS = ["준비", "진행중", "달성", "미달성", "보류"]

REPORT_TYPES = ["시장별 보고서", "월별 보고서", "연간 보고서"]
