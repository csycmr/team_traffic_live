(() => {
  document.querySelectorAll('[data-chart-slot]').forEach(slot => {
    try {
      const chart = JSON.parse(slot.querySelector('script[type="application/json"]').textContent);
      if (typeof window.newsroomChartFigure !== 'function') throw new Error('chart renderer unavailable');
      slot.replaceChildren(window.newsroomChartFigure(chart));
    } catch (_) {
      slot.textContent = '차트를 불러오지 못했습니다.';
    }
  });
  const share = document.getElementById('share-article');
  const status = document.getElementById('share-status');
  if (!share || !status) return;
  share.addEventListener('click', async () => {
    const url = window.location.href;
    try {
      if (navigator.share) {
        await navigator.share({title: document.title, url});
      } else if (navigator.clipboard) {
        await navigator.clipboard.writeText(url);
        status.textContent = '주소를 복사했습니다.';
      } else {
        status.textContent = '주소 표시줄에서 링크를 복사해 주세요.';
      }
    } catch (error) {
      if (error.name !== 'AbortError') status.textContent = '주소 표시줄에서 링크를 복사해 주세요.';
    }
  });
})();
