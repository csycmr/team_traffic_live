const headerVideo = document.querySelector(".traffic-background-video");
const headerMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

const backgroundToggles = document.querySelectorAll('.background-video-toggle');
const backgroundPreference = 'seoul-traffic-background-video';
let backgroundChoice;
try {
  const saved = localStorage.getItem(backgroundPreference);
  if (saved === 'on' || saved === 'off') backgroundChoice = saved;
} catch {
  // Keep the setting for the current page when storage is unavailable.
}

function backgroundVideoEnabled() {
  return Boolean(headerVideo.dataset.src) && (backgroundChoice ? backgroundChoice === 'on' : !headerMotion.matches);
}

function syncHeaderVideo() {
  const enabled = backgroundVideoEnabled();
  document.body.classList.toggle('background-video-off', !enabled);
  for (const button of backgroundToggles) {
    button.setAttribute('aria-pressed', String(enabled));
    button.firstElementChild.textContent = headerVideo.dataset.src ? (enabled ? '배경 영상 켜짐' : '배경 영상 꺼짐') : '배경 영상 확인 중';
    button.disabled = !headerVideo.dataset.src;
  }
  headerVideo.hidden = !enabled;
  if (!enabled) {
    headerVideo.pause();
    return;
  }
  if (!headerVideo.getAttribute('src')) headerVideo.src = headerVideo.dataset.src;
  headerVideo.play().catch(() => {});
}

for (const button of backgroundToggles) {
  button.addEventListener('click', () => {
    backgroundChoice = backgroundVideoEnabled() ? 'off' : 'on';
    try {
      localStorage.setItem(backgroundPreference, backgroundChoice);
    } catch {
      // The toggle still works for the current page.
    }
    syncHeaderVideo();
  });
}
headerMotion.addEventListener('change', syncHeaderVideo);
syncHeaderVideo();

const byId = id => document.getElementById(id);
const clockFormat = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Asia/Seoul', hour: '2-digit', minute: '2-digit', second: '2-digit'
});
const timeNow = () => clockFormat.format(new Date());
const citydataRefreshMs = 5_000;
let citydataTick = 0;
let lastIncidentSnapshot;
let citydataPaused = false;
let citydataReceived = false;
let citydataRequest;
let citydataGeneration = 0;
const citydataPlace = byId('citydata-place');

function incidentElement(incident) {
  const article = document.createElement('article');
  article.className = 'feed-row';
  const meta = document.createElement('div');
  meta.className = 'feed-meta';
  const tag = document.createElement('span');
  tag.className = 'tag alert';
  tag.textContent = incident.subtype || incident.type || '사고·통제';
  const time = document.createElement('time');
  time.className = 'muted';
  time.textContent = incident.occurredAt || '시각 정보 없음';
  meta.append(tag, time);

  const description = document.createElement('p');
  description.className = 'citydata-typewriter';
  const fullText = document.createElement('span');
  fullText.className = 'citydata-type-source';
  fullText.textContent = incident.detail || '상세 정보 없음';
  const typedText = document.createElement('span');
  typedText.setAttribute('aria-hidden', 'true');
  typedText.textContent = fullText.textContent;
  description.append(fullText, typedText);
  article.append(meta, description);
  return article;
}

function renderSlowRoads(segments, total) {
  const container = byId('slow-roads-list');
  const previousScroll = container.scrollTop; // 5초마다 다시 그려도 읽던 위치를 유지한다.
  if (!segments?.length) {
    const message = document.createElement('p');
    message.className = 'muted';
    message.textContent = Array.isArray(segments) ? '현재 서행·정체 구간 없음' : '구간 정보 없음';
    container.replaceChildren(message);
    return;
  }

  const list = document.createElement('ul');
  for (const segment of segments) {
    const row = document.createElement('li');
    const status = document.createElement('strong');
    status.className = segment.status === '정체' ? 'tag alert' : 'tag notice';
    status.textContent = segment.status;
    const direction = [segment.start, segment.end].filter(Boolean).join(' → ');
    const speed = Number.isFinite(segment.speedKmh) ? `${segment.speedKmh} km/h` : '';
    row.append(status, ' ' + [segment.name, direction, speed].filter(Boolean).join(' · '));
    list.append(row);
  }
  container.replaceChildren(list);
  container.scrollTop = previousScroll;
  if (Number.isFinite(total) && total > segments.length) {
    const more = document.createElement('p');
    more.className = 'muted';
    more.textContent = `외 ${(total - segments.length).toLocaleString('ko-KR')}곳`;
    container.append(more);
  }
}

function renderCitydataMetrics(data) {
  renderSlowRoads(data.traffic?.slowSegments, data.traffic?.slowSegmentCount);
  const { traffic, weather, incidents, crowd } = data;
  byId('crowd-status').textContent = crowd?.status || '정보 없음';
  byId('crowd-estimate').textContent =
    Number.isFinite(crowd?.minPeople) && Number.isFinite(crowd?.maxPeople)
      ? `추정 ${crowd.minPeople.toLocaleString('ko-KR')}~${crowd.maxPeople.toLocaleString('ko-KR')}명`
      : '';
  byId('crowd-card').title = crowd?.updatedAt ? `인파 기준 ${crowd.updatedAt}` : '';
  byId('flow').textContent = traffic?.status || '정보 없음';
  countCitydata(byId('speed'), traffic?.averageSpeedKmh);
  byId('updated').textContent = traffic?.updatedAt ? `소통 기준 ${traffic.updatedAt}` : '';
  countCitydata(byId('weather-temperature'), weather?.temperatureC, '°C');
  const conditions = [];
  if (Number.isFinite(weather?.humidityPercent)) conditions.push(`습도 ${weather.humidityPercent}%`);
  if (weather?.precipitationType) conditions.push(`강수 ${weather.precipitationType}`);
  byId('weather-detail').textContent = conditions.join(' · ') || '정보 없음';
  countCitydata(byId('incident-count'), Array.isArray(incidents) ? incidents.length : null);
}

const citydataMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

function animateCitydata(duration, render) {
  if (citydataMotion.matches) {
    render(1);
    return;
  }
  const generation = citydataGeneration;
  const start = performance.now();
  render(0);
  function step(now) {
    if (generation !== citydataGeneration) return;
    const progress = Math.max(0, Math.min((now - start) / duration, 1));
    render(progress);
    if (progress < 1) requestAnimationFrame(step);
  }
  requestAnimationFrame(step);
}

function countCitydata(element, value, suffix = '') {
  if (!Number.isFinite(value)) {
    element.textContent = '—';
    return;
  }
  const decimals = Number.isInteger(value) ? 0 : 1;
  animateCitydata(750, progress => {
    const count = progress === 0 ? 0 : value * (1 - (1 - progress) ** 3);
    element.textContent = count.toFixed(decimals) + suffix;
  });
}

function pulseCitydata(element) {
  if (citydataMotion.matches) return;
  element.animate(
    [{ filter: 'brightness(1.5)' }, { filter: 'brightness(1)' }],
    { duration: 550, easing: 'ease-out' },
  );
}

function typeCitydataIncidents() {
  for (const line of byId('incident-list').querySelectorAll('.citydata-typewriter')) {
    const characters = Array.from(line.firstElementChild.textContent);
    const typed = line.lastElementChild;
    animateCitydata(Math.min(1800, Math.max(400, characters.length * 23)), progress => {
      typed.textContent = characters.slice(0, Math.floor(progress * characters.length)).join('');
    });
  }
}

function renderCitydataIncidents(incidents) {
  const snapshot = JSON.stringify(incidents ?? null);
  if (snapshot === lastIncidentSnapshot) return;
  lastIncidentSnapshot = snapshot;

  if (incidents?.length) {
    byId('incident-list').replaceChildren(...incidents.map(incidentElement));
  } else {
    const message = document.createElement('p');
    message.className = 'muted';
    message.textContent = Array.isArray(incidents) ? '현재 사고·통제 알림이 없습니다.' : '사고·통제 정보 없음';
    byId('incident-list').replaceChildren(message);
  }
}

async function refreshCitydata({ includeIncidents = true, manual = false } = {}) {
  if ((!manual && citydataPaused) || citydataRequest) return;
  const place = citydataPlace.value;
  const controller = new AbortController();
  citydataRequest = controller;
  try {
    const response = await fetch('./api/citydata?' + new URLSearchParams({ place }), { signal: controller.signal });
    if (!response.ok) throw new Error('Citydata is unavailable');
    const data = await response.json();
    if (data.area?.place !== place) throw new Error('Unexpected Citydata area');
    if (controller.signal.aborted) return;
    renderCitydataMetrics(data);
    pulseCitydata(byId('board'));
    pulseCitydata(byId('weather-temperature').closest('.weather'));
    if (includeIncidents || !citydataReceived) {
      renderCitydataIncidents(data.incidents);
      typeCitydataIncidents();
    }
    citydataReceived = true;
    byId('refresh-label').textContent = citydataPaused ? '갱신 일시정지' : '수치 5초 · 속보 10초';
  } catch {
    if (controller.signal.aborted) return;
    if (!citydataReceived) {
      renderCitydataMetrics({});
      renderCitydataIncidents(null);
    }
    byId('refresh-label').textContent = citydataReceived ? '갱신 실패 · 직전 자료 표시 중' : '실시간 정보 불러오기 실패';
  } finally {
    if (citydataRequest === controller) citydataRequest = null;
  }
}

citydataPlace.addEventListener('change', () => {
  citydataRequest?.abort();
  citydataRequest = null;
  citydataGeneration += 1;
  citydataTick = 0;
  citydataReceived = false;
  lastIncidentSnapshot = undefined;
  byId('citydata-weather-area').textContent = citydataPlace.selectedOptions[0].textContent + ' · 날씨';
  renderCitydataMetrics({});
  byId('incident-list').textContent = '사고·통제 정보를 불러오는 중';
  byId('refresh-label').textContent = '갱신 중';
  refreshCitydata({ manual: true });
});

byId('pause').addEventListener('click', event => {
  citydataPaused = !citydataPaused;
  event.currentTarget.setAttribute('aria-pressed', citydataPaused);
  event.currentTarget.textContent = citydataPaused ? '재개' : '일시정지';
  byId('refresh-label').textContent = citydataPaused ? '갱신 일시정지' : '갱신 중';
  if (citydataPaused) {
    citydataRequest?.abort();
    citydataRequest = null;
  } else {
    citydataTick = 0;
    refreshCitydata();
  }
});
setInterval(() => {
  if (citydataPaused) return;
  citydataTick += 1;
  refreshCitydata({ includeIncidents: citydataTick % 2 === 0 });
}, citydataRefreshMs);
refreshCitydata();
setInterval(() => byId('clock').textContent = timeNow() + ' KST', 1000);

const group = {
  traffic: ['도로 정체', '#54e0a7', ''],
  child: ['어린이', '#ffda76', '아'],
  elder: ['노인', '#c5a6ff', '노'],
  disabled: ['장애인', '#86ceb2', '장'],
  incident: ['사고다발', '#ff797d', '!'],
  camera: ['CCTV', '#87c9ff', '▣']
};
const points = [
  ['child', 233, 342, '마포구 어린이보호구역'],
  ['child', 652, 263, '동대문구 어린이보호구역'],
  ['child', 726, 573, '송파구 어린이보호구역'],
  ['elder', 342, 233, '서대문구 노인보호구역'],
  ['elder', 493, 284, '종로구 노인보호구역'],
  ['elder', 603, 550, '강남구 노인보호구역'],
  ['disabled', 349, 541, '동작구 장애인보호구역'],
  ['disabled', 696, 159, '중랑구 장애인보호구역'],
  ['incident', 406, 322, '중구 사고다발 지점'],
  ['incident', 675, 409, '광진구 사고다발 지점'],
  ['incident', 200, 472, '영등포구 사고다발 지점'],
  ['camera', 305, 408, '마포대교 북단 CCTV'],
  ['camera', 490, 451, '반포대교 남단 CCTV'],
  ['camera', 700, 473, '잠실대교 남단 CCTV'],
  ['camera', 571, 325, '동대문 일대 CCTV']
];
const districtLabels = [
  [322, 129, '은평구'], [530, 111, '성북구'], [691, 111, '중랑구'],
  [327, 204, '서대문구'], [445, 224, '종로구'], [568, 257, '동대문구'],
  [205, 315, '마포구'], [454, 302, '중구'], [612, 363, '성동구'],
  [424, 380, '용산구'], [721, 379, '광진구'], [188, 515, '영등포구'],
  [352, 504, '동작구'], [480, 592, '서초구'], [620, 509, '강남구'],
  [738, 526, '송파구'], [280, 599, '관악구'], [815, 406, '강동구']
];
const trafficRoads = [
  [[52, 346], [154, 381], [241, 423], [307, 401], [377, 379], [453, 414], [527, 434], [598, 410], [664, 350], [740, 368], [851, 382]],
  [[39, 452], [132, 475], [206, 498], [299, 478], [379, 448], [456, 469], [528, 507], [603, 499], [668, 455], [734, 453], [858, 484]],
  [[343, 76], [348, 151], [357, 217], [399, 268], [485, 277], [549, 306], [617, 308], [700, 316], [840, 294]],
  [[159, 596], [243, 546], [325, 542], [415, 545], [517, 566], [610, 586], [726, 573], [823, 534]],
  [[522, 173], [508, 240], [502, 316], [489, 376], [490, 451], [516, 520], [525, 633]],
  [[670, 153], [641, 239], [628, 297], [612, 363], [591, 440], [627, 509], [656, 627]]
];
const river = [[-30,371],[76,380],[154,417],[227,456],[278,452],[328,425],[391,413],[454,445],[505,468],[548,472],[601,448],[659,402],[697,391],[751,408],[823,423],[930,394]];
const map = byId('map');
const canvas = byId('basemap');
const ctx = canvas.getContext('2d');
const enabled = new Set();
const detail = byId('detail');
const camera = byId('camera-view');
const cameraCtx = camera.getContext('2d');
let cameraAnimation;
let zoom = 1;
let offset = [0, 0];

Object.entries(group).forEach(([key, [label, color]]) => {
  const button = document.createElement('button');
  button.type = 'button';
  button.setAttribute('aria-pressed', 'false');
  button.innerHTML = '<i class="dot" style="--dot:' + color + '"></i>' + label;
  button.addEventListener('click', () => {
    if (enabled.has(key)) enabled.delete(key);
    else enabled.add(key);
    button.setAttribute('aria-pressed', enabled.has(key));
    draw();
  });
  byId('layers').append(button);
});

function showPoint(type, title) {
  byId('detail-title').textContent = title;
  const descriptions = {
    child: '어린이 보행 안전 시설을 지도에서 확인하는 예시 지점이야.',
    elder: '고령 보행자 보호시설을 지도에서 확인하는 예시 지점이야.',
    disabled: '장애인 보행 안전 시설을 지도에서 확인하는 예시 지점이야.',
    incident: '과거 사고가 집중된 지점을 표시하는 예시야. 발생 건수와 공식 위치는 실제 자료 연결 후 확인할 수 있어.',
    camera: '시연용 CCTV 화면 · 차량 이동을 재현한 애니메이션'
  };
  byId('detail-text').textContent = descriptions[type];
  camera.hidden = type !== 'camera';
  detail.showModal();
  if (type === 'camera') {
    cancelAnimationFrame(cameraAnimation);
    cameraAnimation = requestAnimationFrame(drawCamera);
  }
}
const markers = points.map(([type, x, y, title]) => {
  const [, color, symbol] = group[type];
  const button = document.createElement('button');
  button.className = 'pin';
  button.type = 'button';
  button.style.setProperty('--marker', color);
  button.setAttribute('aria-label', title);
  button.title = title;
  button.textContent = symbol;
  button.addEventListener('click', () => showPoint(type, title));
  byId('pins').append(button);
  return {type, x, y, button};
});
detail.addEventListener('close', () => cancelAnimationFrame(cameraAnimation));

function drawCamera(time) {
  const c = cameraCtx;
  c.fillStyle = '#738691';
  c.fillRect(0, 0, 400, 195);
  c.fillStyle = '#35484c';
  c.fillRect(0, 64, 400, 135);
  c.fillStyle = '#29323a';
  c.beginPath();
  [[157, 62], [246, 62], [390, 195], [10, 195]].forEach(([x, y]) => c.lineTo(x, y));
  c.fill();
  c.strokeStyle = '#b5b3a0';
  c.setLineDash([6, 8]);
  [[178, 106], [199, 199], [224, 291]].forEach(([top, bottom]) => {
    c.beginPath();
    c.moveTo(top, 63);
    c.lineTo(bottom, 195);
    c.stroke();
  });
  c.setLineDash([]);
  for (let i = 0; i < 10; i++) {
    const progress = (time / (7200 + i * 93) + i * .227) % 1;
    const distance = i % 2 ? progress : 1 - progress;
    const y = 66 + distance ** 2 * 127;
    const lane = i % 4 - 1.5;
    const x = 200 + lane * (22 + distance * 64);
    const size = 4 + distance * 19;
    c.fillStyle = ['#bcd2db', '#a67d69', '#68839c'][i % 3];
    c.fillRect(x - size / 2, y - size * .6, size, size * .7);
    c.fillStyle = i % 2 ? '#f4e6b8' : '#ff8f8b';
    c.fillRect(x - size / 2, y, Math.max(1, size / 5), 2);
    c.fillRect(x + size / 3, y, Math.max(1, size / 5), 2);
  }
  c.fillStyle = '#101d27';
  c.fillRect(7, 7, 166, 22);
  c.fillStyle = '#fff';
  c.font = '11px monospace';
  c.fillText('CCTV DEMO  ' + timeNow(), 15, 22);
  cameraAnimation = requestAnimationFrame(drawCamera);
}

function line(route, color, width) {
  ctx.beginPath();
  route.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y));
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';
  ctx.stroke();
}
function landPatch(x, y, rx, ry, angle) {
  ctx.beginPath();
  ctx.ellipse(x, y, rx, ry, angle, 0, Math.PI * 2);
  ctx.fillStyle = '#1d3439';
  ctx.fill();
  ctx.strokeStyle = '#294448';
  ctx.lineWidth = 1;
  ctx.stroke();
}
function draw() {
  const w = map.clientWidth;
  const h = map.clientHeight;
  const ratio = window.devicePixelRatio || 1;
  const pixelWidth = Math.round(w * ratio);
  const pixelHeight = Math.round(h * ratio);
  if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
    canvas.width = pixelWidth;
    canvas.height = pixelHeight;
  }
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.fillStyle = '#172632';
  ctx.fillRect(0, 0, w, h);
  const scale = Math.min(w / 780, h / 630) * zoom;
  const left = (w - 900 * scale) / 2 + offset[0];
  const top = (h - 690 * scale) / 2 + offset[1];
  ctx.translate(left, top);
  ctx.scale(scale, scale);
  for (let i = -18; i < 51; i++) {
    const x = i * 27;
    line([[x - 80,-700],[x - 100,32],[x + 7,236],[x + 53,389],[x + 115,580],[x + 82,1400]], i % 4 === 0 ? '#354652' : '#293c48', i % 4 === 0 ? 2.6 : 1.25);
  }
  for (let i = -22; i < 53; i++) {
    const y = i * 27;
    line([[-700,y + 58],[100,y + 45],[285,y + 20],[455,y - 16],[619,y + 17],[813,y + 24],[1600,y - 30]], i % 4 === 0 ? '#364956' : '#2a3e4a', i % 4 === 0 ? 2.5 : 1.25);
  }
  [[332,64,96,34,.22],[445,145,64,33,-.32],[537,183,35,21,.6],[758,270,44,25,.6],[420,348,42,21,.5],[320,648,93,38,-.29],[649,633,75,28,.24],[781,567,33,17,-.55]].forEach(args => landPatch(...args));
  line(river, '#274758', 47);
  line(river, '#254e63', 41);
  line(river, '#2a576a', 30);
  ctx.fillStyle = '#9bbdca';
  ctx.font = 'italic 14px system-ui';
  ctx.fillText('한강', 555, 472);
  trafficRoads.forEach(route => line(route, '#597081', 5));
  if (enabled.has('traffic')) {
    const colors = ['#54e0a7', '#f2c463', '#fb696b'];
    trafficRoads.forEach((route, roadIndex) => {
      route.slice(1).forEach((point, i) => {
        const phase = (i + roadIndex * 2) % 7;
        line([route[i], point], colors[phase < 3 ? 0 : phase < 5 ? 1 : 2], roadIndex < 2 ? 3.6 : 2.6);
      });
    });
  }
  ctx.font = '600 13px system-ui';
  ctx.textAlign = 'center';
  districtLabels.forEach(([x, y, name]) => {
    ctx.strokeStyle = '#172632';
    ctx.lineWidth = 3;
    ctx.strokeText(name, x, y);
    ctx.fillStyle = '#bacbd7';
    ctx.fillText(name, x, y);
  });
  ctx.textAlign = 'start';
  markers.forEach(({type, x, y, button}) => {
    const px = left + x * scale;
    const py = top + y * scale;
    button.hidden = !enabled.has(type) || px < 13 || px > w - 13 || py < 82 || py > h - 62;
    button.style.display = button.hidden ? 'none' : '';
    button.style.left = px + 'px';
    button.style.top = py + 'px';
  });
}

byId('zoom-in').addEventListener('click', () => { zoom = Math.min(2.5, zoom * 1.25); draw(); });
byId('zoom-out').addEventListener('click', () => { zoom = Math.max(1 / 1.25, zoom / 1.25); draw(); });
byId('reset').addEventListener('click', () => { zoom = 1; offset = [0, 0]; draw(); });
let drag;
canvas.addEventListener('pointerdown', event => {
  canvas.setPointerCapture(event.pointerId);
  drag = [event.clientX - offset[0], event.clientY - offset[1]];
});
canvas.addEventListener('pointermove', event => {
  if (!drag) return;
  offset = [event.clientX - drag[0], event.clientY - drag[1]];
  draw();
});
canvas.addEventListener('lostpointercapture', () => { drag = null; });
new ResizeObserver(draw).observe(map);

byId('clock').textContent = timeNow() + ' KST';
draw();
