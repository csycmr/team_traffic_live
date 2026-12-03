"""분석 자료 모음(/api/analysis/*) 서비스: 실제 data/ 파일 기준 핵심 수치."""

import pytest

from app.errors import ServiceError
from app.services import analysis_service as analysis
from app.services.data_files import AGE_MORTALITY_FILE


def test_age_mortality(real_data_dir):
    data = analysis.age_mortality(real_data_dir)
    last = data.years[-1]
    assert [y.year for y in data.years] == [2022, 2023, 2024, 2025]
    assert (last.elderly_population_share, last.elderly_accident_share, last.elderly_death_share) == (19.97, 27.43, 67.21)
    assert data.totals.elderly_deaths == 259 and data.totals.all_deaths == 442
    assert data.totals.elderly_deaths_per_100_accidents == 3.30
    assert data.totals.other_deaths_per_100_accidents == 0.80
    assert data.totals.accident_rate_ratio == 1.50
    assert data.totals.death_rate_ratio == 6.20
    for y in data.years:  # 연도별 배수 = 연도별 1만·10만 명당 비율의 비
        assert y.accident_rate_ratio == pytest.approx(y.elderly_accidents_per_10k / y.other_accidents_per_10k, abs=0.02)
        assert y.death_rate_ratio == pytest.approx(y.elderly_deaths_per_100k / y.other_deaths_per_100k, abs=0.05)


def test_age_mortality_blank_is_error(write_csv):
    header = "연도,총인구,고령인구,고령보행사고,고령보행사망,전체보행사고,전체보행사망,비고령인구,비고령보행사고,비고령보행사망"
    data_dir = write_csv(AGE_MORTALITY_FILE, f"{header}\n2025,100,20,5,,10,2,80,5,1")
    with pytest.raises(ServiceError, match="비어"):
        analysis.age_mortality(data_dir)


def test_population_zones(real_data_dir):
    data = analysis.population_zones(real_data_dir)
    assert data.population[0].year == 2010 and data.population[-1].year == 2025  # 2026-10 제외
    assert data.children_change_percent == -44.5 and data.elderly_change_percent == 89.5
    last = data.zones[-1]
    assert (last.year, last.child_zones, last.elderly_zones) == (2025, 1658, 195)
    assert (last.child_zones_per_10k, last.elderly_zones_per_10k, last.ratio) == (25.08, 1.03, 24.4)


def test_elderly_walking(real_data_dir):
    data = analysis.elderly_walking(real_data_dir)
    assert "60세 이상" not in [a.age for a in data.ages]
    assert {a.age: a.walk_share_percent for a in data.ages}["70세 이상"] == 35.66
    assert data.districts[0].district == "강북구"
    assert len(data.districts) == 25


def test_zone_allocation(real_data_dir):
    data = analysis.zone_allocation(real_data_dir)
    rho = {(c.supply, c.risk): c.spearman for c in data.correlations}
    assert len(data.districts) == 25
    assert round(rho[("count", "hotspot")], 2) == 0.10
    assert round(rho[("count", "accident")], 2) == 0.38
    assert round(rho[("count", "walk")], 2) == 0.64


def test_zone_accidents(real_data_dir):
    data = analysis.zone_accidents(real_data_dir)
    assert data.facilities == 190
    assert (data.inside_total, data.outside_total) == (68, 399)
    assert (data.inside_any, data.outside_only, data.none) == (37, 112, 41)
    assert data.top[0].name == "경동요양병원" and (data.top[0].inside, data.top[0].outside) == (19, 56)


def test_repeat_hotspots(real_data_dir):
    data = analysis.repeat_hotspots(real_data_dir)
    assert len(data.sites) == 71
    assert sum(s.sites for s in data.streaks) == 71
    three_plus = [s for s in data.sites if s.streak >= 3]
    assert len(three_plus) == 18 and sum(not s.overlap for s in three_plus) == 16


def test_facility_types(real_data_dir):
    data = analysis.facility_types(real_data_dir)
    assert sum(t.zones for t in data.types) == 195
    assert data.types[0].type == "경로당" and data.types[0].zones == 66


def test_new_zones(real_data_dir):
    data = analysis.new_zones(real_data_dir)
    assert len(data.zones) == 19
    assert data.districts[0].district == "송파구" and data.districts[0].total == 10


def test_zone_cameras(real_data_dir):
    data = analysis.zone_cameras(real_data_dir)
    assert (data.child_speed, data.elderly_speed) == (1353, 35)
    assert (data.child_per_100, data.elderly_per_100) == (81.6, 17.95)
    assert (data.cctv_yes, data.cctv_no) == (87, 79)
    assert sum(d.elderly_zero for d in data.districts) == 9


def test_crash_detail(real_data_dir):
    data = analysis.crash_detail(real_data_dir)
    assert [(c.district, c.accidents, c.deaths) for c in data.counts] == [("동대문구", 555, 13), ("도봉구", 209, 7)]
    assert sum(v.deaths for v in data.deaths_by_vehicle) == 20
