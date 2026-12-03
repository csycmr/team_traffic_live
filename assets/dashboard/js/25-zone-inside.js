// 자료 5 · 노인보호구역 190곳 경계 안·주변 100m 고령 보행사고 (/api/analysis/zone-accidents ← 38·39번)
(() => {
  const yearly = document.getElementById("ax-inside-yearly");
  const counts = document.getElementById("ax-inside-counts");
  const top = document.getElementById("ax-inside-top");
  if (!yearly) return;
  AX.run("노인보호구역 안팎 사고", [yearly, counts, top], async () => {
    const data = await AX.api("/api/analysis/zone-accidents");
    AX.bars(yearly, data.years.map((y) => ({
      label: y.year + "년", display: `안 ${AX.fmt(y.inside)} · 밖 ${AX.fmt(y.outside)}`,
      parts: [{ value: y.inside, tone: "old" }, { value: y.outside, tone: "out" }],
    })), { title: "연도별 경계 안·주변 100m 사고" });
    yearly.insertAdjacentHTML("afterbegin", `<div class="ax-legend"><span style="--swatch:#70edc8">경계 안</span><span style="--swatch:#3f5770">경계 밖 100m 이내</span></div>`);
    yearly.insertAdjacentHTML("beforeend", `<p class="ax-note">${data.years[0].year}~${data.years[data.years.length - 1].year}년 합계 안 ${AX.fmt(data.inside_total)}건 · 밖 ${AX.fmt(data.outside_total)}건 (시설 간 중복 제거, ${data.facilities}곳).</p>`);
    AX.tiles(counts, [
      { label: "경계 안 사고가 있었던 곳", value: AX.fmt(data.inside_any), unit: "곳" },
      { label: "경계 안 2개년 이상 사고", value: AX.fmt(data.inside_two_years), unit: "곳" },
      { label: "안 0건 · 밖에서만 사고", value: AX.fmt(data.outside_only), unit: "곳" },
      { label: "안팎 모두 0건", value: AX.fmt(data.none), unit: "곳" },
    ]);
    AX.bars(top, data.top.map((f) => ({
      label: f.name, sub: f.designated_year ? `${f.designated_year}년 지정` : "", display: `${AX.fmt(f.inside)} · ${AX.fmt(f.outside)}`,
      parts: [{ value: f.inside, tone: "old" }, { value: f.outside, tone: "out" }],
    })), { title: "4년 합계 사고가 많은 노인보호구역" });
  });
})();
