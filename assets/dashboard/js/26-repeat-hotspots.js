// 자료 6 · 2025년 고령 보행 사고다발지역 71곳의 반복 선정과 최신 보호구역 (/api/analysis/repeat-hotspots ← 40번)
(() => {
  const streak = document.getElementById("ax-repeat-streak");
  const list = document.getElementById("ax-repeat-table");
  if (!streak) return;
  AX.run("반복 사고다발지역", [streak, list], async () => {
    const data = await AX.api("/api/analysis/repeat-hotspots");
    AX.bars(streak, data.streaks.map((s) => ({
      label: `${s.streak}회 연속`, display: `${s.sites}곳 (겹침 ${s.overlapping})`,
      parts: [{ value: s.overlapping, tone: "zone" }, { value: s.sites - s.overlapping, tone: "old" }],
    })), { title: "2025년부터 거슬러 연속 선정된 횟수" });
    streak.insertAdjacentHTML("afterbegin", `<div class="ax-legend"><span style="--swatch:#8fb8ff">최신 보호구역 경계와 겹침</span><span style="--swatch:#70edc8">겹치지 않음</span></div>`);
    AX.table(list, [
      { key: "district", label: "자치구" },
      { key: "name", label: "지점" },
      { key: (s) => `<span class="ax-dots" aria-label="${data.years.filter((_, i) => s.selected[i]).join(", ")}년 선정">${s.selected.map((m) => m ? "<b>●</b>" : "<i>○</i>").join("")}</span>`,
        label: data.years.map((y) => String(y).slice(2)).join(" "), html: true },
      { key: "streak", label: "연속", num: true },
      { key: "total", label: "누적", num: true },
      { key: (s) => s.overlap ? "겹침" : `${AX.fmt(s.distance_m)}m`, label: "최근접 보호구역까지", num: true },
      { key: "nearest", label: "최근접 보호구역" },
    ], data.sites, { focus: (s) => s.streak >= 3 && !s.overlap });
  });
})();
