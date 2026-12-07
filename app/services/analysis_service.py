"""분석 자료 모음(/api/analysis/*). 대시보드 '자료 1~10' 화면의 수치를 data/ 정제 파일에서 계산한다."""

import json
from pathlib import Path

import pandas as pd

from app.errors import ServiceError
from app.models import (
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
)
from app.services.data_files import (
    AGE_MORTALITY_FILE,
    ALLOCATION_FILE,
    CHILD_ELDERLY_POPULATION_FILE,
    CRASH_DETAIL_FILE,
    FACILITY_TYPE_FILE,
    FACILITY_TYPE_SUMMARY_FILE,
    NEW_ZONE_FILE,
    NEW_ZONE_ROAD_FILE,
    PROTECTION_BOUNDARY_FILE,
    REPEAT_HOTSPOT_FILE,
    WALK_AGE_FILE,
    WALK_DISTRICT_FILE,
    ZONE_ACCIDENT_FILE,
    ZONE_ACCIDENT_TOTAL_FILE,
    ZONE_CAMERA_FILE,
    ZONE_FACILITY_ROSTER_FILE,
    ZONE_SUPPLY_FILE,
    read_csv,
    require_columns,
    resolve_data_dir,
)


def _load(name: str, columns: list[str], data_dir) -> pd.DataFrame:
    frame = read_csv(name, data_dir)
    require_columns(frame, name, columns)
    if frame.empty:
        raise ServiceError(f"{name}에 자료가 없어.", 500)
    return frame


def _optional_int(value) -> int | None:
    return None if pd.isna(value) else int(value)


def _optional_float(value) -> float | None:
    return None if value is None or pd.isna(value) else float(value)


def _optional_text(value) -> str | None:
    return None if pd.isna(value) or not str(value).strip() else str(value).strip()


# ── 자료 1: 연령집단별 보행사고·사망 (42번) ─────────────────────
def age_mortality(data_dir: Path | str | None = None) -> AgeMortality:
    columns = ["연도", "총인구", "고령인구", "고령보행사고", "고령보행사망", "전체보행사고", "전체보행사망",
               "비고령인구", "비고령보행사고", "비고령보행사망"]
    data = _load(AGE_MORTALITY_FILE, columns, data_dir).sort_values("연도")
    if data[columns].isna().any().any():
        raise ServiceError(f"{AGE_MORTALITY_FILE}에 비어 있는 값이 있어.", 500)
    years = []
    for _, r in data.iterrows():
        years.append({
            "year": int(r.연도),
            "elderly_population": int(r.고령인구), "other_population": int(r.비고령인구),
            "elderly_accidents": int(r.고령보행사고), "other_accidents": int(r.비고령보행사고),
            "elderly_deaths": int(r.고령보행사망), "other_deaths": int(r.비고령보행사망),
            "elderly_population_share": round(r.고령인구 / r.총인구 * 100, 2),
            "elderly_accident_share": round(r.고령보행사고 / r.전체보행사고 * 100, 2),
            "elderly_death_share": round(r.고령보행사망 / r.전체보행사망 * 100, 2),
            "elderly_accidents_per_10k": round(r.고령보행사고 / r.고령인구 * 1e4, 2),
            "other_accidents_per_10k": round(r.비고령보행사고 / r.비고령인구 * 1e4, 2),
            "elderly_deaths_per_100k": round(r.고령보행사망 / r.고령인구 * 1e5, 2),
            "other_deaths_per_100k": round(r.비고령보행사망 / r.비고령인구 * 1e5, 2),
            # 인구 대비 비율의 고령/비고령 배수 — 사고·사망을 같은 축(배)에서 비교하기 위한 값
            "accident_rate_ratio": round((r.고령보행사고 / r.고령인구) / (r.비고령보행사고 / r.비고령인구), 2),
            "death_rate_ratio": round((r.고령보행사망 / r.고령인구) / (r.비고령보행사망 / r.비고령인구), 2),
        })
    t = data[columns[1:]].sum()
    totals = {
        "first_year": int(data.연도.iloc[0]), "last_year": int(data.연도.iloc[-1]),
        "elderly_deaths": int(t.고령보행사망), "all_deaths": int(t.전체보행사망),
        "elderly_deaths_per_100_accidents": round(t.고령보행사망 / t.고령보행사고 * 100, 2),
        "other_deaths_per_100_accidents": round(t.비고령보행사망 / t.비고령보행사고 * 100, 2),
        "accident_rate_ratio": round((t.고령보행사고 / t.고령인구) / (t.비고령보행사고 / t.비고령인구), 2),
        "death_rate_ratio": round((t.고령보행사망 / t.고령인구) / (t.비고령보행사망 / t.비고령인구), 2),
    }
    return AgeMortality(years=years, totals=totals)


# ── 자료 2: 어린이·고령 인구와 보호구역 수 (25·26번) ─────────────
def population_zones(data_dir: Path | str | None = None) -> PopulationZones:
    population = _load(CHILD_ELDERLY_POPULATION_FILE, ["기준시점", "어린이인구_0_12세", "고령인구_65세이상"], data_dir)
    zones = _load(ZONE_SUPPLY_FILE, ["연도", "어린이보호구역수", "노인보호구역수", "고령인구1만명당_노인보호구역수"], data_dir)
    # 연말(12월) 시점만 시계열로 쓴다. 2026년 10월 등 연중 자료는 제외.
    year_end = population[population.기준시점.astype(str).str.endswith("-12")].copy()
    year_end["year"] = year_end.기준시점.str[:4].astype(int)
    year_end = year_end.sort_values("year")
    if year_end.empty:
        raise ServiceError(f"{CHILD_ELDERLY_POPULATION_FILE}에 12월 자료가 없어.", 500)
    children = dict(zip(year_end.year, year_end.어린이인구_0_12세))
    first, last = year_end.iloc[0], year_end.iloc[-1]
    supply = []
    for _, r in zones.sort_values("연도").iterrows():
        year = int(r.연도)
        if year not in children:
            raise ServiceError(f"{year}년 12월 어린이 인구가 {CHILD_ELDERLY_POPULATION_FILE}에 없어.", 500)
        child_rate = r.어린이보호구역수 / children[year] * 1e4
        supply.append({
            "year": year, "child_zones": int(r.어린이보호구역수), "elderly_zones": int(r.노인보호구역수),
            "child_zones_per_10k": round(child_rate, 2),
            "elderly_zones_per_10k": round(float(r.고령인구1만명당_노인보호구역수), 2),
            "ratio": round(child_rate / r.고령인구1만명당_노인보호구역수, 1),
        })
    return PopulationZones(
        population=[{"year": int(r.year), "children": int(r.어린이인구_0_12세), "elderly": int(r.고령인구_65세이상)}
                    for _, r in year_end.iterrows()],
        children_change_percent=round((last.어린이인구_0_12세 / first.어린이인구_0_12세 - 1) * 100, 1),
        elderly_change_percent=round((last.고령인구_65세이상 / first.고령인구_65세이상 - 1) * 100, 1),
        zones=supply,
    )


# ── 자료 3: 고령층 도보 이동 (27·29번) ──────────────────────────
def elderly_walking(data_dir: Path | str | None = None) -> ElderlyWalking:
    ages = _load(WALK_AGE_FILE, ["연령대코드", "도보이동량", "전체이동량"], data_dir)
    districts = _load(WALK_DISTRICT_FILE, ["자치구명", "노인보호구역수", "70세이상_도보이동량"], data_dir)
    # '60세 이상'은 60대·70세 이상 합계 행이라 중복 집계하지 않는다.
    ages = ages[ages.연령대코드 != "60세 이상"]
    order = list(dict.fromkeys(ages.연령대코드))
    grouped = ages.groupby("연령대코드")[["도보이동량", "전체이동량"]].sum()
    walk_shares = [{"age": age, "walk_share_percent": round(grouped.loc[age, "도보이동량"] / grouped.loc[age, "전체이동량"] * 100, 2)}
                   for age in order]
    rows = [{
        "district": r.자치구명, "zones": int(r.노인보호구역수), "walks": float(r["70세이상_도보이동량"]),
        "zones_per_million_walks": round(r.노인보호구역수 / r["70세이상_도보이동량"] * 1e6, 3),
    } for _, r in districts.iterrows()]
    rows.sort(key=lambda row: row["zones_per_million_walks"])
    seoul = districts.노인보호구역수.sum() / districts["70세이상_도보이동량"].sum() * 1e6
    return ElderlyWalking(ages=walk_shares, districts=rows, seoul_zones_per_million_walks=round(seoul, 3))


# ── 자료 4: 자치구별 위험과 보호구역 배분 (41번) ────────────────
ALLOCATION_SHARES = {
    "zone_count_share": "보호구역수_비중_pct", "zone_area_share": "경계면적합_비중_pct",
    "hotspot_share": "다발지역수_비중_pct", "accident_share": "사고건수_비중_pct",
    "death_share": "4개년사망자_비중_pct", "walk_share": "도보도착량_비중_pct",
}
ALLOCATION_SUPPLY = {"count": "2025_보호구역수", "area": "2026_경계면적합_m2"}
ALLOCATION_RISK = {
    "hotspot": "2025_다발지역수", "accident": "2025_고령보행사고",
    "death": "2022_2025_고령보행사망", "walk": "2025_70세이상_표본4개월_도보도착량",
}


def zone_allocation(data_dir: Path | str | None = None) -> ZoneAllocation:
    columns = ["자치구명", *ALLOCATION_SHARES.values(), *ALLOCATION_SUPPLY.values(), *ALLOCATION_RISK.values()]
    data = _load(ALLOCATION_FILE, columns, data_dir)
    if data[columns].isna().any().any():
        raise ServiceError(f"{ALLOCATION_FILE}에 비어 있는 값이 있어.", 500)
    districts = [{"district": r.자치구명, **{key: round(float(r[col]), 2) for key, col in ALLOCATION_SHARES.items()}}
                 for _, r in data.iterrows()]
    correlations = [
        {"supply": supply, "risk": risk,
         "spearman": round(float(data[supply_col].rank().corr(data[risk_col].rank())), 3)}
        for supply, supply_col in ALLOCATION_SUPPLY.items() for risk, risk_col in ALLOCATION_RISK.items()
    ]
    return ZoneAllocation(districts=districts, correlations=correlations)


# ── 자료 5: 보호구역 경계 안·주변 100m 사고 (38·39번) ───────────
def zone_accidents(data_dir: Path | str | None = None, top: int = 15) -> ZoneAccidents:
    rows = _load(ZONE_ACCIDENT_FILE, ["관리번호", "시설명", "지정연도", "사고연도", "내부_사고건수", "인접외부_사고건수"], data_dir)
    path = resolve_data_dir(data_dir) / ZONE_ACCIDENT_TOTAL_FILE
    try:
        summary = json.loads(path.read_text(encoding="utf-8"))
        totals = summary["totals"]
    except (OSError, ValueError, KeyError) as error:
        raise ServiceError(f"{ZONE_ACCIDENT_TOTAL_FILE} 파일을 읽지 못했어.", 500) from error
    years = sorted(({"year": int(t["year"]), "inside": int(t["inside"]), "outside": int(t["outside"])} for t in totals),
                   key=lambda t: t["year"])
    facility = rows.groupby("관리번호").agg(
        facility_id=("시설ID", "first"), name=("시설명", "first"), designated_year=("지정연도", "first"),
        inside=("내부_사고건수", "sum"), outside=("인접외부_사고건수", "sum"),
        inside_years=("내부_사고건수", lambda s: int((s > 0).sum())),
    )
    ranked = facility.assign(total=facility.inside + facility.outside).sort_values(
        ["total", "inside"], ascending=False).head(top)
    boundaries = _load(PROTECTION_BOUNDARY_FILE, ["시설ID", "위도", "경도"], data_dir)
    coordinates = (boundaries.dropna(subset=["위도", "경도"])
                   .drop_duplicates("시설ID").set_index("시설ID")[["위도", "경도"]].to_dict("index"))
    police_path = resolve_data_dir(data_dir) / "36_서울_노인보호구역_경찰청_경계.geojson"
    police_coordinates = {}
    if police_path.exists():
        police = json.loads(police_path.read_text(encoding="utf-8-sig"))
        police_coordinates = {str(f["properties"]["관리번호"]): {"위도": f["properties"].get("시설위도"), "경도": f["properties"].get("시설경도")} for f in police["features"]}
    def location(key, row):
        return police_coordinates.get(str(key), coordinates.get(row.facility_id, {}))
    return ZoneAccidents(
        facilities=len(facility), years=years,
        inside_total=sum(t["inside"] for t in years), outside_total=sum(t["outside"] for t in years),
        inside_any=int((facility.inside > 0).sum()), inside_two_years=int((facility.inside_years >= 2).sum()),
        outside_only=int(((facility.inside == 0) & (facility.outside > 0)).sum()),
        none=int(((facility.inside == 0) & (facility.outside == 0)).sum()),
        top=[{"name": r["name"], "designated_year": _optional_int(r.designated_year),
              "inside": int(r.inside), "outside": int(r.outside),
              "lat": _optional_float(location(key, r).get("위도")),
              "lng": _optional_float(location(key, r).get("경도"))} for key, r in ranked.iterrows()],
    )


# ── 자료 6: 반복 사고다발지역 (40번) ────────────────────────────
HOTSPOT_YEARS = [2021, 2022, 2023, 2024, 2025]


def repeat_hotspots(data_dir: Path | str | None = None) -> RepeatHotspots:
    columns = ["자치구", "지점명", "경도", "위도", "최근연속확인횟수", "누적확인횟수", "최신보호구역_경계중첩", "최단거리_m", "최근접시설명",
               *[f"{year}_확인" for year in HOTSPOT_YEARS]]
    data = _load(REPEAT_HOTSPOT_FILE, columns, data_dir)
    sites = [{
        "district": r.자치구, "name": str(r.지점명).removesuffix(" 부근"),
        "selected": [bool(r[f"{year}_확인"]) for year in HOTSPOT_YEARS],
        "streak": int(r.최근연속확인횟수), "total": int(r.누적확인횟수),
        "overlap": bool(r.최신보호구역_경계중첩), "distance_m": float(r.최단거리_m), "nearest": str(r.최근접시설명),
        "lat": float(r.위도), "lng": float(r.경도),
    } for _, r in data.iterrows()]
    sites.sort(key=lambda s: (-s["streak"], -s["total"], s["distance_m"]))
    streaks = []
    for streak in sorted({s["streak"] for s in sites}, reverse=True):
        group = [s for s in sites if s["streak"] == streak]
        streaks.append({"streak": streak, "sites": len(group), "overlapping": sum(s["overlap"] for s in group)})
    return RepeatHotspots(years=HOTSPOT_YEARS, streaks=streaks, sites=sites)


# ── 자료 7: 지정 대상 시설 유형 (33·34번) ───────────────────────
def facility_types(data_dir: Path | str | None = None) -> FacilityTypes:
    summary = _load(FACILITY_TYPE_SUMMARY_FILE, ["잠정유형", "보호구역기록수", "구성비_pct", "2025년말_서울시설수_참고"], data_dir)
    facilities = _load(FACILITY_TYPE_FILE, ["자치구명", "잠정유형"], data_dir)
    summary = summary.sort_values("보호구역기록수", ascending=False)
    types = [{"type": r.잠정유형, "zones": int(r.보호구역기록수), "percent": round(float(r.구성비_pct), 2),
              "seoul_facilities": _optional_int(r["2025년말_서울시설수_참고"])} for _, r in summary.iterrows()]
    order = [t["type"] for t in types]
    districts = []
    for name, group in facilities.groupby("자치구명"):
        counts = group.잠정유형.value_counts()
        districts.append({"district": name, "total": len(group),
                          "counts": {t: int(counts.get(t, 0)) for t in order if counts.get(t, 0)}})
    districts.sort(key=lambda d: (-d["total"], d["district"]))
    return FacilityTypes(types=types, districts=districts)


# ── 자료 8: 2023~2025 신규 지정 (23·24번) ───────────────────────
def new_zones(data_dir: Path | str | None = None) -> NewZones:
    zones = _load(NEW_ZONE_FILE, ["시설ID", "자치구명", "시설명", "명단최초등재연도", "최종신규지정판정", "지정검토사유",
                                  "조사서전체교통사고건수", "조사서차대사람사고건수"], data_dir)
    roads = _load(NEW_ZONE_ROAD_FILE, ["시설ID", "도로명", "연장_m", "구간상태"], data_dir)
    zones = zones.sort_values(["명단최초등재연도", "자치구명", "시설명"])
    items = [{
        "year": int(r.명단최초등재연도), "district": r.자치구명, "name": r.시설명, "decision": str(r.최종신규지정판정),
        "reason": _optional_text(r.지정검토사유),
        "survey_accidents": _optional_int(r.조사서전체교통사고건수),
        "survey_pedestrian_accidents": _optional_int(r.조사서차대사람사고건수),
        "roads": [{"road": str(x.도로명), "length_m": None if pd.isna(x.연장_m) else float(x.연장_m), "status": str(x.구간상태)}
                  for _, x in roads[roads.시설ID == r.시설ID].iterrows()],
    } for _, r in zones.iterrows()]
    districts = []
    for name, group in zones.groupby("자치구명"):
        by_year = group.명단최초등재연도.value_counts().sort_index()
        districts.append({"district": name, "total": len(group), "by_year": {str(y): int(n) for y, n in by_year.items()}})
    districts.sort(key=lambda d: (-d["total"], d["district"]))
    return NewZones(districts=districts, zones=items)


# ── 자료 9: 단속카메라·CCTV (30·32번) ───────────────────────────
def zone_cameras(data_dir: Path | str | None = None) -> ZoneCameras:
    columns = ["자치구", "어린이보호구역수", "노인보호구역수", "어린이_과속신호_기록수", "노인_과속신호_기록수",
               "어린이_불법주정차_기록수", "노인_불법주정차_기록수", "노인_과속신호_기록0건"]
    data = _load(ZONE_CAMERA_FILE, columns, data_dir)
    roster = _load(ZONE_FACILITY_ROSTER_FILE, ["대조상태", "CCTV설치여부"], data_dir)
    total = data[columns[1:]].sum()
    per_100 = lambda speed, zones: round(speed / zones * 100, 2) if zones else 0.0  # noqa: E731
    districts = [{
        "district": r.자치구, "elderly_zones": int(r.노인보호구역수), "elderly_speed": int(r.노인_과속신호_기록수),
        "elderly_per_100": per_100(r.노인_과속신호_기록수, r.노인보호구역수),
        "child_zones": int(r.어린이보호구역수), "child_speed": int(r.어린이_과속신호_기록수),
        "child_per_100": per_100(r.어린이_과속신호_기록수, r.어린이보호구역수),
        "elderly_zero": bool(r.노인_과속신호_기록0건),
    } for _, r in data.iterrows()]
    districts.sort(key=lambda d: (-d["elderly_zones"], d["district"]))
    matched = roster[roster.대조상태 == "대응"]
    yes = int((matched.CCTV설치여부 == "Y").sum())
    return ZoneCameras(
        child_zones=int(total.어린이보호구역수), elderly_zones=int(total.노인보호구역수),
        child_speed=int(total.어린이_과속신호_기록수), elderly_speed=int(total.노인_과속신호_기록수),
        child_per_100=per_100(total.어린이_과속신호_기록수, total.어린이보호구역수),
        elderly_per_100=per_100(total.노인_과속신호_기록수, total.노인보호구역수),
        child_parking=int(total.어린이_불법주정차_기록수), elderly_parking=int(total.노인_불법주정차_기록수),
        districts=districts, cctv_matched=len(matched), cctv_yes=yes, cctv_no=len(matched) - yes,
        roster_rows=len(roster), roster_status={k: int(v) for k, v in roster.대조상태.value_counts().items()},
    )


# ── 자료 10: 동대문·도봉 사고 상세 (02번) ───────────────────────
CRASH_DISTRICTS = ["동대문구", "도봉구"]
CRASH_BLOCKS = [("사고 내용", "사고내용", None), ("도로 형태", "도로형태_대분류", None), ("사고 유형", "사고유형_소분류", 6),
                ("가해 차종", "가해운전자 차종", 6), ("법규 위반", "법규위반", 5), ("주간·야간", "주야", None)]


def crash_detail(data_dir: Path | str | None = None) -> CrashDetail:
    columns = ["사고연도", "자치구명", "사망자수", *[column for _, column, _ in CRASH_BLOCKS]]
    data = _load(CRASH_DETAIL_FILE, columns, data_dir)
    groups = {name: data[data.자치구명 == name] for name in CRASH_DISTRICTS}
    if any(group.empty for group in groups.values()):
        raise ServiceError(f"{CRASH_DETAIL_FILE}에 {', '.join(CRASH_DISTRICTS)} 자료가 모두 있어야 해.", 500)
    blocks = []
    for title, column, limit in CRASH_BLOCKS:
        values = data[column].fillna("미상").value_counts().index[:limit]
        blocks.append({"title": title, "items": [{
            "label": str(value),
            "shares": [round(float((group[column].fillna("미상") == value).mean() * 100), 2) for group in groups.values()],
        } for value in values]})
    vehicles = data.groupby("가해운전자 차종").agg(accidents=("사망자수", "size"), deaths=("사망자수", "sum"))
    vehicles = vehicles[vehicles.deaths > 0].sort_values(["deaths", "accidents"], ascending=False)
    return CrashDetail(
        districts=CRASH_DISTRICTS, first_year=int(data.사고연도.min()), last_year=int(data.사고연도.max()),
        counts=[{"district": name, "accidents": len(group), "deaths": int(group.사망자수.sum())} for name, group in groups.items()],
        blocks=blocks,
        deaths_by_vehicle=[{"vehicle": name, "accidents": int(r.accidents), "deaths": int(r.deaths)} for name, r in vehicles.iterrows()],
    )
