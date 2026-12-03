// 2025년 고령 보행 사고다발지역 71곳의 2021~25 반복 선정과 최신 보호구역 (40번)
(() => {
  const streak = document.getElementById("ax-repeat-streak");
  const list = document.getElementById("ax-repeat-table");
  if (!streak) return;
  AX.run("반복 사고다발지역", [streak, list], async () => {
    const rows = await AX.csv("40_서울_반복사고다발지역_보호구역_연결.csv");
    const years = ["2021", "2022", "2023", "2024", "2025"];
    const data = rows.map((r) => ({
      gu: r.자치구, name: r.지점명.replace(/ 부근$/, ""), streak: AX.num(r.최근연속확인횟수),
      total: AX.num(r.누적확인횟수), overlap: r.최신보호구역_경계중첩 === "1",
      distance: AX.num(r.최단거리_m), nearest: r.최근접시설명, marks: years.map((y) => r[`${y}_확인`] === "1"),
    }));
    AX.bars(streak, [5, 4, 3, 2, 1].map((n) => {
      const group = data.filter((d) => d.streak === n);
      const on = group.filter((d) => d.overlap).length;
      return { label: `${n}회 연속`, display: `${group.length}곳 (겹침 ${on})`, parts: [{ value: on, tone: "zone" }, { value: group.length - on, tone: "old" }] };
    }), { title: "2025년부터 거슬러 연속 선정된 횟수" });
    streak.insertAdjacentHTML("afterbegin", `<div class="ax-legend"><span style="--swatch:#8fb8ff">최신 보호구역 경계와 겹침</span><span style="--swatch:#70edc8">겹치지 않음</span></div>`);

    data.sort((a, b) => b.streak - a.streak || b.total - a.total || a.distance - b.distance);
    AX.table(list, [
      { key: "gu", label: "자치구" },
      { key: "name", label: "지점" },
      { key: (d) => `<span class="ax-dots" aria-label="${years.filter((_, i) => d.marks[i]).join(", ")}년 선정">${d.marks.map((m) => m ? "<b>●</b>" : "<i>○</i>").join("")}</span>`, label: "21 22 23 24 25", html: true },
      { key: "streak", label: "연속", num: true },
      { key: "total", label: "누적", num: true },
      { key: (d) => d.overlap ? "겹침" : `${AX.fmt(d.distance)}m`, label: "최근접 보호구역까지", num: true },
      { key: "nearest", label: "최근접 보호구역" },
    ], data, { focus: (d) => d.streak >= 3 && !d.overlap });
  });
})();
