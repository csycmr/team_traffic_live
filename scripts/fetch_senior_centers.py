
import os
import csv
import re
import time
import json
from pathlib import Path
from datetime import datetime
from collections import Counter
from urllib.parse import unquote

import requests
from dotenv import load_dotenv

load_dotenv(".env", override=True)

KEY = unquote(os.getenv("SENIOR_CENTER_API_KEY", "").strip())
URL = "https://api.data.go.kr/openapi/tn_pubr_public_vill_hall_sen_cent_api"

if not KEY:
    raise SystemExit("ERROR: SENIOR_CENTER_API_KEY is empty")

PAGE_SIZE = 1000

DISTRICTS = """
종로구 중구 용산구 성동구 광진구 동대문구 중랑구
성북구 강북구 도봉구 노원구 은평구 서대문구 마포구
양천구 강서구 구로구 금천구 영등포구 동작구 관악구
서초구 강남구 송파구 강동구
""".split()

FIELDS = {
    "flctNm": "시설명",
    "flctTyp": "시설유형",
    "lctnRoadNmAddr": "소재지도로명주소",
    "lctnLotnoAddr": "소재지지번주소",
    "lat": "위도",
    "lot": "경도",
    "busiCodNm": "영업상태명",
    "telno": "전화번호",
    "builYmd": "건립일자",
    "builArea": "건물면적",
    "mngInstNm": "관리기관명",
    "crtrYmd": "데이터기준일자",
    "insttCode": "제공기관코드",
    "insttNm": "제공기관명",
}

OUT = Path("data/raw/elderly_facilities")
OUT.mkdir(parents=True, exist_ok=True)

today = datetime.now().strftime("%Y%m%d")
output = OUT / f"서울_경로당_표준데이터_API_{today}.csv"

session = requests.Session()


def fetch(page):
    params = {
        "serviceKey": KEY,
        "pageNo": page,
        "numOfRows": PAGE_SIZE,
        "type": "json",
    }

    try:
        response = session.get(URL, params=params, timeout=60)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError, KeyError):
        raise RuntimeError(
            f"API 요청 또는 응답 처리 실패: page={page}"
        ) from None

    header = payload["header"]

    if str(header.get("resultCode")) != "00":
        raise RuntimeError(
            f"API 오류: {header.get('resultMsg')}"
        )

    body = payload["body"]
    items = body.get("items") or []

    if isinstance(items, dict):
        items = items.get("item", [])

    if isinstance(items, dict):
        items = [items]

    if not isinstance(items, list):
        raise RuntimeError("Unexpected items format")

    return items, int(body["totalCount"])


def district_of(row):
    for field in (
        "lctnRoadNmAddr",
        "lctnLotnoAddr",
        "insttNm",
        "mngInstNm",
    ):
        value = str(row.get(field) or "").strip()

        match = re.match(
            r"서울(?:특별시|시)?\s+([가-힣]+구)(?:\s|$)",
            value
        )

        if match and match.group(1) in DISTRICTS:
            return match.group(1)

    return None


page = 1
received = 0
records = []
previous_page = None
expected_total = None

while True:
    items, total = fetch(page)

    if expected_total is None:
        expected_total = total
    elif total != expected_total:
        raise RuntimeError("수집 중 전체 건수가 변경됨")

    if not items and received < total:
        raise RuntimeError("수집 중 빈 페이지 반환")

    signature = json.dumps(
        items, ensure_ascii=False, sort_keys=True
    )

    if signature == previous_page:
        raise RuntimeError("동일 페이지 반복 반환")

    previous_page = signature
    received += len(items)

    for item in items:
        district = district_of(item)

        if district:
            row = {
                target: item.get(source, "")
                for source, target in FIELDS.items()
            }
            row["자치구명"] = district
            records.append(row)

    print(
        f"[페이지 {page}] "
        f"전국 {received:,}/{total:,}건 | "
        f"서울 {len(records):,}건",
        flush=True
    )

    if received >= total:
        break

    page += 1
    time.sleep(0.3)

if received != expected_total:
    raise RuntimeError("전체 수집 건수 불일치")

if not records:
    raise RuntimeError("서울 지역 추출 결과 없음")

columns = ["자치구명"] + list(FIELDS.values())

with output.open(
    "w", encoding="utf-8-sig", newline=""
) as f:
    writer = csv.DictWriter(f, fieldnames=columns)
    writer.writeheader()
    writer.writerows(records)

active = [
    r for r in records
    if r["영업상태명"] == "영업"
    and r["시설유형"] == "경로당"
]


def valid_coord(row):
    try:
        lat = float(row["위도"])
        lon = float(row["경도"])
        return 37.4 <= lat <= 37.8 and 126.7 <= lon <= 127.3
    except (TypeError, ValueError):
        return False


counts = Counter(r["자치구명"] for r in active)

print("\n=== 수집 완료 ===")
print("전국 전체 기록:", received)
print("서울 전체 기록:", len(records))
print("영업 경로당:", len(active))

print("\n[시설 유형]")
print(Counter(r["시설유형"] for r in records))

print("\n[영업 상태]")
print(Counter(r["영업상태명"] for r in records))

print("\n[자치구별 영업 경로당]")
for district in DISTRICTS:
    print(district, counts[district])

print("\n[수록 자치구]")
print(f"{len(counts)}/25")

print("\n[누락 자치구]")
print([d for d in DISTRICTS if counts[d] == 0])

print("\n[영업 경로당 좌표 이상 또는 누락]")
print(sum(not valid_coord(r) for r in active))

print("\n[데이터 기준일자]")
print(Counter(r["데이터기준일자"] for r in records))

print("\n저장:", output)

