"""data 폴더의 정제 CSV를 읽는 공통 함수."""

from pathlib import Path

import pandas as pd

from app.config import get_settings
from app.errors import ServiceError

OECD_FILE = "13_OECD_고령지표_wide.csv"
PANEL_FILE = "01_자치구연도_패널.csv"
PROTECTION_BOUNDARY_FILE = "05_보호구역_경계.csv"
SCHOOL_ZONE_FILE = "09_어린이보호구역_서울_지도용.csv"
HOTSPOT_FILE = "03_다발지역_서울.csv"
HOTSPOT_LINK_FILE = "06_다발지역_보호구역_연결.csv"
PROTECTION_MASTER_FILE = "04_보호구역_마스터.csv"
SEOUL_POPULATION_FILE = "11_서울_연령별_주민등록인구_202609.csv"
CHILD_ZONE_FILE = "12_경찰청_어린이보호구역_지정현황_20260630.csv"
CHILD_CAMERA_FILE = "20_서울_어린이보호구역_무인단속카메라_전후.csv"
# 기준일별 서울 어린이보호구역 지정 목록(시설 한 곳이 한 줄). 예산 표의 구역 수에 쓴다.
# 2025년 예산 = 2025-12-31 기준, 2026년 예산 = 2026-06-30 기준.
CHILD_LIST_FILES = {
    "2025-12-31": "21_서울_어린이보호구역_지정현황_20251231_목록용.csv",
    "2026-06-30": "22_서울_어린이보호구역_지정현황_20260630_목록용.csv",
}
BUDGET_FILE = "14_서울시예산_2026.csv"
BUDGET_FILE = "14_서울시예산_2026.csv"
CHILD_SUMMARY_FILE = "10_어린이보호구역_교통안전_요약.csv"
ACCIDENT_TREND_FILE = "15_TAAS_시도시군구_교통사고_2020-2025.csv"
NATIONAL_DEATHS_FILE = "17_전국사망자_막대도넛.csv"
ELDERLY_POPULATION_FILE = "18_전국_65세이상_주민등록인구.csv"
BOUNDARY_FILE = "08_서울_자치구_경계.geojson"
# 분석 자료 모음(/api/analysis/*)
CRASH_DETAIL_FILE = "02_사고상세_동대문도봉.csv"
NEW_ZONE_FILE = "23_노인보호구역_신규지정이력.csv"
NEW_ZONE_ROAD_FILE = "24_노인보호구역_지정도로구간.csv"
ZONE_SUPPLY_FILE = "25_서울_어린이노인보호구역_연도별.csv"
CHILD_ELDERLY_POPULATION_FILE = "26_서울_어린이고령인구_연도별.csv"
WALK_AGE_FILE = "27_서울_연령별_계절표본_도보이동.csv"
WALK_DISTRICT_FILE = "29_서울_자치구별_고령층도보이동_보호구역.csv"
ZONE_FACILITY_ROSTER_FILE = "30_서울_노인보호구역_안전시설_명단대조.csv"
ZONE_CAMERA_FILE = "32_서울_자치구별_보호구역_무인단속카메라.csv"
FACILITY_TYPE_FILE = "33_서울_노인보호구역_시설유형.csv"
FACILITY_TYPE_SUMMARY_FILE = "34_서울_노인복지시설_유형별_보호구역지정현황.csv"
ZONE_ACCIDENT_FILE = "38_서울_노인보호구역_내외부_사고현황.csv"
ZONE_ACCIDENT_TOTAL_FILE = "39_서울_노인보호구역_내외부_사고_중복제거집계.json"
REPEAT_HOTSPOT_FILE = "40_서울_반복사고다발지역_보호구역_연결.csv"
ALLOCATION_FILE = "41_서울_자치구별_고령보행위험_보호구역배분.csv"
AGE_MORTALITY_FILE = "42_서울_연령집단별_보행사고_사망비교.csv"
# 인터랙티브 특집 《또 그 자리였다》(/api/feature/elder-road)
ELDER_ZONE_FILE = "35_서울_노인보호구역_경찰청.csv"
ELDER_ZONE_BOUNDARY_FILE = "36_서울_노인보호구역_경찰청_경계.geojson"
HOTSPOT_DAMAGE_FILE = "43_서울_사고다발지역_피해규모_보호구역거리.csv"
ELDER_ROAD_REFERENCE_FILE = "45_길위의노인_인터랙티브_참고값.json"


def resolve_data_dir(data_dir: Path | str | None = None) -> Path:
    return Path(data_dir) if data_dir else get_settings().data_dir


def read_csv(name: str, data_dir: Path | str | None = None) -> pd.DataFrame:
    path = resolve_data_dir(data_dir) / name
    try:
        return pd.read_csv(path, encoding="utf-8-sig")
    except (OSError, ValueError) as error:
        raise ServiceError(f"{name} 파일을 읽지 못했어.", 500) from error


def require_columns(frame: pd.DataFrame, name: str, columns: list[str]) -> None:
    missing = [column for column in columns if column not in frame.columns]
    if missing:
        raise ServiceError(f"{name}에 필요한 열이 없어: {', '.join(missing)}", 500)
