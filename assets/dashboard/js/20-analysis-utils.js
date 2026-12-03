// 분석 자료 모음(ax-*) 공통 도구: data/ 폴더의 CSV·JSON을 읽고 막대·선·덤벨·표를 그린다.
// 수치는 모두 저장소 data/ 파일에서 읽어 계산한다(화면에 수치를 직접 적지 않는다).
window.AX = (() => {
  const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function parseCsv(text) {
    const rows = [];
    let row = [], field = "", quoted = false;
    text = text.replace(/^﻿/, "");
    for (let i = 0; i < text.length; i += 1) {
      const c = text[i];
      if (quoted) {
        if (c === '"' && text[i + 1] === '"') { field += '"'; i += 1; }
        else if (c === '"') quoted = false;
        else field += c;
      } else if (c === '"') quoted = true;
      else if (c === ",") { row.push(field); field = ""; }
      else if (c === "\n" || c === "\r") {
        if (c === "\r" && text[i + 1] === "\n") i += 1;
        row.push(field); field = "";
        if (row.length > 1 || row[0] !== "") rows.push(row);
        row = [];
      } else field += c;
    }
    if (field !== "" || row.length) { row.push(field); rows.push(row); }
    const header = rows.shift() || [];
    return rows.map((cells) => Object.fromEntries(header.map((name, index) => [name, cells[index] ?? ""])));
  }

  const dataUrl = (name) => "./data/" + name.split("/").map(encodeURIComponent).join("/");
  async function csv(name) {
    const response = await fetch(dataUrl(name));
    if (!response.ok) throw new Error(`${name} 응답 오류: ${response.status}`);
    return parseCsv(await response.text());
  }
  async function json(name) {
    const response = await fetch(dataUrl(name));
    if (!response.ok) throw new Error(`${name} 응답 오류: ${response.status}`);
    return response.json();
  }

  const num = (value) => (value === "" || value == null ? NaN : Number(value));
  const fmt = (value, digits = 0) => Number.isFinite(value)
    ? new Intl.NumberFormat("ko-KR", { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(value)
    : "—";
  const sum = (rows, key) => rows.reduce((total, row) => total + (Number.isFinite(num(row[key])) ? num(row[key]) : 0), 0);
  const groupBy = (rows, key) => rows.reduce((map, row) => (map.get(row[key]) || map.set(row[key], []).get(row[key])).push(row) && map, new Map());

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
    element.innerHTML = `<div class="ax-bars" role="list"${title ? ` aria-label="${escapeHtml(title)}"` : ""}>${items.map((item) => {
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
      <div class="ax-dumbbell">${rows.map((row) => {
        const pa = row.a / top * 100, pb = row.b / top * 100;
        return `<div class="ax-db-row"><span>${escapeHtml(row.label)}</span>
          <span class="ax-db-track"><span class="ax-db-line" style="left:${Math.min(pa, pb)}%;width:${Math.abs(pa - pb)}%"></span>
            <span class="ax-db-dot" style="left:${pa}%;background:${TONE_COLOR[toneA]}" title="${escapeHtml(nameA)} ${format(row.a)}"></span>
            <span class="ax-db-dot" style="left:${pb}%;background:${TONE_COLOR[toneB]}" title="${escapeHtml(nameB)} ${format(row.b)}"></span></span>
          <span class="ax-value">${format(row.a)} · ${format(row.b)}</span></div>`;
      }).join("")}</div>`;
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

  // 스피어만 순위상관(동순위는 평균 순위)
  function spearman(a, b) {
    const rank = (values) => {
      const order = values.map((v, i) => [v, i]).sort((p, q) => p[0] - q[0]);
      const ranks = Array(values.length);
      for (let i = 0; i < order.length;) {
        let j = i;
        while (j + 1 < order.length && order[j + 1][0] === order[i][0]) j += 1;
        for (let k = i; k <= j; k += 1) ranks[order[k][1]] = (i + j) / 2 + 1;
        i = j + 1;
      }
      return ranks;
    };
    const ra = rank(a), rb = rank(b), n = a.length;
    const mean = (n + 1) / 2;
    let cov = 0, va = 0, vb = 0;
    for (let i = 0; i < n; i += 1) { cov += (ra[i] - mean) * (rb[i] - mean); va += (ra[i] - mean) ** 2; vb += (rb[i] - mean) ** 2; }
    return cov / Math.sqrt(va * vb);
  }

  return { csv, json, num, fmt, sum, groupBy, escapeHtml, run, status, bars, pairBars, line, dumbbell, table, tiles, spearman };
})();
