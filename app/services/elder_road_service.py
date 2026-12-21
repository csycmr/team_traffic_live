"""인터랙티브 특집 《또 그 자리였다》(/elder-road/) 화면 자료.

화면의 숫자·차트·지도 값을 모두 data/ 파일에서 읽어 한 번에 돌려준다.
분석 CSV는 기존 분석 결과를 그대로 쓰고, 연구값·정책 일정·보도 사실·가상 조건은
45번 참고값 JSON에서 읽는다. 새 지표는 계산하지 않는다.
"""

import json
import math
from pathlib import Path

from app.errors import ServiceError
from app.models import ElderRoadFeature
from app.services import analysis_service
from app.services.data_files import (
    BOUNDARY_FILE,
    ELDER_ROAD_REFERENCE_FILE,
    ELDER_ZONE_BOUNDARY_FILE,
    ELDER_ZONE_FILE,
    HOTSPOT_DAMAGE_FILE,
    HOTSPOT_FILE,
    read_csv,
    require_columns,
    resolve_data_dir,
)


def _read_json(name: str, data_dir) -> dict:
    path = resolve_data_dir(data_dir) / name
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ServiceError(f"{name} 파일을 읽지 못했어.", 500) from error


def _meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    return math.hypot((lat1 - lat2) * 111_000, (lng1 - lng2) * 111_000 * math.cos(math.radians(lat1)))


def _ring(coords: list, step: int) -> list[list[float]]:
    """폴리곤 꼭짓점을 step 간격으로 솎아 응답 크기를 줄인다(첫·끝 점 유지)."""
    kept = coords if len(coords) <= 8 else coords[::step] + ([coords[-1]] if (len(coords) - 1) % step else [])
    return [[round(float(x), 5), round(float(y), 5)] for x, y in kept]


def _polygons(name: str, step: int, key: str | None, data_dir) -> list[dict]:
    collection = _read_json(name, data_dir)
    out = []
    for feature in collection.get("features", []):
        geometry = feature.get("geometry") or {}
        polys = geometry.get("coordinates", [])
        if geometry.get("type") == "Polygon":
            polys = [polys]
        for poly in polys:
            if poly:
                out.append({"name": str((feature.get("properties") or {}).get(key, "")) if key else "", "ring": _ring(poly[0], step)})
    return out


def _anchor_series(anchor: dict, data_dir) -> list[dict]:
    """기준 교차로 반경 안의 고령 보행사고 다발지역 기록(사고연도별). 선정되지 않은 해는 값이 없다."""
    frame = read_csv(HOTSPOT_FILE, data_dir)
    require_columns(frame, HOTSPOT_FILE, ["사고연도", "지점명", "사고건수", "사망자수", "중상자수", "사상자수", "경도", "위도"])
    by_year: dict[int, dict] = {}
    for _, r in frame.iterrows():
        if _meters(float(r.위도), float(r.경도), anchor["lat"], anchor["lng"]) > anchor["radius_m"]:
            continue
        year = int(r.사고연도)
        cur = by_year.setdefault(year, {"accidents": 0, "deaths": 0, "serious": 0, "casualties": 0, "spots": []})
        cur["accidents"] += int(r.사고건수)
        cur["deaths"] += int(r.사망자수)
        cur["serious"] += int(r.중상자수)
        cur["casualties"] += int(r.사상자수)
        cur["spots"].append(str(r.지점명).split("(")[-1].rstrip(")"))
    return [{"year": y, **by_year.get(y, {"accidents": None, "deaths": None, "serious": None, "casualties": None, "spots": []})}
            for y in range(anchor["first_year"], anchor["last_year"] + 1)]


def _zones(data_dir) -> list[dict]:
    frame = read_csv(ELDER_ZONE_FILE, data_dir)
    require_columns(frame, ELDER_ZONE_FILE, ["시설명", "시설위도", "시설경도"])
    frame = frame.dropna(subset=["시설위도", "시설경도"])
    return [{"name": str(r.시설명), "lat": round(float(r.시설위도), 6), "lng": round(float(r.시설경도), 6)} for _, r in frame.iterrows()]


def _repeat_damage(names: set[str], data_dir) -> dict:
    frame = read_csv(HOTSPOT_DAMAGE_FILE, data_dir)
    require_columns(frame, HOTSPOT_DAMAGE_FILE, ["지점명", "사고건수", "사망자수", "중상자수", "사고연도"])
    rows = frame[frame.지점명.str.removesuffix(" 부근").isin(names)]
    years = sorted({int(y) for y in rows.사고연도})
    return {"sites": int(len(rows)), "accidents": int(rows.사고건수.sum()), "deaths": int(rows.사망자수.sum()),
            "serious": int(rows.중상자수.sum()), "year": years[-1] if years else None}


def elder_road_feature(data_dir: Path | str | None = None) -> ElderRoadFeature:
    ref = _read_json(ELDER_ROAD_REFERENCE_FILE, data_dir)
    anchor = ref["anchor"]

    repeat = analysis_service.repeat_hotspots(data_dir)
    sites = [s.model_dump() for s in repeat.sites]
    repeat3 = [s for s in sites if s["streak"] >= 3]
    anchor_site = next((s for s in sites if s["name"].startswith(anchor["hotspot_prefix"])), None)
    timeline_site = next((s for s in sites if s["name"].startswith(ref["timeline_hotspot_prefix"])), None)

    series = _anchor_series(anchor, data_dir)
    known = [r for r in series if r["accidents"] is not None]

    types = analysis_service.facility_types(data_dir).types
    zones = _zones(data_dir)

    speeds = {s["key"]: s for s in ref["walking_speeds"]}
    crossing = dict(ref["crossing"])
    crossing["speed_go_value"] = speeds[crossing["speed_go"]]["value"]
    crossing["speed_return_value"] = speeds[crossing["speed_return"]]["value"]

    return ElderRoadFeature(
        anchor={
            "name": anchor["name"], "lat": anchor["lat"], "lng": anchor["lng"], "radius_m": anchor["radius_m"],
            "first_year": anchor["first_year"], "last_year": anchor["last_year"],
            "years_recorded": len(known), "years_total": len(series),
            "accidents": sum(r["accidents"] for r in known), "deaths": sum(r["deaths"] for r in known),
            "nearest_zone_m": round(anchor_site["distance_m"]) if anchor_site else None,
            "nearest_zone_name": anchor_site["nearest"] if anchor_site else None,
            "streak": anchor_site["streak"] if anchor_site else None,
            "series": series,
        },
        summary={
            "hotspots": len(sites),
            "repeat3": len(repeat3),
            "repeat3_out_zone": sum(not s["overlap"] for s in repeat3),
            "streak5": sum(s["streak"] == len(repeat.years) for s in sites),
            "years": repeat.years,
            "zones": len(zones),
            "repeat3_damage": _repeat_damage({s["name"] for s in repeat3}, data_dir),
        },
        hotspots=sites,
        timeline={"site": timeline_site["name"] if timeline_site else ref["timeline_hotspot_prefix"],
                  "selected": timeline_site["selected"] if timeline_site else [],
                  "events": ref["chungnyangni_events"], "source": ref["chungnyangni_events_source"]},
        zones=zones,
        zone_polygons=_polygons(ELDER_ZONE_BOUNDARY_FILE, 3, None, data_dir),
        districts=_polygons(BOUNDARY_FILE, 6, "자치구명", data_dir),
        facility_types=[{"type": t.type, "zones": t.zones, "percent": t.percent} for t in types],
        case_2021=ref["case_2021"],
        walking_speeds=ref["walking_speeds"],
        walking_speeds_source=ref["walking_speeds_source"],
        crossing=crossing,
        crossing_share=ref["crossing_share"],
        plan_2021=ref["plan_2021"],
        sources={
            "anchor": f"{HOTSPOT_FILE} — {anchor['name']} 반경 {anchor['radius_m']}m, 다발지역으로 선정된 해의 기록",
            "hotspots": "40_서울_반복사고다발지역_보호구역_연결.csv",
            "repeat3_damage": HOTSPOT_DAMAGE_FILE,
            "zones": f"{ELDER_ZONE_FILE}, {ELDER_ZONE_BOUNDARY_FILE}",
            "facility_types": "34_서울_노인복지시설_유형별_보호구역지정현황.csv",
            "reference": ELDER_ROAD_REFERENCE_FILE,
        },
    )
