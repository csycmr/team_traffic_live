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
  function line(element, series, { format = (v) => fmt(v), height = 220, yMin = 0, label } = {}) {
    const width = 600, pad = { top: 18, right: 54, bottom: 28, left: 46 };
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

  function radial(element, rows, { format = (v) => (v > 0 ? "+" : v < 0 ? "−" : "") + fmt(Math.abs(v), 1), label } = {}) {
    const size = 640, c = size / 2, zero = 150, outer = 238, inner = 70;
    const top = Math.max(...rows.map((row) => Math.abs(row.value)), 0.1);
    const step = (Math.PI * 2) / rows.length, pad = step * 0.14;
    const point = (r, a) => [c + r * Math.sin(a), c - r * Math.cos(a)];
    const arc = (r0, r1, a0, a1) => {
      const [x0, y0] = point(r0, a0), [x1, y1] = point(r1, a0), [x2, y2] = point(r1, a1), [x3, y3] = point(r0, a1);
      const big = a1 - a0 > Math.PI ? 1 : 0, sweep0 = r1 >= r0 ? 1 : 1;
      return `M${x0},${y0}L${x1},${y1}A${r1},${r1} 0 ${big} ${sweep0} ${x2},${y2}L${x3},${y3}A${r0},${r0} 0 ${big} 0 ${x0},${y0}Z`;
    };
    const rings = [-1, -0.5, 0.5, 1].map((t) => zero + (t > 0 ? (outer - zero) : (zero - inner)) * t);
    const parts = rows.map((row, i) => {
      const a0 = i * step + pad, a1 = (i + 1) * step - pad, mid = (a0 + a1) / 2;
      const r = row.value >= 0 ? zero + (outer - zero) * row.value / top : zero - (zero - inner) * Math.abs(row.value) / top;
      const color = row.value >= 0 ? TONE_COLOR.old : TONE_COLOR.zone;
      const deg = mid * 180 / Math.PI, flip = deg > 180;
      const [lx, ly] = point(outer + 12, mid);
      const rot = flip ? deg + 90 : deg - 90;
      return `<path d="${arc(Math.min(zero, r), Math.max(zero, r), a0, a1)}" fill="${color}"><title>${escapeHtml(row.label)} ${format(row.value)}%p</title></path>
        <text x="${lx}" y="${ly}" transform="rotate(${rot} ${lx} ${ly})" text-anchor="${flip ? "end" : "start"}" dominant-baseline="middle">${escapeHtml(row.label)} <tspan class="ax-radial-num">${format(row.value)}</tspan></text>`;
    }).join("");
    element.innerHTML = `<svg class="ax-radial" viewBox="0 0 ${size} ${size}" role="img" aria-label="${escapeHtml(label || "")}">
      ${rings.map((r) => `<circle cx="${c}" cy="${c}" r="${r}" class="ax-radial-ring"/>`).join("")}
      <circle cx="${c}" cy="${c}" r="${zero}" class="ax-radial-zero"/>
      ${parts}
      <text x="${c}" y="${c - 8}" text-anchor="middle" class="ax-radial-center">기준선 = 0</text>
      <text x="${c}" y="${c + 12}" text-anchor="middle" class="ax-radial-center">바깥 +, 안쪽 −(%p)</text>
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

  return { api, num, fmt, escapeHtml, run, status, bars, pairBars, line, dumbbell, diverging, radial, pies, table, tiles };
})();
