"""Collect one public Safetyzone facility through its normal map UI.

No manual clicks, direct API calls, or stored credentials.
Default pilot: Z035. Run with --headed to observe automatic actions.
"""
import argparse
import csv
import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MASTER = ROOT / "data/35_서울_노인보호구역_경찰청.csv"
MAP = "https://www.safetyzone.go.kr/mapPtl/ptl/mapMain.do"
SEARCH = "selectPtznList.json"
LIST = "selectPtznRoadListInfo.json"
DETAIL = "selectPtznRoadDetailInfo.json"
KST = timezone(timedelta(hours=9))


def save_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def one(locator, name):
    locator.first.wait_for(state="visible", timeout=15000)
    if locator.count() != 1:
        raise RuntimeError(f"{name}: expected one visible control, got {locator.count()}")
    return locator.first


def find_select(page, text):
    for select in page.locator("select:visible").all():
        for option in select.locator("option").all():
            if option.text_content().strip() == text:
                return select
    return None


def choose(page, text):
    select = find_select(page, text)
    if select is None:
        raise RuntimeError(f"Visible dropdown option not found: {text}")
    select.select_option(label=text)
    return select


def confirm(page):
    one(page.get_by_role("button", name="확인", exact=True), "확인").click()


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--headed", action="store_true")
    args = parser.parse_args()
    with MASTER.open(encoding="utf-8-sig", newline="") as f:
        matches = [r for r in csv.DictReader(f) if r["시설ID"] == "Z035"]
    if len(matches) != 1:
        raise RuntimeError("Z035 master row is missing or ambiguous")
    master = matches[0]
    number = master["관리번호"].strip()
    name = master["시설명"]
    now = datetime.now(KST)
    day = now.strftime("%Y%m%d")
    out = ROOT / "data/raw/safetyzone" / day / number / now.strftime("%H%M%S_%f")
    out.mkdir(parents=True, exist_ok=False)
    print(f"Pilot {name} / {number}", flush=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not args.headed)
        context = browser.new_context(viewport={"width": 1440, "height": 1000})
        # Location is not needed for address/name searches. Reject only the
        # geolocation calls before page scripts run; do not read real location.
        context.add_init_script("""
            (() => {
                const geo = navigator.geolocation;
                if (!geo) return;
                const deny = (_, error) => {
                    if (typeof error === 'function') {
                        setTimeout(() => error({code: 1, message: 'Location permission denied'}), 0);
                    }
                };
                Object.defineProperty(geo, 'getCurrentPosition', {value: deny});
                Object.defineProperty(geo, 'watchPosition', {value: (...args) => {
                    deny(...args); return 0;
                }});
                Object.defineProperty(geo, 'clearWatch', {value: () => {}});
            })();
        """)
        page = context.new_page()
        events = []
        step = "open map"

        def observe(response):
            endpoint = urlsplit(response.url).path.rsplit("/", 1)[-1]
            if endpoint in (SEARCH, LIST, DETAIL) and response.request.method == "POST":
                try:
                    payload = response.request.post_data_json
                except Exception:
                    payload = {}
                events.append((endpoint, payload or {}, response))

        page.on("response", observe)

        def matching(endpoint, after=0, region=None):
            for kind, payload, response in events[after:]:
                if kind != endpoint:
                    continue
                if endpoint != SEARCH and str(payload.get("ptznMngNo")) != number:
                    continue
                if region is not None and str(payload.get("ptznRelmSn")) != str(region):
                    continue
                if not response.ok:
                    raise RuntimeError(f"{endpoint}: HTTP {response.status}; stopped")
                return response
            return None

        def wait_response(endpoint, after=0, region=None, allow_facility_dialog=False):
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                response = matching(endpoint, after, region)
                if response is not None:
                    return response.json()
                if allow_facility_dialog and find_select(page, name) is not None:
                    choose(page, name)
                    confirm(page)
                    allow_facility_dialog = False
                page.wait_for_timeout(200)
            raise RuntimeError(f"No matching UI response: {endpoint}")

        def records(value):
            if not isinstance(value, dict) or not isinstance(value.get("list"), list):
                raise RuntimeError("Expected JSON list")
            return value["list"]

        try:
            page.goto(MAP, wait_until="domcontentloaded", timeout=60000)
            page.locator("select:visible").first.wait_for(timeout=30000)
            step = "select name search"
            choose(page, "보호구역 명칭 검색")
            step = "search"
            search = page.get_by_label("보호구역 검색어", exact=True)
            if search.count() == 0:
                search = page.locator("input[type=text]:visible")
            search = one(search, "보호구역 검색어")
            search.fill("경동")
            after = len(events)
            # Use the page's search button where available, otherwise Enter.
            button = page.get_by_role("button", name="검색", exact=True)
            if button.count() == 0:
                button = page.get_by_role("link", name="검색", exact=True)
            if button.count() == 1:
                button.click()
            else:
                # The search icon may have no accessible name.
                group = search.locator("xpath=..")
                candidate = group.locator("button:visible, a:visible")
                if candidate.count() == 1:
                    candidate.click()
                else:
                    search.press("Enter")
            found = records(wait_response(SEARCH, after))
            if not any(str(x.get("ptznMngNo")) == number for x in found):
                raise RuntimeError("Pilot management ID missing from search results")
            print("Search result ID confirmed", flush=True)

            def move_to_facility():
                row = one(page.locator("tr:visible").filter(has_text=name),
                          "facility search result")
                location = row.locator("td").last
                controls = location.locator("button:visible, a:visible")
                if controls.count() == 1:
                    controls.click()
                else:
                    location.click()

            def acquire_road_list():
                after = len(events)
                move_to_facility()
                page.wait_for_timeout(1200)
                response = matching(LIST, after)
                if response is not None:
                    return response.json()
                # Earlier successful runs used this public toolbar action.
                one(page.get_by_text("보호구역 도로별정보 보기", exact=True),
                    "도로별정보 보기").click()
                # The toolbar may show a map-selection instruction. Dismiss
                # it only when present; retain any road list already received.
                notice = page.get_by_text("보호구역을 지도에서 클릭해주세요.", exact=True)
                page.wait_for_timeout(500)
                if notice.is_visible():
                    confirm(page)
                    if matching(LIST, after) is None:
                        # Use the existing facility location control, not a
                        # guessed map pixel, to select the known facility.
                        move_to_facility()
                return wait_response(LIST, after, allow_facility_dialog=True)

            step = "move to facility and collect road list"
            listing = acquire_road_list()
            roads = records(listing)
            if not roads or any(str(x.get("ptznMngNo")) != number for x in roads):
                raise RuntimeError("Empty or mismatched road list")
            save_json(out / "road_list.json", listing)
            if len({str(x["ptznRelmSn"]) for x in roads}) != len(roads):
                raise RuntimeError("Duplicate road region IDs")
            print(f"Road list: {len(roads)}", flush=True)
            rows = []

            for index, road in enumerate(roads):
                road_name = road["rdsgmtNm"]
                region = road["ptznRelmSn"]
                step = f"select road {road_name}"
                if index > 0:
                    if find_select(page, road_name) is None:
                        acquire_road_list()
                deadline = time.monotonic() + 15
                while find_select(page, road_name) is None and time.monotonic() < deadline:
                    page.wait_for_timeout(200)
                after = len(events)
                choose(page, road_name)
                # The first option may trigger a request on selection or
                # require confirmation. Give the normal UI a moment to respond.
                page.wait_for_timeout(350)
                if matching(DETAIL, after, region) is None:
                    confirm(page)
                data = wait_response(DETAIL, after, region)
                detail = records(data)
                if len(detail) != 1:
                    raise RuntimeError(f"Expected one detail row for {region}")
                d = detail[0]
                if (str(d.get("ptznMngNo")) != number or
                    str(d.get("ptznRelmSn")) != str(region) or
                    str(d.get("rdsgmtSn")) != str(road["rdsgmtSn"])):
                    raise RuntimeError("Road detail ID mismatch")
                save_json(out / f"road_{region}.json", data)
                rows.append({"시설ID": "Z035", "수집일": day,
                             "trgtFcltNm": road.get("trgtFcltNm"),
                             "geom": road.get("geom"), **d})
                print(f'{road_name}: length={d.get("prlgLen")}, width={d.get("roadWd")}, speed={d.get("lmtSped")}', flush=True)
                if index + 1 < len(roads):
                    step = "close detail"
                    # The site may render the cancel control as a link or
                    # another element, not an accessible button.
                    cancel = page.get_by_text("취소", exact=True).and_(page.locator(":visible"))
                    cancel.first.wait_for(state="visible", timeout=15000)
                    if cancel.count() != 1:
                        raise RuntimeError(f"Ambiguous visible cancel controls: {cancel.count()}")
                    cancel.first.click()
                    page.wait_for_timeout(1500)

            fields = list(dict.fromkeys(k for row in rows for k in row))
            with (out / "pilot_roads.csv").open("w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
            print(f"Collected {len(rows)} road records: {out}")
        except Exception:
            print(f"Failed at: {step}; output: {out}", flush=True)
            try:
                page.screenshot(path=str(out / "failure.png"))
                print("Visible dropdown options:", [
                    x.locator("option").all_text_contents()
                    for x in page.locator("select:visible").all()
                ], flush=True)
                print("Observed public responses:", [
                    (kind, response.status, {k: v for k, v in payload.items() if k in ("ptznMngNo", "ptznRelmSn")})
                    for kind, payload, response in events
                ], flush=True)
            except Exception:
                pass
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    run()
