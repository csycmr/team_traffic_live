// 자료 9 · 보호구역 무인단속카메라 기록과 노인보호구역 CCTV (/api/analysis/cameras ← 30·32번)
(() => {
  const city = document.getElementById("ax-camera-city");
  const gu = document.getElementById("ax-camera-gu");
  const cctv = document.getElementById("ax-camera-cctv");
  if (!city) return;
  AX.run("보호구역 단속카메라", [city, gu, cctv], async () => {
    const d = await AX.api("/api/analysis/cameras");
    AX.bars(city, [
      { label: "어린이보호구역", sub: `${AX.fmt(d.child_zones)}곳 · ${AX.fmt(d.child_speed)}건`, value: d.child_per_100, tone: "young" },
      { label: "노인보호구역", sub: `${AX.fmt(d.elderly_zones)}곳 · ${AX.fmt(d.elderly_speed)}건`, value: d.elderly_per_100, tone: "old" },
    ], { format: (v) => AX.fmt(v, 1) + "건", title: "보호구역 100곳당 과속·신호 단속 기록" });
    const zero = d.districts.filter((g) => g.elderly_zero).map((g) => g.district);
    city.insertAdjacentHTML("beforeend", `<p class="ax-note">불법주정차 단속 기록은 어린이 ${AX.fmt(d.child_parking)}건, 노인 ${AX.fmt(d.elderly_parking)}건. 노인보호구역 과속·신호 기록이 0건인 구는 ${zero.join(", ")}.</p>`);
    AX.table(gu, [
      { key: "district", label: "자치구" },
      { key: "elderly_zones", label: "노인구역", num: true },
      { key: "elderly_speed", label: "노인 과속·신호", num: true },
      { key: (g) => AX.fmt(g.elderly_per_100, 1), label: "노인 100곳당", num: true },
      { key: "child_zones", label: "어린이구역", num: true },
      { key: "child_speed", label: "어린이 과속·신호", num: true },
      { key: (g) => AX.fmt(g.child_per_100, 1), label: "어린이 100곳당", num: true },
    ], d.districts, { focus: (g) => g.elderly_zero });
    AX.bars(cctv, [
      { label: "CCTV 있음", value: d.cctv_yes, tone: "zone", display: `${d.cctv_yes}곳` },
      { label: "CCTV 없음", value: d.cctv_no, tone: "old", display: `${d.cctv_no}곳` },
    ], { title: "명단과 대응된 노인보호구역의 CCTV 설치 여부" });
    const status = Object.entries(d.roster_status).map(([k, v]) => `${k} ${v}`).join(" · ");
    cctv.insertAdjacentHTML("beforeend", `<p class="ax-note">안전시설 표준데이터 ${d.roster_rows}행 중 명단 대조 결과: ${status}. CCTV는 무인단속카메라와 다른 지표.</p>`);
  });
})();
