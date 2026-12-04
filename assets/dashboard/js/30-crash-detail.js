// 자료 10 · 사고 특성 아이콘 카드
(() => {
  const root=document.getElementById("ax-crash-detail"),counts=document.getElementById("ax-crash-counts");if(!root)return;
  const headingIcons={"사고 내용":"⚠️","도로 형태":"🛣️","사고 유형":"🚶","가해 차종":"🚗","법규 위반":"🚦","주간·야간":"🌗"};
  const itemIcon=(title,label)=>{if(title==="가해 차종"){if(/화물/.test(label))return"🚚";if(/승합/.test(label))return"🚐";if(/이륜/.test(label))return"🏍️";if(/자전거/.test(label))return"🚲";return"🚗";}if(title==="주간·야간")return/야/.test(label)?"🌙":"☀️";if(title==="도로 형태")return/교차/.test(label)?"✚":"━";return headingIcons[title]||"●";};
  AX.run("동대문·도봉 사고 상세",[root,counts],async()=>{const d=await AX.api("/api/analysis/crash-detail"),[A,B]=d.districts;AX.tiles(counts,d.counts.flatMap(c=>[{label:`${c.district} 사고`,value:AX.fmt(c.accidents),unit:"건"},{label:`${c.district} 사망`,value:AX.fmt(c.deaths),unit:"명"}]));
    root.innerHTML=`<div class="ax-legend"><span style="--swatch:#70edc8">${AX.escapeHtml(A)}</span><span style="--swatch:#f2b46d">${AX.escapeHtml(B)}</span></div><div class="ax-icon-blocks">${d.blocks.map(b=>`<section class="ax-icon-panel"><h4 class="audit-heading"><span>${headingIcons[b.title]||"●"}</span>${AX.escapeHtml(b.title)}</h4>${b.items.map(x=>{const max=Math.max(...x.shares,1);return `<div class="ax-icon-item"><span class="icon">${itemIcon(b.title,x.label)}</span><span>${AX.escapeHtml(x.label)}<span class="ax-icon-meter"><i style="width:${Math.max(...x.shares)/max*100}%"></i></span></span><b>${AX.fmt(x.shares[0],1)}·${AX.fmt(x.shares[1],1)}%</b></div>`;}).join("")}</section>`).join("")}</div><p class="ax-note">가해 차종별 사망: ${d.deaths_by_vehicle.map(v=>`${AX.escapeHtml(v.vehicle)} ${v.deaths}명`).join(" · ")}</p>`;
  });
})();
