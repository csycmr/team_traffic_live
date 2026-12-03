// 자료 2 · 어린이·고령 인구와 보호구역 수 (/api/analysis/population-zones ← 25·26번)
(() => {
  const trend = document.getElementById("ax-pop-trend");
  const zones = document.getElementById("ax-zone-counts");
  const perCapita = document.getElementById("ax-zone-per-capita");
  if (!trend) return;
  AX.run("어린이·고령 인구와 보호구역", [trend, zones, perCapita], async () => {
    const data = await AX.api("/api/analysis/population-zones");
    const pop = data.population;
    AX.line(trend, [
      { name: "65세 이상", tone: "old", points: pop.map((p) => ({ x: p.year + "", y: p.elderly / 1e4 })) },
      { name: "0~12세", tone: "young", points: pop.map((p) => ({ x: p.year + "", y: p.children / 1e4 })) },
    ], { format: (v) => AX.fmt(v, 0) + "만", label: "서울 어린이·고령 인구 추이" });
    trend.insertAdjacentHTML("beforeend", `<p class="ax-note">${pop[0].year}→${pop[pop.length - 1].year}년 0~12세 ${AX.fmt(data.children_change_percent, 1)}%, 65세 이상 +${AX.fmt(data.elderly_change_percent, 1)}%. 각 연도 12월 주민등록인구.</p>`);
    AX.pairBars(zones, data.zones.map((z) => ({ label: z.year + "년", a: z.elderly_zones, b: z.child_zones })), { toneA: "old", toneB: "young", format: (v) => AX.fmt(v) + "곳" });
    zones.insertAdjacentHTML("afterbegin", `<div class="ax-legend"><span style="--swatch:#70edc8">노인보호구역</span><span style="--swatch:#f2b46d">어린이보호구역</span></div>`);
    AX.table(perCapita, [
      { key: "year", label: "연도" },
      { key: (z) => AX.fmt(z.child_zones_per_10k, 2), label: "어린이 1만 명당", num: true },
      { key: (z) => AX.fmt(z.elderly_zones_per_10k, 2), label: "노인 1만 명당", num: true },
      { key: (z) => AX.fmt(z.ratio, 1) + "배", label: "격차", num: true },
    ], data.zones);
  });
})();
