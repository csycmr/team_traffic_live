// 자료 5 · 보호구역 안팎 사고 인포그래픽
(() => {
  const yearly=document.getElementById("ax-inside-yearly"), counts=document.getElementById("ax-inside-counts"), top=document.getElementById("ax-inside-top");
  if(!yearly)return;
  AX.run("노인보호구역 안팎 사고",[yearly,counts,top],async()=>{
    const d=await AX.api("/api/analysis/zone-accidents");
    yearly.innerHTML=`<div class="ax-legend"><span style="--swatch:#70edc8">경계 안</span><span style="--swatch:#3f5770">밖 100m</span></div><div class="ax-info-timeline">${d.years.map(y=>`<article class="ax-year-card"><strong>${y.year}</strong><div class="ax-year-rings"><span class="ax-year-ring" style="--ring:#70edc8;width:${38+Math.sqrt(y.inside)*7}px">${y.inside}</span><span class="ax-year-ring" style="--ring:#3f5770;width:${38+Math.sqrt(y.outside)*5}px">${y.outside}</span></div></article>`).join("")}</div><p class="ax-note">원 크기는 사고 건수에 비례. 합계 안 ${AX.fmt(d.inside_total)}건 · 밖 ${AX.fmt(d.outside_total)}건.</p>`;
    const states=[["경계 안 사고",d.inside_any,"●","#70edc8"],["2개년 이상",d.inside_two_years,"↻","#f2b46d"],["밖에서만",d.outside_only,"◎","#8fb8ff"],["안팎 0건",d.none,"○","#607891"]];
    counts.innerHTML=`<div class="ax-facility-state">${states.map(([label,value,icon,color])=>`<article class="ax-state-card" style="--state:${color}"><span class="ax-state-icon">${icon}</span><div><strong>${value}곳</strong><small>${label}</small></div></article>`).join("")}</div>`;
    const located=d.top.filter(x=>x.lat&&x.lng), xs=located.map(x=>x.lng),ys=located.map(x=>x.lat), minX=Math.min(...xs),maxX=Math.max(...xs),minY=Math.min(...ys),maxY=Math.max(...ys);
    const pos=(x,a,b)=>12+(x-a)/(b-a||1)*76;
    top.innerHTML=`<svg class="ax-mini-seoul-map" viewBox="0 0 100 100" role="img" aria-label="사고가 많은 보호구역 15곳 위치"><path d="M20 18L44 8 76 17 92 43 82 78 55 91 22 82 8 54Z" fill="#142638" stroke="#607891"/>${located.map((x,i)=>`<g transform="translate(${pos(x.lng,minX,maxX)} ${100-pos(x.lat,minY,maxY)})"><circle r="${3+Math.sqrt(x.inside+x.outside)}" fill="${x.inside?"#70edc8":"#8fb8ff"}" opacity=".85"><title>${AX.escapeHtml(x.name)} 안 ${x.inside} · 밖 ${x.outside}</title></circle><text class="ax-map-value" x="4" y="2">${i+1}</text></g>`).join("")}</svg><div class="ax-zone-map-list">${d.top.map((x,i)=>`<div class="ax-zone-map-item"><b>${i+1}</b><span>${AX.escapeHtml(x.name)}<small>${x.designated_year?x.designated_year+"년 지정":""}</small></span><strong>안 ${x.inside} · 밖 ${x.outside}</strong></div>`).join("")}</div>`;
  });
})();
