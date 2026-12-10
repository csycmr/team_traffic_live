# 보행신호 분석 자료 사용법

실행: `python scripts/analyze_pedestrian_signals.py`

필요 패키지: pandas, numpy, openpyxl. 기본 청크 크기는 100,000행이다. 원본에서는 지정한 20개 필드만 읽는다. 정렬 검증에 필요한 임시 이진 레코드는 교차로·장비별로 분리하며, 종료 시 제거한다. 원본 CSV나 XLSX를 쓰기 모드로 열지 않는다.

## 관측현황 CSV

`../46_서울_보행신호_교차로별_관측현황.csv`는 ITST_ID당 한 행이다. 식별자는 문자열로 읽어야 한다. 이 자료의 ITST_ID를 시설자료의 교차로관리번호와 확정 결합한 것이 아니다.

| 열 | 의미 |
| --- | --- |
| ITST_ID, EQMN_IDs, equipment_count | 원본 교차로 식별자, 장비 목록, 장비 수 |
| record_count | 원본 레코드 수. 중복도 포함 |
| pedestrian_state_rows | 8방향 중 하나 이상 상태명이 기록된 행 수 |
| pedestrian_any_field_rows | 상태명 또는 잔여시간 중 하나 이상 기록된 행 수 |
| pedestrian_signal_recorded | 상태명 기록이 한 번 이상 있는지 |
| 방향_state_records | 해당 방향의 상태명 비결측 행 수 |
| 방향_remainder_records | 해당 방향의 잔여시간 비결측 행 수 |
| 방향_both_records | 상태명과 잔여시간이 모두 있는 행 수 |
| 방향_remainder_parse_errors | 비결측 잔여값 중 숫자로 변환되지 않은 행 수 |
| 방향_remainder_ge_36000 | 36000 이상 잔여값 행 수. 의미를 확인하지 않은 특수값 후보 |
| 방향_remainder_negative | 음수 잔여값 행 수 |
| REG_DT_start_unzoned, REG_DT_end_unzoned | 교차로별 등록시각 최소·최대. 시간대가 없는 원문 기준 |
| trsm_start_ms, trsm_end_ms | 유효한 전송 epoch 밀리초 최소·최대 |
| TRSM_start_UTC, TRSM_end_UTC | 전송시각의 UTC 표현. 서울시각은 9시간 더함 |
| invalid_reg_dt_rows, invalid_trsm_time_rows | 시각 해석 불가 행 수 |
| source_order_backward_steps | 동일 교차로·장비의 원본 순서에서 시각이 후퇴한 횟수. 청크 사이도 검사 |
| selected_field_duplicate_fingerprint_rows | 선택 필드 전체가 같은 64비트 지문 중복 건수. 충돌 가능성이 이론적으로 있어 원문 전체의 엄밀한 중복 판정은 아님 |
| equipment_duplicate_timestamp_rows | 동일 교차로·장비·전송시각의 첫 행을 제외한 중복 행 수 |
| equipment_conflicting_timestamp_groups | 동일 전송시각에 선택 필드의 지문이 다른 그룹 수 |
| equipment_unique_timestamps | 장비별 고유한 유효 전송시각 수의 합 |
| equipment_gap_count | 정렬된 장비별 고유 시각 사이 간격이 2초 초과인 횟수의 합 |
| equipment_gap_elapsed_seconds | 위 간격의 전체 길이 합. 누락된 시간의 추정치나 실제 유실 건수가 아님 |
| equipment_max_gap_seconds | 장비별 인접 고유 시각 사이 최대 간격 |
| record_missing_assessment | 위 임계값의 관측 공백 유무. 관측 앞뒤 미수집 시간은 포함하지 않음 |
| full_day_coverage_verified | 하루 전체 완전성을 검증하지 않아 False |
| facility_id_identity_verified | 시설 교차로 ID와 동일체계임을 검증하지 않아 False |

방향은 NT, ET, ST, WT, NE, SE, SW, NW이다. 상태명과 잔여시간이 모두 없는 방향을 ‘신호 미설치’로 해석하지 않는다. `pedestrian_state_rows`가 있어도 모든 방향 또는 전 시간대가 관측되었다는 의미는 아니다.

## 원시 상태 구간 진단

`raw_state_run_diagnostics.csv`는 교차로·장비·방향·원시 상태명별 집계다. 이는 운영시간 자료 47이 아니다. raw_runs는 같은 상태명의 연속 관측 구간 수이며, bounded_raw_runs는 앞뒤 상태 전환이 모두 관측되고 경계 간격이 2초 이내인 구간 수이다. 관측 시작·종료, 결측 상태, 관측 공백, 같은 시각의 충돌에 닿는 구간은 censored_raw_runs로 분리한다.

각 구간에서 마지막 동일 상태 관측시각과 첫 동일 상태 관측시각의 차이를 지속시간 하한으로, 다음 상태 첫 관측시각과 이전 상태 마지막 관측시각의 차이를 상한으로 계산한다. 평균 하한·상한과 합계를 제공한다. 표본 간격보다 짧은 미관측 변화가 없다는 보장은 없으며 실제 현시 지속시간을 정확히 확정한 값이 아니다. 동일 시각의 완전 중복은 한 번만 사용하고 충돌 기록은 신뢰 경계에서 제외한다.

보행 녹색·점멸과 원시 상태명의 공식 대응, 완전 주기의 규칙이 확인되지 않아 완전한 보행 주기는 집계하지 않았다. `complete_cycles_counted`는 모두 0이다. 상태명 문구를 임의로 녹색·적색·점멸로 번역하거나 잔여시간을 합산하여 보행 가능시간으로 사용하지 않는다.

## 감사 자료

- `sample.json`: 원본 앞 1만 행의 상태, 결측, 기록 간격과 카운트다운 단위 대조. 전체 교차로 대표 표본은 아니다.
- `summary.json`: 전체 행 수, 고유 교차로·장비 수, 방향별 원시 상태 빈도, 전체 필드 결측, 기록 간격 분포와 처리 방법.
- `facility_join_audit.json`: 시설 CSV·XLSX의 실제 열, 행 수, 결측, ID 중복 및 숫자 일치 후보. 일치 후보를 확정 매칭으로 사용하지 않는다.
- `official_0.md`, `official_1.md`: 공식 보행신호 방향 설명과 현행 API 필드 정의 확인 기록.
- `facility_source_0.md`, `facility_source_1.md`: 시설 데이터의 T-GIS 출처 및 관련 교차로 자료의 정의 확인 기록.
- `run.log`: 실제 전체 순차 처리 로그.

## 공식 근거와 결합 제한

[현행 신호 및 잔여시간 API](https://t-data.seoul.go.kr/dataprovide/trafficdataviewopenapi.do?data_id=10381)의 값 설명은 잔여시간을 **1/10초**로 명시한다. 필드 한글명 ‘센티초’와 혼동하지 않는다. 앞 1만 행의 같은 상태 카운트다운에서도 기록 간격 중앙값 1초, 초당 감소량 중앙값 10을 확인했다. 36000 이상 값의 별도 의미는 확인되지 않았다.

[공식 방향 설명](https://t-data.seoul.go.kr/dataprovide/download.do?id=10000)에 따르면 보행신호 방향은 해당 진입 방향의 차량이 직진할 때 우측에 있는 횡단보도에 대응한다. 북쪽에서 들어오는 차량 기준 NT는 서측 횡단보도이며, 단순히 지도 북쪽 횡단보도에 연결하면 안 된다.

[시설 XLSX 공식 페이지](https://data.seoul.go.kr/dataList/OA-23081/F/1/datasetView.do)는 원본시스템을 T-GIS로 명시한다. C-ITS 신호 ITST_ID와의 공식 대응은 확인하지 못했다. [교차로 Map API](https://t-data.seoul.go.kr/dataprovide/trafficdataviewopenapi.do?data_id=10121)는 ITST_ID·교차로명·중심점 위경도 필드를 제공하므로 추후 검증 근거로 확보할 수 있다. 현재 데이터만으로는 신호 교차로의 이름·좌표를 대조할 수 없다.

[관련 T-GIS 교차로 자료](https://data.seoul.go.kr/dataList/OA-15534/S/1/datasetView.do)는 EPSG:5186이라고 설명하지만, 이것만으로 입력 XLSX의 좌표계를 확정하지 않았다. XLSX 자체의 좌표계 확인이 추가로 필요하다.

입력 시설 CSV와 XLSX에는 횡단보도 관리번호가 있어 시설끼리 연결할 후보 키가 존재한다. 그러나 방향 코드·신호그룹·횡단보도 양끝점·횡단거리는 입력 열에 없다. 공식 교차로 ID 대응과 방향별 신호그룹 대응, 좌표계 및 실제 횡단거리 확인 전에는 고령자 횡단시간 부족 여부를 결론 내릴 수 없다.
