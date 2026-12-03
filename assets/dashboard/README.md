# 대시보드 CSS·JS (seoul-traffic-demo.html)

2026-12-03 `seoul-traffic-demo.html` 안에 있던 인라인 `<style>` 5개와 `<script>` 10개를 이 폴더로 옮겼다.
내용은 한 글자도 바꾸지 않았고, 아래 두 가지만 달라졌다.

- 통계 API 주소: JS 안의 `http://127.0.0.1:8000` 17곳을 `window.API_BASE`로 바꿨다. 주소는 HTML `<head>`의 한 줄에서만 정한다. 배포 시 Flask(`app/flask_app.py`의 `/`)가 그 한 줄을 `STATISTICS_API_ORIGIN`으로 바꾼다.
- 헤더 배경 이미지: CSS 파일 위치가 바뀌어 `main.css`의 경로를 `../../traffic-header.jpg`로 고쳤다.

## 파일

| 파일 | 원래 위치(분리 전 줄) | 내용 |
| --- | --- | --- |
| `css/main.css` | 11 | 전체 기본·레이아웃·섹션 스타일 |
| `css/newsroom-actions.css` | 1288 | 뉴스룸 이동 버튼 |
| `css/header-overrides.css` | 1342 | 헤더 보정 |
| `css/motion.css` | 1367 | 애니메이션(동작 줄이기 설정 존중) |
| `css/rag-chat.css` | 5020 | 질문하기 패널 |
| `js/01-header-live.js` | 2712 | 헤더 영상, 실시간 교통·도시데이터, CCTV |
| `js/02-maps.js` | 3223 | 카카오 지도, 보호구역·다발지역·스쿨존 지도 |
| `js/03-national-donut.js` | 3723 | 전국 사망자 도넛 애니메이션 |
| `js/04-district-table.js` | 3857 | 자치구 표 스크롤 표시 |
| `js/05-elderly-summary.js` | 3892 | 고령 보행사고 요약 카드 |
| `js/06-newsroom-link.js` | 3943 | 뉴스룸 이동 시 스크롤 위치 저장 |
| `js/07-oecd-rankings.js` | 3969 | OECD 순위 |
| `js/08-statistics.js` | 4022 | 통계 API 차트·표 전반(추이, 자치구, 다발지역, 예산 등) |
| `js/09-rag-chat.js` | 5172 | 질문하기 패널 |
| `js/10-page-edges.js` | 5327 | 맨 위·맨 아래 이동 버튼 |

## 규칙

- 스크립트는 `type="module"`이나 `defer` 없이 원래 위치·순서대로 불러온다. 파일끼리 전역 변수를 공유하므로 순서를 바꾸지 않는다.
- 파일을 고치면 HTML의 `?v=` 값을 올려 브라우저 캐시를 갱신한다.
- 새 시각자료는 HTML 섹션 블록 하나와 JS 파일 하나로 추가한다.
- `tests/test_donut_matches_data.py`는 HTML 안의 도넛 마크업을 읽으므로 도넛 SVG는 HTML에 둔다.

## 분석 자료 모음 (2026-12-03 추가)

`#policy-alternatives` 뒤에 붙인 '자료 1~10' 화면. 구성 순서·가감을 정하기 전에 수집·분석 자료를 빠짐없이 늘어놓은 영역이다. 기존 화면과 같이 수치는 FastAPI `/api/analysis/*`(`app/services/analysis_service.py`, 테스트 `tests/test_analysis_service.py`)가 계산하고, JS는 `window.API_BASE`로 받아 그리기만 한다.

| 파일 | 화면 | API(`/api/analysis`) ← 자료 |
| --- | --- | --- |
| `css/analysis.css` | 공통 스타일(`ax-*`) | — |
| `js/20-analysis-utils.js` | 공통 도구 `window.AX`(API 호출, 막대·선·덤벨·표) | — |
| `js/21-age-mortality.js` | 자료 1 연령집단별 보행사고·사망 | `/age-mortality` ← 42 |
| `js/22-population-zones.js` | 자료 2 어린이·고령 인구와 보호구역 수 | `/population-zones` ← 25, 26 |
| `js/23-walking.js` | 자료 3 고령층 도보 이동 | `/walking` ← 27, 29 |
| `js/24-allocation.js` | 자료 4 자치구별 위험과 보호구역 배분(격차 막대) | `/allocation` ← 41 |
| `js/24b-allocation-radial.js` | 자료 4-2 같은 자료를 원형 막대로(비교용) | `/allocation` ← 41 |
| `js/25-zone-inside.js` | 자료 5 보호구역 경계 안·주변 100m 사고 | `/zone-accidents` ← 38, 39 |
| `js/26-repeat-hotspots.js` | 자료 6 반복 사고다발지역 | `/repeat-hotspots` ← 40 |
| `js/27-facility-types.js` | 자료 7 지정 대상 시설 유형 | `/facility-types` ← 33, 34 |
| `js/28-new-zones.js` | 자료 8 2023~25 신규 지정 | `/new-zones` ← 23, 24 |
| `js/29-cameras.js` | 자료 9 단속카메라·CCTV | `/cameras` ← 30, 32 |
| `js/30-crash-detail.js` | 자료 10 동대문·도봉 사고 상세 | `/crash-detail` ← 02 |
