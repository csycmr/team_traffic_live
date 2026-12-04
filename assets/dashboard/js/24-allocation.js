// 자료 4 · 서울 자치구 지도 위 위험-공급 격차 막대
(() => {
  const chart = document.getElementById("ax-allocation-chart");
  const riskSelect = document.getElementById("ax-allocation-risk");
  const supplySelect = document.getElementById("ax-allocation-supply");
  const summary = document.getElementById("ax-allocation-summary");
  if (!chart) return;
  const RISK = { hotspot:{name:"2025 고령 보행 사고다발지역",key:"hotspot_share"}, accident:{name:"2025 고령 보행사고",key:"accident_share"}, death:{name:"2022~25 고령 보행 사망",key:"death_share"}, walk:{name:"70세 이상 도보 도착량",key:"walk_share"} };
  const SUPPLY = { count:{name:"노인보호구역 수",key:"zone_count_share"}, area:{name:"노인보호구역 경계 면적",key:"zone_area_share"} };
  const ringsOf = (geometry) => geometry.type === "Polygon" ? geometry.coordinates : geometry.coordinates.flat();
  AX.run("자치구별 위험과 보호구역 배분", [chart], async () => {
    const [data, geo] = await Promise.all([AX.api("/api/analysis/allocation"), fetch("./data/08_서울_자치구_경계.geojson").then((r) => r.json())]);
    const features = geo.features.filter((f) => f.properties.자치구명 !== "서울 전체");
    const points = features.flatMap((f) => ringsOf(f.geometry).flat());
    const xs = points.map((p) => p[0]), ys = points.map((p) => p[1]);
    const bounds = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    const width = 920, height = 680, padding = 42;
    const midLat = (bounds[2] + bounds[3]) / 2;
    const lonScale = Math.cos(midLat * Math.PI / 180);
    const geoWidth = (bounds[1] - bounds[0]) * lonScale;
    const geoHeight = bounds[3] - bounds[2];
    const scale = Math.min((width - padding * 2) / geoWidth, (height - padding * 2) / geoHeight);
    const mapWidth = geoWidth * scale, mapHeight = geoHeight * scale;
    const offsetX = (width - mapWidth) / 2, offsetY = (height - mapHeight) / 2;
    const project = ([x,y]) => [offsetX + (x - bounds[0]) * lonScale * scale, offsetY + (bounds[3] - y) * scale];
    const path = (f) => ringsOf(f.geometry).map((ring) => ring.map((p,i) => `${i?"L":"M"}${project(p).join(",")}`).join("")+"Z").join("");
    const center = (f) => { const pts=ringsOf(f.geometry).flat().map(project); return [pts.reduce((a,p)=>a+p[0],0)/pts.length,pts.reduce((a,p)=>a+p[1],0)/pts.length]; };
    const draw = () => {
      const risk=RISK[riskSelect.value], supply=SUPPLY[supplySelect.value];
      const rows=data.districts.map((d)=>({...d,value:d[risk.key]-d[supply.key]}));
      const top=Math.max(...rows.map((d)=>Math.abs(d.value)),.1);
      chart.innerHTML=`<svg viewBox="0 0 ${width} ${height}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="서울 자치구별 위험과 보호구역 배분 격차 지도">${features.map((f)=>`<path class="ax-map-district" d="${path(f)}"><title>${AX.escapeHtml(f.properties.자치구명)}</title></path>`).join("")}${features.map((f)=>{const name=f.properties.자치구명,d=rows.find((r)=>r.district===name),[x,y]=center(f);if(!d)return"";const h=Math.max(7,Math.abs(d.value)/top*82),positive=d.value>=0,barY=positive?y-h:y;return `<line class="ax-map-baseline" x1="${x-19}" x2="${x+19}" y1="${y}" y2="${y}"/><rect class="ax-map-bar ${positive?"is-positive":"is-negative"}" x="${x-7}" y="${barY}" width="14" height="${h}" rx="3"><title>${AX.escapeHtml(name)} ${d.value>0?"+":""}${AX.fmt(d.value,1)}%p</title></rect><text class="ax-map-label" x="${x}" y="${y+18}" text-anchor="middle">${AX.escapeHtml(name.replace(/[구]$/, ""))}</text><text class="ax-map-value" x="${x}" y="${positive?barY-6:barY+h+32}" text-anchor="middle">${d.value>0?"+":""}${AX.fmt(d.value,1)}</text>`;}).join("")}</svg>`;
      const rho=Object.entries(RISK).map(([key,item])=>`${item.name} ${AX.fmt(data.correlations.find((c)=>c.supply===supplySelect.value&&c.risk===key)?.spearman,2)}`);
      summary.textContent=`막대 = ${risk.name} 몫 − ${supply.name} 몫(%p). 25개 구 순위상관: ${rho.join(" · ")}.`;
    };
    riskSelect.addEventListener("change",draw); supplySelect.addEventListener("change",draw); draw();
  });
})();
