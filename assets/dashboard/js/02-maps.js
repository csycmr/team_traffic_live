function parseProtectionCsv(csv) {
  const records = [];
  let row = [];
  let field = "";
  let quoted = false;

  for (let i = 0; i < csv.length; i += 1) {
    const character = csv[i];

    if (character === '"') {
      if (quoted && csv[i + 1] === '"') {
        field += '"';
        i += 1;
      } else {
        quoted = !quoted;
      }
    } else if (!quoted && character === ",") {
      row.push(field);
      field = "";
    } else if (!quoted && (character === "\r" || character === "\n")) {
      if (character === "\r" && csv[i + 1] === "\n") i += 1;
      row.push(field);
      records.push(row);
      row = [];
      field = "";
    } else {
      field += character;
    }
  }

  if (row.length || field) records.push([...row, field]);
  const headers = records.shift()?.map(header => header.replace(/^\uFEFF/, "")) ?? [];
  return records
    .filter(record => record.length === headers.length)
    .map(record => Object.fromEntries(headers.map((header, i) => [header, record[i]])));
}

function protectionPopup(record) {
  const popup = document.createElement("div");
  popup.className = "protection-popup";

  const title = document.createElement("strong");
  title.textContent = record.API시설명 || record.명단시설명;
  popup.append(title);

  for (const line of [
    [record.자치구명, record.도로명주소 || record.지번주소].filter(Boolean).join(" · "),
    record.데이터기준일 ? "자료 기준일 " + record.데이터기준일.replace(/^(\d{4})(\d{2})(\d{2})$/, "$1.$2.$3") : "",
    record.위치안내,
    record.명단매칭방식?.includes("검수필요") ? "시설 명단 매칭 검수 필요" : ""
  ].filter(Boolean)) {
    const item = document.createElement("p");
    item.textContent = line;
    popup.append(item);
  }

  return popup;
}


async function showSeoulBoundaries(kakaoMap, outsideColor = "#397ac9") {
  const response = await fetch("./data/08_서울_자치구_경계.geojson");
  if (!response.ok) throw new Error("경계 GeoJSON HTTP " + response.status);

  const { features } = await response.json();
  const [city, districts] = [
    features.find(feature => feature.properties.자치구명 === "서울 전체"),
    features.filter(feature => feature.properties.자치구명 !== "서울 전체")
  ];
  const toMapRing = ring => ring.map(([lng, lat]) => new kakao.maps.LatLng(lat, lng));
  const cityRing = toMapRing(city.geometry.coordinates[0]);
  const outsideRing = toMapRing([
    [118, 28], [118, 46], [137, 46], [137, 28], [118, 28]
  ]);
  new kakao.maps.Polygon({
    map: kakaoMap,
    path: [outsideRing, cityRing],
    strokeOpacity: 0,
    fillColor: outsideColor,
    fillOpacity: 0.27,
    zIndex: 1
  });

  const boundaryStyle = {
    map: kakaoMap,
    strokeWeight: 2,
    strokeColor: "#25466e",
    strokeOpacity: 0.5,
    zIndex: 2
  };
  for (const district of districts) {
    new kakao.maps.Polyline({
      ...boundaryStyle,
      path: district.geometry.coordinates.map(toMapRing)
    });
  }

  new kakao.maps.Polyline({
    ...boundaryStyle,
    path: cityRing,
    strokeWeight: 3,
    zIndex: 3
  });

}

async function readProtectionCsv(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error("CSV HTTP " + response.status);
  return parseProtectionCsv(await response.text());
}

async function readProtectionApi(path) {
  const response = await fetch(window.API_BASE + path);
  if (!response.ok) throw new Error("API HTTP " + response.status);
  return response.json();
}

function hasProtectionCoordinates(row) {
  return Number(row.위도) >= 37 && Number(row.위도) <= 38 &&
    Number(row.경도) >= 126 && Number(row.경도) <= 128;
}

function resolveFacilityCoordinates(facility, geocoder, places) {
  const district = "서울 " + facility.자치구명;
  const address = district + " " + facility.위치;
  return new Promise(resolve => {
    const found = (results, status, accept) => {
      const match = status === kakao.maps.services.Status.OK && results.find(accept);
      const row = match && { 위도: match.y, 경도: match.x };
      resolve(row && hasProtectionCoordinates(row) ? row : null);
    };

    if (/\d$/.test(facility.위치)) {
      geocoder.addressSearch(address, (results, status) => {
        found(results, status, result => {
          const road = result.road_address;
          return road?.region_2depth_name === facility.자치구명 &&
            road.road_name + " " + road.main_building_no +
              (road.sub_building_no ? "-" + road.sub_building_no : "") === facility.위치;
        });
      }, { analyze_type: kakao.maps.services.AnalyzeType.EXACT });
      return;
    }

    places.keywordSearch(district + " " + facility.시설명, (results, status) => {
      found(results, status, result =>
        result.place_name.replace(/\s/g, "") === facility.시설명.replace(/\s/g, "") &&
        result.road_address_name.includes(facility.자치구명 + " " + facility.위치)
      );
    });
  });
}

let mapPopupZIndex = 100;

function createMapPopup(kakaoMap) {
  const overlay = new kakao.maps.CustomOverlay({
    clickable: true,
    yAnchor: 1
  });

  function close() {
    overlay.setMap(null);
  }

  function open(content, position, pinHeight) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "protection-popup-close";
    button.setAttribute("aria-label", "팝업 닫기");
    button.textContent = "×";
    button.addEventListener("click", close);
    content.append(button);
    content.style.marginBottom = pinHeight + "px";

    overlay.setContent(content);
    overlay.setPosition(position);
    overlay.setZIndex(++mapPopupZIndex);
    overlay.setMap(kakaoMap);

    const popupBounds = content.getBoundingClientRect();
    const mapBounds = document.getElementById("kakao-map").getBoundingClientRect();
    const padding = 8;
    const horizontal = Math.max(0, popupBounds.right - mapBounds.right + padding)
      + Math.min(0, popupBounds.left - mapBounds.left - padding);
    const vertical = Math.max(0, popupBounds.bottom - mapBounds.bottom + padding)
      + Math.min(0, popupBounds.top - mapBounds.top - padding);
    if (horizontal || vertical) kakaoMap.panBy(horizontal, vertical);
  }

  return { open, close };
}

async function showAccidentHotspots(kakaoMap) {
  const control = document.getElementById("hotspot-control");
  control.hidden = false;
  control.disabled = true;

  try {
    const response = await fetch(window.API_BASE + "/api/statistics/hotspots");
    if (!response.ok) throw new Error("사고다발지역 HTTP " + response.status);
    const { year, locations } = await response.json();
    const popup = createMapPopup(kakaoMap);

    const markers = locations.map(location => {
      const position = new kakao.maps.LatLng(location.lat, location.lng);
      const dot = document.createElement("button");
      dot.type = "button";
      dot.title = location.name;
      dot.setAttribute("aria-label", location.name + " 사고다발지역");
      dot.className = "hotspot-symbol";
      const marker = new kakao.maps.CustomOverlay({
        position, content: dot, clickable: true, zIndex: 1
      });

      dot.addEventListener("click", () => {
        const detail = document.createElement("div");
        detail.className = "protection-popup";
        const title = document.createElement("strong");
        title.textContent = location.name;
        const summary = document.createElement("p");
        summary.textContent = year + "년 사고 " + location.crashes + "건 · 사망 " + location.deaths + "명";
        detail.append(title, summary);
        popup.open(detail, position, 8);
      });
      return marker;
    });

    document.getElementById("hotspot-total").textContent = markers.length.toLocaleString("ko-KR");
    control.textContent = "사고다발지역 " + markers.length + "곳";
    control.disabled = false;
    control.addEventListener("click", () => {
      const visible = control.getAttribute("aria-pressed") !== "true";
      control.setAttribute("aria-pressed", visible);
      for (const marker of markers) marker.setMap(visible ? kakaoMap : null);
      if (!visible) popup.close();
    });
    kakao.maps.event.addListener(kakaoMap, "click", () => popup.close());
  } catch (error) {
    control.textContent = "사고다발지역 로드 실패";
    console.error("사고다발지역 자료 로드 실패", error);
  }
}

async function showSchoolZones(kakaoMap) {
  const control = document.getElementById("school-control");
  control.hidden = false;
  control.disabled = true;

  try {
    const rows = (await readProtectionApi("/api/school-zones")).zones.map(zone => ({
      시설명: zone.name, 자치구명: zone.district, 도로명주소: zone.road_address ?? "",
      지번주소: zone.lot_address ?? "", 위도: zone.lat, 경도: zone.lng, 데이터기준일: zone.data_date ?? ""
    }));
    const popup = createMapPopup(kakaoMap);
    const pinUrl = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAABQAAAAcCAYAAABh2p9gAAAEzUlEQVR4nH1UW2hcZRD+Zv5zzu6mqU1SGmMvovgSSWsQ+mKaKAEviCIo9oJFfKwvjYkvqSm0pmBosZiYUrGPpSA1FeuDVPDBtKRWsBWJbbFoI22TbNMkm2xDsrvn8s/4cHbT3MjAD4fDzDffzHwzhAWmJ2BoP2xfB7wtlWUfGNJ3jWPqjOGNAGCtpG1kb1ql74anc6d3dSEoxZQwqPRxuAfc2Qq5ciy1M5Xgg5WVifqKigS8hAMQFzMKAj9CNutjetofzPvyWUN7/lwptghI0BNqqIXsr0dT3dVVbuumzeVwk54wASIgQIuJSZmhokBYCHh0ZBbjU2HPjgP5Nu1VQ/vJUn8LnOZeRJePlXU/sznRWln9WOS4zGKVVQnEDEDnC1IRECnYkEShyPT4jDM04vc0tufa+lvgEABcOZZ6u3q99/2WpypCZnZEhIgNICEQzALGjfFsCHjlALtQsWBmFZFo+E7WHc8E7zS0589T/1EkU07Zn8/VVdZ6KU9spEzMQJgHEuvAz74Prm4CAMj4AOTvM4D/EHBTUBEYhyTIB/zXzelb+Sj3vONoYm/NhmStm/RErDIxATYAUpVwmr4BoX5eBaa6CVz9BqKB9wB/BmRciFV2k57UbEjWDqftXmY2eyoqEsoEVS3OSUI4TadAqEdgAdH4BRYg1MNpOhW3AwRVgAlaUZFQZrOHXZe3up5DIqVSc8D6bVBphFXAMwBT/DwDWAVUGoH124AwB2KGiLLrOeS6vJVdl2qIaV5CkBBUvgnEC0S6wAixLKl80zxLAERMcF2q4UXeqvEEZ0eh8kgsi1xifUNnRwF245gFxmGoYypa9BXALQMy10F8GYawrIeGAOLLQOZ67BsviKoowlDHOAzlRhhEykyiJVx2EQ3sg2JwWQ8Vg4gG9sXsoHFRTBIGkYah3HBE7Nls1n95zWNJIiqWbTwgP43o0p5VdQgVEAGioGzWJxF7dmVhlzq/yqZAJc69RNjcfAAFsdqRHp2FjcQyU6xHFYAcIFkFuOXxS1bF/4pgzKQ2EpsenYVY7Wg+gAL3t8BpaM+fH8uEPVMPZlxrxRqHZH6maotjlfi7OHtmUhGxUw9m3LFM2NPQnj9fPA6Lz9eGKrf1iY3lSCQ9fXS2lmiRSP1CROmRGUxMLz5fDChoP+zhbuUd7bm2B1P+7tu3s3fFWqX5dVwkVSVSHb438zA94e/e0Z5rO9ytHF9tXbwM13rhbm9B+POh5Et1teUXH9+49tGQSgIwZMO8b64OZj998ZNc541v4W3djWBe2AsBt7cgvNYL99UjhUvD9wsXEVlihl3AUglKQ3fnJrOZ3Ek9AVN3BuGiTVnan//GYunn58LOiYkccbznJYnYqBBwZio4+dZxTOI1gH5cvKHLAHd1wfZ1wDQf8i/eSxfOkVjDDAtADKn5987cUBDku/UCGB9DlsYvAwSAnY1x1vH7wcGRdM53HCJjSPKzAU1O+kde6cRDDIGWslvV9B8YAPjt8zWn5ZcnVS89Lde/Wnfry9eR0AtgrHzdVmYIALgN1TdB2cxc1+j9XCHI+ZTJ+F0f/QQfQyCsfN1Wt76OmOXVL9ae/aNn7di1D+Guxg4AnNUAdzbGLH9HdDwK+YcXvkbYVwUDLB9Gyf4H8sitOLtbDjcAAAAASUVORK5CYII=";
    control.style.setProperty("--legend-pin", "url(" + pinUrl + ")");
    const image = new kakao.maps.MarkerImage(
      pinUrl,
      new kakao.maps.Size(20, 28),
      { offset: new kakao.maps.Point(10, 28) }
    );

    const markers = rows.filter(hasProtectionCoordinates).map(row => {
      const marker = new kakao.maps.Marker({
        position: new kakao.maps.LatLng(Number(row.위도), Number(row.경도)),
        title: row.시설명,
        image,
        zIndex: 10,
        clickable: true
      });
      kakao.maps.event.addListener(marker, "click", () => {
        const detail = protectionPopup({ ...row, API시설명: row.시설명 });
        popup.open(detail, marker.getPosition(), 28);
      });
      return marker;
    });

    // 버튼 숫자는 공식 지정 수, 지도 핀 수는 표준데이터 서울 기록 수라서 서로 달라.
    const overview = await readProtectionApi("/api/statistics/zone-overview").catch(() => null);
    const pinCount = markers.length.toLocaleString("ko-KR");
    if (overview) {
      const date = overview.child_zone_date;
      control.textContent = "어린이보호구역 " + overview.child.zones.toLocaleString("ko-KR") + "곳";
      control.title = date.slice(0, 4) + "년 " + Number(date.slice(5, 7)) + "월 말 서울 지정 현황 · 지도 핀은 전국어린이보호구역표준데이터의 서울 시설 기록 " + pinCount + "건 기준 · 자료 기준일 2019~2026년";
    } else {
      control.textContent = "어린이보호구역 " + pinCount + "곳";
      control.title = "전국어린이보호구역표준데이터의 서울 시설 기록 · 자료 기준일 2019~2026년";
    }
    control.disabled = false;
    control.addEventListener("click", () => {
      const visible = control.getAttribute("aria-pressed") !== "true";
      control.setAttribute("aria-pressed", visible);
      for (const marker of markers) marker.setMap(visible ? kakaoMap : null);
      if (!visible) popup.close();
    });
    kakao.maps.event.addListener(kakaoMap, "click", () => popup.close());
  } catch (error) {
    control.textContent = "어린이보호구역 로드 실패";
    console.error("어린이보호구역 자료 로드 실패", error);
  }
}

async function showProtectionZones(kakaoMap) {
  const status = document.getElementById("protection-status");
  status.hidden = false;

  try {
    const zoneData = await readProtectionApi("/api/protection-zones");
    const facilities = zoneData.facilities.map(zone => ({
      시설ID: zone.id, 시설명: zone.name, 자치구명: zone.district, 위치: zone.address,
      위도: zone.lat, 경도: zone.lng, 데이터기준일: zone.data_date ?? "",
      명단매칭방식: zone.match_method ?? "", 위치안내: zone.note ?? ""
    }));
    const missing = zoneData.unlocated.map(zone => ({
      시설ID: zone.id, 시설명: zone.name, 자치구명: zone.district, 위치: zone.address
    }));

    const services = kakao.maps.services;
    const geocoder = services && new services.Geocoder();
    const places = services && new services.Places();
    const popup = createMapPopup(kakaoMap);
    const markers = [];

    const pinUrl = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAABQAAAAcCAYAAABh2p9gAAAEs0lEQVR4nIVUTWxUVRT+zrnvvZmObW1JCkXEYFhYBSREVgVsmujKYNAwQCRANEaWtltIWmsiKxO6cYE7ilHaIcJCN26KkRATIKTy4w8UI6XttFPa6dDOzPu557h4M6W2pZ7kbt4993vfOd93DmFxpNUgQxbpAS+V2nhMyew3xmxhY14AALF2zFp7h9ReKBZHziJzIFh4UwlaAOvuZvT0SM2Rq2n2ak4m6hu3J+oa4CQ8cCVLFIj8AP6TPPzCzJAEpS9K51oz1bcVQALSYnCBberIldNu/dqO2nUb4CVdATEgQlr5MQEKZoUKgnLIcxOjCAuTvcVzuzuxXwwybAltgw5+bo9SR6+cTjRt7qhvaozYcVitMEHBTFCtlEOAiEJBIMMiUSSF3Izj54Z7i327O9E26BAA1By9+p5Xv/b7hhc3hszsiAgZJoQCzPmAa2LA0AK1CcBlwIqCmVVEovyjETcoTL5f6mu9SDg2mExRzc3Gza+3eDWeaGSZmVAKgeeTwJEdjD0vMwDgl78F524KZstAjRuzJcdIUAp4Zvi3P4pa2uEkrHM42dTc4iVdUStMTAgs0JgCvj3oYPv6p7rt2WTwTgvjg/4IhTLgGoJaYS/pSrKxucXmRg6zYT6UqGtQECtUQZXSzuyLwQIbqysKBBbYvp5wZp+D0FaUUgWINVHXoIb5ELPjbnU8l1SEmQnFENjWDLS+RLAKeAZgio9nAKvx3bZmoBgiFk2EHc8ldtytTI7bTLHRqMpuQz2BeLFJnwYBII5zFlgCREwgx23mxcmqsaKjBYUKoCsAKgCVOMc1WLBUNVijMKuiqOQh5QK3ssDVhwpDWNZDQ/HdrWycK1UuotAozLJE4e0oCJWYBapQxCyPX4owNK7Lejg0rjh+KYrZVcoiZomCUCUKbztW5Lz/JP9Wsu45AsVT4Rlgpggc+i5a3Yda6bwK+U/yZEXOr2hsEIEJq06KaIXdEmMzzraXVeTE3MQYJLKWOPajKOAQsCYF1HrxWZOKvy2AMatE1s5NjEFFTuBse5nRNuiU+lovhoVsbyE37YpYS46RqqJWnopiFylPzCoqtpCbdsNCtrfU13qxshyWrq+mjtq16+ElEqorWxFEpJHvUyE7hvBJ7j/riwEFMmTR1cXFvl2dfmHiYP7h/X+sFQWRLnejqhJpYXxk1s+PHSz27epEVxfHW1uXMPjkuouvd4bJ9E9ttZu2XK5bt25BpKqtiY31S6HJ/3Xts+I3b/ag+7aHnq3B4knCSqC1H/46uOaVnW3MKlAx8b5WhXF05sHv07MjD15Fzd4ZZCAALZTBywBnHggAhMVST3E6R8RcdTDIMTYoRRwUHn+FH96dQhpYDLYyYOaARXrA+P3tl8u5hxlryYDZAhCFMfPj94ZLQXAa3co4UJ281QAB4LW0AkAwOXmymHvkk3GI2EgwXyI/P/U5Mm/P4i5oKbtnA/aQYEBN8OPee6Wp0X4bKYOMmc8O/1m+NtSPbmVkaBm7ZwMCwB0ooDQ/nT9VnBot+6WA/PzjU7j/qR+zW3G7/U+kBwwA1H107XzdxzeyeOO6i25lPMPwqzMEKr1UiiBfShh04MbOEHczq7L7F/9Iq9hEVdfGAAAAAElFTkSuQmCC";
    status.style.setProperty("--legend-pin", "url(" + pinUrl + ")");
    const markerImage = new kakao.maps.MarkerImage(
      pinUrl,
      new kakao.maps.Size(20, 28),
      { offset: new kakao.maps.Point(10, 28) }
    );

    const addMarker = (facility, location) => {
      const marker = new kakao.maps.Marker({
        position: new kakao.maps.LatLng(Number(location.위도), Number(location.경도)),
        title: facility.시설명,
        image: markerImage,
        zIndex: 20,
        clickable: true
      });

      kakao.maps.event.addListener(marker, "click", () => {
        const detail = protectionPopup({
          ...location,
          API시설명: facility.시설명,
          자치구명: facility.자치구명,
          도로명주소: facility.위치
        });
        popup.open(detail, marker.getPosition(), 28);
      });
      markers.push(marker);
    };

    for (const facility of facilities) addMarker(facility, facility);

    kakao.maps.event.addListener(kakaoMap, "click", () => popup.close());
    if (geocoder && places) {
      for (const facility of missing) {
        const location = await resolveFacilityCoordinates(facility, geocoder, places);
        if (location) addMarker(facility, location);
      }
    }

    status.textContent = "노인보호구역 " + zoneData.total + "곳";
    status.title = "2025년 명단 기준 · 지도에 표시할 수 있는 시설 " + markers.length + "/" + zoneData.total + "곳";
    status.disabled = false;
    status.addEventListener("click", () => {
      const visible = status.getAttribute("aria-pressed") !== "true";
      status.setAttribute("aria-pressed", visible);
      for (const marker of markers) marker.setMap(visible ? kakaoMap : null);
      if (!visible) popup.close();
    });
  } catch (error) {
    status.textContent = "노인보호구역을 불러오지 못했어";
    console.error("노인보호구역 자료 로드 실패", error);
  }
}

function zonePolygonPaths(wkt) {
  return Array.from((wkt ?? '').matchAll(/\(\s*(\([^()]+\)(?:\s*,\s*\([^()]+\))*)\s*\)/g), ([, polygon]) =>
    Array.from(polygon.matchAll(/\(([^()]+)\)/g), ([, ring]) =>
      ring.split(',').map(point => {
        const [lng, lat] = point.trim().split(/\s+/).map(Number);
        return new kakao.maps.LatLng(lat, lng);
      })
    )
  );
}

async function showZoneOverlapMap() {
  const container = document.getElementById('zone-overlap-map');
  const status = document.getElementById('zone-overlap-map-status');
  try {
    const [boundaries, hotspots] = await Promise.all([
      readProtectionApi('/api/protection-zones/boundaries').then(data =>
        data.zones.map(zone => ({ 시설ID: zone.facility_id, 경계WKT: zone.wkt }))),
      fetch(window.API_BASE + '/api/statistics/hotspots').then(response => {
        if (!response.ok) throw new Error('사고다발지역 HTTP ' + response.status);
        return response.json();
      }),
    ]);
    const map = new kakao.maps.Map(container, { center: new kakao.maps.LatLng(37.555, 126.993), level: 8, scrollwheel: true });
    map.setMaxLevel(9);
    showSeoulBoundaries(map, "#193557").catch(error => {
      console.error("서울 경계 로드 실패", error);
    });
    map.addControl(new kakao.maps.ZoomControl(), kakao.maps.ControlPosition.RIGHT);
    const popup = createMapPopup(map);
    kakao.maps.event.addListener(map, 'click', () => popup.close());
    for (const row of boundaries) {
      for (const path of zonePolygonPaths(row.경계WKT)) {
        new kakao.maps.Polygon({ map, path, strokeWeight: 2, strokeColor: '#115cb8',
          strokeOpacity: 0.85, fillColor: '#4f9bf4', fillOpacity: 0.44 });
      }
    }
    for (const location of hotspots.locations) {
      const center = new kakao.maps.LatLng(location.lat, location.lng);
      const marker = new kakao.maps.Circle({ map, center, radius: 90, strokeWeight: 1,
        strokeColor: '#8f380d', strokeOpacity: 1, fillColor: '#f27828', fillOpacity: 0.9 });
      kakao.maps.event.addListener(marker, 'click', () => {
        const detail = document.createElement('div');
        detail.textContent = location.name + ' · 사고 ' + location.crashes + '건';
        popup.open(detail, center, 12);
      });
    }
    status.remove();
  } catch (error) {
    status.textContent = '지도 자료를 불러오지 못했어.';
    console.error('보호구역 비교 지도 로드 실패', error);
  }
}

function observeZoneOverlapMap() {
  const container = document.getElementById('zone-overlap-map');
  if (!('IntersectionObserver' in window)) {
    showZoneOverlapMap();
    return;
  }
  const observer = new IntersectionObserver(entries => {
    if (!entries.some(entry => entry.isIntersecting)) return;
    observer.disconnect();
    showZoneOverlapMap();
  }, { rootMargin: '200px' });
  observer.observe(container);
}

const mapFrame = document.getElementById("map");

if (window.kakao?.maps?.load) {
  kakao.maps.load(() => {
    observeZoneOverlapMap();
    const mapElement = document.getElementById("kakao-map");
    mapElement.hidden = false;

    try {
      const initialLevel = 8;
      const selectedCenter = () => {
        const { lat, lng } = citydataPlace.selectedOptions[0].dataset;
        return new kakao.maps.LatLng(Number(lat), Number(lng));
      };
      const kakaoMap = new kakao.maps.Map(mapElement, {
        center: selectedCenter(),
        level: initialLevel
      });
      kakaoMap.setMaxLevel(initialLevel + 1);
      kakaoMap.addOverlayMapTypeId(kakao.maps.MapTypeId.TRAFFIC);
      setInterval(() => {
        if (citydataPaused || citydataMotion.matches || document.hidden) return;
        // Animate the traffic tiles rendered by the SDK without removing the layer.
        const trafficTiles = mapElement.querySelectorAll('img[src*="/mapserver/file/realtimeroad/"]');
        for (const tile of trafficTiles) {
          tile.animate(
            [{ opacity: 1 }, { opacity: 0.35, offset: 0.45 }, { opacity: 1 }],
            { duration: 850, easing: 'ease-in-out' }
          );
        }
      }, citydataRefreshMs);
      citydataPlace.addEventListener('change', () => {
        kakaoMap.setLevel(citydataPlace.value === 'gwanghwamun' ? initialLevel : 5);
        kakaoMap.setCenter(selectedCenter());
      });
      new ResizeObserver(() => kakaoMap.relayout()).observe(mapElement);
      showSeoulBoundaries(kakaoMap).catch(error => console.error("서울 경계 로드 실패", error));
      showProtectionZones(kakaoMap);
      showAccidentHotspots(kakaoMap);
      showSchoolZones(kakaoMap);
    } catch (error) {
      mapElement.hidden = true;
      mapFrame.classList.add("show-fallback");
      console.error("카카오맵을 표시할 수 없습니다.", error);
      return;
    }

  });
} else {
  mapFrame.classList.add("show-fallback");
}
