// 노인보호구역 지정 대상 시설 유형 (33·34번, 잠정 분류)
(() => {
  const types = document.getElementById("ax-facility-types");
  const byGu = document.getElementById("ax-facility-by-gu");
  if (!types) return;
  AX.run("노인보호구역 시설 유형", [types, byGu], async () => {
    const [summary, facilities] = await Promise.all([
      AX.csv("34_서울_노인복지시설_유형별_보호구역지정현황.csv"),
      AX.csv("33_서울_노인보호구역_시설유형.csv"),
    ]);
    summary.sort((a, b) => AX.num(b.보호구역기록수) - AX.num(a.보호구역기록수));
    AX.bars(types, summary.map((r) => ({
      label: r.잠정유형, sub: r["2025년말_서울시설수_참고"] ? `서울 ${AX.fmt(AX.num(r["2025년말_서울시설수_참고"]))}곳 중` : "",
      value: AX.num(r.보호구역기록수), display: `${r.보호구역기록수}곳 · ${AX.fmt(AX.num(r.구성비_pct), 1)}%`,
      tone: r.잠정유형 === "시장" ? "old" : "zone", focus: r.잠정유형 === "시장",
    })), { title: "노인보호구역 지정 대상 시설 유형" });

    const order = summary.map((r) => r.잠정유형);
    const gu = [...AX.groupBy(facilities, "자치구명")].map(([name, list]) => {
      const counts = Object.fromEntries(order.map((t) => [t, list.filter((f) => f.잠정유형 === t).length]));
      return { name, total: list.length, ...counts };
    }).sort((a, b) => b.total - a.total);
    AX.table(byGu, [
      { key: "name", label: "자치구" },
      { key: "total", label: "합계", num: true },
      ...order.map((t) => ({ key: (row) => row[t] || "", label: t, num: true })),
    ], gu);
  });
})();
