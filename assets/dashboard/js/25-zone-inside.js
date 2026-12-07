// 자료 5 · 보호구역 안팎 사고 인포그래픽
(() => {
  const yearly=document.getElementById("ax-inside-yearly"), counts=document.getElementById("ax-inside-counts"), top=document.getElementById("ax-inside-top");
  if(!yearly)return;
  AX.run("노인보호구역 안팎 사고",[yearly,counts,top],async()=>{
    const d=await AX.api("/api/analysis/zone-accidents");
    const maxTotal=Math.max(...d.years.map(y=>y.inside+y.outside),1);
    yearly.innerHTML=`<div class="ax-legend"><span style="--swatch:#70edc8">경계 안</span><span style="--swatch:#3f5770">밖 100m</span></div><div class="ax-info-timeline">${d.years.map(y=>`<article class="ax-year-card"><strong style="color:#fff">${y.year}</strong><svg viewBox="0 0 120 120" style="width:100%;max-height:120px" role="img" aria-label="안 ${y.inside}, 밖 ${y.outside}"><circle cx="60" cy="60" r="${55*Math.sqrt((y.inside+y.outside)/maxTotal)}" fill="#3f5770"/><circle cx="60" cy="60" r="${55*Math.sqrt(y.inside/maxTotal)}" fill="#70edc8"/><text x="60" y="64" text-anchor="middle" fill="#07131e" font-size="12" font-weight="700">${y.inside}</text><text x="60" y="88" text-anchor="middle" fill="#fff" font-size="12">${y.outside}</text></svg></article>`).join("")}</div><p class="ax-note">원과 고리 면적은 사고 건수에 비례. 합계 안 ${AX.fmt(d.inside_total)}건 · 밖 ${AX.fmt(d.outside_total)}건.</p>`;
    const states=[["경계 안 사고",d.inside_any,"●","#70edc8"],["2개년 이상",d.inside_two_years,"↻","#f2b46d"],["밖에서만",d.outside_only,"◎","#8fb8ff"],["안팎 0건",d.none,"○","#607891"]];
    counts.innerHTML=`<div class="ax-facility-state">${states.map(([label,value,icon,color])=>`<article class="ax-state-card" style="--state:${color}"><span class="ax-state-icon">${icon}</span><div><strong>${value}곳</strong><small style="margin-left:8px">${label}</small></div></article>`).join("")}</div>`;
    const response = await fetch("./data/08_서울_자치구_경계.geojson");
    if (!response.ok) throw new Error("서울 경계 조회 실패");
    const geo = await response.json();
    const polygons = geo.features.flatMap(f => f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.type === "MultiPolygon" ? f.geometry.coordinates : []);
    const points = polygons.flat(2);
    const xs = points.map(p => p[0]), ys = points.map(p => p[1]);
    const minX=Math.min(...xs), maxX=Math.max(...xs), minY=Math.min(...ys), maxY=Math.max(...ys);
    const scale=84/Math.max((maxX-minX)*0.79,maxY-minY);
    const px=x=>50+(x-(minX+maxX)/2)*0.79*scale;
    const py=y=>50-(y-(minY+maxY)/2)*scale;
    const paths=polygons.map(poly=>poly.map(ring=>ring.map((p,i)=>`${i?"L":"M"}${px(p[0])} ${py(p[1])}`).join(" ")+"Z").join(" "));
    top.innerHTML=`<svg class="ax-mini-seoul-map" viewBox="0 0 100 100" role="img" aria-label="사고가 많은 보호구역 15곳 위치">${paths.map(p=>`<path d="${p}" fill="#142638" stroke="#607891" stroke-width=".25" fill-rule="evenodd"/>`).join("")}${d.top.map((x,i)=>({x,i})).filter(({x})=>x.lat&&x.lng).sort((a,b)=>(b.x.inside+b.x.outside)-(a.x.inside+a.x.outside)).map(({x,i})=>`<g tabindex="0" transform="translate(${px(x.lng)} ${py(x.lat)})"><title>${AX.escapeHtml(x.name)} · ${AX.escapeHtml(x.designated_year||"지정연도 미상")} · 안 ${x.inside}건 · 밖 ${x.outside}건</title><circle r="${1.5+Math.sqrt(x.inside+x.outside)*.65}" fill="${x.inside?"#70edc8":"#8fb8ff"}" opacity=".85"/><text x="0" y="0" text-anchor="middle" dominant-baseline="central" style="font-size:5.5px;fill:#07131e;font-weight:700;pointer-events:none">${i+1}</text></g>`).join("")}</svg>`;
  });
})();
