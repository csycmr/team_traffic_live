// 자료 7 · 시설유형 적층기둥과 자치구 모자이크
(() => {
  const types=document.getElementById("ax-facility-types"), byGu=document.getElementById("ax-facility-by-gu"); if(!types)return;
  const colors=["#70edc8","#8fb8ff","#f2b46d","#ff8a7a","#a99cff","#65c6d4","#d6e16e"];
  AX.run("노인보호구역 시설 유형",[types,byGu],async()=>{
    const d=await AX.api("/api/analysis/facility-types");
    const total=d.types.reduce((sum,t)=>sum+t.zones,0)||1;
    let offset=0;
    const segments=d.types.map((t,i)=>{
      const h=t.zones/total*460;
      const y=20+offset;
      offset+=h;
      return {t,i,h,y,mid:y+h/2};
    });
    const labels=segments.map((s,i)=>Math.max(s.mid,20+i*28));
    for(let i=labels.length-2;i>=0;i--) labels[i]=Math.min(labels[i],labels[i+1]-28);
    if(labels.at(-1)>480){const shift=labels.at(-1)-480;for(let i=0;i<labels.length;i++)labels[i]-=shift;}
    types.innerHTML=`<svg viewBox="0 0 340 500" style="display:block;width:100%;height:min(62svh,620px)" role="img" aria-label="시설 유형별 비율">${segments.map(({t,i,h,y,mid})=>`<rect x="20" y="${y}" width="105" height="${h}" fill="${colors[i%colors.length]}"/><path d="M125 ${mid} H145 L165 ${labels[i]} H178" fill="none" stroke="${colors[i%colors.length]}"/><text x="184" y="${labels[i]+4}" fill="#eef6fb" font-size="11">${AX.escapeHtml(t.type)} · ${t.zones}곳 · ${AX.fmt(t.percent,1)}%</text>`).join("")}</svg>`;
    const max=Math.max(...d.districts.map(x=>x.total));
    byGu.innerHTML=`<div class="ax-district-mosaic" style="height:min(62svh,620px);grid-auto-rows:1fr;margin-top:0">${d.districts.map((g)=>{const lead=Object.entries(g.counts).sort((a,b)=>b[1]-a[1])[0]||["없음",0];return `<article class="ax-mosaic-card" style="--mosaic:${colors[d.types.findIndex(t=>t.type===lead[0])%colors.length]};--weight:${25+g.total/max*65}%"><strong>${AX.escapeHtml(g.district)} · ${g.total}곳</strong><span>${Object.entries(g.counts).map(([k,v])=>`${AX.escapeHtml(k)} ${v}`).join(" · ")}</span></article>`;}).join("")}</div>`;
  });
})();
