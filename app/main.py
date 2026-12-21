"""FastAPI 통계 API. 화면과 기존 API는 아직 app/flask_app.py(Flask)가 제공한다."""

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings, load_settings
from app.errors import ServiceError
from app.models import (
    AccidentTrend,
    AgeMortality,
    CrashDetail,
    ElderlyWalking,
    FacilityTypes,
    NewZones,
    PopulationZones,
    RepeatHotspots,
    ZoneAccidents,
    ZoneAllocation,
    ZoneCameras,
    ChildCameraEffect,
    ChildPedestrian,
    DistrictComparison,
    DistrictRates,
    ElderRoadFeature,
    ElderlyPedestrian,
    ElderlyPopulation,
    HotspotReview,
    Hotspots,
    NationalDeaths,
    OecdRankings,
    ProtectionBoundaries,
    ProtectionZones,
    SchoolZones,
    ZoneBeforeAfter,
    ZoneBudget,
    ZoneOverview,
)
from app.services import (
    accident_service,
    analysis_service,
    budget_service,
    cctv_service,
    citydata_service,
    hotspot_service,
    comparison_service,
    elder_road_service,
    oecd_service,
    population_service,
    protection_map_service,
    protection_service,
)

settings = get_settings()

app = FastAPI(title="서울 교통안전 라이브 API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET"],
)


@app.exception_handler(ServiceError)
async def service_error_handler(request, error: ServiceError):
    return JSONResponse(status_code=error.status_code, content=error.payload())


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/oecd/rankings", response_model=OecdRankings)
def get_oecd_rankings():
    return oecd_service.oecd_rankings()


@app.get("/api/traffic/accident-trend", response_model=AccidentTrend)
def get_accident_trend():
    return accident_service.accident_trend()


@app.get("/api/traffic/national-deaths", response_model=NationalDeaths)
def get_national_deaths():
    return accident_service.national_deaths()


@app.get("/api/traffic/child-pedestrian", response_model=ChildPedestrian)
def get_child_pedestrian(year: int = Query(2025)):
    return accident_service.child_pedestrian(year=year)


@app.get("/api/statistics/elderly", response_model=ElderlyPedestrian)
def get_elderly_pedestrian():
    return accident_service.elderly_pedestrian()


@app.get("/api/statistics/elderly/districts", response_model=DistrictRates)
def get_elderly_district_rates():
    return accident_service.elderly_district_rates()


@app.get("/api/statistics/elderly/zone-before-after", response_model=ZoneBeforeAfter)
def get_zone_before_after():
    return protection_service.zone_before_after()


@app.get("/api/statistics/elderly/district-comparison", response_model=DistrictComparison)
def get_district_comparison():
    return comparison_service.district_comparison()


@app.get("/api/protection-zones", response_model=ProtectionZones)
def get_protection_zones():
    return protection_map_service.protection_zones()


@app.get("/api/protection-zones/boundaries", response_model=ProtectionBoundaries)
def get_protection_boundaries():
    return protection_map_service.protection_boundaries()


@app.get("/api/school-zones", response_model=SchoolZones)
def get_school_zones():
    return protection_map_service.school_zones()


@app.get("/api/statistics/zone-overview", response_model=ZoneOverview)
def get_zone_overview():
    return protection_service.zone_overview()


@app.get("/api/traffic/child-camera-effect", response_model=ChildCameraEffect)
def get_child_camera_effect():
    return accident_service.child_camera_effect()


@app.get("/api/budget/zone-improvement", response_model=ZoneBudget)
def get_zone_budget():
    return budget_service.zone_budget()


@app.get("/api/statistics/hotspots", response_model=Hotspots)
def get_hotspots():
    return hotspot_service.hotspots()


@app.get("/api/statistics/hotspots/review", response_model=HotspotReview)
def get_hotspot_review():
    return hotspot_service.hotspot_review()


@app.get("/api/statistics/elderly-population", response_model=ElderlyPopulation)
def get_elderly_population():
    return population_service.elderly_population()


# ── 분석 자료 모음(대시보드 '자료 1~10') ──────────────────────
@app.get("/api/analysis/age-mortality", response_model=AgeMortality)
def get_age_mortality():
    return analysis_service.age_mortality()


@app.get("/api/analysis/population-zones", response_model=PopulationZones)
def get_population_zones():
    return analysis_service.population_zones()


@app.get("/api/analysis/walking", response_model=ElderlyWalking)
def get_elderly_walking():
    return analysis_service.elderly_walking()


@app.get("/api/analysis/allocation", response_model=ZoneAllocation)
def get_zone_allocation():
    return analysis_service.zone_allocation()


@app.get("/api/analysis/zone-accidents", response_model=ZoneAccidents)
def get_zone_accidents():
    return analysis_service.zone_accidents()


@app.get("/api/analysis/repeat-hotspots", response_model=RepeatHotspots)
def get_repeat_hotspots():
    return analysis_service.repeat_hotspots()


@app.get("/api/analysis/facility-types", response_model=FacilityTypes)
def get_facility_types():
    return analysis_service.facility_types()


@app.get("/api/analysis/new-zones", response_model=NewZones)
def get_new_zones():
    return analysis_service.new_zones()


@app.get("/api/analysis/cameras", response_model=ZoneCameras)
def get_zone_cameras():
    return analysis_service.zone_cameras()


@app.get("/api/analysis/crash-detail", response_model=CrashDetail)
def get_crash_detail():
    return analysis_service.crash_detail()


@app.get("/api/feature/elder-road", response_model=ElderRoadFeature)
def get_elder_road_feature():
    """인터랙티브 특집 《또 그 자리였다》 화면의 숫자·차트·지도 자료."""
    return elder_road_service.elder_road_feature()


@app.get("/api/cctv")
def get_cctv():
    return cctv_service.seoul_cctv(load_settings().its_cctv_api_key)


@app.get("/api/citydata")
def get_citydata(place: str = Query("gwanghwamun")):
    current = load_settings()
    return citydata_service.citydata(
        place, current.seoul_citydata_api_key, current.citydata_cache_seconds
    )
