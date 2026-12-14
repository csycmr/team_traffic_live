"""Collect public Safetyzone facilities through the normal map UI.

No manual clicks, direct API calls, or stored credentials.
Default pilot: Z035. Use --all for sequential collection, --limit for a small batch.
"""
import argparse
import csv
import json
import re
import sys
import time
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright
from shapely.geometry import shape, Point
from shapely import transform
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
MASTER = ROOT / "data/35_서울_노인보호구역_경찰청.csv"
BOUNDARIES = ROOT / "data/36_서울_노인보호구역_경찰청_경계.geojson"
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
    one(page.get_by_role("button", name="확인", exact=True).and_(
        page.locator(":visible")), "확인").click()


def collect(master, out, headed=False, pilot=False):
    number = master["관리번호"].strip()
    name = master["시설명"]
    day = datetime.now(KST).strftime("%Y%m%d")
    out.mkdir(parents=True, exist_ok=False)
    print(f"Facility {name} / {number}", flush=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not headed)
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
                facility = page.locator("#popup_09_lg:visible")
                if allow_facility_dialog and facility.count():
                    select = facility.locator("#selectPtznList")
                    option = select.locator(f'option[value="{number}"]')
                    option.wait_for(state="attached", timeout=10000)
                    if option.count() != 1 or option.text_content().strip() != name:
                        raise RuntimeError("Facility dialog management ID mismatch")
                    select.select_option(value=number)
                    print(f"Zone selected: {name}", flush=True)
                    # Selection can itself open the road list and replace this
                    # modal. Never click a stale confirmation after that change.
                    page.wait_for_timeout(350)
                    if matching(endpoint, after, region) is None and facility.is_visible():
                        one(facility.get_by_role("button", name="확인", exact=True),
                            "facility confirmation").click()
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
            step = "search facility"
            def search_for(mode, keyword):
                choose(page, mode)
                search = page.get_by_label("보호구역 검색어", exact=True)
                if search.count() == 0:
                    search = page.locator("input[type=text]:visible")
                search = one(search, "보호구역 검색어")
                search.fill(keyword)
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

                return records(wait_response(SEARCH, after))

            # The proven pilot path stays unchanged. Bulk uses street address
            # first, then official facility name; never accepts an ID mismatch.
            if pilot:
                queries = [("보호구역 명칭 검색", "경동")]
            else:
                address = re.sub(r"\s*\(.*$", "", master["도로명주소"]).strip()
                short_address = re.sub(r"^서울특별시\s+\S+\s+", "", address)
                queries = [
                    ("보호구역 주소 검색", address),
                    ("보호구역 주소 검색", short_address),
                    ("보호구역 명칭 검색", name),
                ]
            found = []
            seen = set()
            for mode, keyword in queries:
                if not keyword or (mode, keyword) in seen:
                    continue
                seen.add((mode, keyword))
                found = search_for(mode, keyword)
                if any(str(item.get("ptznMngNo")) == number for item in found):
                    break
                page.wait_for_timeout(1000)
            else:
                raise RuntimeError("Target ID not found on first result pages; no guessed match")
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

            def click_known_area(after):
                # Discover an actual map instance by its public view/pixel
                # interface; do not guess screen coordinates or call APIs.
                info = page.evaluate("""() => {
                    const objects = [];
                    for (const key of Object.getOwnPropertyNames(window)) {
                        const d = Object.getOwnPropertyDescriptor(window, key);
                        if (d && 'value' in d && d.value && typeof d.value === 'object')
                            objects.push([key, d.value]);
                    }
                    const isMap = x => x && typeof x.getView === 'function'
                        && typeof x.getPixelFromCoordinate === 'function'
                        && typeof x.getViewport === 'function';
                    const candidates = [];
                    for (const [key, obj] of objects) {
                        if (isMap(obj)) candidates.push([key, obj]);
                        if (!/map|gis|vworld/i.test(key)) continue;
                        for (const k of Object.getOwnPropertyNames(obj)) {
                            const d = Object.getOwnPropertyDescriptor(obj, k);
                            if (d && 'value' in d && isMap(d.value))
                                candidates.push([key + '.' + k, d.value]);
                        }
                    }
                    const unique = [...new Map(candidates.map(([key, obj]) => [obj, key])).entries()];
                    const visible = unique.filter(([m]) => {
                        const v = m.getViewport();
                        return v && v.getBoundingClientRect().width > 0
                            && v.getBoundingClientRect().height > 0;
                    });
                    if (visible.length !== 1) return {found: visible.map(x => x[1]),
                        mapGlobals: objects.map(x => x[0]).filter(k => /map|gis|vworld/i.test(k)),
                        scripts: Array.from(document.scripts).map(s => s.src).filter(Boolean).map(s => s.split('?')[0])};
                    const [m, key] = visible[0];
                    return {key, projection: m.getView().getProjection().getCode()};
                }""")
                save_json(out / "map_diagnostic.json", info)
                if not info.get("key") or not info.get("projection"):
                    raise RuntimeError("Map coordinate interface not identified; see map_diagnostic.json")
                data = json.loads(BOUNDARIES.read_text(encoding="utf-8-sig"))
                features = [f for f in data["features"]
                            if str(f["properties"].get("관리번호")) == number]
                if len(features) != 1:
                    raise RuntimeError("No unique existing boundary for map selection")
                geom = shape(features[0]["geometry"])
                if geom.is_empty or not geom.is_valid:
                    raise RuntimeError("Existing boundary empty or invalid")
                transformer = Transformer.from_crs("EPSG:4326", info["projection"], always_xy=True)
                projected = transform(geom, transformer.transform, interleaved=False)
                if projected.is_empty or not projected.is_valid:
                    raise RuntimeError("Projected boundary empty or invalid")
                # A single representative point may fall on an overlapping
                # zone or an obscured part of the map. Use a small, bounded
                # set of interior points; prefer the widest part of the road.
                xmin, ymin, xmax, ymax = projected.bounds
                points = [projected.representative_point()]
                for i in range(1, 12):
                    for j in range(1, 12):
                        pt = Point(xmin + (xmax - xmin) * i / 12,
                                   ymin + (ymax - ymin) * j / 12)
                        if projected.contains(pt):
                            points.append(pt)
                points.sort(key=lambda pt: pt.distance(projected.boundary), reverse=True)
                coordinates = [[pt.x, pt.y] for pt in points]
                candidates = page.evaluate("""({key, coordinates, number, representative, name}) => {
                    const m = key.split('.').reduce((obj, k) => obj[k], window);
                    const v = m.getViewport();
                    const r = v.getBoundingClientRect();
                    const result = [];
                    const target = typeof m.getTargetElement === 'function' ? m.getTargetElement() : v;
                    const size = m.getSize();
                    const diagnostics = {total: coordinates.length, invalidPixel: 0,
                        outsideMap: 0, outsideScreen: 0, obscured: 0, samples: [],
                        center: m.getView().getCenter(), resolution: m.getView().getResolution(),
                        size, rect: {left:r.left, top:r.top, width:r.width, height:r.height}};
                    for (const coord of coordinates) {
                        const p = m.getPixelFromCoordinate(coord);
                        if (!p || !Number.isFinite(p[0]) || !Number.isFinite(p[1])) {
                            diagnostics.invalidPixel++; continue;
                        }
                        if (p[0] < 0 || p[1] < 0 || p[0] >= size[0] || p[1] >= size[1]) {
                            diagnostics.outsideMap++; continue;
                        }
                        const x = r.left + p[0] * r.width / size[0];
                        const y = r.top + p[1] * r.height / size[1];
                        const top = document.elementFromPoint(x, y);
                        if (!top) { diagnostics.outsideScreen++; continue; }
                        if (diagnostics.samples.length < 6) diagnostics.samples.push({
                            pixel:p, x, y, tag:top.tagName, id:top.id,
                            inViewport:v.contains(top), inTarget:!!target && target.contains(top),
                            className:typeof top.className === 'string' ? top.className : '',
                            elementRect:top.getBoundingClientRect().toJSON(),
                            pointerEvents:getComputedStyle(top).pointerEvents,
                            position:getComputedStyle(top).position,
                            zIndex:getComputedStyle(top).zIndex
                        });
                        // The visible basemap can be a sibling of the
                        // discovered OpenLayers viewport. A DOM ancestry
                        // mismatch alone does not establish obstruction.
                        if (top.closest('button, a, input, select, textarea, [role="dialog"], [aria-modal="true"]')) {
                            diagnostics.obscured++; continue;
                        }
                        const outsideTarget = !v.contains(top) && !(target && target.contains(top));
                        if (outsideTarget) {
                            // Only consider a normal pointer click on a plain
                            // map-sized DIV/CANVAS; never remove or click
                            // through overlays or change their pointer events.
                            const b = top.getBoundingClientRect();
                            const style = getComputedStyle(top);
                            const spansMap = b.left <= r.left + 5 && b.top <= r.top + 5
                                && b.right >= r.right - 5 && b.bottom >= r.bottom - 5;
                            const hasText = (top.innerText || '').trim().length > 0;
                            if (!['DIV','CANVAS'].includes(top.tagName) || !spansMap || hasText) {
                                diagnostics.obscured++; continue;
                            }
                        }
                        // Read only already-rendered feature identifiers.
                        const hits = [];
                        if (typeof m.forEachFeatureAtPixel === 'function') {
                            m.forEachFeatureAtPixel(p, (feature, layer) => {
                                const props = typeof feature.getProperties === 'function'
                                    ? feature.getProperties() : {};
                                const ids = {};
                                for (const [k, value] of Object.entries(props)) {
                                    if (/mngno|fcltnm|ptzn|관리번호|시설명/i.test(k)
                                        && ['string','number'].includes(typeof value))
                                        ids[k] = String(value);
                                }
                                hits.push({id: typeof feature.getId === 'function'
                                    ? String(feature.getId() ?? '') : '', properties: ids});
                                return undefined;
                            }, {hitTolerance: 2});
                        }
                        const values = hits.flatMap(h => [h.id, ...Object.values(h.properties)]);
                        const exact = values.includes(number) || values.includes(name);
                        const shared = !!representative && values.includes(representative);
                        result.push({x, y, coordinate: coord, exact, shared,
                                     hitCount: hits.length, hits: hits.slice(0, 8),
                                     element: top.tagName});
                    }
                    result.sort((a, b) => Number(b.exact) - Number(a.exact)
                        || Number(b.shared) - Number(a.shared));
                    const unique = [];
                    for (const item of result) {
                        if (unique.some(p => Math.hypot(p.x-item.x, p.y-item.y) < 20)) continue;
                        unique.push(item);
                        if (unique.length >= 3) break;
                    }
                    return {candidates: unique, diagnostics};
                }""", {"key": info["key"], "coordinates": coordinates,
                         "number": number, "representative": master.get("대표관리번호", ""),
                         "name": name})
                info["candidate_diagnostics"] = candidates["diagnostics"]
                candidates = candidates["candidates"]
                info["candidates"] = candidates
                save_json(out / "map_diagnostic.json", info)
                print("Map diagnostics:", json.dumps(info["candidate_diagnostics"], ensure_ascii=False), flush=True)
                if not candidates:
                    raise RuntimeError("No visible polygon interior on the map")
                for candidate in candidates:
                    print(f"Map selection: {info['projection']} / {number}; "
                          f"pixel=({candidate['x']:.0f},{candidate['y']:.0f}); "
                          f"hits={candidate['hitCount']}; exact={candidate['exact']}; "
                          f"shared={candidate['shared']}", flush=True)
                    page.mouse.click(candidate["x"], candidate["y"])
                    deadline = time.monotonic() + 3
                    while time.monotonic() < deadline:
                        if matching(LIST, after) is not None:
                            return
                        if page.locator("#popup_09_lg:visible, #popup_03_lg:visible").count():
                            return
                        # The dialog can become visible before its options
                        # finish rendering. Stop map clicks and let the normal
                        # response waiter select the exact facility name.
                        if (page.get_by_text("의 보호구역 도로별정보를 조회하시겠습니까?",
                                             exact=False).is_visible()
                                or page.get_by_text("의 보호구역 영역을 조회하시겠습니까?",
                                                    exact=False).is_visible()):
                            print("Zone selection dialog opened; waiting for target option",
                                  flush=True)
                            return
                        page.wait_for_timeout(200)
                raise RuntimeError("No road list after bounded polygon selections; see map_diagnostic.json")

            def acquire_road_list():
                nonlocal step
                after = len(events)
                step = "move to facility"
                move_to_facility()
                page.wait_for_timeout(1200)
                (out / "after_move.html").write_text(page.content(), encoding="utf-8")
                response = matching(LIST, after)
                if response is not None:
                    return response.json()
                # Location selection may open the area modal without road-list
                # data. Close it through its own UI before using the toolbar.
                area = page.locator("#popup_03_lg:visible")
                if area.count():
                    step = "close area selection before road toolbar"
                    one(area.locator(".modal-footer").get_by_role(
                        "button", name="닫기", exact=True), "area close").click()
                    area.wait_for(state="hidden")
                step = "open road information toolbar"
                # Earlier successful runs used this public toolbar action.
                one(page.get_by_text("보호구역 도로별정보 보기", exact=True),
                    "도로별정보 보기").click()
                # The toolbar may show a map-selection instruction. Dismiss
                # it only when present; retain any road list already received.
                notice = page.get_by_text("보호구역을 지도에서 클릭해주세요.", exact=True)
                page.wait_for_timeout(500)
                if notice.is_visible():
                    confirm(page)
                    notice.wait_for(state="hidden", timeout=10000)
                    page.wait_for_timeout(1200)
                    if matching(LIST, after) is None:
                        click_known_area(after)
                step = "wait for road list and facility dialog"
                return wait_response(LIST, after, allow_facility_dialog=True)

            step = "move to facility and collect road list"
            listing = acquire_road_list()
            roads = records(listing)
            (out / "road_list_ui.html").write_text(page.content(), encoding="utf-8")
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
                    if not page.locator("#popup_03_lg:visible").count():
                        acquire_road_list()
                deadline = time.monotonic() + 15
                area = page.locator("#popup_03_lg:visible")
                while not area.count() and time.monotonic() < deadline:
                    page.wait_for_timeout(200)
                select = one(area.locator("#selectPtznD"), "road area selection")
                option = select.locator(f'option[value="{region}"]')
                if option.count() != 1 or option.text_content().strip() != road_name:
                    raise RuntimeError(f"Road area option ID/name mismatch: {region}")
                after = len(events)
                select.select_option(value=str(region))
                # The first option may trigger a request on selection or
                # require confirmation. Give the normal UI a moment to respond.
                page.wait_for_timeout(350)
                if matching(DETAIL, after, region) is None:
                    one(area.get_by_role("button", name="확인", exact=True),
                        "validated road area confirmation").click()
                step = f"wait for road detail {region}: {road_name}"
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
                rows.append({"시설ID": master["시설ID"], "자치구코드": master["자치구코드"], "수집일": day,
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
            print(f"Collected {len(rows)} road records: {out}", flush=True)
            save_json(out / "response_audit.json", [
                {"endpoint": kind, "status": response.status, "request": payload}
                for kind, payload, response in events])
            return rows
        except Exception as exc:
            save_json(out / "error.json", {"step": step, "error": str(exc),
                                         "traceback": traceback.format_exc()})
            print(f"Failed at: {step}; output: {out}", flush=True)
            try:
                (out / "failure.html").write_text(page.content(), encoding="utf-8")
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


def write_csv(path, rows, fields=None):
    fields = fields or list(dict.fromkeys(k for row in rows for k in row))
    if not fields:
        return
    temp = path.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    # Windows/OneDrive can transiently lock the target during replacement.
    # Preserve a separately named snapshot if the canonical target stays locked.
    for delay in (0, 0.5, 1, 2):
        if delay:
            time.sleep(delay)
        try:
            temp.replace(path)
            return
        except PermissionError:
            pass
    snapshot = path.with_name(
        path.stem + "_" + datetime.now(KST).strftime("%Y%m%d_%H%M%S_%f") + ".csv"
    )
    temp.replace(snapshot)
    print(f"WARNING: target CSV locked; latest snapshot saved: {snapshot}", flush=True)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--all", action="store_true", help="Collect master records sequentially")
    parser.add_argument("--limit", type=int, help="Maximum new facility attempts in this run")
    parser.add_argument("--batch", default=None, help="YYYYMMDD batch name for resume")
    parser.add_argument("--number", help="Test one management ID without bulk mode")
    args = parser.parse_args()
    if args.limit is not None and (not args.all or args.limit < 1):
        parser.error("--limit requires --all and a positive integer")
    with MASTER.open(encoding="utf-8-sig", newline="") as f:
        masters = list(csv.DictReader(f))
    ids = [m["관리번호"].strip() for m in masters]
    if any(not n.isdigit() for n in ids) or len(set(ids)) != len(ids):
        raise RuntimeError("Master management IDs missing or duplicated")
    now = datetime.now(KST)
    if not args.all:
        matches = [m for m in masters if (m["관리번호"] == args.number if args.number else m["시설ID"] == "Z035")]
        if len(matches) != 1:
            raise RuntimeError("Z035 master row missing or ambiguous")
        collect(matches[0], ROOT / "data/raw/safetyzone" / now.strftime("%Y%m%d") /
                matches[0]["관리번호"] / now.strftime("%H%M%S_%f"), args.headed, pilot=not args.number)
        return

    batch = args.batch or now.strftime("%Y%m%d")
    if not re.fullmatch(r"[0-9]{8}", batch):
        parser.error("--batch must be YYYYMMDD")
    base = ROOT / "data/raw/safetyzone" / ("bulk_" + batch)
    base.mkdir(parents=True, exist_ok=True)
    status = []
    all_rows = []
    attempted = 0
    stopped = False
    for index, master in enumerate(masters, 1):
        number = master["관리번호"].strip()
        folder = base / number
        folder.mkdir(exist_ok=True)
        marker = folder / "complete.json"
        record = {"관리번호": number, "시설ID": master["시설ID"],
                  "시설명": master["시설명"], "status": "pending", "roads": "", "error": ""}
        if marker.exists():
            saved = json.loads(marker.read_text(encoding="utf-8"))
            rows = saved["rows"]
            if not rows or any(str(row.get("ptznMngNo")) != number for row in rows):
                raise RuntimeError(f"Invalid completion record: {number}")
            all_rows.extend(rows)
            record.update(status="complete", roads=len(rows))
        elif not stopped and (args.limit is None or attempted < args.limit):
            attempted += 1
            print(f"[{index}/{len(masters)}] {master['시설명']}", flush=True)
            attempt = folder / datetime.now(KST).strftime("%Y%m%d_%H%M%S_%f")
            try:
                rows = collect(master, attempt, args.headed)
                temp = folder / "complete.tmp"
                save_json(temp, {"rows": rows, "source": attempt.name})
                temp.replace(marker)
                all_rows.extend(rows)
                record.update(status="complete", roads=len(rows))
            except Exception as exc:
                message = str(exc).splitlines()[0]
                record.update(status="failed", error=message)
                if attempt.exists() and not (attempt / "error.json").exists():
                    save_json(attempt / "error.json", {"step": "initialize collection",
                              "error": str(exc), "traceback": traceback.format_exc()})
                print(f"FAILED {number}: {message}", flush=True)
                if (re.search(r"HTTP (401|403|429|5[0-9][0-9])\\b", message)
                        or message == "No matching UI response: " + LIST
                        or message.startswith(("No visible polygon interior", "Map coordinate interface not identified",
                                               "No road list after bounded polygon",
                                               "Unexpected zone selection dialog"))):
                    stopped = True
                    print("Server rejection or unresolved map selection: stop further requests in this run", flush=True)
            time.sleep(2)
        status.append(record)
        write_csv(base / "collection_status.csv", status)
        if all_rows:
            write_csv(base / "roads.csv", all_rows)
    complete = sum(r["status"] == "complete" for r in status)
    print(f"Complete: {complete}/{len(masters)}; roads: {len(all_rows)}; output: {base}")
    if complete != len(masters):
        sys.exit(2)


if __name__ == "__main__":
    run()
