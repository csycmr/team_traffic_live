/* 《또 그 자리였다》 인터랙티브 특집 1버전
 * - 스크롤텔링: 고정 배경(.stage .scene)이 제자리에서 바뀌고, 글 카드(.step)가 아래에서 위로 지나간다.
 * - 데이터: FastAPI GET /api/feature/elder-road (app/services/elder_road_service.py가 data/ 파일에서 읽음)
 * - 화면의 숫자는 HTML에 적지 않고 '—'로 두었다가 API 값으로 채운다.
 */
(() => {
  'use strict';
  const C = { y: '#F1CC48', k: '#202020', p: '#EEEAE0', r: '#C8463D', t: '#438B85', g: '#A39B8D', road: '#2b2b29', side: '#d9d1bf' };
  const NS = 'http://www.w3.org/2000/svg';
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const el = (tag, attrs = {}, parent, text) => {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
    if (text != null) n.textContent = text;
    if (parent) parent.appendChild(n);
    return n;
  };
  const fmt = n => (typeof n === 'number' ? n.toLocaleString('ko-KR') : n);
  // 배포 시 Flask가 STATISTICS_API_ORIGIN으로 바꿔 준다(대시보드와 같은 방식)
  const API = (window.ELDER_ROAD_API || 'http://127.0.0.1:8000').replace(/\/$/, '');

  /* ---------- 진행 막대 ---------- */
  addEventListener('scroll', () => {
    const h = document.documentElement.scrollHeight - innerHeight;
    $('#progress').style.width = (h > 0 ? 100 * scrollY / h : 0) + '%';
  }, { passive: true });

  /* ---------- 인물 실루엣 (발끝 기준) ---------- */
  function elder(parent, x, y, s, fill, { cart = false, cane = true, bag = false } = {}) {
    const g = el('g', { transform: `translate(${x},${y}) scale(${s})` }, parent);
    el('circle', { cx: 0, cy: -41, r: 5, fill }, g);
    el('path', { d: 'M-5,-35 Q2,-37 5,-30 L6,-14 L-6,-14 Q-8,-26 -5,-35Z', fill }, g);
    el('path', { d: 'M-5,-15 L-7,0 L-3,0 L-1,-12 L1,-12 L3,0 L7,0 L5,-15Z', fill }, g);
    if (cane && !cart) el('path', { d: 'M6,-26 L12,-25 L13,0', stroke: fill, 'stroke-width': 1.6, fill: 'none' }, g);
    if (cart) {
      el('path', { d: 'M6,-24 L16,-22', stroke: fill, 'stroke-width': 1.6 }, g);
      el('rect', { x: 12, y: -21, width: 12, height: 15, rx: 1, fill }, g);
      el('circle', { cx: 14, cy: -2.5, r: 2.4, fill }, g); el('circle', { cx: 22, cy: -2.5, r: 2.4, fill }, g);
    }
    if (bag) {
      el('path', { d: 'M-6,-26 L-10,-16', stroke: fill, 'stroke-width': 1.4 }, g);
      el('rect', { x: -15, y: -17, width: 9, height: 11, rx: 1.5, fill }, g);
    }
    return g;
  }
  function sideCar(parent, x, y, w, h, fill) {
    const g = el('g', {}, parent);
    el('rect', { x, y: y - h, width: w, height: h * .6, rx: 4, fill }, g);
    el('path', { d: `M${x + w * .2},${y - h * .4} L${x + w * .32},${y - h} L${x + w * .72},${y - h} L${x + w * .85},${y - h * .4}Z`, fill }, g);
    el('circle', { cx: x + w * .22, cy: y - 2, r: h * .17, fill }, g); el('circle', { cx: x + w * .78, cy: y - 2, r: h * .17, fill }, g);
    return g;
  }
  function text(parent, x, y, s, size, fill, weight = 700, anchor = 'start') {
    return el('text', { x, y, 'font-size': size, fill, 'font-weight': weight, 'text-anchor': anchor }, parent, s);
  }

  /* ---------- 프롤로그 일러스트 ---------- */
  const night = { forklift: null };
  function drawNight(cs) {
    const s = $('#nightSvg'); s.innerHTML = '';
    el('rect', { width: 1600, height: 900, fill: C.k }, s);
    el('path', { d: 'M0,360 L200,250 L400,360 L600,240 L800,360 L1000,260 L1200,360 L1400,250 L1600,360 L1600,470 L0,470Z', fill: '#3a3a36' }, s);
    el('rect', { x: 100, y: 300, width: 300, height: 80, fill: C.y, opacity: .85 }, s);
    el('rect', { x: 1000, y: 310, width: 350, height: 70, fill: C.y, opacity: .6 }, s);
    el('rect', { x: 0, y: 470, width: 1600, height: 430, fill: C.road }, s);
    el('rect', { x: 0, y: 680, width: 1600, height: 8, fill: C.y, opacity: .8 }, s);
    for (let i = 0; i < 6; i++) el('rect', { x: 650 + i * 52, y: 490, width: 30, height: 400, fill: C.p, opacity: .88 }, s);
    for (const x of [130, 370, 1000, 1240]) sideCar(s, x, 620, 220, 110, '#121212');
    elder(s, 790, 620, 3.1, C.y, { bag: true });
    const f = el('g', { transform: 'translate(1080,860) scale(4.5)', opacity: 0, style: 'transition:opacity .6s' }, s);
    el('rect', { x: 0, y: -22, width: 26, height: 14, fill: C.r }, f);
    el('path', { d: 'M4,-22 L6,-36 L20,-36 L22,-22', stroke: C.r, 'stroke-width': 2.2, fill: 'none' }, f);
    el('rect', { x: 26, y: -40, width: 3, height: 38, fill: C.r }, f); el('rect', { x: 29, y: -5, width: 16, height: 3, fill: C.r }, f);
    el('rect', { x: 31, y: -17, width: 13, height: 12, fill: C.r, opacity: .75 }, f);
    el('circle', { cx: 6, cy: -4, r: 5, fill: C.r }, f); el('circle', { cx: 21, cy: -4, r: 4, fill: C.r }, f);
    night.forklift = f;
    text(s, 70, 140, cs.date.replaceAll('-', '. ').replace(/\. 0/g, '. '), 76, C.y, 900);
    text(s, 72, 200, cs.place, 34, C.p, 500);
    el('rect', { x: 1290, y: 92, width: 250, height: 46, fill: C.r }, s);
    text(s, 1415, 124, '재구성 일러스트', 24, '#fff', 700, 'middle');
  }
  function drawWalker() {
    const s = $('#walkerSvg'); s.innerHTML = '';
    el('rect', { width: 1600, height: 900, fill: C.k }, s);
    el('rect', { x: 0, y: 700, width: 1600, height: 200, fill: '#2b2b29' }, s);
    for (let i = 0; i < 9; i++) el('rect', { x: 980 + i * 60, y: 712, width: 34, height: 40, fill: C.p, opacity: .7 }, s);
    elder(s, 1200, 700, 7, C.y, { cart: true });
    text(s, 1200, 800, '동행 인물 · 섭외 후 사진·영상으로 교체', 26, C.g, 500, 'middle');
  }

  /* ---------- 데이터 ---------- */
  let D = null;
  const series = { years: [], cumAcc: [], cumDead: [] };

  function bindNumbers() {
    const a = D.anchor, sm = D.summary, cr = D.crossing, cs = D.case_2021;
    const sp = Object.fromEntries(D.walking_speeds.map(w => [w.key, w.value]));
    const lastYear = sm.years[sm.years.length - 1];
    const caseYear = +cs.date.slice(0, 4);
    const [cy, cm, cd] = cs.date.split('-').map(Number);
    const pct = r => `${r.type}(${r.percent}%)`;
    const T = D.timeline;
    const v = {
      anchorName: a.name, anchorAcc: a.accidents, anchorDead: a.deaths, anchorYears: a.years_recorded, anchorYearsTotal: a.years_total,
      anchorNearest: a.nearest_zone_m, anchorNearestName: a.nearest_zone_name, anchorStreak: a.streak,
      anchorStreakFrom: String(lastYear - a.streak + 1), lastYear: String(lastYear), yearsN: sm.years.length, repeatMin: 3,
      hotspots: sm.hotspots, repeat3: sm.repeat3, repeat3OutZone: sm.repeat3_out_zone, streak5: sm.streak5, zones: sm.zones,
      damageYear: String(sm.repeat3_damage.year),
      caseDate: `${cy}년 ${cm}월 ${cd}일`, casePlace: cs.place, caseRoad: cs.road, caseSource: cs.source, caseCircumstance: cs.circumstance,
      caseAge: cs.age, caseVehicle: cs.vehicle, yearsSince: new Date().getFullYear() - caseYear,
      speed_general: sp.general, speed_elderly_p15: sp.elderly_p15, speed_aid: sp.aid, speedSource: D.walking_speeds_source,
      distance: cr.distance_m, green: cr.green_s, speedGo: cr.speed_go_value, speedReturn: cr.speed_return_value,
      extend: cr.extend_s, lpi: cr.lpi_s, crossingSource: cr.source,
      calcText: `계산: 초속 ${cr.speed_return_value}m × ${cr.green_s}초 = ${(cr.speed_return_value * cr.green_s).toFixed(1)}m · × ${cr.green_s + cr.extend_s}초 = ${(cr.speed_return_value * (cr.green_s + cr.extend_s)).toFixed(1)}m · 보행섬이 있으면 ${cr.island_segment_m}m씩 두 번(각 ${(cr.island_segment_m / cr.speed_return_value).toFixed(1)}초).`,
      crossingShare: D.crossing_share.value,
      topTypes: D.facility_types.slice(0, 2).map(pct).join('·'),
      eventsText: T.events.map(e => `${e.year}년 ${e.label}`).join(', '), eventsSource: T.source,
      timelineSite: T.site, timelineCount: T.selected.filter(Boolean).length,
      planSource: D.plan_2021.source, planConfirmed: `${D.plan_2021.confirmed.join('·')} ${D.plan_2021.confirmed.length}곳`,
      srcDamage: D.sources.repeat3_damage, srcHotspots: D.sources.hotspots, srcTypes: D.sources.facility_types,
    };
    $$('[data-bind]').forEach(n => { if (v[n.dataset.bind] != null) n.textContent = fmt(v[n.dataset.bind]); });
    $('#planList').innerHTML = D.plan_2021.items.map(p => `<li><b>${p.type}</b> ${p.target ? p.target + ' ' : ''}${p.count}곳</li>`).join('');
    const srcs = [...Object.values(D.sources), D.walking_speeds_source, D.crossing.source, `${cs.source} — 기사에 없는 내용은 쓰지 않았다`, `${D.crossing_share.label}: ${D.crossing_share.source}`];
    $('#sourceList').innerHTML = srcs.map(t => `<li>${t}</li>`).join('');
    let ca = 0, cd2 = 0;
    for (const r of a.series) {
      ca += r.accidents || 0; cd2 += r.deaths || 0;
      series.years.push(r); series.cumAcc.push(ca); series.cumDead.push(cd2);
    }
  }

  /* ---------- 카운터 ---------- */
  function setCounter(i) {
    const r = series.years[i]; if (!r) return;
    $('#cYear').textContent = r.year;
    $('#cAcc').textContent = series.cumAcc[i];
    $('#cDeath').textContent = series.cumDead[i];
    $('#cNote').textContent = r.accidents == null
      ? `${r.year}년: 다발지역으로 선정되지 않은 해 (기록 없음)`
      : `${r.year}년: 사고 ${r.accidents}건 · 사망 ${r.deaths}명 · ${r.spots.join(', ')}`;
  }

  /* ---------- 카카오 로드뷰 ---------- */
  const rvs = [];
  function rvFail(reason) {
    console.warn('로드뷰:', reason);
    ['rvFallback', 'rvFallback2'].forEach(id => {
      const n = document.getElementById(id); if (!n) return;
      n.hidden = false; const p = $('.rv-reason', n); if (p) p.textContent = `로드뷰를 불러오지 못했습니다 · ${reason}`;
    });
  }
  // 서두·에필로그 로드뷰 시점: 카카오맵 제기동 고산자로(경동시장사거리 서쪽), 2026년 06월 촬영 파노라마
  // https://map.kakao.com/?map_attribute=ROADVIEW&panoid=1212407736&pan=0.0&tilt=13.0 (urlX=508459, urlY=1132972)
  const RV_VIEW = { panoId: 1212407736, lat: 37.578243, lng: 127.038305, pan: 0, tilt: 13 };
  function initRoadviews() {
    const targets = ['roadview', 'roadview2'];
    if (!window.kakao || !kakao.maps || !kakao.maps.load) return rvFail('카카오맵 SDK가 로드되지 않음(키·허용 도메인 확인)');
    let settled = false;
    const timer = setTimeout(() => { if (!settled) rvFail('응답 시간 초과(키·허용 도메인 확인)'); }, 8000);
    try {
      kakao.maps.load(() => {
        const pos = new kakao.maps.LatLng(RV_VIEW.lat, RV_VIEW.lng);
        targets.forEach(id => {
          const rv = new kakao.maps.Roadview(document.getElementById(id));
          rv.setPanoId(RV_VIEW.panoId, pos);
          const item = { rv, ready: false, active: false, pan: RV_VIEW.pan, tilt: RV_VIEW.tilt };
          kakao.maps.event.addListener(rv, 'init', () => { settled = true; clearTimeout(timer); item.ready = true; setView(item); });
          rvs.push(item);
        });
        if (!reduce) requestAnimationFrame(spin);
      });
    } catch (e) { settled = true; clearTimeout(timer); rvFail(e.message); }
  }
  function setView(it) {
    try {
      const vp = kakao.maps.Viewpoint ? new kakao.maps.Viewpoint(it.pan, it.tilt, 0) : { pan: it.pan, tilt: it.tilt, zoom: 0 };
      it.rv.setViewpoint(vp);
    } catch (e) { it.ready = false; }
  }
  function spin() {
    for (const it of rvs) {
      if (!it.ready || !it.active) continue;
      it.pan = (it.pan + 0.05) % 360;
      setView(it);
    }
    requestAnimationFrame(spin);
  }

  /* ---------- 1부 차트 ---------- */
  function drawMatrix(hl) {
    const s = $('#matrixSvg'); s.innerHTML = '';
    const rows = D.hotspots.filter(h => h.streak >= 3).sort((a, b) => b.streak - a.streak || a.name.localeCompare(b.name, 'ko'));
    const years = D.summary.years;
    const W = 1000, rowH = 28, top = 70, left = 300, cw = 118;
    s.setAttribute('viewBox', `0 0 ${W} ${top + rows.length * rowH + 40}`);
    text(s, 20, 34, '3년 이상 연속 선정된 고령 보행사고 다발지역', 22, C.k, 900);
    years.map(String).forEach((y, j) => text(s, left + j * cw + cw / 2, top - 12, y, 15, C.g, 700, 'middle'));
    rows.forEach((h, i) => {
      const dim = hl === 5 && h.streak < years.length;
      const g = el('g', { opacity: dim ? .25 : 1, style: 'transition:opacity .5s' }, s);
      const key = h.name.startsWith('경동시장') || h.name.startsWith('청량리');
      text(g, 20, top + i * rowH + 19, `${h.district} ${h.name}`, 15, C.k, key ? 900 : 500);
      h.selected.forEach((v, j) => el('rect', { x: left + j * cw + 3, y: top + i * rowH + 3, width: cw - 6, height: rowH - 6, fill: v ? C.r : '#dcd6c8' }, g));
      text(g, left + years.length * cw + 14, top + i * rowH + 19, h.overlap ? '보호구역 안' : '보호구역 밖', 13, h.overlap ? C.t : C.k, 700);
    });
    if (hl === 5) {
      const n = rows.filter(h => h.streak === years.length).length;
      el('rect', { x: left - 2, y: top - 1, width: cw * years.length + 4, height: n * rowH + 2, fill: 'none', stroke: C.k, 'stroke-width': 3 }, s);
    }
  }
  function drawUnits() {
    const s = $('#unitsSvg'); s.innerHTML = '';
    s.setAttribute('viewBox', '0 0 1000 520');
    const hs = [...D.hotspots].sort((a, b) => b.streak - a.streak);
    text(s, 40, 50, `${D.summary.hotspots}곳 → ${D.summary.repeat3}곳 → ${D.summary.streak5}곳`, 34, C.k, 900);
    hs.forEach((h, i) => {
      const cx = 60 + (i % 12) * 46, cy = 120 + Math.floor(i / 12) * 46;
      el('circle', { cx, cy, r: 16, fill: h.streak === D.summary.years.length ? C.r : h.streak >= 3 ? C.y : C.g }, s);
    });
    [[C.r, `${D.summary.years.length}년 연속 선정 ${D.summary.streak5}곳`], [C.y, `3년 이상 연속 ${D.summary.repeat3}곳`], [C.g, `${D.summary.years[D.summary.years.length - 1]}년 다발지역 ${D.summary.hotspots}곳`]].forEach(([c, l], k) => {
      el('rect', { x: 640, y: 120 + k * 44, width: 22, height: 22, fill: c }, s);
      text(s, 674, 138 + k * 44, l, 20, C.k, 700);
    });
  }
  function drawKpi() {
    const r = D.summary.repeat3_damage;
    $('#kpi').innerHTML = `<div><b style="color:${C.k}">${fmt(r.accidents)}</b><span>건의 사고</span></div><div><b style="color:${C.r}">${fmt(r.deaths)}</b><span>명 사망</span></div><div><b style="color:${C.r}">${fmt(r.serious)}</b><span>명 중상</span></div>`;
  }
  function drawTimeline() {
    const s = $('#timelineSvg'); s.innerHTML = '';
    s.setAttribute('viewBox', '0 0 1000 460');
    const T = D.timeline, ys = D.summary.years;
    const y0 = Math.min(ys[0], ...T.events.map(e => e.year)), y1 = Math.max(ys[ys.length - 1], ...T.events.map(e => e.year));
    const x = y => 80 + (y - y0) / Math.max(1, y1 - y0) * 840;
    text(s, 40, 46, '청량리 일대 · 사고 기록과 행정 대응', 24, C.k, 900);
    el('line', { x1: 60, y1: 170, x2: 940, y2: 170, stroke: C.r, 'stroke-width': 4 }, s);
    el('line', { x1: 60, y1: 320, x2: 940, y2: 320, stroke: C.t, 'stroke-width': 4 }, s);
    text(s, 60, 140, `${T.site} 부근 다발지역 선정`, 16, C.r, 700);
    text(s, 60, 360, '행정 대응', 16, C.t, 700);
    for (let y = y0; y <= y1; y++) text(s, x(y), 250, String(y), 16, C.g, 700, 'middle');
    T.selected.forEach((v, j) => { if (v) el('circle', { cx: x(ys[j]), cy: 170, r: 12, fill: C.r }, s); });
    T.events.forEach((e, k) => {
      el('rect', { x: x(e.year) - 10, y: 310, width: 20, height: 20, fill: C.t }, s);
      text(s, x(e.year), 400 + (k % 2) * 30, e.label, 15, C.k, 700, 'middle');
    });
  }

  /* ---------- 2부 차트 ---------- */
  function drawSignal() {
    const s = $('#signalSvg'); s.innerHTML = ''; s.setAttribute('viewBox', '0 0 1000 480');
    text(s, 40, 50, '보행신호는 어떻게 정해지나', 26, C.k, 900);
    el('rect', { x: 60, y: 120, width: 300, height: 70, fill: '#4caf50' }, s); text(s, 210, 164, '녹색 고정', 22, '#fff', 900, 'middle');
    el('rect', { x: 360, y: 120, width: 560, height: 70, fill: '#4caf50', opacity: .45 }, s); text(s, 640, 164, '녹색 점멸 = 횡단거리 ÷ 산정 보행속도', 22, C.k, 900, 'middle');
    text(s, 60, 260, '산정 속도로 걷는 사람', 18, C.k, 700); el('rect', { x: 360, y: 240, width: 560, height: 26, fill: C.k }, s);
    text(s, 60, 330, '더 느린 걸음', 18, C.r, 900); el('rect', { x: 360, y: 310, width: 560, height: 26, fill: C.r, opacity: .9 }, s);
    el('rect', { x: 920, y: 310, width: 70, height: 26, fill: C.r, opacity: .35 }, s); text(s, 980, 370, '시간이 모자란다', 18, C.r, 900, 'end');
    text(s, 60, 440, '* 실제 산정 속도와 녹색 고정 시간은 지침 원문·현장 운영값으로 교체', 14, C.g, 500);
  }
  function drawSpeed() {
    const s = $('#speedSvg'); s.innerHTML = ''; s.setAttribute('viewBox', '0 0 1000 440');
    const vals = D.walking_speeds.map(w => w.value);
    const lo = Math.floor((Math.min(...vals) - .15) * 10) / 10, hi = Math.ceil((Math.max(...vals) + .15) * 10) / 10;
    const x = v => 80 + (v - lo) / (hi - lo) * 840;
    text(s, 40, 50, '보행속도 (m/s)', 26, C.k, 900);
    el('line', { x1: 80, y1: 300, x2: 920, y2: 300, stroke: C.k, 'stroke-width': 2 }, s);
    for (let v = lo; v <= hi + 1e-9; v += .2) { el('line', { x1: x(v), y1: 292, x2: x(v), y2: 308, stroke: C.k }, s); text(s, x(v), 334, v.toFixed(1), 15, C.g, 700, 'middle'); }
    const sorted = [...D.walking_speeds].sort((a, b) => b.value - a.value);
    sorted.forEach((w, i) => {
      const slow = w.value < 1, ly = i % 2 ? 210 : 150;
      const an = i === sorted.length - 1 ? 'end' : i === sorted.length - 2 ? 'start' : 'middle';
      const c = slow ? C.r : C.k;
      el('line', { x1: x(w.value), y1: ly + 12, x2: x(w.value), y2: 288, stroke: c, 'stroke-dasharray': '4 4' }, s);
      el('circle', { cx: x(w.value), cy: 300, r: 13, fill: c }, s);
      text(s, x(w.value), ly, `${w.label} ${w.value}`, 19, c, 900, an);
    });
    text(s, 80, 400, `${D.walking_speeds_source}. 개인의 능력을 이 값으로 규정하지 않는다.`, 14, C.g, 500);
  }
  function drawTurn() {
    const s = $('#turnSvg'); s.innerHTML = '';
    el('rect', { width: 640, height: 360, fill: C.road }, s);
    for (const [x, y] of [[0, 0], [420, 0], [0, 240], [420, 240]]) el('rect', { x, y, width: 220, height: 120, fill: C.side }, s);
    for (let i = 0; i < 7; i++) el('rect', { x: 228, y: 128 + i * 16, width: 184, height: 8, fill: C.p, opacity: .85 }, s);
    el('path', { d: 'M300,360 L300,280 Q300,180 400,178 L640,178', stroke: C.r, 'stroke-width': 7, fill: 'none' }, s);
    const car = el('g', { transform: 'translate(300,320)' }, s);
    el('rect', { x: -16, y: -26, width: 32, height: 52, rx: 8, fill: C.y }, car);
    elder(s, 350, 232, 1.4, C.p);
    el('circle', { cx: 362, cy: 184, r: 22, fill: 'none', stroke: C.y, 'stroke-width': 5 }, s);
    text(s, 400, 120, '충돌 지점', 22, C.y, 900);
  }
  function drawPict() {
    const n = Math.round(D.crossing_share.value);
    $('#pict').innerHTML = Array.from({ length: 100 }, (_, i) => `<i class="${i < n ? 'on' : ''}"></i>`).join('');
  }

  /* ---------- 3부 지도 ---------- */
  const map = { vb: null, target: null, mode: 'zones', layers: {} };
  const BOUNDS = { minLng: 126.76, maxLng: 127.19, minLat: 37.42, maxLat: 37.705 };
  const KX = Math.cos(37.56 * Math.PI / 180);
  const W0 = (BOUNDS.maxLng - BOUNDS.minLng) * KX * 2000, H0 = (BOUNDS.maxLat - BOUNDS.minLat) * 2000;
  const proj = (lng, lat) => [(lng - BOUNDS.minLng) * KX * 2000, (BOUNDS.maxLat - lat) * 2000];
  function drawMap() {
    const s = $('#mapSvg'); s.innerHTML = '';
    s.setAttribute('preserveAspectRatio', 'xMidYMid meet');
    const L = map.layers;
    L.gu = el('g', {}, s);
    for (const g of D.districts) el('path', { d: 'M' + g.ring.map(c => proj(...c).map(v => v.toFixed(1)).join(',')).join('L') + 'Z', fill: C.side, stroke: C.p, 'stroke-width': 2, 'vector-effect': 'non-scaling-stroke' }, L.gu);
    L.zonePoly = el('g', {}, s);
    for (const z of D.zone_polygons) el('path', { d: 'M' + z.ring.map(c => proj(...c).map(v => v.toFixed(1)).join(',')).join('L') + 'Z', fill: C.t, opacity: .85 }, L.zonePoly);
    L.zonePt = el('g', {}, s);
    for (const z of D.zones) { const [x, y] = proj(z.lng, z.lat); el('circle', { cx: x, cy: y, r: 3.2, fill: C.t, 'data-r': 3.2 }, L.zonePt); }
    L.hot = el('g', { style: 'transition:opacity .5s' }, s);
    L.ring = el('g', { style: 'transition:opacity .5s' }, s);
    for (const h of D.hotspots) {
      const [x, y] = proj(h.lng, h.lat);
      el('circle', { cx: x, cy: y, r: 5.5, fill: C.r, 'data-r': 5.5, 'data-repeat': h.streak >= 3 ? 1 : 0 }, L.hot);
      if (h.streak >= 3) el('circle', { cx: x, cy: y, r: 11, fill: 'none', stroke: h.overlap ? C.t : C.k, 'stroke-width': 2.4, 'data-r': 11, 'data-sw': 2.4 }, L.ring);
    }
    L.zoom = el('g', { opacity: 0, style: 'transition:opacity .5s' }, s);
    const [ax, ay] = proj(D.anchor.lng, D.anchor.lat);
    // 가장 가까운 보호구역 경계 꼭짓점까지 선을 긋는다(표시용, 거리 값은 40번 자료)
    let best = null;
    for (const z of D.zone_polygons) for (const c of z.ring) { const [x, y] = proj(...c); const d = Math.hypot(x - ax, y - ay); if (!best || d < best.d) best = { x, y, d }; }
    if (best) el('line', { x1: ax, y1: ay, x2: best.x, y2: best.y, stroke: C.k, 'stroke-width': 2, 'stroke-dasharray': '5 4', 'vector-effect': 'non-scaling-stroke' }, L.zoom);
    el('circle', { cx: ax, cy: ay, r: 9, fill: C.y, stroke: C.k, 'stroke-width': 3, 'data-r': 9, 'data-sw': 3 }, L.zoom);
    map.label = text(L.zoom, ax + 14, ay - 14, D.anchor.name, 18, C.k, 900);
    map.full = [0, 0, W0, H0];
    const span = 34;
    map.zoomVb = [ax - span * 1.6, ay - span, span * 3.2, span * 2];
    setVb(map.full);
    $('#mapLegend').innerHTML = `<span><i style="background:${C.t}"></i>노인보호구역</span><span><i style="background:${C.r};border-radius:50%"></i>고령 보행사고 다발지역(2025)</span><span><i style="border:2px solid ${C.k};border-radius:50%"></i>3년 이상 연속</span>`;
  }
  function setVb(vb) {
    map.vb = vb;
    const s = $('#mapSvg'); s.setAttribute('viewBox', vb.map(v => v.toFixed(2)).join(' '));
    const k = vb[2] / W0; // 확대할수록 점이 커지지 않게
    $$('[data-r]', s).forEach(c => c.setAttribute('r', c.dataset.r * k * 1.6));
    $$('[data-sw]', s).forEach(c => c.setAttribute('stroke-width', c.dataset.sw * k * 1.6));
    if (map.label) { map.label.setAttribute('font-size', 18 * k * 1.6); }
  }
  function animateVb(to) {
    const from = map.vb.slice(); const t0 = performance.now(); const dur = reduce ? 0 : 900;
    const step = now => {
      const p = dur ? Math.min(1, (now - t0) / dur) : 1; const e = p < .5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;
      setVb(from.map((v, i) => v + (to[i] - v) * e));
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }
  function setMapMode(mode) {
    if (map.mode === mode) return; map.mode = mode;
    const L = map.layers;
    L.hot.style.opacity = mode === 'zones' ? 0 : 1;
    L.ring.style.opacity = mode === 'repeat' || mode === 'zoom' ? 1 : 0;
    $$('circle', L.hot).forEach(c => c.setAttribute('opacity', mode === 'repeat' && c.dataset.repeat === '0' ? .25 : 1));
    L.zoom.style.opacity = mode === 'zoom' ? 1 : 0;
    animateVb(mode === 'zoom' ? map.zoomVb : map.full);
  }

  /* ---------- 3·4부 도식 ---------- */
  function drawTypeBars() {
    const types = D.facility_types;
    const cols = [C.t, C.y, C.g, C.r, '#cfc7b6', '#8f877a', '#bfb7a6'];
    $('#typeBars').innerHTML = types.map((r, i) => `<div style="flex:${r.zones};background:${cols[i % cols.length]}" title="${r.type} ${r.zones}곳 (${r.percent}%)"><span>${r.percent > 7 ? `${r.type} ${r.zones}` : ''}</span></div>`).join('');
  }
  function box(s, x, y, w, h, fill, label, color, dash) {
    el('rect', { x, y, width: w, height: h, fill, stroke: dash ? C.k : 'none', 'stroke-dasharray': dash ? '6 4' : 'none', 'stroke-width': 2 }, s);
    label.split('\n').forEach((l, i, a) => text(s, x + w / 2, y + h / 2 + 7 + (i - (a.length - 1) / 2) * 24, l, 19, color, 900, 'middle'));
  }
  function arrow(s, x1, y1, x2, y2, dash) {
    el('line', { x1, y1, x2, y2, stroke: C.k, 'stroke-width': 3, 'stroke-dasharray': dash ? '6 5' : 'none' }, s);
    const a = Math.atan2(y2 - y1, x2 - x1);
    el('path', { d: `M${x2},${y2} L${x2 - 12 * Math.cos(a - .45)},${y2 - 12 * Math.sin(a - .45)} L${x2 - 12 * Math.cos(a + .45)},${y2 - 12 * Math.sin(a + .45)}Z`, fill: C.k }, s);
  }
  function drawPath() {
    const s = $('#pathSvg'); s.innerHTML = '';
    box(s, 20, 50, 190, 70, C.t, '시설 신청', '#fff');
    box(s, 20, 220, 190, 70, C.side, '행정 직접 지정', C.k, true);
    box(s, 280, 135, 150, 80, C.k, '지자체 검토', C.y);
    box(s, 480, 135, 140, 80, C.y, '지정', C.k);
    arrow(s, 210, 85, 278, 160); arrow(s, 210, 255, 278, 195, true); arrow(s, 430, 175, 478, 175);
    text(s, 20, 335, '사고 기록은 어디에서 반영되나?', 18, C.r, 900);
  }
  function drawFlow() {
    const s = $('#flowSvg'); s.innerHTML = '';
    text(s, 20, 40, '지금', 18, C.g, 900);
    box(s, 20, 55, 260, 70, C.t, '시설 신청', '#fff'); arrow(s, 280, 90, 350, 90); box(s, 352, 55, 268, 70, C.y, '보호구역 지정', C.k);
    text(s, 20, 175, '제안', 18, C.r, 900);
    box(s, 20, 190, 180, 80, C.t, '시설 신청', '#fff'); arrow(s, 200, 230, 226, 230);
    box(s, 228, 190, 200, 80, C.r, '3년 연속\n다발지역 검토', '#fff'); arrow(s, 428, 230, 452, 230);
    box(s, 454, 190, 166, 80, C.y, '지정·개선', C.k);
  }
  function drawCycle() {
    const s = $('#cycleSvg'); s.innerHTML = '';
    el('circle', { cx: 320, cy: 190, r: 120, fill: 'none', stroke: C.k, 'stroke-width': 4, 'stroke-dasharray': '16 10' }, s);
    [['다발지역 선정', -90, C.r, '#fff'], ['현장 진단·조치', 30, C.y, C.k], ['효과 재평가·공개', 150, C.t, '#fff']].forEach(([l, a, f, c]) => {
      const x = 320 + 120 * Math.cos(a * Math.PI / 180), y = 190 + 120 * Math.sin(a * Math.PI / 180);
      box(s, x - 105, y - 28, 210, 56, f, l, c);
    });
    el('line', { x1: 410, y1: 300, x2: 450, y2: 260, stroke: C.r, 'stroke-width': 8 }, s);
    el('line', { x1: 410, y1: 260, x2: 450, y2: 300, stroke: C.r, 'stroke-width': 8 }, s);
  }

  /* ---------- 횡단 시뮬레이터 ---------- */
  class Crossing {
    constructor(root, mode, cr) {
      this.root = root; this.mode = mode; this.cr = cr;
      this.cap = mode === 'A' ? cr.speed_go_value : cr.speed_return_value; this.cart = mode !== 'A';
      this.dist = cr.distance_m; this.green = cr.green_s; this.timeScale = cr.time_scale; // 화면 1초 = 가상 time_scale초
      this.opts = new Set();
      this.build(); this.reset();
    }
    build() {
      const s = el('svg', { viewBox: '0 0 1000 380', role: 'img', 'aria-label': `${this.dist}m 횡단보도를 건너는 모의 화면` });
      this.root.appendChild(s); this.svg = s;
      el('rect', { width: 1000, height: 380, fill: '#1c1c1b' }, s);
      for (let x = 0, i = 0; x < 1000; i++) { const w = 50 + (i * 37) % 60, h = 80 + (i * 53) % 140; el('rect', { x, y: 270 - h, width: w - 4, height: h, fill: '#262624' }, s); x += w; }
      el('rect', { x: 0, y: 270, width: 1000, height: 110, fill: '#2f2f2c' }, s);
      this.X0 = 130; this.X1 = 870;
      el('rect', { x: 0, y: 300, width: this.X0, height: 80, fill: C.side }, s);
      el('rect', { x: this.X1, y: 300, width: 1000 - this.X1, height: 80, fill: C.side }, s);
      for (let i = 0; i < 15; i++) el('rect', { x: this.X0 + 8 + i * 49.5, y: 300, width: 26, height: 22, fill: C.p, opacity: .85 }, s);
      text(s, this.X0, 350, '0m', 16, C.g, 700); text(s, this.X1, 350, `${this.dist}m`, 16, C.g, 700, 'end');
      this.island = el('g', { opacity: 0 }, s);
      el('rect', { x: (this.X0 + this.X1) / 2 - 40, y: 286, width: 80, height: 18, rx: 4, fill: C.t }, this.island);
      text(this.island, (this.X0 + this.X1) / 2, 360, '보행섬', 18, C.t, 900, 'middle');
      this.car = el('g', {}, s); sideCar(this.car, 0, 0, 130, 56, '#111');
      this.carShade = el('rect', { x: 0, y: -56, width: 130, height: 34, fill: C.r, opacity: 0 }, this.car);
      // 신호등·시계
      el('rect', { x: 30, y: 40, width: 70, height: 130, rx: 10, fill: '#111', stroke: '#444' }, s);
      this.lr = el('circle', { cx: 65, cy: 78, r: 22 }, s); this.lg = el('circle', { cx: 65, cy: 134, r: 22 }, s);
      this.clock = text(s, 65, 212, String(this.green), 34, C.y, 900, 'middle');
      text(s, 65, 236, '초', 14, C.g, 700, 'middle');
      this.walkG = el('g', {}, s);
      this.bracket = el('g', { opacity: 0 }, s);
      this.bLine = el('line', { y1: 210, y2: 210, x2: this.X1, stroke: C.r, 'stroke-width': 4 }, this.bracket);
      this.bL = el('line', { y1: 196, y2: 224, stroke: C.r, 'stroke-width': 4 }, this.bracket);
      el('line', { x1: this.X1, x2: this.X1, y1: 196, y2: 224, stroke: C.r, 'stroke-width': 4 }, this.bracket);
      this.bText = text(this.bracket, 0, 186, '', 34, C.r, 900, 'middle');
      this.lpiTag = text(s, 500, 60, '', 22, C.y, 900, 'middle');
      // 조작부
      const bar = document.createElement('div'); bar.className = 'sim-bar'; this.root.appendChild(bar);
      if (this.mode !== 'C') {
        this.tapBtn = Object.assign(document.createElement('button'), { className: 'tap', type: 'button', textContent: '걸음 재촉하기 ▶' });
        this.tapBtn.setAttribute('aria-describedby', 'tapHelp' + this.mode);
        bar.appendChild(this.tapBtn);
        this.tapBtn.addEventListener('pointerdown', e => { e.preventDefault(); this.tap(); });
        this.tapBtn.addEventListener('keydown', e => { if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); this.tap(); } });
        this.autoBtn = Object.assign(document.createElement('button'), { className: 'ghost', type: 'button', textContent: '자동으로 보기' });
        this.autoBtn.addEventListener('click', () => { this.auto = true; this.start(); });
        bar.appendChild(this.autoBtn);
      } else {
        this.playBtn = Object.assign(document.createElement('button'), { className: 'tap', type: 'button', textContent: '다시 건너기 ▶' });
        this.playBtn.addEventListener('click', () => { this.reset(); this.auto = true; this.start(); });
        bar.appendChild(this.playBtn);
      }
      this.resetBtn = Object.assign(document.createElement('button'), { className: 'ghost', type: 'button', textContent: '처음부터' });
      this.resetBtn.addEventListener('click', () => this.reset());
      bar.appendChild(this.resetBtn);
      this.msg = document.createElement('p'); this.msg.className = 'msg'; this.msg.setAttribute('aria-live', 'polite'); this.msg.id = 'tapHelp' + this.mode;
      bar.appendChild(this.msg);
    }
    setOpts(set) { this.opts = set; this.island.setAttribute('opacity', set.has('island') ? 1 : 0); this.reset(); }
    reset() {
      cancelAnimationFrame(this.raf);
      this.pos = 0; this.t = 0; this.effort = 0; this.running = false; this.done = false; this.locked = false; this.auto = false;
      this.phase = 1; this.waitUntil = 0; this.carX = 0; this.endedOnce = false; this.leftAtRed = null;
      this.signal = this.green + (this.opts.has('extend') ? this.cr.extend_s : 0);
      this.segment = this.opts.has('island') ? this.cr.island_segment_m : this.dist;
      if (this.tapBtn) { this.tapBtn.disabled = false; this.autoBtn.disabled = false; }
      this.msg.textContent = this.mode === 'C' ? '조건을 고르고 "다시 건너기"를 누르세요.' : '버튼(또는 스페이스바)을 빠르게 눌러 걸음을 재촉하세요.';
      this.lpiTag.textContent = '';
      if (this.mode === 'B') { const a = $('#afterB'); if (a) a.hidden = true; }
      this.render();
    }
    tap() {
      if (this.locked || this.done) return;
      if (!this.running) this.start();
      this.effort = Math.min(1, this.effort + .22);
    }
    start() {
      if (this.running) return;
      this.running = true; this.last = performance.now();
      if (this.autoBtn) this.autoBtn.disabled = true;
      const loop = now => {
        const dt = Math.min(.05, (now - this.last) / 1000); this.last = now;
        this.step(dt);
        this.render();
        if (this.running) this.raf = requestAnimationFrame(loop);
      };
      this.raf = requestAnimationFrame(loop);
    }
    speed() {
      if (this.auto) return this.cap;
      return this.cap * (.25 + .75 * this.effort);
    }
    step(dtReal) {
      const dt = dtReal * this.timeScale;
      if (this.waitUntil) { // 보행섬 대기
        if (performance.now() < this.waitUntil) return;
        this.waitUntil = 0; this.t = 0; this.phase = 2;
        this.msg.textContent = `다음 신호. 남은 ${this.dist - this.segment}m를 건넌다.`;
      }
      this.t += dt;
      if (!this.auto) this.effort = Math.max(0, this.effort - .9 * dtReal);
      const red = this.t >= this.signal;
      // LPI: 차량은 보행 신호 3초 뒤 출발
      if (this.mode === 'C' && this.opts.has('lpi')) this.lpiTag.textContent = this.t < this.cr.lpi_s ? '보행자 먼저 출발 · 차량 대기' : '차량 출발 · 보행자는 이미 횡단보도 안';
      if (!red) {
        this.pos = Math.min(this.dist, this.pos + this.speed() * dt);
        const segEnd = this.phase === 1 ? this.segment : this.dist;
        if (this.segment < this.dist && this.phase === 1 && this.pos >= segEnd) {
          this.pos = segEnd; this.waitUntil = performance.now() + 1400;
          this.msg.textContent = `보행섬 도착 (${(segEnd / this.cap).toFixed(1)}초). 안전하게 다음 신호를 기다린다.`;
          return;
        }
        if (this.pos >= this.dist) return this.finish(true);
        return;
      }
      // 신호 종료
      const left = this.dist - this.pos;
      if (this.mode === 'A') {
        if (!this.endedOnce) { this.endedOnce = true; this.leftAtRed = left; this.auto = true; }
        this.msg.textContent = `신호가 끝났다. ${this.leftAtRed.toFixed(1)}m가 남았다. 남은 거리는 운전자의 양보에 맡겨진다.`;
        this.pos = Math.min(this.dist, this.pos + this.cap * .9 * dt);
        if (this.pos >= this.dist) { this.running = false; this.done = true; this.endedOnce = false; }
        return;
      }
      this.leftAtRed = left; this.finish(false);
    }
    finish(ok) {
      this.running = false; this.done = true;
      if (this.tapBtn) this.tapBtn.disabled = true;
      if (ok) {
        const parts = [];
        if (this.opts.has('extend')) parts.push(`신호 ${this.cr.extend_s}초 연장`);
        if (this.opts.has('island')) parts.push('보행섬');
        if (this.opts.has('lpi')) parts.push('보행자 우선 출발');
        this.msg.textContent = `끝까지 건넜다${parts.length ? ' · ' + parts.join(' + ') : ''}.`;
      } else {
        this.locked = true;
        const tip = this.mode === 'C'
          ? (this.opts.has('extend') && !this.opts.has('island') ? ` ${this.cr.extend_s}초를 더해도 모자란다. 시간만으로는 닿지 않는 걸음이 있다.` : this.opts.has('lpi') && !this.opts.has('island') ? ' 우선 출발은 회전 차량을 피하게 하지만 거리를 줄이지는 않는다.' : '')
          : ' 입력이 끝났다.';
        this.msg.textContent = `신호가 끝났다. 아직 길 위에 ${this.leftAtRed.toFixed(1)}m가 남았다.${tip}`;
        if (this.mode === 'B') { const a = $('#afterB'); if (a) a.hidden = false; }
      }
      this.render();
    }
    render() {
      const sig = Math.max(0, this.signal - this.t);
      const red = this.t >= this.signal && !this.waitUntil;
      const flash = !red && sig < this.signal * .6;
      this.lr.setAttribute('fill', red ? C.r : '#333');
      this.lg.setAttribute('fill', red ? '#333' : '#4caf50');
      this.lg.setAttribute('opacity', flash && Math.floor(performance.now() / 300) % 2 ? .25 : 1);
      this.clock.textContent = this.waitUntil ? '–' : Math.ceil(sig);
      const x = this.X0 + (this.pos / this.dist) * (this.X1 - this.X0);
      this.walkG.innerHTML = ''; elder(this.walkG, x, 300, 2.6, C.y, { cart: this.cart });
      const showB = this.done && !(this.dist - this.pos < .05) || (this.mode === 'A' && this.endedOnce);
      this.bracket.setAttribute('opacity', showB ? 1 : 0);
      if (showB) {
        const x1 = x + (this.cart ? 66 : 38);
        this.bLine.setAttribute('x1', x1); this.bL.setAttribute('x1', x1); this.bL.setAttribute('x2', x1);
        this.bText.setAttribute('x', Math.min((x1 + this.X1) / 2, 820));
        this.bText.textContent = `${(this.leftAtRed ?? this.dist - this.pos).toFixed(1)}m 남음`;
      }
      // 차량: 오른쪽 차로에서 대기, 신호가 바뀌면 조금 다가온다(충돌 장면은 그리지 않는다)
      const carX = red ? 900 : 930;
      this.car.setAttribute('transform', `translate(${carX},290)`);
      this.carShade.setAttribute('opacity', red && this.mode === 'B' ? .35 : 0);
    }
  }

  function initSims() {
    const sims = {};
    $$('.sim').forEach(n => { sims[n.dataset.sim] = new Crossing(n, n.dataset.sim, D.crossing); });
    const opts = $('#optionsC');
    if (opts && sims.C) opts.addEventListener('change', () => sims.C.setOpts(new Set($$('input:checked', opts).map(i => i.value))));
  }

  /* ---------- 스크롤 컨트롤러 ---------- */
  function initScrolly() {
    const active = new Map();
    const activate = step => {
      const sec = step.closest('.scrolly');
      const id = step.dataset.scene;
      $$('.scene', sec).forEach(s => s.classList.toggle('on', s.dataset.scene === id));
      active.set(sec, step);
      // 장면별 상태
      if (step.dataset.night) night.forklift && night.forklift.setAttribute('opacity', step.dataset.night === '2' ? 1 : 0);
      if (step.dataset.hl != null) drawMatrix(+step.dataset.hl);
      if (step.dataset.map) setMapMode(step.dataset.map);
      if (sec.dataset.stage === 'prologue') {
        const mode = step.dataset.rv;
        $('#counter').classList.toggle('on', mode === 'count' || mode === 'total');
        if (mode === 'total') setCounter(series.years.length - 1);
        if (mode === 'intro') setCounter(0);
      }
      const rvOn = (sec.dataset.stage === 'prologue' && id === 'rv') || sec.dataset.stage === 'epilogue';
      rvs.forEach((it, k) => {
        const on = rvOn && ((k === 0) === (sec.dataset.stage === 'prologue'));
        if (on && !it.active && it.ready) { try { it.rv.relayout(); } catch (e) { /* 무시 */ } }
        it.active = on;
      });
    };
    const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) activate(e.target); }), { rootMargin: '-45% 0px -45% 0px' });
    $$('.step').forEach(s => io.observe(s));
    // 첫 화면은 첫 글 카드가 가리키는 장면으로 시작한다(프롤로그 타이틀은 검은 화면)
    $$('.scrolly').forEach(sec => {
      const step = $('.step', sec), id = step && step.dataset.scene;
      const first = (id && $(`.scene[data-scene="${id}"]`, sec)) || $('.scene', sec);
      if (first) first.classList.add('on');
    });
    // 카운트 단계: 스크롤 위치를 연도로 바꾼다
    const countStep = $('.step[data-rv="count"]');
    addEventListener('scroll', () => {
      if (!countStep || !series.years.length) return;
      const r = countStep.getBoundingClientRect();
      if (r.top > innerHeight * .5 || r.bottom < innerHeight * .5) return;
      const p = Math.min(.999, Math.max(0, (innerHeight * .5 - r.top) / r.height));
      setCounter(Math.floor(p * series.years.length));
    }, { passive: true });
  }

  /* ---------- 시작 ---------- */
  drawWalker(); drawSignal(); drawTurn(); drawPath(); drawFlow(); drawCycle();
  fetch(`${API}/api/feature/elder-road`).then(r => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); }).then(data => {
    D = data;
    bindNumbers(); setCounter(0); drawNight(D.case_2021);
    drawMatrix(0); drawUnits(); drawKpi(); drawTimeline(); drawSpeed(); drawPict(); drawMap(); drawTypeBars();
    initSims(); initScrolly(); initRoadviews();
  }).catch(err => {
    console.error('특집 자료(API) 로드 실패', err);
    initScrolly();
    rvFail('통계 API에 연결하지 못함');
    $$('.sim').forEach(n => { n.innerHTML = '<p class="small" style="padding:1rem;color:#A39B8D">통계 API에 연결하지 못해 시뮬레이터를 표시할 수 없습니다.</p>'; });
  });
})();
