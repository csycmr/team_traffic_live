// 자료 10 · 동대문구·도봉구 고령 보행자 사고 상세 (/api/analysis/crash-detail ← 02번)
(() => {
  const root = document.getElementById("ax-crash-detail");
  const counts = document.getElementById("ax-crash-counts");
  if (!root) return;
  AX.run("동대문·도봉 사고 상세", [root, counts], async () => {
    const d = await AX.api("/api/analysis/crash-detail");
    const [A, B] = d.districts;
    AX.tiles(counts, d.counts.flatMap((c) => [
      { label: `${c.district} 사고`, value: AX.fmt(c.accidents), unit: "건" },
      { label: `${c.district} 사망`, value: AX.fmt(c.deaths), unit: "명" },
    ]));
    counts.insertAdjacentHTML("afterbegin", `<p class="ax-lead">${d.first_year}~${d.last_year}년 65세 이상 보행자 피해 사고</p>`);
    root.innerHTML = `<div class="ax-legend"><span style="--swatch:#70edc8">${AX.escapeHtml(A)}</span><span style="--swatch:#f2b46d">${AX.escapeHtml(B)}</span><span>각 구 사고 중 비중(%)</span></div>
      <div class="ax-grid">${d.blocks.map((b, i) => `<div><h4 class="audit-heading">${AX.escapeHtml(b.title)}</h4><div data-ax-block="${i}"></div></div>`).join("")}</div>`;
    d.blocks.forEach((b, i) => {
      AX.pairBars(root.querySelector(`[data-ax-block="${i}"]`), b.items.map((item) => ({ label: item.label, a: item.shares[0], b: item.shares[1] })), { format: (v) => AX.fmt(v, 1) });
    });
    root.insertAdjacentHTML("beforeend", `<p class="ax-note">가해 차종별 사망(두 구 합계): ${d.deaths_by_vehicle.map((v) => `${AX.escapeHtml(v.vehicle)} ${v.deaths}명/사고 ${v.accidents}건`).join(" · ")}.</p>`);
  });
})();
