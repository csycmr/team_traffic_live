// 고령층 도보 이동 (27·29번 CSV, 2025년 1·4·7·10월 생활이동 표본)
(() => {
  const byAge = document.getElementById("ax-walk-age");
  const byDistrict = document.getElementById("ax-walk-district");
  if (!byAge) return;
  AX.run("고령층 도보 이동", [byAge, byDistrict], async () => {
    const [ages, districts] = await Promise.all([
      AX.csv("27_서울_연령별_계절표본_도보이동.csv"),
      AX.csv("29_서울_자치구별_고령층도보이동_보호구역.csv"),
    ]);
    // '60세 이상'은 60대·70세 이상의 합계 행이라 중복 합산하지 않는다.
    const groups = [...AX.groupBy(ages.filter((r) => r.연령대코드 !== "60세 이상"), "연령대코드")];
    AX.bars(byAge, groups.map(([age, rows]) => ({
      label: age, value: AX.sum(rows, "도보이동량") / AX.sum(rows, "전체이동량") * 100,
      tone: age === "70세 이상" ? "old" : "muted", focus: age === "70세 이상",
    })), { format: (v) => AX.fmt(v, 1) + "%", title: "연령대별 이동 중 도보 비중" });

    const rows = districts.map((r) => ({
      label: r.자치구명, zones: AX.num(r.노인보호구역수),
      walk: AX.num(r["70세이상_도보이동량"]), per: AX.num(r["70세이상_도보이동100만건당_보호구역수"]),
    })).sort((a, b) => a.per - b.per);
    AX.bars(byDistrict, rows.map((r) => ({
      label: r.label, sub: `${r.zones}곳 · ${AX.fmt(r.walk / 1e4, 0)}만 건`, value: r.per,
      tone: "zone",
    })), { format: (v) => AX.fmt(v, 2), title: "70세 이상 도보 100만 건당 노인보호구역 수" });
    const total = rows.reduce((s, r) => s + r.zones, 0) / rows.reduce((s, r) => s + r.walk, 0) * 1e6;
    byDistrict.insertAdjacentHTML("beforeend", `<p class="ax-note">서울 전체 ${AX.fmt(total, 2)}곳. 막대 옆은 노인보호구역 수 · 70세 이상 도보 도착량(4개월 표본).</p>`);
  });
})();
