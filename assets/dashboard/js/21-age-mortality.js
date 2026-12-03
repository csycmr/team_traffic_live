// 자료 1 · 연령집단별 보행사고·사망 — 비중 원그래프, 고령/비고령 배수 추이, 4년 합산 숫자판 (/api/analysis/age-mortality ← 42번 CSV)
(() => {
  const share = document.getElementById("ax-age-share");
  const ratio = document.getElementById("ax-age-ratio");
  const totals = document.getElementById("ax-age-totals");
  if (!share) return;
  AX.run("연령집단별 보행사고·사망", [share, ratio, totals], async () => {
    const { years, totals: t } = await AX.api("/api/analysis/age-mortality");
    const last = years[years.length - 1];
    AX.pies(share, [
      { label: "인구", value: last.elderly_population_share, tone: "muted" },
      { label: "보행사고", value: last.elderly_accident_share, tone: "old" },
      { label: "보행 사망", value: last.elderly_death_share, tone: "death" },
    ], { rest: "65세 미만" });
    share.insertAdjacentHTML("afterbegin", `<p class="ax-lead">${last.year}년 서울에서 65세 이상이 차지하는 비중</p>`);
    const times = (v) => AX.fmt(v, 1) + "배";
    AX.line(ratio, [
      { name: "보행 사망", tone: "death", points: years.map((y) => ({ x: y.year + "", y: y.death_rate_ratio })) },
      { name: "보행사고", tone: "old", points: years.map((y) => ({ x: y.year + "", y: y.accident_rate_ratio })) },
    ], { format: times, label: "인구 대비 보행사고·사망, 65세 이상 ÷ 65세 미만" });
    ratio.insertAdjacentHTML("afterbegin", `<p class="ax-lead">${last.year}년 65세 이상은 인구 대비 보행사고가 65세 미만의 ${times(last.accident_rate_ratio)}, 보행 사망은 ${times(last.death_rate_ratio)}</p>`);
    AX.tiles(totals, [
      { label: "사고 100건당 사망 · 65세 이상", value: AX.fmt(t.elderly_deaths_per_100_accidents, 2), unit: "명" },
      { label: "사고 100건당 사망 · 65세 미만", value: AX.fmt(t.other_deaths_per_100_accidents, 2), unit: "명" },
      { label: "인구 대비 보행사고 격차", value: AX.fmt(t.accident_rate_ratio, 2), unit: "배" },
      { label: "인구 대비 보행 사망 격차", value: AX.fmt(t.death_rate_ratio, 2), unit: "배" },
    ]);
    totals.insertAdjacentHTML("afterbegin", `<p class="ax-lead">${t.first_year}~${t.last_year}년 합산 · 고령 보행 사망 ${AX.fmt(t.elderly_deaths)}명 / 전체 ${AX.fmt(t.all_deaths)}명</p>`);
  });
})();
