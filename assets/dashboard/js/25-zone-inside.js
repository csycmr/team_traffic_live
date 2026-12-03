// 노인보호구역 190곳 경계 안·주변 100m 고령 보행사고 (38·39번)
(() => {
  const yearly = document.getElementById("ax-inside-yearly");
  const counts = document.getElementById("ax-inside-counts");
  const top = document.getElementById("ax-inside-top");
  if (!yearly) return;
  AX.run("노인보호구역 안팎 사고", [yearly, counts, top], async () => {
    const [summary, rows] = await Promise.all([
      AX.json("39_서울_노인보호구역_내외부_사고_중복제거집계.json"),
      AX.csv("38_서울_노인보호구역_내외부_사고현황.csv"),
    ]);
    AX.bars(yearly, summary.totals.map((t) => ({
      label: t.year + "년", display: `안 ${AX.fmt(t.inside)} · 밖 ${AX.fmt(t.outside)}`,
      parts: [{ value: t.inside, tone: "old" }, { value: t.outside, tone: "out" }],
    })), { title: "연도별 경계 안·주변 100m 사고" });
    const all = summary.totals.reduce((s, t) => ({ inside: s.inside + t.inside, outside: s.outside + t.outside }), { inside: 0, outside: 0 });
    yearly.insertAdjacentHTML("afterbegin", `<div class="ax-legend"><span style="--swatch:#70edc8">경계 안</span><span style="--swatch:#3f5770">경계 밖 100m 이내</span></div>`);
    yearly.insertAdjacentHTML("beforeend", `<p class="ax-note">${summary.totals[0].year}~${summary.totals.at(-1).year}년 합계 안 ${AX.fmt(all.inside)}건 · 밖 ${AX.fmt(all.outside)}건 (시설 간 중복 제거, ${summary.complete_facilities}곳).</p>`);

    const byFacility = [...AX.groupBy(rows, "관리번호")].map(([, list]) => ({
      name: list[0].시설명, year: list[0].지정연도,
      inside: AX.sum(list, "내부_사고건수"), outside: AX.sum(list, "인접외부_사고건수"),
      insideYears: list.filter((r) => AX.num(r.내부_사고건수) > 0).length,
      deaths: AX.sum(list, "100m포함_사망자수"),
    }));
    AX.tiles(counts, [
      { label: "경계 안 사고가 있었던 곳", value: AX.fmt(byFacility.filter((f) => f.inside > 0).length), unit: "곳" },
      { label: "경계 안 2개년 이상 사고", value: AX.fmt(byFacility.filter((f) => f.insideYears >= 2).length), unit: "곳" },
      { label: "안 0건 · 밖에서만 사고", value: AX.fmt(byFacility.filter((f) => f.inside === 0 && f.outside > 0).length), unit: "곳" },
      { label: "안팎 모두 0건", value: AX.fmt(byFacility.filter((f) => f.inside + f.outside === 0).length), unit: "곳" },
    ]);
    const ranked = byFacility.sort((a, b) => (b.inside + b.outside) - (a.inside + a.outside) || b.inside - a.inside).slice(0, 15);
    AX.bars(top, ranked.map((f) => ({
      label: f.name, sub: f.year ? `${f.year}년 지정` : "", display: `${AX.fmt(f.inside)} · ${AX.fmt(f.outside)}`,
      parts: [{ value: f.inside, tone: "old" }, { value: f.outside, tone: "out" }],
    })), { title: "4년 합계 사고가 많은 노인보호구역 15곳" });
  });
})();
