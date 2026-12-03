// 자료 8 · 2023~2025년 명단에 새로 오른 노인보호구역 (/api/analysis/new-zones ← 23·24번)
(() => {
  const byGu = document.getElementById("ax-new-by-gu");
  const list = document.getElementById("ax-new-table");
  if (!byGu) return;
  AX.run("신규 지정 노인보호구역", [byGu, list], async () => {
    const data = await AX.api("/api/analysis/new-zones");
    AX.bars(byGu, data.districts.map((d, i) => ({
      label: d.district, value: d.total, display: `${d.total}곳`, tone: i === 0 ? "old" : "zone",
      sub: Object.entries(d.by_year).map(([y, n]) => `${y} ${n}`).join(" · "),
    })), { title: "자치구별 신규 등재" });
    byGu.insertAdjacentHTML("beforeend", `<p class="ax-note">총 ${data.zones.length}곳. 막대 옆 작은 글씨는 명단 최초 등재 연도별 곳 수.</p>`);
    const roads = (z) => z.roads.map((r) => `${r.road}${r.length_m != null ? ` ${AX.fmt(r.length_m)}m` : ""}${r.status !== "공식 지정" ? `(${r.status})` : ""}`).join(", ");
    const lead = data.districts[0]?.district;
    AX.table(list, [
      { key: "year", label: "등재" },
      { key: "district", label: "자치구" },
      { key: "name", label: "시설" },
      { key: "decision", label: "판정" },
      { key: (z) => z.reason || "미확보", label: "지정 검토 사유" },
      { key: (z) => z.survey_accidents != null ? `${z.survey_accidents}건${z.survey_pedestrian_accidents != null ? ` (차대사람 ${z.survey_pedestrian_accidents})` : ""}` : "", label: "조사서 사고" },
      { key: roads, label: "지정 도로 구간" },
    ], data.zones, { focus: (z) => z.district === lead });
  });
})();
