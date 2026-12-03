// 동대문구·도봉구 고령 보행자 사고 상세 (02번, 2022~2025)
(() => {
  const root = document.getElementById("ax-crash-detail");
  const counts = document.getElementById("ax-crash-counts");
  if (!root) return;
  AX.run("동대문·도봉 사고 상세", [root, counts], async () => {
    const rows = await AX.csv("02_사고상세_동대문도봉.csv");
    const A = "동대문구", B = "도봉구";
    const byGu = { [A]: rows.filter((r) => r.자치구명 === A), [B]: rows.filter((r) => r.자치구명 === B) };
    const years = [...new Set(rows.map((r) => r.사고연도))].sort();
    AX.tiles(counts, [
      { label: `${A} 사고`, value: AX.fmt(byGu[A].length), unit: "건" },
      { label: `${A} 사망`, value: AX.fmt(AX.sum(byGu[A], "사망자수")), unit: "명" },
      { label: `${B} 사고`, value: AX.fmt(byGu[B].length), unit: "건" },
      { label: `${B} 사망`, value: AX.fmt(AX.sum(byGu[B], "사망자수")), unit: "명" },
    ]);
    counts.insertAdjacentHTML("afterbegin", `<p class="ax-lead">${years[0]}~${years.at(-1)}년 65세 이상 보행자 피해 사고</p>`);

    const share = (list, key, value) => list.filter((r) => r[key] === value).length / list.length * 100;
    const blocks = [
      { title: "사고 내용", key: "사고내용" },
      { title: "도로 형태", key: "도로형태_대분류" },
      { title: "사고 유형", key: "사고유형_소분류", limit: 6 },
      { title: "가해 차종", key: "가해운전자 차종", limit: 6 },
      { title: "법규 위반", key: "법규위반", limit: 5 },
      { title: "주간·야간", key: "주야" },
    ];
    root.innerHTML = `<div class="ax-legend"><span style="--swatch:#70edc8">${A}</span><span style="--swatch:#f2b46d">${B}</span><span>각 구 사고 중 비중(%)</span></div>
      <div class="ax-grid">${blocks.map((b, i) => `<div><h4 class="audit-heading">${b.title}</h4><div id="ax-crash-block-${i}"></div></div>`).join("")}</div>`;
    blocks.forEach((b, i) => {
      const values = [...AX.groupBy(rows, b.key)].sort((p, q) => q[1].length - p[1].length).map(([v]) => v).slice(0, b.limit || 99);
      AX.pairBars(document.getElementById(`ax-crash-block-${i}`), values.map((v) => ({
        label: v || "미상", a: share(byGu[A], b.key, v), b: share(byGu[B], b.key, v),
      })), { format: (v) => AX.fmt(v, 1) });
    });
    // 가해 차종별 사망: 화물차 등 대형 차량의 치명도 확인용
    const deathByVehicle = [...AX.groupBy(rows, "가해운전자 차종")].map(([v, list]) => ({ label: v, accidents: list.length, deaths: AX.sum(list, "사망자수") }))
      .filter((d) => d.deaths > 0).sort((p, q) => q.deaths - p.deaths);
    root.insertAdjacentHTML("beforeend", `<p class="ax-note">가해 차종별 사망(두 구 합계): ${deathByVehicle.map((d) => `${d.label} ${d.deaths}명/사고 ${d.accidents}건`).join(" · ")}.</p>`);
  });
})();
