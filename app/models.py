"""API 응답 형태. 화면 JavaScript가 읽는 필드 이름을 여기서 고정한다."""

from pydantic import BaseModel, Field


class OecdCountry(BaseModel):
    country: str
    iso3: str
    rate: float = Field(ge=0)
    rank: int = Field(ge=1)


class OecdYear(BaseModel):
    year: int
    country_count: int = Field(ge=0)
    countries: list[OecdCountry]


class OecdRankings(BaseModel):
    years: list[OecdYear]


class AccidentTrendYear(BaseModel):
    year: int
    nationwide_accidents: int = Field(ge=0)
    nationwide_deaths: int = Field(ge=0)
    seoul_accidents: int = Field(ge=0)
    seoul_injuries: int = Field(ge=0)
    seoul_deaths: int = Field(ge=0)


class AccidentTrend(BaseModel):
    years: list[AccidentTrendYear]


class ElderlyDeathsByMode(BaseModel):
    """65세 이상 사망자의 사고 당시 상태(도넛 그래프). 그 외는 전체에서 뺀 값."""

    pedestrian: int = Field(ge=0)
    two_wheeler: int = Field(ge=0)
    car: int = Field(ge=0)
    bicycle: int = Field(ge=0)
    other: int = Field(ge=0)


class NationalDeathYear(BaseModel):
    """전국 교통사고 사망자(막대). 상태별 구분은 자료가 있는 연도(2020~2023)에만 채운다."""

    year: int
    total_deaths: int = Field(ge=0)
    elderly_deaths: int = Field(ge=0)
    elderly_share_percent: float = Field(ge=0, le=100)
    elderly_by_mode: ElderlyDeathsByMode | None = None


class NationalDeaths(BaseModel):
    years: list[NationalDeathYear]


class ElderlyPopulationPoint(BaseModel):
    """전국 65세 이상 주민등록인구(명). 기준 시점은 연·월 말이다."""

    year: int
    month: int = Field(ge=1, le=12)
    population: int = Field(gt=0)


class ElderlyPopulation(BaseModel):
    points: list[ElderlyPopulationPoint]


class ChildPedestrian(BaseModel):
    """서울 어린이(12세 이하) 보행자 교통사고."""

    year: int
    accidents: int = Field(ge=0)
    deaths: int = Field(ge=0)


class ElderlyPedestrian(BaseModel):
    """서울 고령(65세 이상) 보행자 교통사고 자치구 합계와 사고율."""

    year: int
    region: str
    districts: int
    accidents: int = Field(ge=0)
    deaths: int = Field(ge=0)
    injuries: int = Field(ge=0)
    population_65plus: int = Field(gt=0)
    accidents_per_10k: float = Field(ge=0)  # 고령인구 1만 명당 고령 보행자 사고(건)
    all_pedestrian_deaths: int = Field(ge=0)
    death_share_percent: float = Field(ge=0, le=100)  # 전체 보행 사망자 중 고령층(%)
    previous_year: int
    accidents_change: int  # 전년 대비 사고 증감(건)
    deaths_change: int  # 전년 대비 사망 증감(명)


class DistrictRate(BaseModel):
    """자치구 한 곳의 고령 보행자 사고율과 전년 대비 변화."""

    district: str
    population_65plus: int = Field(gt=0)
    accidents: int = Field(ge=0)
    hotspots: int = Field(ge=0)  # 사고다발지역 수
    protection_zones: int = Field(ge=0)  # 노인보호구역 수
    overlaps: int = Field(ge=0)  # 사고다발지역·보호구역 경계 중첩 수
    accidents_per_10k: float = Field(ge=0)
    bar_percent: float = Field(ge=0)  # 막대 길이. 축 최댓값은 25건(1만 명당)
    rank: int = Field(ge=1)
    previous_rank: int = Field(ge=1)
    rank_change: int  # 전년 순위 - 올해 순위 (상승 +)
    rate_gap: float  # 서울 평균 대비 격차
    accidents_change: int
    accidents_change_percent: float | None  # 전년 사고가 0건이면 None


class DistrictRates(BaseModel):
    year: int
    previous_year: int
    seoul_accidents_per_10k: float
    districts: list[DistrictRate]


class ZoneBeforeAfterCase(BaseModel):
    district: str
    designated_year: int
    zones: int = Field(ge=1)  # 2025년 명단 기준 지정 구역 수
    accidents_before: int = Field(ge=0)  # 지정 전년도
    accidents_at: int = Field(ge=0)  # 지정연도
    accidents_after: int = Field(ge=0)  # 지정 이듬해
    accidents_change: int  # 이듬해 - 전년도
    rate_before: float = Field(ge=0)
    rate_at: float = Field(ge=0)
    rate_after: float = Field(ge=0)


class ZoneBeforeAfter(BaseModel):
    districts: int = Field(ge=0)
    increased: int = Field(ge=0)
    decreased: int = Field(ge=0)
    unchanged: int = Field(ge=0)
    cases: list[ZoneBeforeAfterCase]


class ComparisonPoint(BaseModel):
    year: int
    population_65plus: int = Field(gt=0)
    accidents: int = Field(ge=0)
    accidents_per_10k: float = Field(ge=0)


class ComparisonSeries(BaseModel):
    name: str
    points: list[ComparisonPoint]


class DistrictComparison(BaseModel):
    years: list[int]
    series: list[ComparisonSeries]  # 서울 전체가 맨 앞, 그다음 비교 자치구


class Hotspot(BaseModel):
    id: str
    name: str
    district: str
    crashes: int = Field(ge=0)
    deaths: int = Field(ge=0)
    lat: float
    lng: float


class Hotspots(BaseModel):
    year: int
    locations: list[Hotspot]


class HotspotReviewItem(BaseModel):
    name: str  # 자치구 법정동 부근명
    district: str
    crashes: int = Field(ge=0)
    overlaps: bool  # 보호구역 경계와 겹침
    distance_m: int | None  # 겹치면 None, 아니면 가장 가까운 경계까지 직선거리


class HotspotDistrictCount(BaseModel):
    district: str
    overlapping: int = Field(ge=0)
    outside: int = Field(ge=0)


class HotspotCandidate(BaseModel):
    district: str
    selected: int = Field(ge=0)  # 선정 영역 수
    outside: int = Field(ge=0)
    overlapping: int = Field(ge=0)
    undetermined: int = Field(ge=0)
    accidents_per_10k: float = Field(ge=0)


class HotspotReview(BaseModel):
    year: int
    total: int = Field(ge=0)  # 판정 가능한 다발지역
    overlapping: int = Field(ge=0)
    outside: int = Field(ge=0)
    undetermined: int = Field(ge=0)
    outside_percent: float
    items: list[HotspotReviewItem]  # 사고 많은 순
    districts: list[HotspotDistrictCount]
    candidates: list[HotspotCandidate]


class ProtectionZone(BaseModel):
    id: str
    name: str
    district: str
    address: str
    lat: float
    lng: float
    data_date: str | None  # 경계 자료 기준일(YYYYMMDD)
    match_method: str | None  # 명단과 경계 자료를 잇는 방식
    note: str | None  # 위치 안내


class UnlocatedFacility(BaseModel):
    id: str
    name: str
    district: str
    address: str


class ProtectionZones(BaseModel):
    year: int
    total: int = Field(ge=0)  # 명단 시설 수
    facilities: list[ProtectionZone]  # 좌표가 있는 시설
    unlocated: list[UnlocatedFacility]  # 좌표가 없어 지도에서 주소로 찾아야 하는 시설


class ProtectionBoundary(BaseModel):
    facility_id: str
    wkt: str


class ProtectionBoundaries(BaseModel):
    zones: list[ProtectionBoundary]


class SchoolZone(BaseModel):
    name: str
    district: str
    road_address: str | None
    lot_address: str | None
    lat: float
    lng: float
    data_date: str | None


class SchoolZones(BaseModel):
    zones: list[SchoolZone]


class ZoneDensityGroup(BaseModel):
    population: int = Field(gt=0)
    zones: int = Field(gt=0)
    zones_per_10k: float = Field(ge=0)  # 인구 1만 명당 보호구역 수
    people_per_zone: int = Field(gt=0)  # 보호구역 1곳당 인구(반올림)


class ZoneOverview(BaseModel):
    population_month: str  # 인구 기준 연월
    child_zone_date: str  # 어린이보호구역 지정 현황 기준일
    elderly_year: int  # 노인보호구역 명단 연도
    child: ZoneDensityGroup  # 0~12세
    elderly: ZoneDensityGroup  # 65세 이상


class CameraPeriod(BaseModel):
    period: str  # 예: 2018~2019
    accidents: int = Field(ge=0)  # 어린이 보행사고
    injuries: int = Field(ge=0)  # 어린이 보행 부상자


class ChildCameraEffect(BaseModel):
    cameras: int = Field(gt=0)
    before: CameraPeriod
    after: CameraPeriod
    accidents_reduction_percent: int  # 사고 감소율(반올림)


class BudgetProject(BaseModel):
    name: str  # 예산서 세부사업명
    budget_2025: int = Field(ge=0)  # 천원
    budget_2026: int = Field(ge=0)
    zones_2025: int = Field(gt=0)  # 2025년 예산 편성 기준(2024년 12월 말) 지정 구역 수
    zones_2026: int = Field(gt=0)  # 2026년 예산 편성 기준(2025년 12월 말) 지정 구역 수
    per_zone_2025_man_won: int = Field(ge=0)  # 1곳당 환산액(만 원)
    per_zone_2026_man_won: int = Field(ge=0)


class ZoneBudget(BaseModel):
    pdf_page: int
    child: BudgetProject
    elderly_disabled: BudgetProject  # 장애인 보호구역과 합산 편성이라 1곳당 금액은 상한 추정치


# ── 분석 자료 모음(/api/analysis/*) ─────────────────────────────
# 대시보드 '자료 1~10' 화면용. 계산은 app/services/analysis_service.py.


class AgeMortalityYear(BaseModel):
    year: int
    elderly_population: int = Field(gt=0)  # 65세 이상
    other_population: int = Field(gt=0)  # 65세 미만
    elderly_accidents: int = Field(ge=0)
    other_accidents: int = Field(ge=0)
    elderly_deaths: int = Field(ge=0)
    other_deaths: int = Field(ge=0)
    elderly_population_share: float  # 전체 인구 중 65세 이상(%)
    elderly_accident_share: float  # 전체 보행사고 중 65세 이상(%)
    elderly_death_share: float  # 전체 보행 사망 중 65세 이상(%)
    elderly_accidents_per_10k: float
    other_accidents_per_10k: float
    elderly_deaths_per_100k: float
    other_deaths_per_100k: float
    accident_rate_ratio: float  # 그해 인구 대비 보행사고 고령/비고령(배)
    death_rate_ratio: float  # 그해 인구 대비 보행 사망 고령/비고령(배)


class AgeMortalityTotals(BaseModel):
    first_year: int
    last_year: int
    elderly_deaths: int
    all_deaths: int
    elderly_deaths_per_100_accidents: float
    other_deaths_per_100_accidents: float
    accident_rate_ratio: float  # 인구 대비 보행사고 고령/비고령
    death_rate_ratio: float  # 인구 대비 보행 사망 고령/비고령


class AgeMortality(BaseModel):
    years: list[AgeMortalityYear]
    totals: AgeMortalityTotals


class PopulationPoint(BaseModel):
    year: int
    children: int = Field(gt=0)  # 0~12세, 12월
    elderly: int = Field(gt=0)  # 65세 이상, 12월


class ZoneSupplyYear(BaseModel):
    year: int
    child_zones: int = Field(ge=0)
    elderly_zones: int = Field(ge=0)
    child_zones_per_10k: float  # 0~12세 1만 명당
    elderly_zones_per_10k: float  # 65세 이상 1만 명당
    ratio: float  # 어린이/노인


class PopulationZones(BaseModel):
    population: list[PopulationPoint]
    children_change_percent: float
    elderly_change_percent: float
    zones: list[ZoneSupplyYear]


class WalkShare(BaseModel):
    age: str
    walk_share_percent: float


class DistrictWalk(BaseModel):
    district: str
    zones: int = Field(ge=0)
    walks: float = Field(ge=0)  # 70세 이상 표본 4개월 도보 도착량
    zones_per_million_walks: float


class ElderlyWalking(BaseModel):
    ages: list[WalkShare]
    districts: list[DistrictWalk]  # 도보 100만 건당 보호구역 적은 순
    seoul_zones_per_million_walks: float


class AllocationDistrict(BaseModel):
    district: str
    zone_count_share: float  # 서울 전체 중 비중(%)
    zone_area_share: float
    hotspot_share: float
    accident_share: float
    death_share: float
    walk_share: float


class AllocationCorrelation(BaseModel):
    supply: str  # count | area
    risk: str  # hotspot | accident | death | walk
    spearman: float


class ZoneAllocation(BaseModel):
    districts: list[AllocationDistrict]
    correlations: list[AllocationCorrelation]


class ZoneAccidentYear(BaseModel):
    year: int
    inside: int = Field(ge=0)
    outside: int = Field(ge=0)  # 경계 밖 100m 이내


class ZoneAccidentFacility(BaseModel):
    name: str
    designated_year: int | None
    inside: int = Field(ge=0)
    outside: int = Field(ge=0)
    lat: float | None = None
    lng: float | None = None


class ZoneAccidents(BaseModel):
    facilities: int
    years: list[ZoneAccidentYear]  # 시설 간 중복 제거
    inside_total: int
    outside_total: int
    inside_any: int  # 경계 안 사고가 있었던 시설
    inside_two_years: int  # 경계 안 사고가 2개년 이상
    outside_only: int  # 안 0건 · 밖에서만
    none: int  # 안팎 모두 0건
    top: list[ZoneAccidentFacility]  # 시설별 합계 상위(중복 가능)


class HotspotStreak(BaseModel):
    streak: int
    sites: int
    overlapping: int


class RepeatHotspot(BaseModel):
    district: str
    name: str
    selected: list[bool]  # 2021~2025 선정 여부
    streak: int
    total: int
    overlap: bool
    distance_m: float
    nearest: str
    lat: float
    lng: float


class RepeatHotspots(BaseModel):
    years: list[int]
    streaks: list[HotspotStreak]
    sites: list[RepeatHotspot]


class FacilityTypeCount(BaseModel):
    type: str
    zones: int
    percent: float
    seoul_facilities: int | None  # 보건복지부 2025년 말 시설 수(참고)


class DistrictFacilityTypes(BaseModel):
    district: str
    total: int
    counts: dict[str, int]


class FacilityTypes(BaseModel):
    types: list[FacilityTypeCount]
    districts: list[DistrictFacilityTypes]


class NewZoneRoad(BaseModel):
    road: str
    length_m: float | None
    status: str


class NewZone(BaseModel):
    year: int
    district: str
    name: str
    decision: str
    reason: str | None
    survey_accidents: int | None
    survey_pedestrian_accidents: int | None
    roads: list[NewZoneRoad]


class NewZoneDistrict(BaseModel):
    district: str
    total: int
    by_year: dict[str, int]


class NewZones(BaseModel):
    districts: list[NewZoneDistrict]
    zones: list[NewZone]


class DistrictCameras(BaseModel):
    district: str
    elderly_zones: int
    elderly_speed: int  # 과속·신호 단속 기록
    elderly_per_100: float
    child_zones: int
    child_speed: int
    child_per_100: float
    elderly_zero: bool


class ZoneCameras(BaseModel):
    child_zones: int
    elderly_zones: int
    child_speed: int
    elderly_speed: int
    child_per_100: float
    elderly_per_100: float
    child_parking: int
    elderly_parking: int
    districts: list[DistrictCameras]
    cctv_matched: int  # 명단과 대응된 안전시설 데이터 행
    cctv_yes: int
    cctv_no: int
    roster_rows: int
    roster_status: dict[str, int]


class CrashShare(BaseModel):
    label: str
    shares: list[float]  # districts 순서의 비중(%)


class CrashBlock(BaseModel):
    title: str
    items: list[CrashShare]


class CrashCount(BaseModel):
    district: str
    accidents: int
    deaths: int


class VehicleDeaths(BaseModel):
    vehicle: str
    accidents: int
    deaths: int


class CrashDetail(BaseModel):
    districts: list[str]
    first_year: int
    last_year: int
    counts: list[CrashCount]
    blocks: list[CrashBlock]
    deaths_by_vehicle: list[VehicleDeaths]


# ── 인터랙티브 특집 《또 그 자리였다》 ───────────────────────────
class ElderRoadYear(BaseModel):
    year: int
    accidents: int | None
    deaths: int | None
    serious: int | None
    casualties: int | None
    spots: list[str]


class ElderRoadAnchor(BaseModel):
    name: str
    lat: float
    lng: float
    radius_m: int
    first_year: int
    last_year: int
    years_recorded: int
    years_total: int
    accidents: int
    deaths: int
    nearest_zone_m: int | None
    nearest_zone_name: str | None
    streak: int | None
    series: list[ElderRoadYear]


class ElderRoadDamage(BaseModel):
    sites: int
    accidents: int
    deaths: int
    serious: int
    year: int | None


class ElderRoadSummary(BaseModel):
    hotspots: int
    repeat3: int
    repeat3_out_zone: int
    streak5: int
    years: list[int]
    zones: int
    repeat3_damage: ElderRoadDamage


class ElderRoadPoint(BaseModel):
    name: str
    lat: float
    lng: float


class ElderRoadPolygon(BaseModel):
    name: str
    ring: list[list[float]]


class ElderRoadFacilityType(BaseModel):
    type: str
    zones: int
    percent: float


class ElderRoadFeature(BaseModel):
    anchor: ElderRoadAnchor
    summary: ElderRoadSummary
    hotspots: list[RepeatHotspot]
    timeline: dict
    zones: list[ElderRoadPoint]
    zone_polygons: list[ElderRoadPolygon]
    districts: list[ElderRoadPolygon]
    facility_types: list[ElderRoadFacilityType]
    case_2021: dict
    walking_speeds: list[dict]
    walking_speeds_source: str
    crossing: dict
    crossing_share: dict
    plan_2021: dict
    sources: dict[str, str]
