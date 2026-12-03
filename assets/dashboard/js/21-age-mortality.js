// 자료 1 · 연령집단별 보행사고·사망 (/api/analysis/age-mortality ← 42번 CSV)
(() => {
  const share = document.getElementById("ax-age-share");
  const rates = document.getElementById("ax-age-rates");
  const deaths = document.getElementById("ax-age-death-rates");
  const totals = document.getElementById("ax-age-totals");
  if (!share) return;
  AX.run("연령집단별 보행사고·사망", [share, rates, deaths, totals], async () => {
    const { years, totals: t } = await AX.api("/api/analysis/age-mortality");
    const last = years[years.length - 1];
    AX.bars(share, [
      { label: "인구", value: last.elderly_population_share, tone: "muted" },
      { label: "보행사고", value: last.elderly_accident_share, tone: "old" },
      { label: "보행 사망", value: last.elderly_death_share, tone: "death" },
    ], { max: 100, format: (v) => AX.fmt(v, 1) + "%", title: `${last.year}년 서울에서 65세 이상이 차지하는 비중` });
    share.insertAdjacentHTML("afterbegin", `<p class="ax-lead">${last.year}년 서울에서 65세 이상이 차지하는 비중</p>`);
    const series = (old, other) => [
      { name: "65세 이상", tone: "old", points: years.map((y) => ({ x: y.year + "", y: y[old] })) },
      { name: "65세 미만", tone: "muted", points: years.map((y) => ({ x: y.year + "", y: y[other] })) },
    ];
    AX.line(rates, series("elderly_accidents_per_10k", "other_accidents_per_10k"), { format: (v) => AX.fmt(v, 1), label: "인구 1만 명당 보행사고" });
    AX.line(deaths, series("elderly_deaths_per_100k", "other_deaths_per_100k"), { format: (v) => AX.fmt(v, 1), label: "인구 10만 명당 보행 사망" });
    AX.tiles(totals, [
      { label: "사고 100건당 사망 · 65세 이상", value: AX.fmt(t.elderly_deaths_per_100_accidents, 2), unit: "명" },
      { label: "사고 100건당 사망 · 65세 미만", value: AX.fmt(t.other_deaths_per_100_accidents, 2), unit: "명" },
      { label: "인구 대비 보행사고 격차", value: AX.fmt(t.accident_rate_ratio, 2), unit: "배" },
      { label: "인구 대비 보행 사망 격차", value: AX.fmt(t.death_rate_ratio, 2), unit: "배" },
    ]);
    totals.insertAdjacentHTML("afterbegin", `<p class="ax-lead">${t.first_year}~${t.last_year}년 합산 · 고령 보행 사망 ${AX.fmt(t.elderly_deaths)}명 / 전체 ${AX.fmt(t.all_deaths)}명</p>`);
  });
})();
