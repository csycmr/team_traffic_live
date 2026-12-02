"""교통안전 라이브 자체 데이터로 만드는 기사 삽입용 시각자료."""
from __future__ import annotations

from functools import lru_cache

import pandas as pd

from newsroom.data_catalog import catalog_reporting_pack
from newsroom.paths import processed_data_dir


def _read(filename: str) -> pd.DataFrame:
    return pd.read_csv(processed_data_dir() / filename, encoding="utf-8-sig")


def _number(value, digits: int = 2):
    if pd.isna(value):
        return None
    number = float(value)
    return int(number) if number.is_integer() else round(number, digits)


def _series(name: str, values, color: str) -> dict:
    return {"name": name, "values": [_number(value) for value in values], "color": color}


@lru_cache(maxsize=1)
def chart_assets() -> list[dict]:
    """저장소 CSV를 읽어 브라우저가 그릴 수 있는 차트 명세를 반환한다."""
    zones = _read("25_서울_어린이노인보호구역_연도별.csv").sort_values("연도")
    populations = _read("26_서울_어린이고령인구_연도별.csv").sort_values("기준시점")
    walking = _read("29_서울_자치구별_고령층도보이동_보호구역.csv").sort_values(
        "70세이상_도보이동100만건당_보호구역수"
    )
    cameras = _read("32_서울_자치구별_보호구역_무인단속카메라.csv").sort_values(
        "노인_100곳당_과속신호_기록수", ascending=False
    )
    facilities = _read("34_서울_노인복지시설_유형별_보호구역지정현황.csv").sort_values(
        "보호구역기록수", ascending=False
    )

    return [
        {
            "id": "zone-trend",
            "title": "서울 어린이·노인보호구역 수 추이",
            "subtitle": "같은 연도의 두 보호구역 규모를 비교합니다.",
            "chart_type": "line",
            "labels": [str(int(value)) for value in zones["연도"]],
            "series": [
                _series("어린이보호구역", zones["어린이보호구역수"], "#2878b5"),
                _series("노인보호구역", zones["노인보호구역수"], "#c04444"),
            ],
            "unit": "곳",
            "source": "25_서울_어린이노인보호구역_연도별.csv",
            "verification": "CHECKED",
            "limitations": ["연도별 지정 현황이며 보호구역의 면적·시설 수준·정책 효과를 뜻하지 않습니다."],
        },
        {
            "id": "population-change",
            "title": "서울 어린이·고령인구 변화",
            "subtitle": "0~12세 인구와 65세 이상 인구의 장기 변화를 함께 봅니다.",
            "chart_type": "line",
            "labels": populations["기준시점"].astype(str).tolist(),
            "series": [
                _series("0~12세", populations["어린이인구_0_12세"], "#2878b5"),
                _series("65세 이상", populations["고령인구_65세이상"], "#c04444"),
            ],
            "unit": "명",
            "source": "26_서울_어린이고령인구_연도별.csv · KOSIS DT_1B04006",
            "verification": "CHECKED",
            "limitations": ["주민등록인구 변화이며 실제 보행량이나 개인별 사고 위험을 나타내지 않습니다."],
        },
        {
            "id": "walking-zone-gap",
            "title": "자치구별 70세 이상 도보이동 대비 노인보호구역",
            "subtitle": "계절 표본 도보이동 100만 건당 보호구역 기록 수입니다.",
            "chart_type": "bar",
            "labels": walking["자치구명"].astype(str).tolist(),
            "series": [_series(
                "도보이동 100만 건당 보호구역",
                walking["70세이상_도보이동100만건당_보호구역수"],
                "#b44b47",
            )],
            "unit": "곳",
            "source": "29_서울_자치구별_고령층도보이동_보호구역.csv",
            "verification": "EXPLORATORY",
            "limitations": [
                "2025년 1·4·7·10월 표본 이동량을 합친 탐색 지표입니다.",
                "고유 이용자 수, 도로별 보행 노출량, 보호구역 지정 필요도를 직접 뜻하지 않습니다.",
            ],
        },
        {
            "id": "camera-record-gap",
            "title": "자치구별 보호구역 100곳당 과속·신호 단속 기록",
            "subtitle": "어린이보호구역과 노인보호구역의 공개 데이터 기록 수를 비교합니다.",
            "chart_type": "bar",
            "labels": cameras["자치구"].astype(str).tolist(),
            "series": [
                _series("어린이보호구역", cameras["어린이_100곳당_과속신호_기록수"], "#2878b5"),
                _series("노인보호구역", cameras["노인_100곳당_과속신호_기록수"], "#c04444"),
            ],
            "unit": "기록",
            "source": "32_서울_자치구별_보호구역_무인단속카메라.csv",
            "verification": "EXPLORATORY",
            "limitations": [
                "공개 API의 관리번호 기록 수이며 실제 카메라 장비 대수나 설치율이 아닙니다.",
                "보호구역 기준일과 카메라 수집일이 다르므로 행정 원자료 대조가 필요합니다.",
            ],
        },
        {
            "id": "facility-type",
            "title": "서울 노인보호구역의 대상 시설 유형",
            "subtitle": "공개 명단을 시설명·주소로 잠정 분류한 구성입니다.",
            "chart_type": "bar",
            "labels": facilities["잠정유형"].astype(str).tolist(),
            "series": [_series("보호구역 기록", facilities["보호구역기록수"], "#84624a")],
            "unit": "건",
            "source": "34_서울_노인복지시설_유형별_보호구역지정현황.csv",
            "verification": "PROVISIONAL",
            "limitations": [
                "시설명·주소를 토대로 한 잠정 분류이며 공식 지정률이 아닙니다.",
                "시설 명단과 보호구역 명단의 기준일·시설 단위가 달라 지정률을 계산하지 않았습니다.",
            ],
        },
    ]


def chart_asset(chart_id: str) -> dict | None:
    return next((item for item in chart_assets() if item["id"] == chart_id), None)


def reporting_pack(year: int, district: str, keyword: str = "", memo: str = "") -> dict:
    """전체 CSV 카탈로그에서 관련 자료를 고르고 기존 차트 단서를 결합한다."""
    findings: list[dict] = []
    zones = _read("25_서울_어린이노인보호구역_연도별.csv")
    row = zones[zones["연도"] == int(year)]
    if not row.empty:
        item = row.iloc[0]
        findings.append({
            "id": "F-ZONE-TREND",
            "status": "CHECKED",
            "finding": (
                f"{year}년 서울 노인보호구역은 {int(item['노인보호구역수']):,}곳, "
                f"어린이보호구역은 {int(item['어린이보호구역수']):,}곳으로 집계됐다."
            ),
            "source": "25_서울_어린이노인보호구역_연도별.csv",
            "chart_id": "zone-trend",
            "limitations": ["두 집단의 인구 규모·이동량·시설 수준을 보정하지 않은 단순 지정 현황 비교입니다."],
        })

    populations = _read("26_서울_어린이고령인구_연도별.csv")
    population_row = populations[populations["기준시점"].astype(str).str.startswith(f"{year}-")]
    if not population_row.empty:
        item = population_row.iloc[-1]
        findings.append({
            "id": "F-POPULATION-CHANGE",
            "status": "CHECKED",
            "finding": (
                f"{item['기준시점']} 서울의 65세 이상 주민등록인구는 "
                f"{int(item['고령인구_65세이상']):,}명, 0~12세는 {int(item['어린이인구_0_12세']):,}명이다."
            ),
            "source": "26_서울_어린이고령인구_연도별.csv · KOSIS DT_1B04006",
            "chart_id": "population-change",
            "limitations": ["주민등록인구 비교이며 실제 보행량이나 개인별 사고 위험을 뜻하지 않습니다."],
        })

    walking = _read("29_서울_자치구별_고령층도보이동_보호구역.csv")
    selected = walking[walking["자치구명"] == district] if district != "서울 전체" else pd.DataFrame()
    if not selected.empty:
        item = selected.iloc[0]
        findings.append({
            "id": "F-WALKING-GAP",
            "status": "EXPLORATORY",
            "finding": (
                f"{district}의 2025년 계절 표본에서 70세 이상 도보이동 100만 건당 "
                f"노인보호구역 기록은 {_number(item['70세이상_도보이동100만건당_보호구역수'])}곳이다."
            ),
            "source": "29_서울_자치구별_고령층도보이동_보호구역.csv",
            "chart_id": "walking-zone-gap",
            "limitations": ["4개 표본월 이동량이며 고유 인원·도로별 노출량·정책 수요를 직접 뜻하지 않습니다."],
        })

    cameras = _read("32_서울_자치구별_보호구역_무인단속카메라.csv")
    selected = cameras[cameras["자치구"] == district] if district != "서울 전체" else pd.DataFrame()
    if not selected.empty:
        item = selected.iloc[0]
        findings.append({
            "id": "F-CAMERA-RECORD",
            "status": "EXPLORATORY",
            "finding": (
                f"{district}의 노인보호구역 100곳당 과속·신호 단속 공개 기록은 "
                f"{_number(item['노인_100곳당_과속신호_기록수'])}건이다."
            ),
            "source": "32_서울_자치구별_보호구역_무인단속카메라.csv",
            "chart_id": "camera-record-gap",
            "limitations": ["관리번호 기록 수로, 실제 장비 대수나 설치율로 단정할 수 없습니다."],
        })

    catalog_pack = catalog_reporting_pack(keyword, memo, district, year)
    return {
        "source_scope": "서울 교통안전 라이브 data 폴더의 모든 CSV",
        "selection_context": {
            "keyword": keyword[:80],
            "memo": memo[:3000],
        },
        "catalog_count": catalog_pack["catalog_count"],
        "catalog_overview": catalog_pack["catalog_overview"],
        "selected_datasets": catalog_pack["selected_datasets"],
        "findings": [*findings, *catalog_pack["findings"]],
        "chart_ids": [item["id"] for item in chart_assets()],
        "editorial_rule": (
            "CHECKED만 확인된 사실로 사용하고 EXPLORATORY·PROVISIONAL은 취재 단서로 표시한다. "
            "선별 데이터의 sample_records는 대표 행이며 합계·평균으로 해석하지 않는다."
        ),
    }
