// 자료 6 · 목록과 카카오지도 연동
(() => {
  const streak=document.getElementById("ax-repeat-streak"), list=document.getElementById("ax-repeat-table"), mapEl=document.getElementById("ax-repeat-map");
  if(!streak||!mapEl)return;
  AX.run("반복 사고다발지역",[streak,list,mapEl],async()=>{
    const d=await AX.api("/api/analysis/repeat-hotspots");
    streak.insertAdjacentHTML("beforeend",`<div class="ax-legend"><span style="--swatch:#8fb8ff">보호구역 겹침</span><span style="--swatch:#70edc8">비겹침</span></div>`);
    AX.bars(streak,d.streaks.map(s=>({label:`${s.streak}회`,display:`${s.sites}곳`,parts:[{value:s.overlapping,tone:"zone"},{value:s.sites-s.overlapping,tone:"old"}]})));
    list.innerHTML=d.sites.map((s,i)=>`<button type="button" data-index="${i}"><b>${AX.escapeHtml(s.district)} · ${AX.escapeHtml(s.name)}</b><small>${s.streak}회 연속 · 보호구역 ${s.overlap?"겹침":AX.fmt(s.distance_m)+"m"}</small></button>`).join("");
    await new Promise((resolve,reject)=>kakao.maps.load(resolve));
    const map=new kakao.maps.Map(mapEl,{center:new kakao.maps.LatLng(37.5665,126.978),level:8});
    const info=new kakao.maps.InfoWindow({removable:true});
    const markers=d.sites.map((s,i)=>{
      const marker=new kakao.maps.Marker({map,position:new kakao.maps.LatLng(s.lat,s.lng),title:s.name});
      kakao.maps.event.addListener(marker,"click",()=>select(i));
      return marker;
    });
    function select(i){const s=d.sites[i],marker=markers[i];list.querySelectorAll("button").forEach((b,n)=>b.classList.toggle("is-active",n===i));const b=list.children[i];b?.scrollIntoView({block:"nearest"});map.panTo(marker.getPosition());info.setContent(`<div style="padding:10px 12px;min-width:220px;color:#17212b"><strong>${AX.escapeHtml(s.name)}</strong><p style="margin:6px 0 0">${AX.escapeHtml(s.district)} · ${s.streak}회 연속<br>최근접 보호구역: ${AX.escapeHtml(s.nearest)} (${AX.fmt(s.distance_m)}m)</p></div>`);info.open(map,marker);}
    list.addEventListener("click",e=>{const b=e.target.closest("button[data-index]");if(b)select(Number(b.dataset.index));}); select(0);
  });
})();
