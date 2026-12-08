// 자료 9 · 카메라 픽토그램과 자치구 카드
(() => {
  const city=document.getElementById("ax-camera-city"),gu=document.getElementById("ax-camera-gu"),cctv=document.getElementById("ax-camera-cctv");if(!city)return;
  AX.run("보호구역 단속카메라",[city,gu,cctv],async()=>{
    const d=await AX.api("/api/analysis/cameras");
    city.innerHTML=`<div class="ax-camera-pictos">${[["어린이보호구역",d.child_per_100,d.child_zones,d.child_speed,"#f2b46d"],["노인보호구역",d.elderly_per_100,d.elderly_zones,d.elderly_speed,"#70edc8"]].map(([name,rate,zones,records,color])=>`<article class="ax-camera-card" style="color:${color}"><div class="ax-camera-icon"></div><strong>${AX.fmt(rate,1)}건</strong><span style="display:block;white-space:nowrap">${name} 100곳당</span><small style="display:block;white-space:nowrap">${AX.fmt(zones)}곳 · 기록 ${AX.fmt(records)}건</small></article>`).join("")}</div><p class="ax-note">불법주정차 단속 기록: 어린이 ${AX.fmt(d.child_parking)}건 · 노인 ${AX.fmt(d.elderly_parking)}건</p>`;
    gu.innerHTML=`<div class="ax-camera-districts">${d.districts.map(g=>`<article class="ax-camera-gu-card ${g.elderly_zero?"is-zero":""}"><strong>${AX.escapeHtml(g.district)} ${g.elderly_zero?"⚠ 0건":""}</strong><span>노인 ${g.elderly_speed}건 / 100곳당 ${AX.fmt(g.elderly_per_100,1)}<br>어린이 ${g.child_speed}건 / 100곳당 ${AX.fmt(g.child_per_100,1)}</span></article>`).join("")}</div>`;
    const pct=d.cctv_matched?d.cctv_yes/d.cctv_matched*100:0;
    cctv.innerHTML=`<div class="ax-camera-pictos"><article class="ax-camera-card"><div class="ax-camera-icon"></div><strong>${d.cctv_yes}곳</strong><span>CCTV 있음 · ${AX.fmt(pct,1)}%</span></article><article class="ax-camera-card" style="color:#607891"><div class="ax-camera-icon"></div><strong>${d.cctv_no}곳</strong><span>CCTV 없음</span></article></div>`;
  });
})();
