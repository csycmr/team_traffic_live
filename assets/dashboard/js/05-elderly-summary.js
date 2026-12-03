  async function updateElderlyStatistics() {
    try {
      const response = await fetch("/api/statistics/elderly");

      if (!response.ok) {
        throw new Error(`API 요청 실패: ${response.status}`);
      }

      const data = await response.json();

      const accidentsElement = document.getElementById(
        "elderly-accidents"
      );

      const deathsElement = document.getElementById(
        "elderly-deaths"
      );

      if (accidentsElement) {
        accidentsElement.textContent =
          data.accidents.toLocaleString("ko-KR");
      }

      if (deathsElement) {
        deathsElement.textContent =
          data.deaths.toLocaleString("ko-KR");
      }

      console.log("고령 보행자 통계 API 연결 성공:", data);
    } catch (error) {
      console.error("고령 보행자 통계 연결 실패:", error);
    }
  }

  updateElderlyStatistics();
