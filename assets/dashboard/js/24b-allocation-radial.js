// 자료 4-2 · 같은 배분 자료를 원형 막대로 (/api/analysis/allocation ← 41번). 자료 4와 비교용.
(() => {
  const chart = document.getElementById("ax-radial-chart");
  const riskSelect = document.getElementById("ax-radial-risk");
  const supplySelect = document.getElementById("ax-radial-supply");
  const summary = document.getElementById("ax-radial-summary");
  if (!chart) return;
  const RISK = {
    hotspot: { name: "2025 고령 보행 사고다발지역", key: "hotspot_share" },
    accident: { name: "2025 고령 보행사고", key: "accident_share" },
    death: { name: "2022~25 고령 보행 사망", key: "death_share" },
    walk: { name: "70세 이상 도보 도착량", key: "walk_share" },
  };
  const SUPPLY = { count: { name: "노인보호구역 수", key: "zone_count_share" }, area: { name: "노인보호구역 경계 면적", key: "zone_area_share" } };
  AX.run("자치구별 배분 원형 막대", [chart], async () => {
    const data = await AX.api("/api/analysis/allocation");
    const draw = () => {
      const risk = RISK[riskSelect.value], supply = SUPPLY[supplySelect.value];
      const rows = data.districts.map((d) => ({ label: d.district, value: d[risk.key] - d[supply.key] })).sort((p, q) => q.value - p.value);
      AX.radial(chart, rows, { label: `${risk.name} 몫 − ${supply.name} 몫` });
      summary.textContent = `막대 = ${risk.name} 몫 − ${supply.name} 몫(%p). 12시 방향부터 시계 방향으로 격차가 큰 순. 바깥(초록)은 위험에 비해 보호구역이 부족한 구, 안쪽(파랑)은 보호구역이 더 많은 구.`;
    };
    riskSelect.addEventListener("change", draw);
    supplySelect.addEventListener("change", draw);
    draw();
  });
})();
