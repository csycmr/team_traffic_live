{
  const districtRows = document.querySelector("#district-risk .zone-data-table tbody");
  const scrollRegion = districtRows.closest(".district-table-scroll");
  const line = document.createElement("span");
  line.className = "district-average-line";
  line.setAttribute("aria-hidden", "true");
  scrollRegion.append(line);

  // 표 행은 API가 채우니까 첫 막대는 그릴 때마다 다시 찾고, 행이 없으면 평균선을 숨겨.
  const positionAverage = () => {
    const firstTrack = districtRows.querySelector(".district-track");
    if (!firstTrack) {
      line.style.display = "none";
      return;
    }
    line.style.display = "";
    const track = firstTrack.getBoundingClientRect();
    const rows = districtRows.getBoundingClientRect();
    const region = scrollRegion.getBoundingClientRect();

    line.style.left = track.left - region.left - scrollRegion.clientLeft
      + scrollRegion.scrollLeft + track.width * 0.4308 + "px";
    line.style.top = rows.top - region.top - scrollRegion.clientTop
      + scrollRegion.scrollTop + "px";
    line.style.height = rows.height + "px";
  };

  positionAverage();
  const districtChartObserver = new ResizeObserver(positionAverage);
  districtChartObserver.observe(districtRows);
  new MutationObserver(positionAverage).observe(districtRows, { childList: true });
}
