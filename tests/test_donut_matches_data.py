"""동적 도넛 그래프의 데이터와 CSV 원본을 검증한다."""

import re
from pathlib import Path

import pandas as pd

from app.services.accident_service import national_deaths
from app.services.data_files import NATIONAL_DEATHS_FILE


HTML = Path(__file__).resolve().parents[1] / "seoul-traffic-demo.html"

MODES = {
    "pedestrian": "65세이상_보행중",
    "two_wheeler": "65세이상_이륜차",
    "car": "65세이상_승용차",
    "bicycle": "65세이상_자전거",
    "other": "65세이상_그외(차감)",
}


def test_page_donuts_equal_csv(real_data_dir):
    """도넛 그래프의 대상 연도와 통계 데이터를 검증한다."""

    data = pd.read_csv(
        real_data_dir / NATIONAL_DEATHS_FILE,
        encoding="utf-8-sig",
    ).set_index("연도")

    expected = data.dropna(subset=list(MODES.values()))

    html = HTML.read_text(encoding="utf-8")

    drawn_years = [
        int(year)
        for year in re.findall(
            r'<figcaption id="national-donut-\d+">(\d{4})년</figcaption>',
            html,
        )
    ]

    assert drawn_years == sorted(expected.index.tolist())

    result = national_deaths(real_data_dir).model_dump()

    actual = {
        row["year"]: row
        for row in result["years"]
        if row["elderly_by_mode"] is not None
    }

    assert sorted(actual) == drawn_years

    for year in drawn_years:
        row = expected.loc[year]

        total = int(row["65세이상_사망자수"])

        expected_modes = {
            name: int(row[column])
            for name, column in MODES.items()
        }

        assert actual[year]["elderly_deaths"] == total
        assert actual[year]["elderly_by_mode"] == expected_modes
        assert sum(expected_modes.values()) == total


def test_walking_is_largest_every_drawn_year(real_data_dir):
    """연도별로 보행 중 사망자가 가장 많은지 검증한다."""

    result = national_deaths(real_data_dir).model_dump()

    drawn = [
        row
        for row in result["years"]
        if row["elderly_by_mode"] is not None
    ]

    assert drawn, "상태별 사망자 데이터가 없습니다."

    for row in drawn:
        modes = row["elderly_by_mode"]

        others = [
            count
            for name, count in modes.items()
            if name != "pedestrian"
        ]

        assert modes["pedestrian"] > max(others), row["year"]