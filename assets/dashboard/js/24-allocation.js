// 자치구별 고령 보행 위험과 노인보호구역 배분 (41번 CSV)
(() => {
  const chart = document.getElementById("ax-allocation-chart");
  const riskSelect = document.getElementById("ax-allocation-risk");
  const supplySelect = document.getElementById("ax-allocation-supply");
  const summary = document.getElementById("ax-allocation-summary");
  if (!chart) return;
  const RISK = {
    hotspot: { name: "2025 고령 보행 사고다발지역", share: "다발지역수_비중_pct", raw: "2025_다발지역수" },
    accident: { name: "2025 고령 보행사고", share: "사고건수_비중_pct", raw: "2025_고령보행사고" },
    death: { name: "2022~25 고령 보행 사망", share: "4개년사망자_비중_pct", raw: "2022_2025_고령보행사망" },
    walk: { name: "70세 이상 도보 도착량", share: "도보도착량_비중_pct", raw: "2025_70세이상_표본4개월_도보도착량" },
  };
  const SUPPLY = {
    count: { name: "노인보호구역 수", share: "보호구역수_비중_pct", raw: "2025_보호구역수" },
    area: { name: "노인보호구역 경계 면적", share: "경계면적합_비중_pct", raw: "2026_경계면적합_m2" },
  };
  AX.run("자치구별 위험과 보호구역 배분", [chart], async () => {
    const rows = await AX.csv("41_서울_자치구별_고령보행위험_보호구역배분.csv");
    const draw = () => {
      const risk = RISK[riskSelect.value], supply = SUPPLY[supplySelect.value];
      const data = rows.map((r) => ({ label: r.자치구명, a: AX.num(r[supply.share]), b: AX.num(r[risk.share]) }))
        .sort((p, q) => (q.b - q.a) - (p.b - p.a));
      AX.dumbbell(chart, data, { nameA: `${supply.name} 비중`, nameB: `${risk.name} 비중` });
      const rho = AX.spearman(rows.map((r) => AX.num(r[supply.raw])), rows.map((r) => AX.num(r[risk.raw])));
      const pairs = Object.values(RISK).map((item) => `${item.name} ${AX.fmt(AX.spearman(rows.map((r) => AX.num(r[supply.raw])), rows.map((r) => AX.num(r[item.raw]))), 2)}`);
      summary.textContent = `25개 구 순위상관(스피어만) · ${supply.name} 기준: 선택한 지표 ${AX.fmt(rho, 2)} / ${pairs.join(" · ")}. 위에서부터 위험 몫이 보호구역 몫보다 큰 구.`;
    };
    riskSelect.addEventListener("change", draw);
    supplySelect.addEventListener("change", draw);
    draw();
  });
})();
