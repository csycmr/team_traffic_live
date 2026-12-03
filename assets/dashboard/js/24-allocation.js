// 자료 4 · 자치구별 고령 보행 위험과 노인보호구역 배분, 격차 막대 (/api/analysis/allocation ← 41번)
(() => {
  const chart = document.getElementById("ax-allocation-chart");
  const riskSelect = document.getElementById("ax-allocation-risk");
  const supplySelect = document.getElementById("ax-allocation-supply");
  const summary = document.getElementById("ax-allocation-summary");
  if (!chart) return;
  const RISK = {
    hotspot: { name: "2025 고령 보행 사고다발지역", key: "hotspot_share" },
    accident: { name: "2025 고령 보행사고", key: "accident_share" },
    death: { name: "2022~25 고령 보행 사망", key: "death_share" },
    walk: { name: "70세 이상 도보 도착량", key: "walk_share" },
  };
  const SUPPLY = { count: { name: "노인보호구역 수", key: "zone_count_share" }, area: { name: "노인보호구역 경계 면적", key: "zone_area_share" } };
  AX.run("자치구별 위험과 보호구역 배분", [chart], async () => {
    const data = await AX.api("/api/analysis/allocation");
    const draw = () => {
      const risk = RISK[riskSelect.value], supply = SUPPLY[supplySelect.value];
      const rows = data.districts.map((d) => ({ label: d.district, a: d[supply.key], b: d[risk.key], value: d[risk.key] - d[supply.key] }))
        .sort((p, q) => q.value - p.value);
      AX.diverging(chart, rows, { posLabel: `${risk.name} 몫이 더 큼(보호구역 부족)`, negLabel: `${supply.name} 몫이 더 큼` });
      const rho = Object.entries(RISK).map(([key, item]) => {
        const found = data.correlations.find((c) => c.supply === supplySelect.value && c.risk === key);
        return `${item.name} ${AX.fmt(found?.spearman, 2)}`;
      });
      summary.textContent = `${supply.name}와 각 위험 지표의 25개 구 순위상관(스피어만): ${rho.join(" · ")}. 막대 = 위험 몫 − 보호구역 몫(%p). 오른쪽 끝 작은 글씨는 보호구역 몫 → 위험 몫.`;
    };
    riskSelect.addEventListener("change", draw);
    supplySelect.addEventListener("change", draw);
    draw();
  });
})();
