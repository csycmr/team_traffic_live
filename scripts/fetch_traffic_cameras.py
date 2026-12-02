
import os
import time
import csv
from datetime import datetime
from pathlib import Path
from collections import Counter

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

API_KEY = os.getenv("DATA_GO_KR_API_KEY")

if not API_KEY:
    raise RuntimeError("DATA_GO_KR_API_KEY 설정 필요")

URL = (
    "https://api.data.go.kr/openapi/"
    "tn_pubr_public_unmanned_traffic_camera_api"
)

RAW_DIR = ROOT / "data" / "raw" / "safety_facilities"
RAW_DIR.mkdir(parents=True, exist_ok=True)

TODAY = datetime.now().strftime("%Y%m%d")
RAW_PATH = RAW_DIR / f"무인교통단속카메라_API_{TODAY}.csv"

PAGE_SIZE = 1000
page = 1
rows = []
expected_total = None

with requests.Session() as session:
    while True:
        params = {
            "serviceKey": API_KEY,
            "pageNo": page,
            "numOfRows": PAGE_SIZE,
            "type": "json",
            "ctprvnNm": "서울특별시",
        }

        try:
            response = session.get(
                URL, params=params, timeout=60
            )
        except requests.RequestException:
            raise RuntimeError("API 연결 실패") from None

        if response.status_code != 200:
            raise RuntimeError(
                f"HTTP 오류: {response.status_code}"
            )

        result = response.json()
        header = result.get("header", {})

        if header.get("resultCode") != "00":
            raise RuntimeError(
                f"API 오류: {header.get('resultMsg')}"
            )

        body = result["body"]
        total = int(body["totalCount"])

        if expected_total is None:
            expected_total = total
        elif total != expected_total:
            raise RuntimeError("수집 중 전체 건수 변경")

        items = body.get("items") or {}
        batch = items.get("item") or []

        if isinstance(batch, dict):
            batch = [batch]

        if not batch:
            break

        rows.extend(batch)

        print(
            f"[페이지 {page}] "
            f"{len(rows):,}/{expected_total:,}건 수집"
        )

        if len(rows) >= expected_total:
            break

        page += 1
        time.sleep(0.3)

if not rows:
    raise RuntimeError("수집된 데이터 없음")

if len(rows) != expected_total:
    raise RuntimeError(
        f"건수 불일치: {len(rows)} / {expected_total}"
    )

if any(
    row.get("ctprvnNm") != "서울특별시"
    for row in rows
):
    raise RuntimeError("서울 지역 필터 확인 필요")

fields = list(
    dict.fromkeys(key for row in rows for key in row)
)

with RAW_PATH.open(
    "w", encoding="utf-8-sig", newline=""
) as f:
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)

print("\n=== 수집 완료 ===")
print("저장 위치:", RAW_PATH)
print("전체 기록:", len(rows))

for field, label in [
    ("ctprvnNm", "시도별 기록"),
    ("signguNm", "자치구별 기록"),
    ("prtcareaType", "보호구역구분 코드"),
    ("regltSe", "단속구분 코드"),
    ("referenceDate", "데이터 기준일"),
]:
    print(f"\n[{label}]")
    counts = Counter(
        row.get(field, "") for row in rows
    )

    for value, count in counts.most_common():
        print(value or "미입력", count)

keys = [
    (
        row.get("insttCode"),
        row.get("mnlssRegltCameraManageNo"),
    )
    for row in rows
]

print("\n[관리기관+카메라관리번호 중복]")
print(len(keys) - len(set(keys)))
