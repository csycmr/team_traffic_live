// 2023~2025년 명단에 새로 오른 노인보호구역 (23·24번)
(() => {
  const byGu = document.getElementById("ax-new-by-gu");
  const list = document.getElementById("ax-new-table");
  if (!byGu) return;
  AX.run("신규 지정 노인보호구역", [byGu, list], async () => {
    const [zones, roads] = await Promise.all([
      AX.csv("23_노인보호구역_신규지정이력.csv"),
      AX.csv("24_노인보호구역_지정도로구간.csv"),
    ]);
    const gu = [...AX.groupBy(zones, "자치구명")].map(([name, rows]) => ({
      label: name, value: rows.length,
      sub: [...AX.groupBy(rows, "명단최초등재연도")].map(([y, r]) => `${y} ${r.length}`).join(" · "),
    })).sort((a, b) => b.value - a.value);
    AX.bars(byGu, gu.map((g, i) => ({ ...g, tone: i === 0 ? "old" : "zone", display: `${g.value}곳` })), { title: "자치구별 신규 등재" });
    byGu.insertAdjacentHTML("beforeend", `<p class="ax-note">총 ${zones.length}곳. 막대 옆 작은 글씨는 명단 최초 등재 연도별 곳 수.</p>`);

    const roadText = (id) => roads.filter((r) => r.시설ID === id)
      .map((r) => `${r.도로명}${r.연장_m ? ` ${r.연장_m}m` : ""}${r.구간상태 && r.구간상태 !== "공식 지정" ? `(${r.구간상태})` : ""}`).join(", ");
    zones.sort((a, b) => a.명단최초등재연도.localeCompare(b.명단최초등재연도) || a.자치구명.localeCompare(b.자치구명, "ko"));
    AX.table(list, [
      { key: "명단최초등재연도", label: "등재" },
      { key: "자치구명", label: "자치구" },
      { key: "시설명", label: "시설" },
      { key: "최종신규지정판정", label: "판정" },
      { key: (r) => r.지정검토사유 || "미확보", label: "지정 검토 사유" },
      { key: (r) => r.조사서전체교통사고건수 ? `${r.조사서전체교통사고건수}건${r.조사서차대사람사고건수 ? ` (차대사람 ${r.조사서차대사람사고건수})` : ""}` : "", label: "조사서 사고" },
      { key: (r) => roadText(r.시설ID), label: "지정 도로 구간" },
    ], zones, { focus: (r) => r.자치구명 === gu[0].label });
  });
})();
