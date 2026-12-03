/* 기사용 자체 데이터 차트: 외부 라이브러리 없이 SVG로 그린다. */
(() => {
  const NS = 'http://www.w3.org/2000/svg';
  const node = (tag, attrs = {}, text = '') => {
    const item = document.createElementNS(NS, tag);
    Object.entries(attrs).forEach(([key, value]) => item.setAttribute(key, String(value)));
    if (text !== '') item.textContent = String(text);
    return item;
  };
  const short = value => {
    const n = Number(value);
    if (Math.abs(n) >= 1000000) return `${(n / 1000000).toFixed(1)}백만`;
    if (Math.abs(n) >= 10000) return `${(n / 10000).toFixed(1)}만`;
    return n.toLocaleString('ko-KR', {maximumFractionDigits: 2});
  };
  function legend(svg, chart, width) {
    let x = 54;
    chart.series.forEach(series => {
      svg.append(node('circle', {cx: x, cy: 22, r: 5, fill: series.color}));
      svg.append(node('text', {x: x + 10, y: 26, class: 'chart-svg-label'}, series.name));
      x += Math.min(230, 28 + series.name.length * 13);
      if (x > width - 180) x = 54;
    });
  }
  function line(svg, chart, width, height) {
    const left = 58, right = 20, top = 45, bottom = 46;
    const values = chart.series.flatMap(series => series.values).filter(value => value != null).map(Number);
    const min = Math.min(...values), max = Math.max(...values), span = Math.max(1, max - min);
    const x = i => left + i * (width - left - right) / Math.max(1, chart.labels.length - 1);
    const y = value => top + (max - Number(value)) * (height - top - bottom) / span;
    [0, .5, 1].forEach(step => {
      const yy = top + step * (height - top - bottom);
      svg.append(node('line', {x1: left, x2: width - right, y1: yy, y2: yy, class: 'chart-axis-grid'}));
      svg.append(node('text', {x: left - 8, y: yy + 4, 'text-anchor': 'end', class: 'chart-svg-tick'}, short(max - span * step)));
    });
    const labelEvery = Math.max(1, Math.ceil(chart.labels.length / 7));
    chart.labels.forEach((label, i) => {
      if (i % labelEvery === 0 || i === chart.labels.length - 1)
        svg.append(node('text', {x: x(i), y: height - 16, 'text-anchor': 'middle', class: 'chart-svg-tick'}, label));
    });
    chart.series.forEach(series => {
      const points = series.values.map((value, i) => value == null ? null : `${x(i)},${y(value)}`).filter(Boolean);
      svg.append(node('polyline', {points: points.join(' '), fill: 'none', stroke: series.color, 'stroke-width': 3, 'stroke-linejoin': 'round'}));
      series.values.forEach((value, i) => {
        if (value != null) svg.append(node('circle', {cx: x(i), cy: y(value), r: 3.5, fill: series.color}));
      });
    });
  }
  function bars(svg, chart, width, height) {
    const left = 128, right = 26, top = 44, bottom = 18;
    const all = chart.series.flatMap(series => series.values).filter(value => value != null).map(Number);
    const max = Math.max(1, ...all), row = (height - top - bottom) / chart.labels.length;
    const group = Math.max(3, Math.min(12, (row - 4) / chart.series.length));
    chart.labels.forEach((label, index) => {
      const base = top + index * row;
      svg.append(node('text', {x: left - 8, y: base + row / 2 + 4, 'text-anchor': 'end', class: 'chart-svg-tick'}, label));
      chart.series.forEach((series, seriesIndex) => {
        const value = series.values[index];
        if (value == null) return;
        const y = base + (row - group * chart.series.length) / 2 + seriesIndex * group;
        const w = Number(value) / max * (width - left - right);
        svg.append(node('rect', {x: left, y, width: Math.max(1, w), height: Math.max(2, group - 1), fill: series.color, rx: 1}));
        if (chart.labels.length <= 12)
          svg.append(node('text', {x: Math.min(width - right, left + w + 5), y: y + group - 2, class: 'chart-svg-value'}, short(value)));
      });
    });
  }
  function dataTable(chart) {
    const wrap = document.createElement('div'); wrap.className = 'data-chart-table-wrap';
    const table = document.createElement('table'); table.className = 'data-chart-table';
    const head = document.createElement('thead'); const headRow = document.createElement('tr');
    (chart.columns || []).forEach(label => { const th = document.createElement('th'); th.textContent = label; headRow.append(th); });
    head.append(headRow); table.append(head);
    const body = document.createElement('tbody');
    (chart.rows || []).forEach(row => {
      const tr = document.createElement('tr');
      row.forEach(value => { const td = document.createElement('td'); td.textContent = value == null ? '—' : String(value); tr.append(td); });
      body.append(tr);
    });
    table.append(body); wrap.append(table); return wrap;
  }
  function figure(chart) {
    const box = document.createElement('figure');
    box.className = 'data-chart';
    box.dataset.chartId = chart.id;
    const heading = document.createElement('div'); heading.className = 'data-chart-heading';
    const title = document.createElement('strong'); title.textContent = chart.title;
    const subtitle = document.createElement('span'); subtitle.textContent = chart.subtitle || '';
    heading.append(title, subtitle); box.append(heading);
    if (chart.chart_type === 'table') {
      box.append(dataTable(chart));
    } else {
      const width = 720;
      const height = chart.chart_type === 'bar' ? Math.max(250, Math.min(760, 55 + chart.labels.length * 24)) : 330;
      const svg = node('svg', {viewBox: `0 0 ${width} ${height}`, role: 'img', 'aria-label': chart.title});
      legend(svg, chart, width);
      if (chart.chart_type === 'bar') bars(svg, chart, width, height); else line(svg, chart, width, height);
      box.append(svg);
    }
    const caption = document.createElement('figcaption');
    const source = document.createElement('span'); source.textContent = `자료: ${chart.source}`;
    const status = document.createElement('em');
    status.textContent = chart.verification === 'CHECKED' ? '확인된 집계' : chart.verification === 'EXPLORATORY' ? '탐색 분석' : '잠정 분류';
    caption.append(source, status);
    (chart.limitations || []).forEach(text => {
      const note = document.createElement('small'); note.textContent = `※ ${text}`; caption.append(note);
    });
    box.append(caption);
    return box;
  }
  window.newsroomChartFigure = figure;
})();
