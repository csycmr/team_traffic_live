// 자료 1 · 연령집단별 보행사고·사망 — 비중 물높이 큐브, 4년 합산 숫자판, 고령/비고령 배수 픽토그램
// (/api/analysis/age-mortality ← 42번 CSV)
(() => {
  const share = document.getElementById("ax-age-share");
  const ratio = document.getElementById("ax-age-ratio");
  const totals = document.getElementById("ax-age-totals");
  if (!share) return;
  AX.run("연령집단별 보행사고·사망", [share, ratio, totals], async () => {
    const { years, totals: t } = await AX.api("/api/analysis/age-mortality");
    const last = years[years.length - 1];
    AX.cubes(share, [
      { label: "인구", value: last.elderly_population_share, tone: "muted" },
      { label: "보행사고", value: last.elderly_accident_share, tone: "old" },
      { label: "보행 사망", value: last.elderly_death_share, tone: "death" },
    ], { rest: "65세 미만" });
    share.insertAdjacentHTML("afterbegin", `<p class="ax-lead">${last.year}년 서울에서 65세 이상이 차지하는 비중</p>`);

    AX.tiles(totals, [
      { label: "사고 100건당 사망 · 65세 이상", value: AX.fmt(t.elderly_deaths_per_100_accidents, 2), unit: "명" },
      { label: "사고 100건당 사망 · 65세 미만", value: AX.fmt(t.other_deaths_per_100_accidents, 2), unit: "명" },
      { label: "인구 대비 보행사고 격차", value: AX.fmt(t.accident_rate_ratio, 2), unit: "배" },
      { label: "인구 대비 보행 사망 격차", value: AX.fmt(t.death_rate_ratio, 2), unit: "배" },
    ]);
    totals.querySelector(".ax-tiles").classList.add("is-quad");
    totals.insertAdjacentHTML("afterbegin", `<p class="ax-lead">${t.first_year}~${t.last_year}년 합산 · 고령 보행 사망 ${AX.fmt(t.elderly_deaths)}명 / 전체 ${AX.fmt(t.all_deaths)}명</p>`);

    // 왼쪽: 보행사고 배수(해마다 비슷해 4년 합산 값 하나로), 오른쪽: 연도별 보행 사망 배수
    const x = (v) => AX.fmt(v, 1);
    const yearly = years.map((y) => `${String(y.year).slice(2)}년 ${x(y.accident_rate_ratio)}`).join(" · ");
    ratio.innerHTML = `<div class="ax-picto">
      <section class="ax-picto-acc" aria-label="보행사고 배수">
        <h4 class="audit-heading">보행사고 · ${t.first_year}~${t.last_year}년 합산</h4>
        <div class="ax-picto-pair">
          <figure><figcaption>65세 미만</figcaption>${AX.people(1, "muted", { cls: "is-big" })}<b>1명</b></figure>
          <figure><figcaption>65세 이상</figcaption>${AX.people(t.accident_rate_ratio, "old", { cls: "is-big" })}<b class="is-old">${x(t.accident_rate_ratio)}명</b></figure>
        </div>
        <p class="ax-picto-note">연도별 ${yearly}배 · 해마다 비슷해 합산값으로 표시</p>
      </section>
      <section class="ax-picto-death" aria-label="연도별 보행 사망 배수">
        <h4 class="audit-heading">보행 사망 · 65세 미만 1명일 때 65세 이상은</h4>
        <div class="ax-picto-rows">${years.map((y) => `<div class="ax-picto-row">
          <span class="ax-picto-year">${y.year}</span>
          ${AX.people(1, "muted")}<span class="ax-picto-vs">:</span>
          ${AX.people(y.death_rate_ratio, "death")}
          <b class="is-death">${x(y.death_rate_ratio)}명</b></div>`).join("")}</div>
      </section>
    </div>`;
    ratio.insertAdjacentHTML("afterbegin", `<p class="ax-lead">인구 규모를 같게 맞추면, 65세 미만 1명이 다칠 때 65세 이상은 ${x(t.accident_rate_ratio)}명이 다치고, ${last.year}년 보행 사망은 ${x(last.death_rate_ratio)}명이다</p>`);
  });
})();
