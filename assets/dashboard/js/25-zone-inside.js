// 자료 5 · 보호구역 안팎 사고 인포그래픽
(() => {
  const yearly=document.getElementById("ax-inside-yearly"), counts=document.getElementById("ax-inside-counts"), top=document.getElementById("ax-inside-top");
  if(!yearly)return;
  AX.run("노인보호구역 안팎 사고",[yearly,counts,top],async()=>{
    const d=await AX.api("/api/analysis/zone-accidents");
    const maxTotal=Math.max(...d.years.map(y=>y.inside+y.outside),1);
    yearly.innerHTML=`<div class="ax-legend"><span style="--swatch:#70edc8">경계 안</span><span style="--swatch:#3f5770">밖 100m</span></div><div class="ax-info-timeline">${d.years.map(y=>`<article class="ax-year-card"><strong style="color:#fff">${y.year}</strong><svg viewBox="0 0 120 120" style="width:100%;max-height:120px" role="img" aria-label="안 ${y.inside}, 밖 ${y.outside}"><circle cx="60" cy="60" r="${55*Math.sqrt((y.inside+y.outside)/maxTotal)}" fill="#3f5770"/><circle cx="60" cy="60" r="${55*Math.sqrt(y.inside/maxTotal)}" fill="#70edc8"/><text x="60" y="64" text-anchor="middle" fill="#07131e" font-size="12" font-weight="700">${y.inside}</text><text x="60" y="${60+(55*Math.sqrt(y.inside/maxTotal)+55*Math.sqrt((y.inside+y.outside)/maxTotal))/2+4}" text-anchor="middle" fill="#fff" font-size="12">${y.outside}</text></svg></article>`).join("")}</div><p class="ax-note">원과 고리 면적은 사고 건수에 비례. 합계 안 ${AX.fmt(d.inside_total)}건 · 밖 ${AX.fmt(d.outside_total)}건.</p>`;
    const states=[["경계 안 사고",d.inside_any,"●","#70edc8"],["2개년 이상",d.inside_two_years,"↻","#f2b46d"],["밖에서만",d.outside_only,"◎","#8fb8ff"],["안팎 0건",d.none,"○","#607891"]];
    counts.innerHTML=`<div class="ax-facility-state">${states.map(([label,value,icon,color])=>`<article class="ax-state-card" style="--state:${color}"><span class="ax-state-icon">${icon}</span><div><strong>${value}곳</strong><small style="margin-left:8px">${label}</small></div></article>`).join("")}</div>`;
    const response = await fetch("./data/08_서울_자치구_경계.geojson");
    if (!response.ok) throw new Error("서울 경계 조회 실패");
    const geo = await response.json();
    const polygons = geo.features.flatMap(f => f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.type === "MultiPolygon" ? f.geometry.coordinates : []);
    const points = polygons.flat(2);
    const xs = points.map(p => p[0]), ys = points.map(p => p[1]);
    const minX=Math.min(...xs), maxX=Math.max(...xs), minY=Math.min(...ys), maxY=Math.max(...ys);
    const scale=94/Math.max((maxX-minX)*0.79,maxY-minY);
    const px=x=>50+(x-(minX+maxX)/2)*0.79*scale;
    const py=y=>50-(y-(minY+maxY)/2)*scale;
    const paths=polygons.map(poly=>poly.map(ring=>ring.map((p,i)=>`${i?"L":"M"}${px(p[0])} ${py(p[1])}`).join(" ")+"Z").join(" "));
    // 동일 크기 마커를 실제 좌표에 최대한 가깝게 배치하고 겹침은 연결선으로 보정한다.
    const radius=3.2, gap=radius*2+0.8;
    const markers=d.top.map((x,i)=>({x,i})).filter(({x})=>Number.isFinite(x.lat)&&Number.isFinite(x.lng)).map(m=>({...m,ax:px(m.x.lng),ay:py(m.x.lat)}));
    const placed=[];
    for(const m of markers){
      let best=null;
      for(let distance=0;distance<=100&&!best;distance+=0.5){
        const steps=distance===0?1:Math.max(24,Math.ceil(distance*8));
        for(let j=0;j<steps;j++){
          const angle=j*2*Math.PI/steps;
          const cx=m.ax+distance*Math.cos(angle),cy=m.ay+distance*Math.sin(angle);
          if(cx<radius||cx>100-radius||cy<radius||cy>100-radius)continue;
          if(placed.every(p=>Math.hypot(p.cx-cx,p.cy-cy)>=gap)){best={...m,cx,cy};break;}
        }
      }
      if(best)placed.push(best);
    }
    top.style.position="relative";
    top.innerHTML=`<svg style="height:100%;min-height:0;max-height:none;width:100%;outline:none" class="ax-mini-seoul-map" viewBox="0 0 100 100" role="img" aria-label="사고가 많은 보호구역 15곳 위치">${paths.map(p=>`<path d="${p}" fill="#142638" stroke="#607891" stroke-width=".25" fill-rule="evenodd"/>`).join("")}${placed.filter(m=>Math.hypot(m.cx-m.ax,m.cy-m.ay)>.5).map(m=>`<line x1="${m.ax}" y1="${m.ay}" x2="${m.cx}" y2="${m.cy}" stroke="#9eb2c6" stroke-width=".25" pointer-events="none"/><circle cx="${m.ax}" cy="${m.ay}" r=".45" fill="#9eb2c6" pointer-events="none"/>`).join("")}${placed.map(({x,i,cx,cy})=>`<g data-zone-index="${i}" style="cursor:pointer;outline:none" transform="translate(${cx} ${cy})"><circle r="${radius}" fill="${x.inside?"#70edc8":"#8fb8ff"}" opacity="1"/><text x="0" y="0" text-anchor="middle" dominant-baseline="central" style="font-size:3px;user-select:none;fill:#07131e;font-weight:700;pointer-events:none">${x.inside+x.outside}</text></g>`).join("")}</svg><p class="ax-note" style="position:absolute;bottom:0;left:0;margin:0;pointer-events:none">원 크기 동일 · 숫자 = 사고 합계(건) · 연결선 = 실제 위치</p><div class="ax-zone-hover" hidden style="position:absolute;z-index:20;pointer-events:none;background:#101d2b;border:1px solid #607891;border-radius:8px;padding:12px;color:#eef6fb;box-shadow:0 4px 16px #0008;max-width:95%;font-size:13px"></div>`;
    const popup=top.querySelector(".ax-zone-hover");
    const show=(event,marker)=>{
      const x=d.top[Number(marker.dataset.zoneIndex)];
      popup.innerHTML=`<table style="border-collapse:collapse;text-align:left">${[["시설명",x.name],["지정연도",x.designated_year?x.designated_year+"년":"미상"],["경계 안",x.inside+"건"],["경계 밖 100m",x.outside+"건"],["합계",(x.inside+x.outside)+"건"]].map(([k,v])=>`<tr><th style="padding:5px 12px 5px 0;border-bottom:1px solid #34475b;color:#9eb2c6;white-space:nowrap">${k}</th><td style="padding:5px 0;border-bottom:1px solid #34475b">${AX.escapeHtml(v)}</td></tr>`).join("")}</table>`;
      popup.hidden=false;
      const bounds=top.getBoundingClientRect();
      popup.style.left=Math.max(0,Math.min(event.clientX-bounds.left+14,bounds.width-popup.offsetWidth))+"px";
      popup.style.top=Math.max(0,Math.min(event.clientY-bounds.top+14,bounds.height-popup.offsetHeight))+"px";
    };
    top.querySelectorAll("[data-zone-index]").forEach(marker=>{
      marker.addEventListener("pointerenter",e=>show(e,marker));
      marker.addEventListener("pointermove",e=>show(e,marker));
      marker.addEventListener("pointerleave",()=>{popup.hidden=true;});
      marker.addEventListener("click",e=>show(e,marker));
    });
  });
})();
