// 자료 8 · 자치구 히트맵과 신규 시설 근거표
(() => {
  const byGu=document.getElementById("ax-new-by-gu"),list=document.getElementById("ax-new-table"),year=document.getElementById("ax-new-year");if(!byGu)return;
  const ringsOf=(g)=>g.type==="Polygon"?g.coordinates:g.coordinates.flat();
  AX.run("신규 지정 노인보호구역",[byGu,list],async()=>{
    const [d,geo]=await Promise.all([AX.api("/api/analysis/new-zones"),fetch("./data/08_서울_자치구_경계.geojson").then(r=>r.json())]);
    const features=geo.features.filter(f=>f.properties.자치구명!=="서울 전체"),pts=features.flatMap(f=>ringsOf(f.geometry).flat()),xs=pts.map(p=>p[0]),ys=pts.map(p=>p[1]),b=[Math.min(...xs),Math.max(...xs),Math.min(...ys),Math.max(...ys)];
    const project=([x,y])=>[20+(x-b[0])/(b[1]-b[0])*560,20+(b[3]-y)/(b[3]-b[2])*360];
    const pathOf=f=>ringsOf(f.geometry).map(r=>r.map((p,i)=>`${i?"L":"M"}${project(p).join(",")}`).join("")+"Z").join("");
    const center=f=>{const p=ringsOf(f.geometry).flat().map(project);return[p.reduce((a,x)=>a+x[0],0)/p.length,p.reduce((a,x)=>a+x[1],0)/p.length];};
    const draw=()=>{const selected=year.value,rows=d.districts.map(g=>({district:g.district,value:selected==="all"?g.total:(g.by_year[selected]||0)})),max=Math.max(...rows.map(x=>x.value),1);byGu.innerHTML=`<svg class="ax-mini-seoul-map" viewBox="0 0 600 400" role="img" aria-label="자치구별 신규 노인보호구역 히트맵">${features.map(f=>{const name=f.properties.자치구명,v=rows.find(x=>x.district===name)?.value||0,[x,y]=center(f),alpha=.12+v/max*.78;return `<path d="${pathOf(f)}" fill="rgba(112,237,200,${alpha})" stroke="#607891"><title>${AX.escapeHtml(name)} ${v}곳</title></path><text class="ax-map-label" x="${x}" y="${y}" text-anchor="middle">${AX.escapeHtml(name.replace(/구$/,""))}</text><text class="ax-map-value" x="${x}" y="${y+10}" text-anchor="middle">${v}곳</text>`;}).join("")}</svg><p class="ax-note">${selected==="all"?"2023~2025년 전체":selected+"년"} 신규 등재 · 진할수록 많은 자치구</p>`;};
    year.addEventListener("change",draw);draw();
    const roads=z=>z.roads.map(r=>`${r.road}${r.length_m!=null?" "+AX.fmt(r.length_m)+"m":""}`).join(", ");
    AX.table(list,[{key:"year",label:"등재"},{key:"district",label:"자치구"},{key:"name",label:"시설"},{key:"decision",label:"판정"},{key:z=>z.reason||"미확보",label:"지정 검토 사유"},{key:z=>z.survey_accidents!=null?`${z.survey_accidents}건`:"",label:"조사서 사고"},{key:roads,label:"도로 구간"}],d.zones);
  });
})();
