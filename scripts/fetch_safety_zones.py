
import os
import json
import csv
import time
from pathlib import Path
from datetime import datetime
from collections import Counter
from urllib.parse import unquote

import requests
from dotenv import load_dotenv

load_dotenv(".env", override=True)

KEY = unquote(os.getenv("SAFETY_ZONE_API_KEY", "").strip())
URL = "https://apis.data.go.kr/1320000/safetyzonedtlinfo/getdtllist"

if not KEY:
    raise SystemExit("ERROR: SAFETY_ZONE_API_KEY is empty")

DISTRICTS = {
    "11110": "종로구",
    "11140": "중구",
    "11170": "용산구",
    "11200": "성동구",
    "11215": "광진구",
    "11230": "동대문구",
    "11260": "중랑구",
    "11290": "성북구",
    "11305": "강북구",
    "11320": "도봉구",
    "11350": "노원구",
    "11380": "은평구",
    "11410": "서대문구",
    "11440": "마포구",
    "11470": "양천구",
    "11500": "강서구",
    "11530": "구로구",
    "11545": "금천구",
    "11560": "영등포구",
    "11590": "동작구",
    "11620": "관악구",
    "11650": "서초구",
    "11680": "강남구",
    "11710": "송파구",
    "11740": "강동구",
}

PAGE_SIZE = 100

output = Path("data/raw/safety_zones")
output.mkdir(parents=True, exist_ok=True)

today = datetime.now().strftime("%Y%m%d")
base = output / f"경찰청_서울_보호구역_API_{today}"

session = requests.Session()
records = []

for code, name in DISTRICTS.items():
    page = 1
    district_records = []

    while True:
        params = {
            "serviceKey": KEY,
            "numOfRows": PAGE_SIZE,
            "pageNo": page,
            "sggCd": code,
        }

        try:
            response = session.get(URL, params=params, timeout=60)
            response.raise_for_status()
            payload = response.json()["response"]
        except (requests.RequestException, ValueError, KeyError):
            raise SystemExit(
                f"ERROR: {name} {page}페이지 요청 실패"
            ) from None

        header = payload["header"]

        if str(header["resultCode"]) != "00":
            raise RuntimeError(
                f"{name}: {header['resultMsg']}"
            )

        body = payload["body"]
        total = int(body["totalCount"])

        items = body.get("items") or {}
        items = items.get("item", []) if isinstance(items, dict) else []

        if isinstance(items, dict):
            items = [items]

        district_records.extend(items)

        print(
            f"[{name}] {len(district_records)}/{total}건"
        )

        if len(district_records) >= total:
            break

        if not items:
            raise RuntimeError(f"{name}: 조회 중 데이터 누락")

        page += 1
        time.sleep(0.3)

    if len(district_records) != total:
        raise RuntimeError(f"{name}: 전체 건수 불일치")

    if any(str(x.get("sggCd")) != code for x in district_records):
        raise RuntimeError(f"{name}: 자치구 코드 불일치")

    records.extend(district_records)
    time.sleep(0.3)

with open(base.with_suffix(".json"), "w", encoding="utf-8") as f:
    json.dump(records, f, ensure_ascii=False, indent=2)

fields = list(dict.fromkeys(
    key for row in records for key in row
))

with open(
    base.with_suffix(".csv"),
    "w",
    encoding="utf-8-sig",
    newline=""
) as f:
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(records)

print("\n=== 수집 완료 ===")
print("전체 기록:", len(records))

print("\n[시설 유형별]")
types = {"1": "어린이", "2": "노인", "3": "장애인"}

for code, count in Counter(
    str(r.get("fcltTypeCd")) for r in records
).items():
    print(types.get(code, code), count)

print("\n[사용 여부]")
print(Counter(r.get("useYn") for r in records))

print("\n[지정 구분]")
print(Counter(str(r.get("assignType")) for r in records))

elderly = [
    r for r in records
    if str(r.get("fcltTypeCd")) == "2"
]

print("\n[노인보호구역 자치구별 기록]")
for code, name in DISTRICTS.items():
    count = sum(
        str(r.get("sggCd")) == code for r in elderly
    )
    print(name, count)

print("\n[노인보호구역 사용 여부 및 지정 구분]")
print(Counter(
    (r.get("useYn"), str(r.get("assignType")))
    for r in elderly
))

print("\n[노인보호구역 geometry 보유]")
print(sum(bool(r.get("fturGeomVl")) for r in elderly))

print("\n[노인보호구역 관리번호 중복 기록 수]")
print(len(elderly) - len({
    r.get("ptznMngNo") for r in elderly
}))

print("\n[노인보호구역 샘플]")
print(json.dumps(elderly[:3], ensure_ascii=False, indent=2))

print("\n저장 위치:", base)
