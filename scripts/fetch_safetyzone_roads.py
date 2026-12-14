"""Pilot collection of public Safetyzone road records in a normal browser session.

Run from repo root: python scripts/fetch_safetyzone_roads.py
Only collects Z035 by default; no bulk mode until the pilot is reviewed.
Never stores request headers, cookies, or tokens.
"""
import argparse
import csv
import json
import time
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://www.safetyzone.go.kr"
PREFIX = "/mapPtl/ptl/"
MASTER = ROOT / "data/35_서울_노인보호구역_경찰청.csv"
LIST = "selectPtznRoadListInfo.json"
DETAIL = "selectPtznRoadDetailInfo.json"

def save_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def records(data):
    if not isinstance(data, dict) or not isinstance(data.get("list"), list):
        raise RuntimeError("Unexpected JSON response: expected list")
    return data["list"]

def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--facility-id", default="Z035")
    args = parser.parse_args()
    with MASTER.open(encoding="utf-8-sig", newline="") as f:
        matches = [r for r in csv.DictReader(f) if r["시설ID"] == args.facility_id]
    if len(matches) != 1:
        raise SystemExit(f"Expected one existing master row, found {len(matches)}")
    master = matches[0]
    number = master["관리번호"].strip()
    if not number or not number.isdigit():
        raise SystemExit("Invalid existing management number")
    day = datetime.now(ZoneInfo("Asia/Seoul")).strftime("%Y%m%d")
    out = ROOT / "data/raw/safetyzone" / day / number
    out.mkdir(parents=True, exist_ok=True)
    if (out / "road_list.json").exists():
        raise SystemExit(f"Existing raw response; preserve or move previous pilot first: {out}")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        try:
            page = browser.new_page()
            page.goto(BASE + PREFIX + "mapMain.do", wait_until="domcontentloaded")
            print("In the opened map, search 경동, select 경동요양병원, then choose 보호구역 도로별정보 보기.")
            print("This captures the normal public request headers in memory only.")
            with page.expect_response(
                lambda r: r.url == BASE + PREFIX + LIST and r.request.method == "POST",
                timeout=180000,
            ) as event:
                pass
            response = event.value
            if not response.ok:
                raise RuntimeError(f"Initial list HTTP {response.status}")
            headers = response.request.all_headers()
            payload = response.request.post_data_json
            if str(payload.get("ptznMngNo")) != number:
                raise RuntimeError("Selected facility does not match target master number")
            csrf = headers.get("x-csrf-token")
            if not csrf:
                raise RuntimeError("Normal browser CSRF header unavailable; stop")
            listing = response.json()
            roads = records(listing)
            if not roads:
                raise RuntimeError("Empty road list; not a zero-facility observation")
            save_json(out / "road_list.json", listing)
            rows = []
            for road in roads:
                if str(road.get("ptznMngNo")) != number:
                    raise RuntimeError("Road list facility mismatch")
                region = road["ptznRelmSn"]
                time.sleep(1.5)
                result = page.evaluate("""async ({base, endpoint, csrf, number, region}) => {
                    const tokenResponse = await fetch(base + '/getToken.json?' + Date.now(), {
                        credentials: 'same-origin', cache: 'no-store'
                    });
                    if (!tokenResponse.ok) return {error: 'token HTTP ' + tokenResponse.status};
                    const tokenData = await tokenResponse.json();
                    if (!tokenData.requestToken) return {error: 'missing request token'};
                    const response = await fetch(base + endpoint, {
                        method: 'POST', credentials: 'same-origin',
                        headers: {'Content-Type': 'application/json',
                                  'Accept': 'application/json, text/javascript, */*; q=0.01',
                                  'X-Requested-With': 'XMLHttpRequest',
                                  'X-CSRF-Token': csrf,
                                  'requesttoken': tokenData.requestToken},
                        body: JSON.stringify({ptznMngNo: number, ptznRelmSn: region})
                    });
                    if (!response.ok) return {error: 'detail HTTP ' + response.status};
                    return {data: await response.json()};
                }""", {"base": BASE, "endpoint": PREFIX + DETAIL, "csrf": csrf,
                         "number": number, "region": region})
                if "error" in result:
                    raise RuntimeError(result["error"] + "; stopped, no bypass or retry")
                data = result["data"]
                detail = records(data)
                if len(detail) != 1:
                    raise RuntimeError(f"Expected one detail row for {region}, got {len(detail)}")
                d = detail[0]
                if (str(d.get("ptznMngNo")) != number or
                    str(d.get("ptznRelmSn")) != str(region) or
                    str(d.get("rdsgmtSn")) != str(road["rdsgmtSn"])):
                    raise RuntimeError("Road detail ID mismatch")
                save_json(out / f"road_{region}.json", data)
                rows.append({"시설ID": args.facility_id, "수집일": day,
                             "trgtFcltNm": road.get("trgtFcltNm"),
                             "geom": road.get("geom"), **d})
                print(f'{road["rdsgmtNm"]}: length={d.get("prlgLen")}, width={d.get("roadWd")}, speed={d.get("lmtSped")}')
            if len({str(r["ptznRelmSn"]) for r in rows}) != len(rows):
                raise RuntimeError("Duplicate region IDs")
            fields = list(dict.fromkeys(k for row in rows for k in row))
            with (out / "pilot_roads.csv").open("w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
            print(f"Collected {len(rows)} road records: {out}")
        finally:
            browser.close()

if __name__ == "__main__":
    run()
