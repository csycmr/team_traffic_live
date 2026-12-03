"""교통안전 라이브 자체 데이터로 만드는 기사 삽입용 시각자료."""
from __future__ import annotations

from functools import lru_cache
import re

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


def _own_analysis_charts() -> list[dict]:
    """팀이 직접 가공한 저장소 CSV로 만드는 차트(분석 데이터 최신 갱신분)."""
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


def _safe(builder):
    """대시보드 통계 하나를 차트로 변환한다. 실패해도 나머지 차트에는 영향을 주지 않는다."""
    try:
        return builder()
    except Exception:
        return None


def _dashboard_charts() -> list[dict]:
    """서울 교통안전 라이브 화면(seoul-traffic-demo.html)에 이미 시연 중인 통계를
    같은 CSV·서비스 코드(app/services)로 다시 계산해 같은 차트 형식으로 만든다.
    지도·위치 목록·국가별 원표처럼 꺾은선·막대로 옮길 수 없는 시각자료는 포함하지 않는다.
    """
    from app.services import (
        accident_service,
        comparison_service,
        oecd_service,
        population_service,
        protection_service,
    )

    def national_death_trend():
        years = accident_service.national_deaths().years
        return {
            "id": "national-death-trend",
            "title": "전국 교통사고 사망자 추이(전체 vs 65세 이상)",
            "subtitle": "연도별 전체 사망자와 65세 이상 사망자 수를 함께 봅니다.",
            "chart_type": "line",
            "labels": [str(y.year) for y in years],
            "series": [
                _series("전체 사망자", [y.total_deaths for y in years], "#3a3a3a"),
                _series("65세 이상 사망자", [y.elderly_deaths for y in years], "#c04444"),
            ],
            "unit": "명",
            "source": "서울 교통안전 라이브 대시보드 · 전국 교통사고 사망자 통계",
            "verification": "CHECKED",
            "limitations": ["사고 당시 연령 구분 자료가 있는 연도에 한해 65세 이상 수치가 채워집니다."],
        }

    def elderly_population_trend():
        points = population_service.elderly_population().points
        return {
            "id": "elderly-population-trend",
            "title": "전국 65세 이상 주민등록인구 추이",
            "subtitle": "월 단위 주민등록인구 변화입니다.",
            "chart_type": "line",
            "labels": [f"{p.year}.{p.month:02d}" for p in points],
            "series": [_series("65세 이상 인구", [p.population for p in points], "#2878b5")],
            "unit": "명",
            "source": "서울 교통안전 라이브 대시보드 · 전국 65세 이상 주민등록인구",
            "verification": "CHECKED",
            "limitations": ["주민등록인구이며 실제 외출·보행 인구를 뜻하지 않습니다."],
        }

    def district_accident_rate():
        data = accident_service.elderly_district_rates()
        ranked = sorted(data.districts, key=lambda d: d.rank)
        return {
            "id": "district-accident-rate",
            "title": "자치구별 고령 보행자 사고율(인구 1만 명당)",
            "subtitle": f"{data.year}년 기준, 사고율이 높은 자치구부터 나열합니다.",
            "chart_type": "bar",
            "labels": [d.district for d in ranked],
            "series": [_series("1만 명당 사고", [d.accidents_per_10k for d in ranked], "#b44b47")],
            "unit": "건",
            "source": "서울 교통안전 라이브 대시보드 · 자치구별 고령 보행자 사고율",
            "verification": "CHECKED",
            "limitations": [
                f"서울 평균은 {data.seoul_accidents_per_10k}건이며, "
                f"전년({data.previous_year}년) 대비 증감은 포함하지 않습니다."
            ],
        }

    def district_comparison_rate():
        data = comparison_service.district_comparison()
        palette = ["#3a3a3a", "#2878b5", "#c04444", "#84624a"]
        return {
            "id": "district-comparison-rate",
            "title": "서울 전체·자치구 고령 보행자 사고율 비교 추이",
            "subtitle": "서울 전체와 비교 자치구의 인구 1만 명당 사고 건수 추이입니다.",
            "chart_type": "line",
            "labels": [str(year) for year in data.years],
            "series": [
                _series(s.name, [p.accidents_per_10k for p in s.points], palette[i % len(palette)])
                for i, s in enumerate(data.series)
            ],
            "unit": "건/만명",
            "source": "서울 교통안전 라이브 대시보드 · 자치구 비교",
            "verification": "CHECKED",
            "limitations": ["비교 대상 자치구는 대시보드에 고정된 자치구입니다."],
        }

    def zone_before_after_shift():
        data = protection_service.zone_before_after()
        return {
            "id": "zone-before-after-shift",
            "title": "노인보호구역 지정 전후 사고 증감 분포",
            "subtitle": f"지정연도가 확인되는 {data.districts}개 자치구 기준입니다.",
            "chart_type": "bar",
            "labels": ["증가", "감소", "변화없음"],
            "series": [_series("자치구 수", [data.increased, data.decreased, data.unchanged], "#84624a")],
            "unit": "개 자치구",
            "source": "서울 교통안전 라이브 대시보드 · 보호구역 지정 전후 비교",
            "verification": "EXPLORATORY",
            "limitations": ["지정 전년·지정연도·다음해 비교이며 지정의 인과적 효과를 증명하지 않습니다."],
        }

    def child_camera_effect_chart():
        data = accident_service.child_camera_effect()
        return {
            "id": "child-camera-effect",
            "title": "어린이보호구역 무인단속카메라 설치 전후 비교",
            "subtitle": f"카메라 {data.cameras}대 설치 기준 전후 비교입니다.",
            "chart_type": "bar",
            "labels": [data.before.period, data.after.period],
            "series": [
                _series("보행사고", [data.before.accidents, data.after.accidents], "#2878b5"),
                _series("보행 부상자", [data.before.injuries, data.after.injuries], "#c04444"),
            ],
            "unit": "건",
            "source": "서울 교통안전 라이브 대시보드 · 무인단속카메라 효과",
            "verification": "EXPLORATORY",
            "limitations": ["카메라 설치 외 다른 안전시설·캠페인 변화를 통제하지 않은 단순 전후 비교입니다."],
        }

    def zone_density_compare():
        data = protection_service.zone_overview()
        return {
            "id": "zone-density-compare",
            "title": "어린이·노인보호구역 인구 1만 명당 밀도 비교",
            "subtitle": f"어린이 {data.child_zone_date} 기준, 노인 {data.elderly_year}년 명단 기준입니다.",
            "chart_type": "bar",
            "labels": ["어린이보호구역", "노인보호구역"],
            "series": [_series(
                "인구 1만 명당 보호구역 수",
                [data.child.zones_per_10k, data.elderly.zones_per_10k],
                "#84624a",
            )],
            "unit": "곳",
            "source": "서울 교통안전 라이브 대시보드 · 보호구역 밀도",
            "verification": "CHECKED",
            "limitations": ["두 보호구역의 기준 시점(인구·명단)이 서로 다릅니다."],
        }

    def oecd_compare():
        data = oecd_service.oecd_rankings()
        if not data.years:
            raise ValueError("OECD 데이터 없음")
        latest = max(data.years, key=lambda y: y.year)
        top = sorted(latest.countries, key=lambda c: c.rank)[:15]
        return {
            "id": "oecd-elderly-pedestrian-rate",
            "title": "OECD 고령 보행자 교통사고 사망률 국제 비교",
            "subtitle": f"{latest.year}년 기준, 사망률 상위 {len(top)}개국입니다.",
            "chart_type": "bar",
            "labels": [c.country for c in top],
            "series": [_series("인구 10만 명당 사망률", [c.rate for c in top], "#b44b47")],
            "unit": "명(10만 명당)",
            "source": "서울 교통안전 라이브 대시보드 · OECD 순위",
            "verification": "CHECKED",
            "limitations": ["국가별 통계 기준연도·집계방식 차이가 있을 수 있습니다."],
        }

    builders = [
        national_death_trend,
        elderly_population_trend,
        district_accident_rate,
        district_comparison_rate,
        zone_before_after_shift,
        child_camera_effect_chart,
        zone_density_compare,
        oecd_compare,
    ]
    return [chart for chart in (_safe(builder) for builder in builders) if chart is not None]


def _table(title: str, subtitle: str, source: str, columns: list[str], rows: list[list],
           chart_id: str, verification: str = "CHECKED", limitations: list[str] | None = None,
           visual_kind: str = "table") -> dict:
    return {
        "id": chart_id,
        "title": title,
        "subtitle": subtitle,
        "chart_type": "table",
        "visual_kind": visual_kind,
        "columns": columns,
        "rows": [[_number(value) if isinstance(value, (int, float)) else str(value) for value in row] for row in rows],
        "labels": [],
        "series": [],
        "unit": "",
        "source": source,
        "verification": verification,
        "limitations": limitations or [],
    }


def _supplemental_visuals() -> list[dict]:
    """대시보드의 지도·표와 후속 CSV를 기사에 삽입 가능한 정적 오브제로 바꾼다."""
    result: list[dict] = []

    def hotspot_map_table():
        frame = _read("06_다발지역_보호구역_연결.csv").sort_values(
            ["사망자수", "사고건수"], ascending=False
        ).head(12)
        return _table(
            "사고다발지역과 노인보호구역 거리 지도 요약",
            "대시보드 지도에 표시된 주요 지점의 사고·사망·최근접 보호구역 거리입니다.",
            "대시보드 중첩 지도 · 06_다발지역_보호구역_연결.csv",
            ["자치구", "지점", "사고", "사망", "최단거리(m)", "경계중첩"],
            [[r["자치구명"], r["지점명"], r["사고건수"], r["사망자수"],
              r["최단거리_m"], "중첩" if bool(r["경계중첩"]) else "비중첩"] for _, r in frame.iterrows()],
            "hotspot-zone-map-summary", "EXPLORATORY",
            ["지도 폴리곤 자체가 아니라 기사 삽입용 요약표입니다. 현재 확보한 경계에는 누락이 있을 수 있습니다."],
            "map-source",
        )

    def repeat_hotspots():
        frame = _read("40_서울_반복사고다발지역_보호구역_연결.csv").sort_values(
            ["최근연속확인횟수", "누적확인횟수"], ascending=False
        ).head(12)
        return _table(
            "반복 확인된 사고다발지역과 보호구역 거리",
            "여러 해 반복 선정된 지점을 최근 연속 확인 횟수 순으로 봅니다.",
            "40_서울_반복사고다발지역_보호구역_연결.csv · docs/DATA_STRUCTURE.md",
            ["자치구", "지점", "연속", "누적", "최단거리(m)", "최근접 시설"],
            [[r["자치구"], r["지점명"], r["최근연속확인횟수"], r["누적확인횟수"],
              r["최단거리_m"], r["최근접시설명"]] for _, r in frame.iterrows()],
            "repeat-hotspots-table", "EXPLORATORY",
            ["연도별 다발지역의 공간 매칭 결과이며 개별 사고의 반복 발생을 뜻하지 않습니다."],
        )

    def zone_accident_context():
        frame = _read("38_서울_노인보호구역_내외부_사고현황.csv")
        grouped = frame.groupby("사고연도", as_index=False)[
            ["내부_사고건수", "100m포함_사고건수", "인접외부_사고건수"]
        ].sum().sort_values("사고연도")
        return {
            "id": "zone-inside-outside-trend",
            "title": "노인보호구역 내부·100m 포함·인접 외부 사고",
            "subtitle": "보호구역 경계와 주변 범위별 사고 건수 추이입니다.",
            "chart_type": "line",
            "labels": grouped["사고연도"].astype(str).tolist(),
            "series": [
                _series("경계 내부", grouped["내부_사고건수"], "#c04444"),
                _series("100m 포함", grouped["100m포함_사고건수"], "#84624a"),
                _series("인접 외부", grouped["인접외부_사고건수"], "#2878b5"),
            ],
            "unit": "건",
            "source": "38_서울_노인보호구역_내외부_사고현황.csv · docs/DATA_STRUCTURE.md",
            "verification": "EXPLORATORY",
            "limitations": ["범위가 겹칠 수 있으므로 세 계열을 서로 더하지 않습니다."],
        }

    def age_group_comparison():
        frame = _read("42_서울_연령집단별_보행사고_사망비교.csv").sort_values("연도")
        return {
            "id": "age-group-pedestrian-deaths",
            "title": "서울 고령·비고령 보행사망 비교",
            "subtitle": "연령집단별 보행사망자 수를 같은 연도에서 비교합니다.",
            "chart_type": "line",
            "labels": frame["연도"].astype(str).tolist(),
            "series": [
                _series("고령", frame["고령보행사망"], "#c04444"),
                _series("비고령", frame["비고령보행사망"], "#2878b5"),
            ],
            "unit": "명",
            "source": "42_서울_연령집단별_보행사고_사망비교.csv · docs/DATA_STRUCTURE.md",
            "verification": "CHECKED",
            "limitations": ["인구 규모가 다른 집단의 사망자 수 단순 비교입니다."],
        }

    def district_risk_table():
        frame = _read("41_서울_자치구별_고령보행위험_보호구역배분.csv").sort_values(
            "고령인구1만명당_사고", ascending=False
        ).head(12)
        return _table(
            "자치구별 고령보행 위험과 보호구역 배분",
            "고령인구 1만 명당 사고가 높은 자치구의 보호구역·다발지역 지표입니다.",
            "41_서울_자치구별_고령보행위험_보호구역배분.csv · docs/DATA_STRUCTURE.md",
            ["자치구", "사고/만명", "사망", "보호구역", "다발지역", "도보100만건당 보호구역"],
            [[r["자치구명"], r["고령인구1만명당_사고"], r["2025_고령보행사망"],
              r["2025_보호구역수"], r["2025_다발지역수"],
              r["표본도보100만건당_보호구역수"]] for _, r in frame.iterrows()],
            "district-risk-allocation-table", "EXPLORATORY",
            ["여러 기준시점과 표본 이동량을 결합한 취재 우선순위용 비교표입니다."],
        )

    def child_accident_trend():
        frame = _read("10_어린이보호구역_교통안전_요약.csv")
        frame = frame[(frame["자료구분"] == "전체 교통사고") & frame["사고연도"].notna()].sort_values("사고연도")
        return {
            "id": "child-traffic-trend",
            "title": "전국 12세 이하 교통사고·사망 추이",
            "subtitle": "어린이보호구역 정책의 비교 선례로 쓰이는 전국 추이입니다.",
            "chart_type": "line",
            "labels": frame["사고연도"].astype(int).astype(str).tolist(),
            "series": [
                _series("사고", frame["사고건수"], "#2878b5"),
                _series("사망", frame["사망자수"], "#c04444"),
            ],
            "unit": "건·명",
            "source": "대시보드 어린이 선례 그래프 · 10_어린이보호구역_교통안전_요약.csv",
            "verification": "CHECKED",
            "limitations": ["전국 모든 도로의 어린이 사고이며 보호구역 안에서만 발생한 사고가 아닙니다."],
        }

    def national_death_composition():
        frame = _read("17_전국사망자_막대도넛.csv").sort_values("연도")
        return {
            "id": "national-elderly-death-composition",
            "title": "전국 교통사고 사망자 중 65세 이상 비중",
            "subtitle": "대시보드 막대·도넛 그래프의 연도별 핵심 수치를 한 계열로 봅니다.",
            "chart_type": "line",
            "labels": frame["연도"].astype(str).tolist(),
            "series": [_series("65세 이상 비중", frame["65세이상_비중(%)"], "#c04444")],
            "unit": "%",
            "source": "대시보드 전국 사망자 막대·도넛 · 17_전국사망자_막대도넛.csv",
            "verification": "CHECKED",
            "limitations": ["사망자 수 비중이며 사고 발생 위험률이나 인구 대비 사망률이 아닙니다."],
        }

    def protection_budget_table():
        frame = _read("14_서울시예산_2026.csv")
        frame = frame[
            frame["항목"].fillna("").str.contains("보호구역 개선") & frame["2026예산_천원"].notna()
        ].drop_duplicates("항목")
        return _table(
            "서울시 보호구역 개선사업 예산 비교",
            "2025년 예산과 2026년 편성액 및 증감을 비교합니다.",
            "대시보드 예산 그래프 · 14_서울시예산_2026.csv",
            ["사업", "2025(천원)", "2026(천원)", "증감(천원)"],
            [[r["항목"], r["2025예산_천원"], r["2026예산_천원"], r["증감_천원"]] for _, r in frame.iterrows()],
            "protection-budget-table", "CHECKED",
            ["예산서 편성액이며 실제 집행액이나 사업 효과가 아닙니다."],
        )

    def zone_facility_map_table():
        frame = _read("04_보호구역_마스터.csv").sort_values(["자치구명", "시설명"])
        return _table(
            "서울 노인보호구역 시설 지도 목록",
            "대시보드 시설 지도에 쓰이는 보호구역 명단을 자치구·시설·지정연도로 정리했습니다.",
            "대시보드 보호구역 시설 지도 · 04_보호구역_마스터.csv",
            ["자치구", "시설", "위치", "지정연도", "경계기록"],
            [[r["자치구명"], r["시설명"], r["위치"], r["지정연도"], r["API경계기록수"]]
             for _, r in frame.head(50).iterrows()],
            "zone-facility-map-list", "CHECKED",
            ["기사 화면에는 지도 대신 목록으로 표시하며, 전체 명단 중 앞 50건을 제공합니다."],
            "map-source",
        )

    for builder in (hotspot_map_table, repeat_hotspots, zone_accident_context,
                    age_group_comparison, district_risk_table, child_accident_trend,
                    national_death_composition, protection_budget_table,
                    zone_facility_map_table):
        item = _safe(builder)
        if item is not None:
            result.append(item)
    return result


@lru_cache(maxsize=1)
def chart_assets() -> list[dict]:
    """본문에 넣을 수 있는 모든 시각자료: 팀 자체 분석 차트 + 교통안전 라이브 대시보드 통계."""
    return [*_own_analysis_charts(), *_dashboard_charts(), *_supplemental_visuals()]


def chart_asset(chart_id: str) -> dict | None:
    return next((item for item in chart_assets() if item["id"] == chart_id), None)


def suggest_chart_assets(context: dict, limit: int = 3) -> list[dict]:
    """기사거리의 제목·앵글·근거와 가까운 시각자료 메타데이터를 고른다."""
    query = " ".join(str(context.get(key) or "") for key in ("title", "angle", "facts_json"))
    terms = {token.lower() for token in re.findall(r"[가-힣A-Za-z0-9]+", query) if len(token) >= 2}
    preferred = set()
    gaps = context.get("reporting_gaps_json")
    if isinstance(gaps, dict):
        preferred.update(gaps.get("suggested_chart_ids") or [])
    ranked = []
    for index, chart in enumerate(chart_assets()):
        searchable = " ".join(str(chart.get(key) or "") for key in ("title", "subtitle", "source")).lower()
        score = sum(1 for term in terms if term in searchable) + (20 if chart["id"] in preferred else 0)
        ranked.append((score, -index, chart))
    ranked.sort(reverse=True, key=lambda item: (item[0], item[1]))
    return [{
        "id": chart["id"], "title": chart["title"], "subtitle": chart.get("subtitle"),
        "chart_type": chart.get("chart_type"), "verification": chart.get("verification"),
    } for score, _, chart in ranked[:max(1, min(int(limit), 5))] if score > 0 or not terms]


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
