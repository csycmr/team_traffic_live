// 자료 3 · 고령층 도보 이동 (/api/analysis/walking ← 27·29번, 2025년 1·4·7·10월 표본)
(() => {
  const byAge = document.getElementById("ax-walk-age");
  const byDistrict = document.getElementById("ax-walk-district");
  if (!byAge) return;
  AX.run("고령층 도보 이동", [byAge, byDistrict], async () => {
    const data = await AX.api("/api/analysis/walking");
    AX.bars(byAge, data.ages.map((a) => ({
      label: a.age, value: a.walk_share_percent, tone: a.age === "70세 이상" ? "old" : "muted", focus: a.age === "70세 이상",
    })), { format: (v) => AX.fmt(v, 1) + "%", title: "연령대별 이동 중 도보 비중" });
    AX.bars(byDistrict, data.districts.map((d) => ({
      label: d.district, sub: `${d.zones}곳 · ${AX.fmt(d.walks / 1e4, 0)}만 건`, value: d.zones_per_million_walks, tone: "zone",
    })), { format: (v) => AX.fmt(v, 2), title: "70세 이상 도보 이동 대비 노인보호구역 수" });
    byDistrict.insertAdjacentHTML("beforeend", `<p class="ax-note">값은 70세 이상 도보 이동 100만 건당 노인보호구역 수(서울 전체 ${AX.fmt(data.seoul_zones_per_million_walks, 2)}곳). 막대 옆은 노인보호구역 수 · 70세 이상 도보 도착량(4개월 표본).</p>`);
  });
})();
