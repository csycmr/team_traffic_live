// 어린이·고령 인구와 보호구역 수 (25·26번 CSV)
(() => {
  const trend = document.getElementById("ax-pop-trend");
  const zones = document.getElementById("ax-zone-counts");
  const perCapita = document.getElementById("ax-zone-per-capita");
  if (!trend) return;
  AX.run("어린이·고령 인구와 보호구역", [trend, zones, perCapita], async () => {
    const [population, zoneRows] = await Promise.all([
      AX.csv("26_서울_어린이고령인구_연도별.csv"),
      AX.csv("25_서울_어린이노인보호구역_연도별.csv"),
    ]);
    const yearEnd = population.filter((r) => r.기준시점.endsWith("-12"));
    AX.line(trend, [
      { name: "65세 이상", tone: "old", points: yearEnd.map((r) => ({ x: r.기준시점.slice(0, 4), y: AX.num(r.고령인구_65세이상) / 1e4 })) },
      { name: "0~12세", tone: "young", points: yearEnd.map((r) => ({ x: r.기준시점.slice(0, 4), y: AX.num(r.어린이인구_0_12세) / 1e4 })) },
    ], { format: (v) => AX.fmt(v, 0) + "만", label: "서울 어린이·고령 인구 추이" });
    const first = yearEnd[0], last = yearEnd[yearEnd.length - 1];
    const change = (key) => (AX.num(last[key]) / AX.num(first[key]) - 1) * 100;
    trend.insertAdjacentHTML("beforeend", `<p class="ax-note">${first.기준시점.slice(0, 4)}→${last.기준시점.slice(0, 4)}년 0~12세 ${AX.fmt(change("어린이인구_0_12세"), 1)}%, 65세 이상 +${AX.fmt(change("고령인구_65세이상"), 1)}%. 각 연도 12월 주민등록인구.</p>`);

    const childPop = Object.fromEntries(yearEnd.map((r) => [r.기준시점.slice(0, 4), AX.num(r.어린이인구_0_12세)]));
    AX.pairBars(zones, zoneRows.map((r) => ({ label: r.연도 + "년", a: AX.num(r.노인보호구역수), b: AX.num(r.어린이보호구역수) })), { toneA: "old", toneB: "young", format: (v) => AX.fmt(v) + "곳" });
    zones.insertAdjacentHTML("afterbegin", `<div class="ax-legend"><span style="--swatch:#70edc8">노인보호구역</span><span style="--swatch:#f2b46d">어린이보호구역</span></div>`);

    AX.table(perCapita, [
      { key: "연도", label: "연도" },
      { key: (r) => AX.fmt(AX.num(r.어린이보호구역수) / childPop[r.연도] * 1e4, 2), label: "어린이 1만 명당", num: true },
      { key: (r) => AX.fmt(AX.num(r.고령인구1만명당_노인보호구역수), 2), label: "노인 1만 명당", num: true },
      { key: (r) => AX.fmt(AX.num(r.어린이보호구역수) / childPop[r.연도] / AX.num(r.고령인구1만명당_노인보호구역수) * 1e4, 1) + "배", label: "격차", num: true },
    ], zoneRows);
  });
})();
