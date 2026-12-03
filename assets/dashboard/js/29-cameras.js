// 어린이·노인보호구역 무인단속카메라 기록과 노인보호구역 CCTV (30·32번)
(() => {
  const city = document.getElementById("ax-camera-city");
  const gu = document.getElementById("ax-camera-gu");
  const cctv = document.getElementById("ax-camera-cctv");
  if (!city) return;
  AX.run("보호구역 단속카메라", [city, gu, cctv], async () => {
    const [rows, roster] = await Promise.all([
      AX.csv("32_서울_자치구별_보호구역_무인단속카메라.csv"),
      AX.csv("30_서울_노인보호구역_안전시설_명단대조.csv"),
    ]);
    const childZones = AX.sum(rows, "어린이보호구역수"), oldZones = AX.sum(rows, "노인보호구역수");
    const childSpeed = AX.sum(rows, "어린이_과속신호_기록수"), oldSpeed = AX.sum(rows, "노인_과속신호_기록수");
    AX.bars(city, [
      { label: "어린이보호구역", sub: `${AX.fmt(childZones)}곳 · ${AX.fmt(childSpeed)}건`, value: childSpeed / childZones * 100, tone: "young" },
      { label: "노인보호구역", sub: `${AX.fmt(oldZones)}곳 · ${AX.fmt(oldSpeed)}건`, value: oldSpeed / oldZones * 100, tone: "old" },
    ], { format: (v) => AX.fmt(v, 1) + "건", title: "보호구역 100곳당 과속·신호 단속 기록" });
    city.insertAdjacentHTML("beforeend", `<p class="ax-note">불법주정차 단속 기록은 어린이 ${AX.fmt(AX.sum(rows, "어린이_불법주정차_기록수"))}건, 노인 ${AX.fmt(AX.sum(rows, "노인_불법주정차_기록수"))}건. 노인보호구역 과속·신호 기록이 0건인 구는 ${rows.filter((r) => r.노인_과속신호_기록0건 === "1").map((r) => r.자치구).join(", ")}.</p>`);

    rows.sort((a, b) => AX.num(b.노인보호구역수) - AX.num(a.노인보호구역수));
    AX.table(gu, [
      { key: "자치구", label: "자치구" },
      { key: "노인보호구역수", label: "노인구역", num: true },
      { key: "노인_과속신호_기록수", label: "노인 과속·신호", num: true },
      { key: (r) => AX.fmt(AX.num(r.노인_100곳당_과속신호_기록수), 1), label: "노인 100곳당", num: true },
      { key: "어린이보호구역수", label: "어린이구역", num: true },
      { key: "어린이_과속신호_기록수", label: "어린이 과속·신호", num: true },
      { key: (r) => AX.fmt(AX.num(r.어린이_100곳당_과속신호_기록수), 1), label: "어린이 100곳당", num: true },
    ], rows, { focus: (r) => r.노인_과속신호_기록0건 === "1" });

    const matched = roster.filter((r) => r.대조상태 === "대응");
    const yes = matched.filter((r) => r.CCTV설치여부 === "Y").length;
    AX.bars(cctv, [
      { label: "CCTV 있음", value: yes, tone: "zone", display: `${yes}곳` },
      { label: "CCTV 없음", value: matched.length - yes, tone: "old", display: `${matched.length - yes}곳` },
    ], { title: "명단과 대응된 노인보호구역의 CCTV 설치 여부" });
    const status = [...AX.groupBy(roster, "대조상태")].map(([k, v]) => `${k} ${v.length}`).join(" · ");
    cctv.insertAdjacentHTML("beforeend", `<p class="ax-note">안전시설 표준데이터 ${roster.length}행 중 명단 대조 결과: ${status}. CCTV는 무인단속카메라와 다른 지표.</p>`);
  });
})();
