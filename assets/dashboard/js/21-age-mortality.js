// 연령집단별 보행사고·사망 비교 (42번 CSV: 01번 패널 재집계)
(() => {
  const share = document.getElementById("ax-age-share");
  const rates = document.getElementById("ax-age-rates");
  const deaths = document.getElementById("ax-age-death-rates");
  const totals = document.getElementById("ax-age-totals");
  if (!share) return;
  AX.run("연령집단별 보행사고·사망", [share, rates, deaths, totals], async () => {
    const rows = (await AX.csv("42_서울_연령집단별_보행사고_사망비교.csv")).map((r) => Object.fromEntries(Object.entries(r).map(([k, v]) => [k, AX.num(v)])));
    rows.sort((a, b) => a.연도 - b.연도);
    const last = rows[rows.length - 1];
    AX.bars(share, [
      { label: "인구", value: last.고령인구 / last.총인구 * 100, tone: "muted" },
      { label: "보행사고", value: last.고령보행사고 / last.전체보행사고 * 100, tone: "old" },
      { label: "보행 사망", value: last.고령보행사망 / last.전체보행사망 * 100, tone: "death" },
    ], { max: 100, format: (v) => AX.fmt(v, 1) + "%", title: `${last.연도}년 서울에서 65세 이상이 차지하는 비중` });
    share.insertAdjacentHTML("afterbegin", `<p class="ax-lead">${last.연도}년 서울에서 65세 이상이 차지하는 비중</p>`);

    const series = (key, base, scale) => [
      { name: "65세 이상", tone: "old", points: rows.map((r) => ({ x: r.연도 + "", y: r["고령" + key] / r.고령인구 * scale })) },
      { name: "65세 미만", tone: "muted", points: rows.map((r) => ({ x: r.연도 + "", y: r["비고령" + key] / r.비고령인구 * scale })) },
    ];
    AX.line(rates, series("보행사고", "인구", 1e4), { format: (v) => AX.fmt(v, 1), label: "인구 1만 명당 보행사고" });
    AX.line(deaths, series("보행사망", "인구", 1e5), { format: (v) => AX.fmt(v, 1), label: "인구 10만 명당 보행 사망" });

    const t = rows.reduce((acc, r) => { for (const k of Object.keys(r)) acc[k] = (acc[k] || 0) + r[k]; return acc; }, {});
    const oldAcc = t.고령보행사고 / t.고령인구, youngAcc = t.비고령보행사고 / t.비고령인구;
    const oldDeath = t.고령보행사망 / t.고령인구, youngDeath = t.비고령보행사망 / t.비고령인구;
    AX.tiles(totals, [
      { label: "사고 100건당 사망 · 65세 이상", value: AX.fmt(t.고령보행사망 / t.고령보행사고 * 100, 2), unit: "명" },
      { label: "사고 100건당 사망 · 65세 미만", value: AX.fmt(t.비고령보행사망 / t.비고령보행사고 * 100, 2), unit: "명" },
      { label: "인구 대비 보행사고 격차", value: AX.fmt(oldAcc / youngAcc, 2), unit: "배" },
      { label: "인구 대비 보행 사망 격차", value: AX.fmt(oldDeath / youngDeath, 2), unit: "배" },
    ]);
    totals.insertAdjacentHTML("afterbegin", `<p class="ax-lead">${rows[0].연도}~${last.연도}년 합산 · 고령 보행 사망 ${AX.fmt(t.고령보행사망)}명 / 전체 ${AX.fmt(t.전체보행사망)}명</p>`);
  });
})();
