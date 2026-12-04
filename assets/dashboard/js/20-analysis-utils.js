// 분석 자료 모음(ax-*) 공통 도구: /api/analysis/* 응답을 받아 막대·선·덤벨·표를 그린다.
// 수치 계산은 app/services/analysis_service.py가 하고, 여기서는 그리기만 한다.
window.AX = (() => {
  const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  async function api(path) {
    const response = await fetch(window.API_BASE + path);
    if (!response.ok) throw new Error(`${path} 응답 오류: ${response.status}`);
    return response.json();
  }

  const num = (value) => (value === "" || value == null ? NaN : Number(value));
  const fmt = (value, digits = 0) => Number.isFinite(value)
    ? new Intl.NumberFormat("ko-KR", { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(value)
    : "—";

  function status(element, message, isError = false) {
    if (!element) return;
    element.innerHTML = `<p class="ax-status${isError ? " is-error" : ""}">${escapeHtml(message)}</p>`;
  }
  // 섹션 하나를 불러오는 동안 대기 문구, 실패 시 각 칸에 실패 문구를 남긴다.
  async function run(label, elements, task) {
    elements.forEach((element) => status(element, "자료를 불러오는 중"));
    try {
      await task();
      console.info(`${label} 자료 연결 완료`);
    } catch (error) {
      console.error(`${label} 자료를 불러오지 못했어.`, error);
      elements.forEach((element) => status(element, "자료를 불러오지 못했습니다.", true));
    }
  }

  // items: {label, value, display?, tone?, sub?, focus?, parts?:[{value,tone}]}
  function bars(element, items, { max, format = (v) => fmt(v), title } = {}) {
    const top = (max ?? Math.max(...items.map((item) => item.parts ? item.parts.reduce((s, p) => s + p.value, 0) : item.value), 0)) || 1;
    element.innerHTML = `<div class="ax-bars${items.length > 8 ? " is-dense" : ""}" role="list"${title ? ` aria-label="${escapeHtml(title)}"` : ""}>${items.map((item) => {
      const parts = item.parts || [{ value: item.value, tone: item.tone || "muted" }];
      let left = 0;
      const fills = parts.map((part) => {
        const width = Math.max(0, part.value / top * 100);
        const html = `<span class="ax-fill" data-tone="${part.tone}" style="left:${left}%;width:${width}%"></span>`;
        left += width;
        return html;
      }).join("");
      const total = parts.reduce((s, p) => s + p.value, 0);
      return `<div class="ax-bar-row${item.focus ? " is-focus" : ""}" role="listitem">
        <span class="ax-label" title="${escapeHtml(item.label)}">${escapeHtml(item.label)}${item.sub ? ` <small>${escapeHtml(item.sub)}</small>` : ""}</span>
        <span class="ax-track">${fills}</span>
        <span class="ax-value">${escapeHtml(item.display ?? format(total))}</span>
      </div>`;
    }).join("")}</div>`;
  }

  // 두 집단 비교 막대. items: {label, a, b, displayA?, displayB?}
  function pairBars(element, items, { toneA = "old", toneB = "young", format = (v) => fmt(v, 1) } = {}) {
    const top = Math.max(...items.flatMap((item) => [item.a, item.b]), 0) || 1;
    element.innerHTML = `<div class="ax-bars">${items.map((item) => `
      <div class="ax-bar-row">
        <span class="ax-label" title="${escapeHtml(item.label)}">${escapeHtml(item.label)}</span>
        <span class="ax-track is-pair">
          <span><span class="ax-fill" data-tone="${toneA}" style="width:${item.a / top * 100}%"></span></span>
          <span><span class="ax-fill" data-tone="${toneB}" style="width:${item.b / top * 100}%"></span></span>
        </span>
        <span class="ax-value">${escapeHtml(item.displayA ?? format(item.a))} · ${escapeHtml(item.displayB ?? format(item.b))}</span>
      </div>`).join("")}</div>`;
  }

  const TONE_COLOR = { old: "#70edc8", young: "#f2b46d", death: "#ff8a7a", muted: "#8ea0b5", zone: "#8fb8ff" };
  // series: [{name, tone, points:[{x, y}]}]
  function line(element, series, { format = (v) => fmt(v), width = 600, height = 220, yMin = 0, label } = {}) {
    const pad = { top: 18, right: 54, bottom: 28, left: 46 };
    const xs = [...new Set(series.flatMap((s) => s.points.map((p) => p.x)))];
    const ys = series.flatMap((s) => s.points.map((p) => p.y)).filter(Number.isFinite);
    const yMax = Math.max(...ys) * 1.12 || 1;
    const low = yMin ?? Math.min(...ys);
    const x = (value) => pad.left + (xs.length === 1 ? 0.5 : xs.indexOf(value) / (xs.length - 1)) * (width - pad.left - pad.right);
    const y = (value) => pad.top + (1 - (value - low) / (yMax - low)) * (height - pad.top - pad.bottom);
    const ticks = Array.from({ length: 5 }, (_, i) => low + (yMax - low) * i / 4);
    const step = Math.ceil(xs.length / 8);
    const svg = `<svg class="ax-line" viewBox="0 0 ${width} ${height}" role="img" aria-label="${escapeHtml(label || "")}">
      ${ticks.map((t) => `<line class="ax-grid-line" x1="${pad.left}" x2="${width - pad.right}" y1="${y(t)}" y2="${y(t)}"/><text x="${pad.left - 6}" y="${y(t) + 4}" text-anchor="end">${format(t)}</text>`).join("")}
      ${xs.map((v, i) => (i % step === 0 || i === xs.length - 1) ? `<text x="${x(v)}" y="${height - 8}" text-anchor="middle">${escapeHtml(v)}</text>` : "").join("")}
      ${series.map((s) => {
        const pts = s.points.filter((p) => Number.isFinite(p.y));
        const d = pts.map((p, i) => `${i ? "L" : "M"}${x(p.x).toFixed(1)},${y(p.y).toFixed(1)}`).join("");
        const last = pts[pts.length - 1];
        const color = TONE_COLOR[s.tone] || TONE_COLOR.muted;
        return `<path d="${d}" stroke="${color}"/>
          ${pts.map((p) => `<circle cx="${x(p.x)}" cy="${y(p.y)}" r="3" fill="${color}"><title>${escapeHtml(s.name)} ${escapeHtml(p.x)}: ${format(p.y)}</title></circle>`).join("")}
          ${last ? `<text class="ax-point-label" x="${x(last.x) + 6}" y="${y(last.y) + 4}">${format(last.y)}</text>` : ""}`;
      }).join("")}
    </svg>`;
    element.innerHTML = svg + `<div class="ax-legend">${series.map((s) => `<span style="--swatch:${TONE_COLOR[s.tone] || TONE_COLOR.muted}">${escapeHtml(s.name)}</span>`).join("")}</div>`;
  }

  // rows: {label, a, b} — a(보호구역 몫)·b(위험 몫), 같은 축(%)
  function dumbbell(element, rows, { nameA, nameB, toneA = "zone", toneB = "old", format = (v) => fmt(v, 1) + "%" } = {}) {
    const top = Math.max(...rows.flatMap((row) => [row.a, row.b]), 0) * 1.05 || 1;
    element.innerHTML = `<div class="ax-legend"><span style="--swatch:${TONE_COLOR[toneA]}">${escapeHtml(nameA)}</span><span style="--swatch:${TONE_COLOR[toneB]}">${escapeHtml(nameB)}</span></div>
      <div class="ax-dumbbell is-dense">${rows.map((row) => {
        const pa = row.a / top * 100, pb = row.b / top * 100;
        return `<div class="ax-db-row"><span>${escapeHtml(row.label)}</span>
          <span class="ax-db-track"><span class="ax-db-line" style="left:${Math.min(pa, pb)}%;width:${Math.abs(pa - pb)}%"></span>
            <span class="ax-db-dot" style="left:${pa}%;background:${TONE_COLOR[toneA]}" title="${escapeHtml(nameA)} ${format(row.a)}"></span>
            <span class="ax-db-dot" style="left:${pb}%;background:${TONE_COLOR[toneB]}" title="${escapeHtml(nameB)} ${format(row.b)}"></span></span>
          <span class="ax-value">${format(row.a)} · ${format(row.b)}</span></div>`;
      }).join("")}</div>`;
  }


  // 격차 막대: 0을 가운데 두고 양수는 오른쪽(위험 몫이 더 큼), 음수는 왼쪽(보호구역 몫이 더 큼).
  // rows: {label, value, a, b} — value = b − a(%p), a·b는 원래 두 값(%)
  function diverging(element, rows, { posLabel, negLabel, format = (v) => (v > 0 ? "+" : v < 0 ? "−" : "") + fmt(Math.abs(v), 1) } = {}) {
    const top = Math.max(...rows.map((row) => Math.abs(row.value)), 0.1) * 1.05;
    element.innerHTML = `<div class="ax-div-head"><span>◀ ${escapeHtml(negLabel)}</span><span>${escapeHtml(posLabel)} ▶</span></div>
      <div class="ax-diverging is-dense" role="list">${rows.map((row) => {
        const width = Math.abs(row.value) / top * 50;
        const side = row.value >= 0 ? `left:50%;width:${width}%` : `left:${50 - width}%;width:${width}%`;
        return `<div class="ax-div-row" role="listitem">
          <span class="ax-label">${escapeHtml(row.label)}</span>
          <span class="ax-div-track"><span class="ax-div-zero"></span><span class="ax-div-bar" data-tone="${row.value >= 0 ? "old" : "zone"}" style="${side}"></span></span>
          <span class="ax-value"><b>${escapeHtml(format(row.value))}%p</b> <small>${fmt(row.a, 1)}% → ${fmt(row.b, 1)}%</small></span>
        </div>`;
      }).join("")}</div>`;
  }

  // 원형 막대: 기준 원(0)에서 양수는 바깥, 음수는 안쪽으로 뻗는다. rows: {label, value}
  // 비중 원그래프 여러 개를 나란히. items: {label, value(0~100), tone}
  function pies(element, items, { format = (v) => fmt(v, 1) + "%", rest = "그 외" } = {}) {
    const r = 46, c = 50;
    const slice = (pct) => {
      const p = Math.max(0, Math.min(100, pct));
      if (p >= 99.95) return `<circle cx="${c}" cy="${c}" r="${r}"/>`;
      const a = (p / 100) * Math.PI * 2;
      const x = c + r * Math.sin(a), y = c - r * Math.cos(a);
      return `<path d="M${c} ${c} L${c} ${c - r} A${r} ${r} 0 ${p > 50 ? 1 : 0} 1 ${x.toFixed(2)} ${y.toFixed(2)} Z"/>`;
    };
    element.innerHTML = `<div class="ax-pies">${items.map((item) => {
      const color = TONE_COLOR[item.tone] || TONE_COLOR.muted;
      const label = `${item.label} ${format(item.value)}, ${rest} ${format(100 - item.value)}`;
      return `<figure class="ax-pie">
        <svg viewBox="0 0 100 100" role="img" aria-label="${escapeHtml(label)}">
          <circle cx="${c}" cy="${c}" r="${r}" class="ax-pie-rest"/>
          <g fill="${color}">${slice(item.value)}</g>
        </svg>
        <figcaption><strong style="color:${color}">${format(item.value)}</strong><span>${escapeHtml(item.label)}</span></figcaption>
      </figure>`;
    }).join("")}</div>
    <p class="ax-pie-key">색칠한 조각 = 65세 이상 · 어두운 부분 = ${escapeHtml(rest)}</p>`;
  }

  // 투명 정육면체 안에 비중(%)만큼 물이 찬 그림. items: {label, value(0~100), tone}
  let uid = 0;
  function cubes(element, items, { format = (v) => fmt(v, 1) + "%", rest = "그 외" } = {}) {
    const W = 100, H = 100, DX = 34, DY = 20, X0 = 6, Y0 = 6 + DY;   // 앞면 W×H, 깊이 (DX, -DY)
    const pt = (x, y) => `${x.toFixed(1)},${y.toFixed(1)}`;
    const wave = (yl, phase) => {   // 앞면 수면의 출렁 라인(왼→오)
      const amp = 2.2, n = 3, seg = W / (n * 2);
      let d = `M${pt(X0, yl)}`;
      for (let i = 0; i < n * 2; i += 1) {
        const x1 = X0 + seg * i, sign = (i % 2 ? -1 : 1) * (phase ? -1 : 1);
        d += ` Q${pt(x1 + seg / 2, yl - amp * sign)} ${pt(x1 + seg, yl)}`;
      }
      return d;
    };
    const front = (yl, phase) => `${wave(yl, phase)} L${pt(X0 + W, Y0 + H)} L${pt(X0, Y0 + H)} Z`;
    element.innerHTML = `<div class="ax-cubes">${items.map((item) => {
      const p = Math.max(0, Math.min(100, item.value));
      const yl = Y0 + H * (1 - p / 100);
      const color = TONE_COLOR[item.tone] || TONE_COLOR.muted;
      const id = `axcube${uid += 1}`;
      const label = `${item.label} ${format(p)}, ${rest} ${format(100 - p)}`;
      return `<figure class="ax-cube">
        <svg viewBox="0 0 ${X0 * 2 + W + DX} ${Y0 + H + 6}" role="img" aria-label="${escapeHtml(label)}">
          <defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${color}" stop-opacity=".95"/><stop offset="1" stop-color="${color}" stop-opacity=".55"/></linearGradient></defs>
          <g class="ax-cube-back">
            <polyline points="${pt(X0 + DX, Y0 + H - DY)} ${pt(X0 + DX, Y0 - DY)}"/>
            <polyline points="${pt(X0 + DX, Y0 + H - DY)} ${pt(X0 + W + DX, Y0 + H - DY)}"/>
            <polyline points="${pt(X0 + DX, Y0 + H - DY)} ${pt(X0, Y0 + H)}"/>
          </g>
          <g class="ax-cube-water">
            <polygon points="${pt(X0 + W, yl)} ${pt(X0 + W + DX, yl - DY)} ${pt(X0 + W + DX, Y0 + H - DY)} ${pt(X0 + W, Y0 + H)}" fill="${color}" opacity=".45"/>
            <polygon points="${pt(X0, yl)} ${pt(X0 + W, yl)} ${pt(X0 + W + DX, yl - DY)} ${pt(X0 + DX, yl - DY)}" fill="${color}" opacity=".35"/>
            <path d="${front(yl, 0)}" fill="url(#${id})"><animate attributeName="d" dur="3.2s" repeatCount="indefinite" values="${front(yl, 0)};${front(yl, 1)};${front(yl, 0)}"/></path>
            <path class="ax-cube-surface" d="${wave(yl, 0)}"><animate attributeName="d" dur="3.2s" repeatCount="indefinite" values="${wave(yl, 0)};${wave(yl, 1)};${wave(yl, 0)}"/></path>
          </g>
          <g class="ax-cube-glass">
            <rect x="${X0}" y="${Y0}" width="${W}" height="${H}"/>
            <polygon points="${pt(X0, Y0)} ${pt(X0 + DX, Y0 - DY)} ${pt(X0 + W + DX, Y0 - DY)} ${pt(X0 + W, Y0)}"/>
            <polygon points="${pt(X0 + W, Y0)} ${pt(X0 + W + DX, Y0 - DY)} ${pt(X0 + W + DX, Y0 + H - DY)} ${pt(X0 + W, Y0 + H)}"/>
          </g>
        </svg>
        <figcaption><strong style="color:${color}">${format(p)}</strong><span>${escapeHtml(item.label)}</span></figcaption>
      </figure>`;
    }).join("")}</div>
    <p class="ax-pie-key">물 높이 = 65세 이상이 차지하는 비중 · 빈 부분 = ${escapeHtml(rest)}</p>`;
  }

  // 사람 픽토그램 n개(소수면 마지막 하나를 그만큼만 칠함). HTML 문자열을 돌려준다.
  function people(n, tone, { cls = "" } = {}) {
    const color = TONE_COLOR[tone] || TONE_COLOR.muted;
    const full = Math.floor(n + 1e-9), part = n - full;
    const icon = (frac) => {
      const id = `axppl${uid += 1}`;
      const body = `<circle cx="10" cy="6" r="5"/><path d="M3.5 15.5a3.5 3.5 0 0 1 3.5-3.5h6a3.5 3.5 0 0 1 3.5 3.5V27h-3v12h-3.2V29h-0.6v10H5.5V27h-2z"/>`;
      return `<svg class="ax-person" viewBox="0 0 20 40" aria-hidden="true">
        <g fill="#22324a">${body}</g>
        ${frac >= 1 ? `<g fill="${color}">${body}</g>` : `<clipPath id="${id}"><rect width="${(20 * frac).toFixed(2)}" height="40"/></clipPath><g fill="${color}" clip-path="url(#${id})">${body}</g>`}
      </svg>`;
    };
    return `<span class="ax-people ${cls}">${Array.from({ length: full }, () => icon(1)).join("")}${part > 0.04 ? icon(part) : ""}</span>`;
  }

  // 점 밀도 산점도: 1점 = 1개. 정사각형 안에 무작위(고정 시드) 배치. groups: {label, count, tone}
  function dotField(element, groups, { seed = 7 } = {}) {
    const rand = (k) => { let t = (k + seed * 7919) >>> 0; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
    let k = 0;
    const layers = groups.map((g, gi) => {
      const color = TONE_COLOR[g.tone] || TONE_COLOR.muted;
      const r = gi === groups.length - 1 ? 0.95 : 0.7;
      let dots = "";
      for (let i = 0; i < g.count; i += 1) {
        const base = (gi + 1) * 100000 + i;   // 같은 점은 연도를 바꿔도 같은 자리
        dots += `<circle cx="${(2 + rand(base * 2) * 96).toFixed(2)}" cy="${(2 + rand(base * 2 + 1) * 96).toFixed(2)}" r="${r}"/>`;
        k += 1;
      }
      return `<g fill="${color}"${gi === groups.length - 1 ? ' class="ax-dot-top"' : ""}>${dots}</g>`;
    }).join("");
    element.innerHTML = `<svg class="ax-dotfield" viewBox="0 0 100 100" role="img" aria-label="${escapeHtml(groups.map((g) => `${g.label} ${fmt(g.count)}곳`).join(", "))}">
      <rect x="0" y="0" width="100" height="100" class="ax-dotfield-bg"/>${layers}</svg>`;
  }

  function radial(element, rows, { format = (v) => (v > 0 ? "+" : v < 0 ? "−" : "") + fmt(Math.abs(v), 1), label } = {}) {
    const size = 640, c = size / 2, zero = 150, outer = 238, inner = 70;
    const top = Math.max(...rows.map((row) => Math.abs(row.value)), 0.1);
    const step = (Math.PI * 2) / rows.length;
    const point = (r, a) => [c + r * Math.sin(a), c - r * Math.cos(a)];
    const rings = [-1, -0.5, 0.5, 1].map((t) => zero + (t > 0 ? (outer - zero) : (zero - inner)) * t);
    const parts = rows.map((row, i) => {
      const mid = (i + 0.5) * step;
      const r = row.value >= 0 ? zero + (outer - zero) * row.value / top : zero - (zero - inner) * Math.abs(row.value) / top;
      const color = row.value >= 0 ? TONE_COLOR.old : TONE_COLOR.zone;
      const [x0, y0] = point(zero, mid), [x1, y1] = point(r, mid);
      const deg = mid * 180 / Math.PI, flip = deg > 180;
      const [lx, ly] = point(outer + 12, mid);
      const rot = flip ? deg + 90 : deg - 90;
      return `<line x1="${x0}" y1="${y0}" x2="${x1}" y2="${y1}" stroke="${color}" stroke-width="16" stroke-linecap="round" class="ax-radial-bar ${row.value >= 0 ? "is-positive" : "is-negative"}"><title>${escapeHtml(row.label)} ${format(row.value)}%p</title></line>
        <circle cx="${x1}" cy="${y1}" r="5" fill="${color}" stroke="#f3f7fb" stroke-width="1.5" class="ax-radial-tip"/>
        <text x="${lx}" y="${ly}" transform="rotate(${rot} ${lx} ${ly})" text-anchor="${flip ? "end" : "start"}" dominant-baseline="middle">${escapeHtml(row.label)} <tspan class="ax-radial-num" style="fill:${color};font-weight:800">${format(row.value)}</tspan></text>`;
    }).join("");
    element.innerHTML = `<svg class="ax-radial" viewBox="0 0 ${size} ${size}" role="img" aria-label="${escapeHtml(label || "")}">
      ${rings.map((r) => `<circle cx="${c}" cy="${c}" r="${r}" class="ax-radial-ring"/>`).join("")}
      <circle cx="${c}" cy="${c}" r="${zero + 10}" fill="none" stroke="${TONE_COLOR.old}" stroke-width="12" opacity=".10"/>
      <circle cx="${c}" cy="${c}" r="${zero - 10}" fill="none" stroke="${TONE_COLOR.zone}" stroke-width="12" opacity=".10"/>
      <circle cx="${c}" cy="${c}" r="${zero}" fill="none" stroke="#07111d" stroke-width="24" opacity=".96"/>
      <circle cx="${c}" cy="${c}" r="${zero}" class="ax-radial-zero" style="stroke:#7f93a8;stroke-width:6"/>
      ${parts}
      <rect x="${c - 76}" y="${c - 24}" width="152" height="48" rx="24" fill="#101d2b" stroke="#607891" stroke-width="1"/>
      <text x="${c}" y="${c - 5}" text-anchor="middle" class="ax-radial-center">0 기준 고리</text>
      <text x="${c}" y="${c + 13}" text-anchor="middle" class="ax-radial-center">안쪽 −  ·  바깥 +</text>
    </svg>`;
  }

  // columns: [{key, label, num?, html?}] — html이면 값이 이미 안전한 HTML
  function table(element, columns, rows, { focus } = {}) {
    element.innerHTML = `<div class="ax-table-wrap" tabindex="0"><table class="ax-table">
      <thead><tr>${columns.map((c) => `<th scope="col"${c.num ? ' class="num"' : ""}>${escapeHtml(c.label)}</th>`).join("")}</tr></thead>
      <tbody>${rows.map((row) => `<tr${focus && focus(row) ? ' class="is-focus"' : ""}>${columns.map((c) => {
        const value = typeof c.key === "function" ? c.key(row) : row[c.key];
        return `<td${c.num ? ' class="num"' : ""}>${c.html ? value : escapeHtml(value)}</td>`;
      }).join("")}</tr>`).join("")}</tbody></table></div>`;
  }

  function tiles(element, items) {
    element.innerHTML = `<dl class="ax-tiles">${items.map((item) => `<div class="ax-tile"><dt>${escapeHtml(item.label)}</dt><dd>${escapeHtml(item.value)}${item.unit ? `<small>${escapeHtml(item.unit)}</small>` : ""}</dd></div>`).join("")}</dl>`;
  }

  return { api, num, fmt, escapeHtml, run, status, bars, pairBars, line, dumbbell, diverging, radial, pies, cubes, people, dotField, table, tiles };
})();
