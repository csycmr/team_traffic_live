// 자료 7 · 시설유형 적층기둥과 자치구 모자이크
(() => {
  const types=document.getElementById("ax-facility-types"), byGu=document.getElementById("ax-facility-by-gu"); if(!types)return;
  const colors=["#70edc8","#8fb8ff","#f2b46d","#ff8a7a","#a99cff","#65c6d4","#d6e16e"];
  AX.run("노인보호구역 시설 유형",[types,byGu],async()=>{
    const d=await AX.api("/api/analysis/facility-types");
    types.innerHTML=`<div class="ax-stack-column">${d.types.map((t,i)=>`<div class="ax-stack-segment" style="height:${Math.max(6,t.percent)}%;background:${colors[i%colors.length]}"><span>${AX.escapeHtml(t.type)}<br>${t.zones}곳 · ${AX.fmt(t.percent,1)}%</span></div>`).join("")}</div>`;
    const max=Math.max(...d.districts.map(x=>x.total));
    byGu.innerHTML=`<div class="ax-district-mosaic">${d.districts.map((g)=>{const lead=Object.entries(g.counts).sort((a,b)=>b[1]-a[1])[0]||["없음",0];return `<article class="ax-mosaic-card" style="--mosaic:${colors[d.types.findIndex(t=>t.type===lead[0])%colors.length]};--weight:${25+g.total/max*65}%"><strong>${AX.escapeHtml(g.district)} · ${g.total}곳</strong><span>${Object.entries(g.counts).map(([k,v])=>`${AX.escapeHtml(k)} ${v}`).join(" · ")}</span></article>`;}).join("")}</div>`;
  });
})();
