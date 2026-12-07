// 자료 8 · 신규 시설 근거표
(() => {
  const list=document.getElementById("ax-new-table");
  if(!list)return;
  AX.run("신규 지정 노인보호구역",[list],async()=>{
    const d=await AX.api("/api/analysis/new-zones");
    const roads=z=>z.roads.map(r=>`${r.road}${r.length_m!=null?" "+AX.fmt(r.length_m)+"m":""}`).join(", ");
    AX.table(list,[{key:"year",label:"등재"},{key:"district",label:"자치구"},{key:"name",label:"시설"},{key:"decision",label:"판정"},{key:z=>z.reason||"미확보",label:"지정 검토 사유"},{key:z=>z.survey_accidents!=null?`${z.survey_accidents}건`:"",label:"조사서 사고"},{key:roads,label:"도로 구간"}],d.zones.filter(z=>String(z.name??"").trim() && String(z.name).trim().toLowerCase()!=="nan"));
  });
})();
