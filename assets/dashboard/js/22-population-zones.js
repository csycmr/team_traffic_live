// 자료 2 · 어린이·고령 인구와 보호구역 수 (/api/analysis/population-zones ← 25·26번)
(() => {
  const trend = document.getElementById("ax-pop-trend");
  const zones = document.getElementById("ax-zone-counts");
  const perCapita = document.getElementById("ax-zone-per-capita");
  if (!trend) return;
  AX.run("어린이·고령 인구와 보호구역", [trend, zones, perCapita], async () => {
    const data = await AX.api("/api/analysis/population-zones");
    const pop = data.population;
    // 카드 크기에 맞춰 그린다(글자 크기 유지). 창 크기가 바뀌면 다시 그린다.
    const note = `<p class="ax-note">${pop[0].year}→${pop[pop.length - 1].year}년 0~12세 ${AX.fmt(data.children_change_percent, 1)}%, 65세 이상 +${AX.fmt(data.elderly_change_percent, 1)}%. 각 연도 12월 주민등록인구.</p>`;
    const drawTrend = () => {
      const w = trend.clientWidth, h = trend.clientHeight;
      const fitted = w > 300 && h > 260;
      trend.innerHTML = "";
      AX.line(trend, [
        { name: "65세 이상", tone: "old", points: pop.map((p) => ({ x: p.year + "", y: p.elderly / 1e4 })) },
        { name: "0~12세", tone: "young", points: pop.map((p) => ({ x: p.year + "", y: p.children / 1e4 })) },
      ], { format: (v) => AX.fmt(v, 0) + "만", label: "서울 어린이·고령 인구 추이", width: fitted ? w : 600, height: fitted ? h - 70 : 300 });
      trend.insertAdjacentHTML("beforeend", note);
    };
    drawTrend();
    let resizeTimer;
    window.addEventListener("resize", () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(drawTrend, 150); });
    // 연말 보호구역 수: 1점 = 1곳 산점도, 연도 선택
    const years = data.zones.map((z) => z.year);
    zones.innerHTML = `<div class="ax-dot-head">
        <div class="ax-legend" id="ax-zone-legend"></div>
        <label class="ax-select"><select id="ax-zone-year" aria-label="연도 선택">${years.map((y) => `<option value="${y}"${y === years[years.length - 1] ? " selected" : ""}>${y}년</option>`).join("")}</select></label>
      </div><div class="ax-dot-box"></div><p class="ax-pie-key">점 1개 = 보호구역 1곳 · 연말 기준</p>`;
    const box = zones.querySelector(".ax-dot-box");
    const legend = zones.querySelector("#ax-zone-legend");
    const draw = (year) => {
      const z = data.zones.find((item) => item.year === Number(year));
      AX.dotField(box, [
        { label: "어린이보호구역", count: z.child_zones, tone: "young" },
        { label: "노인보호구역", count: z.elderly_zones, tone: "old" },
      ]);
      legend.innerHTML = `<span style="--swatch:#f2b46d">어린이보호구역 ${AX.fmt(z.child_zones)}곳</span><span style="--swatch:#70edc8">노인보호구역 ${AX.fmt(z.elderly_zones)}곳</span>`;
    };
    zones.querySelector("#ax-zone-year").addEventListener("change", (event) => draw(event.target.value));
    draw(years[years.length - 1]);
    AX.table(perCapita, [
      { key: "year", label: "연도" },
      { key: (z) => AX.fmt(z.child_zones_per_10k, 2), label: "어린이 1만 명당", num: true },
      { key: (z) => AX.fmt(z.elderly_zones_per_10k, 2), label: "노인 1만 명당", num: true },
      { key: (z) => AX.fmt(z.ratio, 1) + "배", label: "격차", num: true },
    ], data.zones);
    perCapita.querySelector(".ax-table").classList.add("is-even", "is-large");
  });
})();
