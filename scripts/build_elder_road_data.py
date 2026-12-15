"""인터랙티브 특집 《길 위의 노인》(/elder-road/) 화면용 데이터를 만든다.

저장소의 기존 분석 결과만 읽어 화면에 필요한 값으로 묶는다. 새로운 지표를 계산하지 않는다.
실행: python scripts/build_elder_road_data.py  →  elder-road/data/story.json
"""
import csv
import json
import math
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "elder-road" / "data" / "story.json"

# 경동시장교차로 (40번 자료의 2025 다발지역 좌표)
ANCHOR = {"name": "경동시장교차로", "lat": 37.578388, "lng": 127.039033}
YEARS = ["2021", "2022", "2023", "2024", "2025"]


def rows(name):
    with open(DATA / name, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def meters(lat1, lng1, lat2, lng2):
    return math.hypot((lat1 - lat2) * 111_000, (lng1 - lng2) * 111_000 * math.cos(math.radians(lat1)))


def simplify(coords, step):
    """폴리곤 꼭짓점을 step 간격으로 솎아 파일 크기를 줄인다 (첫·끝 점 유지)."""
    if len(coords) <= 8:
        return coords
    kept = coords[::step]
    if kept[-1] != coords[-1]:
        kept.append(coords[-1])
    return [[round(x, 5), round(y, 5)] for x, y in kept]


def anchor_series():
    """경동시장교차로 다발지역(반경 150m 안의 기록)의 사고연도별 사고·사망.

    다발지역으로 선정된 해의 기록만 있다. 선정되지 않은 해는 null.
    """
    by_year = {}
    for r in rows("03_다발지역_서울.csv"):
        d = meters(float(r["위도"]), float(r["경도"]), ANCHOR["lat"], ANCHOR["lng"])
        if d > 150:
            continue
        y = int(r["사고연도"])
        cur = by_year.setdefault(y, {"accidents": 0, "deaths": 0, "casualties": 0, "serious": 0, "spots": []})
        cur["accidents"] += int(r["사고건수"])
        cur["deaths"] += int(r["사망자수"])
        cur["serious"] += int(r["중상자수"])
        cur["casualties"] += int(r["사상자수"])
        cur["spots"].append(r["지점명"].split("(")[-1].rstrip(")"))
    return [{"year": y, **by_year[y]} if y in by_year else {"year": y, "accidents": None, "deaths": None}
            for y in range(2016, 2026)]


def hotspots():
    out = []
    for r in rows("40_서울_반복사고다발지역_보호구역_연결.csv"):
        out.append({
            "name": r["지점명"], "gu": r["자치구"], "lat": float(r["위도"]), "lng": float(r["경도"]),
            "years": [int(r[f"{y}_확인"]) for y in YEARS],
            "streak": int(r["최근연속확인횟수"]), "total": int(r["누적확인횟수"]),
            "inZone": r["최신보호구역_경계중첩"] == "1",
            "nearestM": round(float(r["최단거리_m"])), "nearest": r["최근접시설명"],
        })
    return out


def damage_2025():
    """43번 자료: 2025 선정 다발지역별 사고 규모 (반복 18곳 합계용)."""
    out = {}
    for r in rows("43_서울_사고다발지역_피해규모_보호구역거리.csv"):
        out[r["지점명"]] = {"acc": int(r["사고건수"]), "dead": int(r["사망자수"]), "serious": int(r["중상자수"])}
    return out


def zones():
    types = {r["시설ID"]: r["잠정유형"] for r in rows("33_서울_노인보호구역_시설유형.csv")}
    out = []
    for r in rows("35_서울_노인보호구역_경찰청.csv"):
        if not r["시설위도"]:
            continue
        out.append({"name": r["시설명"], "lat": round(float(r["시설위도"]), 6), "lng": round(float(r["시설경도"]), 6),
                    "type": types.get(r["명단후보"]) or types.get(r["시설ID"]) or "미분류"})
    return out


def zone_type_counts():
    c = Counter(r["잠정유형"] for r in rows("33_서울_노인보호구역_시설유형.csv"))
    return [{"type": k, "n": v} for k, v in c.most_common()]


def polygons(path, step, key=None):
    gj = json.loads((DATA / path).read_text(encoding="utf-8"))
    out = []
    for f in gj["features"]:
        g = f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        for p in polys:
            out.append({"name": (f["properties"] or {}).get(key, "") if key else "", "ring": simplify(p[0], step)})
    return out


def main():
    hs = hotspots()
    dmg = damage_2025()
    repeat = [h for h in hs if h["streak"] >= 3]
    rep_dmg = [dmg[h["name"]] for h in repeat if h["name"] in dmg]
    story = {
        "anchor": ANCHOR,
        "anchorSeries": anchor_series(),
        "hotspots": hs,
        "summary": {
            "hotspots": len(hs),
            "repeat3": len(repeat),
            "repeat3OutZone": sum(not h["inZone"] for h in repeat),
            "streak5": sum(h["streak"] == 5 for h in hs),
            "repeat2025": {"acc": sum(d["acc"] for d in rep_dmg), "dead": sum(d["dead"] for d in rep_dmg),
                           "serious": sum(d["serious"] for d in rep_dmg)},
        },
        "zones": zones(),
        "zoneTypes": zone_type_counts(),
        "zonePolys": polygons("36_서울_노인보호구역_경찰청_경계.geojson", 3),
        "gu": polygons("08_서울_자치구_경계.geojson", 6, "자치구명"),
        "sources": {
            "anchorSeries": "03_다발지역_서울.csv (경동시장교차로 반경 150m, 선정된 해의 기록만)",
            "hotspots": "40_서울_반복사고다발지역_보호구역_연결.csv (2025 다발지역 71곳, 2021~2025 확인)",
            "repeat2025": "43_서울_사고다발지역_피해규모_보호구역거리.csv (2025 선정 자료)",
            "zones": "35_서울_노인보호구역_경찰청.csv, 36 경계, 33 시설유형",
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(story, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(OUT, OUT.stat().st_size, story["summary"], [s for s in story["anchorSeries"] if s["deaths"] is not None])


if __name__ == "__main__":
    main()
