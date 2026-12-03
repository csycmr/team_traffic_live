  async function loadAccidentTrend() {
    try {
      const response = await fetch(
        window.API_BASE + "/api/traffic/accident-trend"
      );

      if (!response.ok) {
        throw new Error(`교통사고 추이 API 응답 오류: ${response.status}`);
      }

      const { years } = await response.json();
      const chart = document.querySelector(".audit-trend");
      const tableRows = [...chart.querySelectorAll("tbody tr")];

      // 기존 그래프의 연도 순서와 API 응답을 대조해.
      const sameYears = years.length === tableRows.length
        && years.every(({ year }, index) =>
          year === Number(tableRows[index].cells[0].textContent)
        );

      if (!sameYears) {
        throw new Error("그래프와 API의 연도 구성이 달라.");
      }

      const series = [
        { selector: ".audit-series-national", field: "nationwide_accidents" },
        { selector: ".audit-series-seoul", field: "seoul_accidents" }
      ];

      const formatCount = new Intl.NumberFormat("ko-KR");
      const seoul2025 = years.find(({ year }) => year === 2025);
      const annualAccidentCard = document.getElementById("seoul-annual-accidents");

      if (annualAccidentCard && seoul2025) {
        annualAccidentCard.textContent =
          formatCount.format(seoul2025.seoul_accidents);
      }

      const annualInjuriesCard = document.getElementById("seoul-annual-injuries");
      const annualDeathsCard = document.getElementById("seoul-annual-deaths");

      if (annualInjuriesCard && Number.isInteger(seoul2025?.seoul_injuries)) {
        annualInjuriesCard.textContent = formatCount.format(seoul2025.seoul_injuries);
      }

      if (annualDeathsCard && Number.isInteger(seoul2025?.seoul_deaths)) {
        annualDeathsCard.textContent = formatCount.format(seoul2025.seoul_deaths);
      }

      for (const [seriesIndex, { selector, field }] of series.entries()) {
        const group = chart.querySelector(`svg ${selector}`);
        const dots = group.querySelectorAll("circle");
        const labels = group.querySelectorAll("text");

        const points = years.map((row, index) => {
          const count = row[field];
          const x = dots[index].getAttribute("cx");
          // 기존 축에서 0건은 y=148, 5만 건은 y=119.6이야.
          const y = 148 - (count / 50000) * 28.4;
          const label = formatCount.format(count);

          dots[index].setAttribute("cy", y);
          labels[index].setAttribute("y", y - 9);
          labels[index].textContent = label;
          tableRows[index].cells[seriesIndex + 1].textContent = label;

          return `${x},${y}`;
        });

        group.querySelector("polyline").setAttribute("points", points.join(" "));
      }

      observeChartEntrance("#audit-video .audit-trend-plot");
      console.info("전국·서울 교통사고 추이 API 연결 완료", years.length);
    } catch (error) {
      console.error("교통사고 추이 데이터를 불러오지 못했어.", error);
    }
  }

  loadAccidentTrend();

  async function loadChildPedestrian() {
    try {
      const response = await fetch(
        window.API_BASE + "/api/traffic/child-pedestrian"
      );

      if (!response.ok) {
        throw new Error(`어린이 보행사고 API 응답 오류: ${response.status}`);
      }

      const child = await response.json();
      const accidentsCard = document.getElementById("child-pedestrian-accidents");
      const deathsCard = document.getElementById("child-pedestrian-deaths");

      if (!accidentsCard || !deathsCard
        || !Number.isInteger(child.accidents)
        || !Number.isInteger(child.deaths)) {
        throw new Error("어린이 보행사고 카드나 API 값을 확인해 줘.");
      }

      const formatCount = new Intl.NumberFormat("ko-KR");
      accidentsCard.textContent = formatCount.format(child.accidents);
      deathsCard.textContent = formatCount.format(child.deaths);

      console.info("어린이 보행사고 API 연결 완료", child.year);
    } catch (error) {
      console.error("어린이 보행사고 데이터를 불러오지 못했어.", error);
    }
  }

  loadChildPedestrian();

  async function loadElderlyRates() {
    try {
      const response = await fetch(
        window.API_BASE + "/api/statistics/elderly"
      );

      if (!response.ok) {
        throw new Error(`고령 보행사고 API 응답 오류: ${response.status}`);
      }

      const elderly = await response.json();
      const numbers = [
        elderly.accidents_per_10k,
        elderly.death_share_percent,
        elderly.accidents_change,
        elderly.deaths_change
      ];

      if (!numbers.every(Number.isFinite)) {
        throw new Error("고령 보행사고 API 값을 확인해 줘.");
      }

      const formatCount = new Intl.NumberFormat("ko-KR");
      const formatChange = (value, unit) =>
        `전년 대비 ${value > 0 ? "+" : value < 0 ? "−" : ""}${formatCount.format(Math.abs(value))}${unit}`;
      const rate = elderly.accidents_per_10k.toFixed(2);
      const setText = (id, text) => {
        const element = document.getElementById(id);
        if (element) element.textContent = text;
      };

      setText("elderly-accident-rate", rate);
      setText("elderly-death-share", elderly.death_share_percent.toFixed(1));
      setText("elderly-accidents-change", formatChange(elderly.accidents_change, "건"));
      setText("elderly-deaths-change", formatChange(elderly.deaths_change, "명"));
      setText("district-average-rate", `서울시 평균 ${rate}`);

      console.info("고령 보행사고 사고율 API 연결 완료", elderly.year);
    } catch (error) {
      console.error("고령 보행사고 사고율을 불러오지 못했어.", error);
    }
  }

  loadElderlyRates();


  function revealGraphWhenVisible(chart) {
    if (!("IntersectionObserver" in window) ||
        !window.matchMedia("(prefers-reduced-motion: no-preference)").matches) return;

    chart.classList.add("graph-waiting");
    const observer = new IntersectionObserver(entries => {
      if (!entries.some(entry => entry.isIntersecting && entry.intersectionRatio >= 0.2)) return;
      chart.classList.replace("graph-waiting", "graph-visible");
      observer.disconnect();
    }, { threshold: 0.2 });
    observer.observe(chart);
  }

  function drawChangeMap(districts) {
    const map = document.querySelector(".change-map");
    const rows = new Map(districts.map(row => [row.district, row]));
    const groups = Array.from(map.querySelectorAll("[data-district]"));
    const rates = districts.map(row => row.accidents_change_percent).filter(Number.isFinite);
    const limit = Math.max(10, 10 * Math.ceil(Math.max(0, ...rates.map(Math.abs)) / 10));
    const format = (value, digits) => value.toLocaleString("ko-KR", {
      signDisplay: "exceptZero",
      minimumFractionDigits: digits,
      maximumFractionDigits: digits
    });
    const percent = row => Number.isFinite(row.accidents_change_percent)
      ? format(row.accidents_change_percent, 1) + "%"
      : "증감률 산출 불가";
    const shade = rate => {
      if (!Number.isFinite(rate)) return "#718092";
      const neutral = [224, 229, 235];
      const end = rate < 0 ? [22, 84, 171] : [197, 38, 55];
      const weight = Math.abs(rate) / limit;
      const rgb = neutral.map((v, i) => Math.round(v + (end[i] - v) * weight));
      return "rgb(" + rgb.join(", ") + ")";
    };
    document.querySelector("#change-low").textContent = "−" + limit + "%";
    document.querySelector("#change-high").textContent = "+" + limit + "%";
    const tbody = document.querySelector(".change-table tbody");
    const sortedDistricts = [...districts].sort((a, b) =>
      b.accidents - a.accidents || a.district.localeCompare(b.district, "ko")
    );
    const tableRows = sortedDistricts.map(row => {
      const tr = document.createElement("tr");
      const name = document.createElement("th");
      name.scope = "row";
      name.textContent = row.district;
      tr.append(name);
      tr.insertCell().textContent = (row.accidents - row.accidents_change) + "건";
      tr.insertCell().textContent = row.accidents + "건";
      const delta = row.accidents_change;
      const cell = tr.insertCell();
      if (delta !== 0) {
        const arrow = document.createElement("span");
        const increased = delta > 0;
        arrow.className = increased ? "increase" : "decrease";
        arrow.textContent = increased ? "▲" : "▼";
        arrow.setAttribute("role", "img");
        arrow.setAttribute("aria-label", increased ? "증가" : "감소");
        cell.append(arrow, " ");
      }
      cell.append(Math.abs(delta) + "건");
      tr.insertCell().textContent = Number.isFinite(row.accidents_change_percent) ? percent(row) : "—";
      return tr;
    });
    tbody.replaceChildren(...tableRows);

    const stage = map.closest(".change-stage");
    const tip = stage.querySelector(".change-tip");
    const values = tip.querySelectorAll("dd");
    let active;
    function hide() {
      active?.removeAttribute("aria-describedby");
      active = null;
      tip.hidden = true;
    }
    function show(group, row) {
      hide();
      active = group;
      tip.querySelector("strong").textContent = row.district;
      values[0].textContent = row.rank + "위";
      values[1].textContent = row.previous_rank + "위";
      values[2].textContent = format(row.accidents_change, 0) + "건";
      values[3].textContent = percent(row);
      tip.hidden = false;
      group.setAttribute("aria-describedby", tip.id);
      const rect = group.querySelector("text").getBoundingClientRect();
      const frame = stage.getBoundingClientRect();
      const x = (rect.left + rect.right) / 2 - frame.left;
      const above = rect.top - frame.top - tip.offsetHeight - 8;
      tip.style.left = Math.max(0, Math.min(x - tip.offsetWidth / 2, frame.width - tip.offsetWidth)) + "px";
      tip.style.top = (above >= 0 ? above : rect.bottom - frame.top + 8) + "px";
    }
    for (const [index, group] of groups.entries()) {
      group.style.setProperty("--district-delay", index * 18 + "ms");
      const row = rows.get(group.dataset.district);
      if (!row) continue;
      group.querySelector("path").style.fill = shade(row.accidents_change_percent);
      group.setAttribute("aria-label", row.district + " " + percent(row));
      group.onpointerenter = event => {
        if (event.pointerType !== "touch") show(group, row);
      };
      group.onpointerleave = event => {
        if (event.pointerType !== "touch" && active === group) hide();
      };
      group.onclick = group.onfocus = () => show(group, row);
      group.onblur = () => { if (active === group) hide(); };
      group.onkeydown = event => {
        if (event.key === "Escape") hide();
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          show(group, row);
        }
      };
    }
    document.addEventListener("pointerdown", event => {
      if (!map.contains(event.target.closest("[data-district]"))) hide();
    });
    window.addEventListener("resize", hide);
    revealGraphWhenVisible(map);
  }

  async function loadDistrictRates() {
    try {
      const response = await fetch(
        window.API_BASE + "/api/statistics/elderly/districts"
      );

      if (!response.ok) {
        throw new Error(`자치구 사고율 API 응답 오류: ${response.status}`);
      }

      const { districts } = await response.json();
      const riskBody = document.querySelector("#district-risk .zone-data-table tbody");

      if (!riskBody || !Array.isArray(districts) || districts.length !== 25) {
        throw new Error("자치구 표나 API 값을 확인해 줘.");
      }

      const formatCount = new Intl.NumberFormat("ko-KR");
      const escapeHtml = (text) =>
        String(text).replace(/[&<>"']/g, (char) => (
          { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]
        ));

      riskBody.innerHTML = districts.map((row) => `
            <tr>
              <th scope="row">${escapeHtml(row.district)}</th><td>${formatCount.format(row.population_65plus)}</td><td>${row.accidents}</td><td>${row.hotspots}</td><td>${row.protection_zones}</td><td>${row.overlaps}</td>
              <td class="district-rate">${row.accidents_per_10k.toFixed(2)}</td>
              <td><span class="district-track" aria-hidden="true"><span style="--rate:${row.bar_percent.toFixed(2)}%"></span></span></td>
            <td class="district-name-end">${escapeHtml(row.district)}</td></tr>`).join("");

      drawChangeMap(districts);
      observeChartEntrance("#district-risk .district-table-scroll");
      console.info("자치구 고령 보행사고율 API 연결 완료", districts.length);
    } catch (error) {
      console.error("자치구 고령 보행사고율을 불러오지 못했어.", error);
    }
  }

  loadDistrictRates();

  async function loadNationalDeaths() {
    try {
      const response = await fetch(
        window.API_BASE + "/api/traffic/national-deaths"
      );

      if (!response.ok) {
        throw new Error(`전국 사망자 API 응답 오류: ${response.status}`);
      }

      const { years } = await response.json();
      const items = new Map(
        [...document.querySelectorAll(".national-years .national-year")].map((item) => [
          item.querySelector(".national-year-label")?.textContent.trim(),
          item,
        ])
      );

      if (!Array.isArray(years) || years.length === 0 || years.length !== items.size) {
        throw new Error("전국 사망자 막대 수와 API 연도 수가 달라.");
      }

      const formatCount = new Intl.NumberFormat("ko-KR");
      const AXIS_MAX = 3500; // 막대 높이 100%에 해당하는 사망자 수(눈금 3,000이 85.7%)

      years.forEach((row) => {
        const item = items.get(`${row.year}년`);

        if (!item) {
          throw new Error(`${row.year}년 막대를 찾지 못했어.`);
        }

        item.querySelector(".national-year-total").innerHTML =
          `<span class="oecd-sr">전체 </span>${formatCount.format(row.total_deaths)}명`;
        item.style.setProperty("--total", `${(row.total_deaths / AXIS_MAX) * 100}%`);

        // 65세 이상 값은 OECD 자료가 있는 연도에만 온다. null이면 화면 값을 유지한다.
        if (row.elderly_deaths !== null && row.elderly_share_percent !== null) {
          item.querySelector(".national-older").innerHTML = `
                  <span><span class="oecd-sr">65세 이상 </span>${formatCount.format(row.elderly_deaths)}명</span>
                  <strong><span class="oecd-sr">비중 </span>${row.elderly_share_percent.toFixed(1)}%</strong>`;
          item.style.setProperty("--older", `${(row.elderly_deaths / row.total_deaths) * 100}%`);
        }
      });

      // 문장 속 비중 두 곳(첫 해·마지막 해)을 모두 API 값으로 채워.
      const leadStrongs = document.querySelectorAll(".national-lead strong");
      [[leadStrongs[0], years[0]], [leadStrongs[1], years[years.length - 1]]].forEach(([target, row]) => {
        if (target && row && row.elderly_share_percent !== null) {
          target.textContent = `${row.elderly_share_percent.toFixed(1)}%`;
        }
      });

      observeChartEntrance("#national-fatalities .national-plot");
      console.info("전국 사망자 API 연결 완료", years.length);
    } catch (error) {
      console.error("전국 사망자 막대를 불러오지 못했어.", error);
    }
  }

  loadNationalDeaths();

  async function loadElderlyPopulation() {
    try {
      const response = await fetch(
        window.API_BASE + "/api/statistics/elderly-population"
      );

      if (!response.ok) {
        throw new Error(`65세 이상 인구 API 응답 오류: ${response.status}`);
      }

      const { points } = await response.json();
      const svg = document.querySelector(".national-population svg");

      if (!svg || !Array.isArray(points) || points.length < 2) {
        throw new Error("65세 이상 인구 그래프나 API 값을 확인해 줘.");
      }

      const SVG_NS = "http://www.w3.org/2000/svg";
      const formatCount = new Intl.NumberFormat("ko-KR");
      // 기존 그래프의 좌표 규칙: 첫·끝 점의 x는 82·478, y 눈금은 900만 명=85, 100만 명당 25.5.
      const FIRST_X = 82;
      const LAST_X = 478;
      const yOf = (population) => 85 - (population / 10000 - 900) * 0.255;
      const make = (name, attributes = {}, text = "") => {
        const element = document.createElementNS(SVG_NS, name);
        Object.entries(attributes).forEach(([key, value]) => element.setAttribute(key, value));
        if (text) element.textContent = text;
        return element;
      };

      const shapes = points.map((point, index) => ({
        x: Number((FIRST_X + ((LAST_X - FIRST_X) * index) / (points.length - 1)).toFixed(2)),
        y: Number(yOf(point.population).toFixed(2)),
        title: `${point.year}년 ${point.month}월 말 ${formatCount.format(point.population)}명`,
        value: formatCount.format(Math.round(point.population / 10000)),
        label: point.month === 12 ? `${point.year}년` : `${point.year}년 ${point.month}월`,
      }));

      svg.querySelector("polyline").setAttribute(
        "points",
        shapes.map((shape) => `${shape.x},${shape.y}`).join(" ")
      );
      svg.querySelectorAll("g").forEach((group) => group.remove());
      shapes.forEach((shape) => {
        const group = make("g");
        group.append(
          make("title", {}, shape.title),
          make("circle", { cx: shape.x, cy: shape.y, r: 4 }),
          make("text", { class: "population-value", x: shape.x, y: Number((shape.y - 8).toFixed(2)) }, shape.value),
          make("text", { x: shape.x, y: 105 }, shape.label)
        );
        svg.append(group);
      });
      svg.setAttribute("aria-label", shapes.map((shape) => shape.title).join(", "));

      observeChartEntrance("#national-fatalities .national-population");
      console.info("65세 이상 주민등록인구 API 연결 완료", points.length);
    } catch (error) {
      console.error("65세 이상 주민등록인구를 불러오지 못했어.", error);
    }
  }

  loadElderlyPopulation();

  function drawDesignationChart(card, year, rows, ceiling, colors) {
    const svg = card.querySelector("svg");
    const report = card.querySelector("output");
    const years = [year - 1, year, year + 1];
    const xs = [44, 189, 334];
    const y = value => 235 - value / ceiling * 205;
    const element = (tag, attributes, text) => {
      const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
      for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
      if (text !== undefined) node.textContent = text;
      svg.append(node);
      return node;
    };
    const line = (x1, y1, x2, y2, stroke, dash = "") =>
      element("line", { x1, y1, x2, y2, stroke, "stroke-dasharray": dash });
    svg.replaceChildren();
    for (let tick = 0; tick <= ceiling; tick += 40) {
      line(xs[0], y(tick), xs[2], y(tick), "#344759");
      element("text", { x: 34, y: y(tick) + 4, "text-anchor": "end" }, tick);
    }
    line(xs[1], 21, xs[1], 235, "#c2ceda", "4 4");
    years.forEach((date, index) => {
      element("text", { x: xs[index], y: 260, "text-anchor": "middle" },
        date + (date === year ? "년 지정" : "년"));
    });

    const points = new Map();
    let previousLabel = -Infinity;
    for (const row of [...rows].sort((a, b) => b.accidents_after - a.accidents_after)) {
      const values = [row.accidents_before, row.accidents_at, row.accidents_after];
      const color = colors.get(row.district);
      element("polyline", {
        points: values.map((value, index) => xs[index] + "," + y(value)).join(" "),
        fill: "none", stroke: color, "stroke-width": 2.6, pathLength: 1
      });
      const end = y(values[2]);
      const label = Math.max(end, previousLabel + 17);
      previousLabel = label;
      line(xs[2] + 4, end, 347, label, color);
      element("text", { x: 351, y: label + 4, style: "fill:" + color }, row.district);
      values.forEach((value, index) => {
        const key = index + "/" + value;
        if (!points.has(key)) points.set(key, { index, value, names: [], color });
        points.get(key).names.push(row.district);
      });
    }
    for (const { index, value, names, color } of points.values()) {
      const description = years[index] + "년 · " + names.join("·") + " · " + value + "건";
      element("circle", { cx: xs[index], cy: y(value), r: 3.8, fill: color,
        class: "designation-mark", style: "--mark-delay:" + index * 475 + "ms" });
      const hit = element("circle", { cx: xs[index], cy: y(value), r: 8,
        fill: "transparent", tabindex: 0, role: "button", "aria-label": description });
      const display = () => { report.textContent = description; };
      hit.onpointerenter = hit.onfocus = hit.onclick = display;
      hit.onkeydown = event => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          display();
        }
      };
    }
    revealGraphWhenVisible(card);
  }

  async function loadZoneBeforeAfter() {
    try {
      const response = await fetch(
        window.API_BASE + "/api/statistics/elderly/zone-before-after"
      );

      if (!response.ok) {
        throw new Error(`지정 전후 비교 API 응답 오류: ${response.status}`);
      }

      const data = await response.json();
      const section = document.querySelector("#zone-before-after");
      const cards = section.querySelectorAll(".designation-card");
      const palette = ["#7dc9ff", "#ffb275", "#7be0c2", "#d7abff", "#ffe080", "#f590a7", "#b7d970"];
      const districts = [...new Set(data.cases.map(row => row.district))];
      const colors = new Map(districts.map((name, i) => [name, palette[i % palette.length]]));
      const peak = Math.max(...data.cases.flatMap(row =>
        [row.accidents_before, row.accidents_at, row.accidents_after]));
      const ceiling = Math.max(40, Math.ceil(peak / 40) * 40);
      for (const card of cards) {
        const year = Number(card.dataset.year);
        const rows = data.cases.filter(row => row.designated_year === year);
        drawDesignationChart(card, year, rows, ceiling, colors);
      }
      section.querySelector(".audit-heading").textContent =
        data.districts + "개 자치구 · " + data.cases.length + "개 지정 사례";
      section.querySelector(".audit-chart-caption").textContent =
        "지정 전년도와 이듬해 비교 · 증가 " + data.increased + "개 · 감소 " + data.decreased +
        "개 · 동일 " + data.unchanged + "개 · 단위 건";

      console.info("노인보호구역 지정 전후 API 연결 완료", data.cases.length);
    } catch (error) {
      console.error("노인보호구역 지정 전후 비교를 불러오지 못했어.", error);
    }
  }

  loadZoneBeforeAfter();

  async function loadDistrictComparison() {
    try {
      const response = await fetch(
        window.API_BASE + "/api/statistics/elderly/district-comparison"
      );

      if (!response.ok) {
        throw new Error(`자치구 비교 API 응답 오류: ${response.status}`);
      }

      const { years, series } = await response.json();
      const section = document.querySelector("#district-comparison");
      const rateSvg = section && section.querySelector('[data-risk-plot="rate"] svg');
      const countSvg = section && section.querySelector('[data-risk-plot="count"] svg');
      const tableBody = section && section.querySelector(".risk-comparison-data tbody");

      if (!rateSvg || !countSvg || !tableBody || !Array.isArray(series) || series.length !== 3 || years.length !== 4) {
        throw new Error("비교 차트나 API 값을 확인해 줘.");
      }

      // 그래프 축은 화면에 고정돼 있다. 사고율 0~25건, 사고 건수 0~2,500건이고 y 420(0) ~ 60(최댓값)이야.
      const plots = [
        // 점 위치는 반올림 전 사고율(사고 ÷ 인구 × 10,000)로 잡고, 적히는 숫자는 반올림한 값을 쓴다.
        {
          svg: rateSvg, max: 25,
          value: (point) => (point.accidents / point.population_65plus) * 10000,
          label: (point) => point.accidents_per_10k.toFixed(2),
        },
        {
          svg: countSvg, max: 2500,
          value: (point) => point.accidents,
          label: (point) => point.accidents.toLocaleString("ko-KR"),
        },
      ];
      const firstX = 100;
      const lastX = 955;

      for (const plot of plots) {
        const groups = plot.svg.querySelectorAll("g[style*='--child-series-color']");
        if (groups.length !== series.length) {
          throw new Error("차트의 계열 개수가 API와 달라.");
        }
        series.forEach((item, seriesIndex) => {
          const shapes = item.points.map((point, index) => {
            const value = plot.value(point);
            if (value > plot.max) {
              throw new Error(`${item.name} ${point.year}년 값이 그래프 축(${plot.max})보다 커. 축을 늘려 줘.`);
            }
            const x = firstX + ((lastX - firstX) * index) / (years.length - 1);
            const y = 420 - (value / plot.max) * 360;
            // 맨 아래 계열은 값이 아래쪽에 적혀 서로 겹치지 않게 한다. 기존 화면과 같아.
            const labelY = seriesIndex === series.length - 1 ? y + 23 : y - 14;
            return { x, y, labelY, text: plot.label(point) };
          });
          groups[seriesIndex].innerHTML =
            `<polyline pathLength="1" points="${shapes.map((s) => `${s.x},${s.y}`).join(" ")}"/>` +
            shapes.map((s) =>
              `<circle cx="${s.x}" cy="${s.y}" r="4"/><text class="child-value" x="${s.x}" y="${s.labelY}">${s.text}</text>`
            ).join("");
        });
      }

      const formatCount = new Intl.NumberFormat("ko-KR");
      const escapeHtml = (text) =>
        String(text).replace(/[&<>"']/g, (char) => (
          { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]
        ));
      tableBody.innerHTML = years.map((year, index) => series.map((item) => {
        const point = item.points[index];
        return `<tr><th scope="row">${year}</th><td>${escapeHtml(item.name)}</td><td>${formatCount.format(point.population_65plus)}</td><td>${formatCount.format(point.accidents)}</td><td>${point.accidents_per_10k.toFixed(2)}</td></tr>`;
      }).join("\n")).join("\n");

      observeChartEntrance("#district-comparison .risk-comparison-plot");
      console.info("자치구 비교 추이 API 연결 완료", series.length);
    } catch (error) {
      console.error("자치구 비교 추이를 불러오지 못했어.", error);
    }
  }

  loadDistrictComparison();

  async function loadHotspotReview() {
    try {
      const response = await fetch(
        window.API_BASE + "/api/statistics/hotspots/review"
      );

      if (!response.ok) {
        throw new Error(`사고다발지역 검토 API 응답 오류: ${response.status}`);
      }

      const review = await response.json();
      const overlap = document.querySelector("#zone-overlap");
      const section = document.querySelector("#zone-review");
      const counts = overlap && overlap.querySelectorAll(".overlap-counts dd");
      const topBody = section && section.querySelector(".review-list > .review-table-wrap tbody");
      const restBody = section && section.querySelector(".review-details tbody");
      const restTitle = section && section.querySelector(".review-details summary");
      const chartSection = section && section.querySelector("[aria-labelledby='review-chart-title']");
      const chartList = chartSection && chartSection.querySelector(".review-chart ol");
      const chartCaption = chartSection && chartSection.querySelector(".audit-chart-caption");
      const chartSource = chartSection && chartSection.querySelector(".review-source");
      const candidateBody = section && section.querySelector(".review-candidates tbody");

      if (!counts || counts.length !== 3 || !topBody || !restBody || !restTitle || !chartList
          || !chartCaption || !chartSource || !candidateBody || !Array.isArray(review.items)) {
        throw new Error("검토 자료 표나 API 값을 확인해 줘.");
      }

      // 막대 그래프 세로 축이 0~10곳으로 고정돼 있어서, 넘으면 조용히 잘리지 않게 알려 준다.
      const tallest = Math.max(...review.districts.map((d) => d.overlapping + d.outside));
      if (tallest > 10) {
        throw new Error(`자치구 막대(${tallest}곳)가 그래프 축(10곳)보다 커. 축을 늘려 줘.`);
      }

      const escapeHtml = (text) =>
        String(text).replace(/[&<>"']/g, (char) => (
          { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]
        ));
      const rowHtml = (item) => {
        const distance = item.overlaps
          ? '<span class="review-badge">겹침</span>'
          : `${item.distance_m.toLocaleString("ko-KR")}m`;
        return `
          <tr><th scope="row">${escapeHtml(item.name)}</th><td>${item.crashes}건</td><td>${distance}</td></tr>`;
      };

      counts[0].textContent = `${review.total}곳`;
      counts[1].textContent = `${review.overlapping}곳`;
      counts[2].textContent = `${review.outside}곳`;

      const topCount = 12;
      topBody.innerHTML = review.items.slice(0, topCount).map(rowHtml).join("");
      restBody.innerHTML = review.items.slice(topCount).map(rowHtml).join("");
      restTitle.textContent = `나머지 ${Math.max(review.items.length - topCount, 0)}곳 자료 표 보기`;

      chartList.innerHTML = review.districts.map((d) => `
            <li aria-label="${escapeHtml(d.district)}, 겹침 ${d.overlapping}곳, 보호구역 밖 ${d.outside}곳"><div class="review-stack" aria-hidden="true"><span class="review-inside" style="--count:${d.overlapping}">${d.overlapping || ""}</span><span class="review-outside" style="--count:${d.outside}">${d.outside || ""}</span></div><span aria-hidden="true">${escapeHtml(d.district)}</span></li>`).join("");
      chartCaption.textContent =
        `${review.year}년 사고다발지역 선정 영역 수(곳) · 선정 지역이 있는 ${review.districts.length}개 자치구`;
      chartSource.innerHTML =
        `판정 가능한 ${review.total}곳 중 보호구역 밖은 <strong>${review.outside}곳(${review.outside_percent.toFixed(1)}%)</strong>입니다.`;

      candidateBody.innerHTML = review.candidates.map((c) => `
          <tr><th scope="row">${escapeHtml(c.district)}</th><td>${c.selected}</td><td>${c.outside}</td><td>${c.overlapping}</td><td>${c.undetermined}</td><td>${c.accidents_per_10k.toFixed(2)}</td></tr>`).join("");

      observeChartEntrance("#zone-review .review-chart");
      console.info("사고다발지역 검토 API 연결 완료", review.items.length);
    } catch (error) {
      console.error("사고다발지역 검토 자료를 불러오지 못했어.", error);
    }
  }

  loadHotspotReview();

  async function loadZoneOverview() {
    try {
      const response = await fetch(window.API_BASE + "/api/statistics/zone-overview");

      if (!response.ok) {
        throw new Error(`보호구역 현황 API 응답 오류: ${response.status}`);
      }

      const data = await response.json();
      const chart = document.querySelector(".school-zone-overview .zone-density");
      const source = document.querySelector(".school-zone-overview .compare-chart > .policy-source");
      const bars = chart ? chart.querySelectorAll(":scope > div[style*='--zone-width']") : [];
      const values = chart ? chart.querySelectorAll(".zone-density-value") : [];
      const people = chart ? chart.querySelectorAll(".zone-density-people strong") : [];

      if (!source || bars.length !== 2 || values.length !== 2 || people.length !== 2) {
        throw new Error("보호구역 현황 막대나 문구를 확인해 줘.");
      }

      // 축이 0~30곳이라 막대 너비는 30곳 대비 비율이야.
      [data.child, data.elderly].forEach((group, index) => {
        bars[index].style.setProperty("--zone-width", `${(group.zones_per_10k / 30 * 100).toFixed(4)}%`);
        values[index].textContent = `${group.zones_per_10k.toFixed(2)}곳`;
        people[index].textContent = `약 ${group.people_per_zone.toLocaleString("ko-KR")}명`;
      });
      source.textContent = `어린이 인구는 ${data.child.population.toLocaleString("ko-KR")}명이며 어린이보호구역은 ${data.child_zone_date.slice(0, 4)}년 기준 ${data.child.zones.toLocaleString("ko-KR")}곳입니다. 노인 인구는 ${data.elderly.population.toLocaleString("ko-KR")}명이며 노인보호구역은 ${data.elderly_year}년 기준 ${data.elderly.zones.toLocaleString("ko-KR")}곳입니다.`;

      observeChartEntrance("#school-zone-precedent .zone-density");
      console.info("서울 보호구역 현황 API 연결 완료", 2);
    } catch (error) {
      console.error("서울 보호구역 현황을 불러오지 못했어.", error);
    }
  }

  loadZoneOverview();

  async function loadChildCameraEffect() {
    try {
      const response = await fetch(window.API_BASE + "/api/traffic/child-camera-effect");

      if (!response.ok) {
        throw new Error(`어린이 무인단속카메라 전후 API 응답 오류: ${response.status}`);
      }

      const data = await response.json();
      const section = document.querySelector("#policy-school-zones")?.closest("section");
      const caption = section && section.querySelector(".audit-chart-caption");
      const columns = section ? section.querySelectorAll(".school-study-bars > div") : [];

      if (!caption || columns.length !== 2) {
        throw new Error("어린이 무인단속카메라 전후 막대를 확인해 줘.");
      }

      // 막대 높이는 기존 화면처럼 사고 1건당 3px이야.
      [["설치 전", data.before], ["설치 후", data.after]].forEach(([label, group], index) => {
        columns[index].querySelector("dt").innerHTML = `${label}<br>${group.period}년`;
        columns[index].querySelector("strong").textContent = `${group.accidents}건`;
        columns[index].querySelector("span").style.setProperty("--bar-height", `${group.accidents * 3}px`);
      });
      caption.textContent = `어린이 보행사고 ${data.before.accidents}건 → ${data.after.accidents}건 · ${data.accidents_reduction_percent}% 감소`;

      observeChartEntrance("#school-zone-precedent .school-study-bars");
      console.info("어린이보호구역 카메라 전후 API 연결 완료", 2);
    } catch (error) {
      console.error("어린이 무인단속카메라 전후 비교를 불러오지 못했어.", error);
    }
  }

  loadChildCameraEffect();

  async function loadZoneBudget() {
    try {
      const response = await fetch(window.API_BASE + "/api/budget/zone-improvement");

      if (!response.ok) {
        throw new Error(`보호구역 개선 예산 API 응답 오류: ${response.status}`);
      }

      const data = await response.json();
      const rows = document.querySelectorAll("#zone-budget .policy-law-table tbody tr");

      if (rows.length !== 4) {
        throw new Error("보호구역 개선 예산 표를 확인해 줘.");
      }

      // 예산서는 천원 단위라 10만 천원 = 1억 원이야. 1곳당 환산액은 서버가 만 원 단위로 계산해 줘.
      const billion = (thousandWon) => `${(thousandWon / 100000).toFixed(2)}억 원`;
      const number = (value) => value.toLocaleString("ko-KR");
      const cells = (row) => row.querySelectorAll("td");
      const lines = [
        [data.child, "2025", "곳", ""],
        [data.child, "2026", "곳", ""],
        [data.elderly_disabled, "2025", "곳 (노인)", " 이하"],
        [data.elderly_disabled, "2026", "곳 (노인)", " 이하"],
      ];

      lines.forEach(([project, year, zoneSuffix, limit], index) => {
        const td = cells(rows[index]);
        td[1].textContent = billion(project[`budget_${year}`]);
        td[2].textContent = `${number(project[`zones_${year}`])}${zoneSuffix}`;
        td[3].textContent = `약 ${number(project[`per_zone_${year}_man_won`])}만 원${limit}`;
      });


      const projects = [
        ["어린이보호구역 개선", data.child],
        ["노인·장애인보호구역 개선", data.elderly_disabled],
      ];
      for (const [chartId, perSite] of [
        ["zone-budget-chart", false],
        ["zone-per-site-chart", true],
      ]) {
        const values = project => perSite
          ? [project.per_zone_2025_man_won, project.per_zone_2026_man_won]
          : [project.budget_2025 / 100000, project.budget_2026 / 100000];
        const largest = Math.max(...projects.flatMap(([, project]) => values(project)));
        const tickUnit = perSite ? 100 : 50;
        const step = Math.max(1, Math.ceil(largest / (5 * tickUnit))) * tickUnit;
        const axisMax = step * 5;
        const changeFormat = new Intl.NumberFormat("ko-KR", {
          signDisplay: "exceptZero", maximumFractionDigits: 1, minimumFractionDigits: 1,
        });
        const groups = projects.map(([name, project], index) => {
          const [before, after] = values(project);
          const difference = after - before;
          const percent = before ? ` · ${changeFormat.format(difference / before * 100)}%` : "";
          const sign = difference < 0 ? "−" : difference > 0 ? "+" : "";
          const bars = [before, after].map(amount => `
            <div class="budget-track">
              <div class="budget-bar" style="height:${amount / axisMax * 100}%">
                <strong>${perSite ? number(amount) + "만 원" + (index === 1 ? " 이하" : "") : billion(amount * 100000)}</strong>
              </div>
            </div>`).join("");
          return `<div class="budget-group">
            <div class="budget-bars">${bars}</div>
            <div class="budget-years"><span>2025년</span><span>2026년</span></div>
            <h4>${name}</h4>
            ${perSite ? "" : `<p>전년 대비 ${sign}${billion(Math.abs(difference) * 100000)}${percent}</p>`}
          </div>`;
        });
        const ticks = Array.from({ length: 6 }, (_, index) => `<span>${(5 - index) * step}</span>`).join("");
        document.getElementById(chartId).innerHTML = `
          <p class="budget-unit">단위: ${perSite ? "만 원" : "억 원"}</p>
          <div class="budget-plot"><div class="budget-y-axis">${ticks}</div>${groups.join("")}</div>`;
      }

      observeChartEntrance("#zone-budget .budget-chart");
      console.info("보호구역 개선 예산 API 연결 완료", 4);
    } catch (error) {
      console.error("보호구역 개선 예산을 불러오지 못했어.", error);
    }
  }

  loadZoneBudget();

  // 65세 이상 사망자 상태별 도넛: 17번 CSV(API)로 기존 입체 도넛 모양을 그대로 다시 그려.
  // 보행 중 조각은 138° 방향으로 앞(아래)쪽에 띄우고(중심 115,84 · 두께 21),
  // 나머지는 그 끝에서 시계 방향으로 이륜차 → 승용차 → 자전거 → 그 외 순서야(중심 126,86 · 두께 14).
  function buildDonutSvg(values) {
    const OUTER = [104, 73], INNER = [42, 30];
    const MAIN = [126, 86], FRONT = [115, 84];
    const names = ["보행 중", "이륜차", "승용차", "자전거", "그 외"];
    // 조각 이름표 위치: 조각 가운데 각도에서 약간 비켜 놓은 값(원본 도넛을 따라 맞춘 값)
    const labelFit = [null, [0.52, 6.4], [0.584, -0.7], [0.618, 0.7], [0.458, -8.2]];
    const total = values.reduce((sum, value) => sum + value, 0);
    const span = values.map((value) => value / total * 360);
    const rad = (degree) => degree * Math.PI / 180;
    const fix = (value) => value.toFixed(2);
    const point = ([cx, cy], [rx, ry], degree) => [cx + rx * Math.cos(rad(degree)), cy + ry * Math.sin(rad(degree))];
    const at = ([x, y]) => `${fix(x)} ${fix(y)}`;
    const down = ([x, y], depth) => [x, y + depth];
    const large = (from, to) => (to - from > 180 ? 1 : 0);

    const frontStart = 138 - span[0] / 2, frontEnd = 138 + span[0] / 2;
    const slices = [{ start: frontStart, end: frontEnd, center: FRONT, depth: 21 }];
    let angle = frontEnd;
    for (let index = 1; index < 5; index += 1) {
      slices.push({ start: angle, end: angle + span[index], center: MAIN, depth: 14 });
      angle += span[index];
    }

    const surface = (slice, number) => {
      const a = point(slice.center, OUTER, slice.start), b = point(slice.center, OUTER, slice.end);
      const c = point(slice.center, INNER, slice.end), d = point(slice.center, INNER, slice.start);
      const flag = large(slice.start, slice.end);
      return `<path d="M ${at(a)} A 104 73 0 ${flag} 1 ${at(b)} L ${at(c)} A 42 30 0 ${flag} 0 ${at(d)} Z" fill="var(--slice-${number})" class="national-donut-surface" stroke="var(--edge-${number})"/>`;
    };
    // 벽면: 안쪽 벽은 위쪽 반(180~360°), 바깥 벽은 아래쪽 반(0~180° = 360~540°)만 보여.
    const wall = (slice, number, radii, from, to) => {
      const p = point(slice.center, radii, from), q = point(slice.center, radii, to);
      const [rx, ry] = radii;
      return `<path d="M ${at(p)} A ${rx} ${ry} 0 0 1 ${at(q)} L ${at(down(q, slice.depth))} A ${rx} ${ry} 0 0 0 ${at(down(p, slice.depth))} Z" fill="var(--side-${number})"/>`;
    };
    const radial = (slice, number, degree) => {
      const outer = point(slice.center, OUTER, degree), inner = point(slice.center, INNER, degree);
      return `<path d="M ${at(outer)} L ${at(inner)} L ${at(down(inner, slice.depth))} L ${at(down(outer, slice.depth))} Z" fill="var(--side-${number})"/>`;
    };

    const parts = [];
    for (let index = 1; index < 5; index += 1) {
      const slice = slices[index], number = index + 1;
      const innerFrom = Math.max(slice.start, 180), innerTo = Math.min(slice.end, 360);
      if (innerTo - innerFrom > 1e-9) parts.push(wall(slice, number, INNER, innerFrom, innerTo));
      const outerFrom = Math.max(slice.start, 360), outerTo = Math.min(slice.end, 540);
      if (outerTo - outerFrom > 1e-9) parts.push(wall(slice, number, OUTER, outerFrom, outerTo));
    }
    for (let index = 1; index < 5; index += 1) parts.push(surface(slices[index], index + 1));

    const front = slices[0];
    if (front.end > 180) parts.push(wall(front, 1, INNER, 180, front.end));
    if (front.start < 180) parts.push(wall(front, 1, OUTER, front.start, 180));
    parts.push(radial(front, 1, front.start), radial(front, 1, front.end), surface(front, 1));

    names.forEach((name, index) => {
      const count = `${values[index].toLocaleString("ko-KR")}명`;
      if (index === 0) {
        const x = FRONT[0] + 73 * Math.cos(rad(front.start + 33.9));
        parts.push(`<text class="national-slice-label national-slice-label-pedestrian" transform="translate(-25 -5)" x="${fix(x)}" y="133.05" style="--label-size: 11px"><tspan x="${fix(x)}">${name}</tspan><tspan x="${fix(x)}" dy="11">${count}</tspan></text>`);
        return;
      }
      const [fraction, shift] = labelFit[index];
      const middle = (slices[index].start + slices[index].end) / 2 + shift;
      const [x, y] = point(MAIN, [42 + fraction * 62, 30 + fraction * 43], middle);
      parts.push(`<text class="national-slice-label" x="${fix(x)}" y="${fix(y)}" style="--label-size: 9.5px"><tspan x="${fix(x)}">${name}</tspan><tspan x="${fix(x)}" dy="11">${count}</tspan></text>`);
    });
    parts.push(`<text class="national-donut-total" x="126" y="99">${total.toLocaleString("ko-KR")}<tspan>명</tspan></text>`);
    return parts.join("");
  }

  async function loadNationalDonuts() {
    try {
      const response = await fetch(window.API_BASE + "/api/traffic/national-deaths");

      if (!response.ok) {
        throw new Error(`전국 사망자 API 응답 오류: ${response.status}`);
      }

      const data = await response.json();
      const card = document.querySelector("#national-status")?.closest("article");
      const container = card && card.querySelector(".national-donuts");
      const note = card && card.querySelector(".national-note");
      const years = Array.isArray(data.years) ? data.years.filter((row) => row.elderly_by_mode) : [];

      if (!container || !note || years.length === 0) {
        throw new Error("상태별 도넛 자리나 API 값을 확인해 줘.");
      }

      const order = ["pedestrian", "two_wheeler", "car", "bicycle", "other"];
      const labels = ["보행 중", "이륜차 승차 중", "승용차 승차 중", "자전거 승차 중", "그 외(차감)"];
      const kept = new Set();

      for (const row of years) {
        const values = order.map((key) => row.elderly_by_mode[key]);
        const total = values.reduce((sum, value) => sum + value, 0);
        let figure = container.querySelector(`#national-donut-${row.year}`)?.closest("figure");

        if (!figure) {
          figure = document.createElement("figure");
          figure.className = "national-donut";
          figure.setAttribute("aria-labelledby", `national-donut-${row.year}`);
          figure.innerHTML = `<figcaption id="national-donut-${row.year}">${row.year}년</figcaption><svg class="national-donut-shape" viewBox="0 0 246 184" aria-hidden="true"></svg><p class="oecd-sr"></p><ul class="oecd-sr" role="list"></ul>`;
          container.append(figure);
        }

        figure.querySelector("svg").innerHTML = buildDonutSvg(values);
        figure.querySelector("p.oecd-sr").textContent = `65세 이상 사망자 합계 ${total.toLocaleString("ko-KR")}명`;
        figure.querySelector("ul.oecd-sr").innerHTML = values
          .map((value, index) => `<li>${labels[index]} ${value.toLocaleString("ko-KR")}명 (${(value / total * 100).toFixed(1)}%)</li>`)
          .join("");
        kept.add(`national-donut-${row.year}`);
      }

      for (const figure of container.querySelectorAll("figure.national-donut")) {
        if (!kept.has(figure.getAttribute("aria-labelledby"))) figure.remove();
      }

      const walkingLargest = years.every((row) => {
        const mode = row.elderly_by_mode;
        return mode.pedestrian > Math.max(mode.two_wheeler, mode.car, mode.bicycle, mode.other);
      });
      note.textContent = walkingLargest
        ? `단위 명 · 보행 중 사망이 ${years.length}년 연속 가장 많았습니다.`
        : "단위 명";

      observeChartEntrance("#national-fatalities .national-donut");
      console.info("65세 이상 사망자 상태 도넛 API 연결 완료", years.length);
    } catch (error) {
      console.error("65세 이상 사망자 상태 도넛을 불러오지 못했어.", error);
    }
  }

  loadNationalDonuts();
