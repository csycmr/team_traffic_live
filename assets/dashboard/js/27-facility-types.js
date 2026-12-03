// 자료 7 · 노인보호구역 지정 대상 시설 유형 (/api/analysis/facility-types ← 33·34번, 잠정 분류)
(() => {
  const types = document.getElementById("ax-facility-types");
  const byGu = document.getElementById("ax-facility-by-gu");
  if (!types) return;
  AX.run("노인보호구역 시설 유형", [types, byGu], async () => {
    const data = await AX.api("/api/analysis/facility-types");
    AX.bars(types, data.types.map((t) => ({
      label: t.type, sub: t.seoul_facilities ? `서울 ${AX.fmt(t.seoul_facilities)}곳 중` : "",
      value: t.zones, display: `${t.zones}곳 · ${AX.fmt(t.percent, 1)}%`,
      tone: t.type === "시장" ? "old" : "zone", focus: t.type === "시장",
    })), { title: "노인보호구역 지정 대상 시설 유형" });
    const order = data.types.map((t) => t.type);
    AX.table(byGu, [
      { key: "district", label: "자치구" },
      { key: "total", label: "합계", num: true },
      ...order.map((type) => ({ key: (d) => d.counts[type] || "", label: type, num: true })),
    ], data.districts);
  });
})();
