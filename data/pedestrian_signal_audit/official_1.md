출처: https://t-data.seoul.go.kr/dataprovide/trafficdataviewopenapi.do?data_id=10381
확인일: 2026-12-10

[메인메뉴 바로가기](https://t-data.seoul.go.kr/dataprovide/trafficdataviewopenapi.do?data_id=10381#naviGation) [본문 바로가기](https://t-data.seoul.go.kr/dataprovide/trafficdataviewopenapi.do?data_id=10381#mainContents)

제공유형

OPEN API




JSON



## (실시간) 신호제어기 신호정보 및 잔여시간 현시 정보 서비스

교차로별 최신 신호현시와 잔여시간을 결합하여 제공


※ 본 신호 정보는 호출시점의 현황을 제공하는 참고용 데이터로 호출 지연 등의 사유로 현황과 차이가 있을 수 있으므로,

실제 교차로 내 신호등을 반드시 확인하거나 이용자가 확인할 수 있도록 안내해주시길 바랍니다.


### 상세 정보

상세 정보

서비스명

(실시간) 신호제어기 신호정보 및 잔여시간 현시 정보 서비스

활용신청수

310

공개일자

2026-09-07

수정일자

2026-09-11

업데이트 주기

실시간

유형분류

C-ITS

제공기관

C-ITS

제공부서

미래첨단교통과

서비스유형

담당자 전화번호

02-2133-4954

저작권정책

![저작자 표시(BY)](https://t-data.seoul.go.kr/assets/images/cc_by.png)

키워드

교차로별 최신 신호현시와 잔여시간을 결합하여 제공

### Open API활용

Open API 이용안내

활용신청


요청인자

| 변수명 | 타입 | 필수 여부 | 변수 크기 | 변수 설명 | 값 설명 | 샘플데이터 |
| --- | --- | --- | --- | --- | --- | --- |
| itstId |  | 필수 | 5 | 교차로 ID | 교차로 ID | 20386 |
| sggCd |  |  | 5 | 시군구코드 | 시군구코드 | 11040 |
| type |  |  | - | 매체유형 | xml/json json이 기본값 | json |
| pageNo |  |  | - | 페이지 번호 | 페이지 번호 | 1 |
| numOfRows |  |  | - | 페이지당 데이터 개수 | 페이지당 데이터 개수 | 10 |
| apikey |  | 필수 | - | 인증키 | 서울교통데이터포털에서 발급받은 인증키 | 인증키 |

요청인자 목록

출력인자

| 변수명 | 변수 설명 | 값 설명 | 샘플데이터 |
| --- | --- | --- | --- |
| swStsgRmdrCs | 남서\_직진신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| swUtsgRmdrCs | 남서\_유턴신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| nwBssgRmdrCs | 북서\_버스신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| nwBcsgRmdrCs | 북서\_자전거신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| nwLtsgRmdrCs | 북서\_좌회전신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| nwPdsgRmdrCs | 북서\_보행신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| nwStsgRmdrCs | 북서\_직진신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | 354 |
| nwUtsgRmdrCs | 북서\_유턴신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| rgtrId | 등록자ID |  | V2X |
| regDt | 등록일시 |  | 20260928045727 |
| wtBssgRmdrCs | 서쪽\_버스신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| trsmUtcTime | 전송UTC시간 | unix timestamp형식 | 1790571447594 |
| trsmYear | 패킷전송년 | 년도(YYYY) | 2026 |
| trsmMt | 패킷전송월 | 월(MM) | 09 |
| trsmDy | 패킷전송일 | 일(DD) | 28 |
| swLtsgRmdrCs | 남서\_좌회전신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| swPdsgRmdrCs | 남서\_보행신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| trsmTm | 패킷전송시간 | 시(hh),분(mm),초(ss) 형식 | 135727 |
| trsmMs | 패킷전송밀리초 |  | 594 |
| itstId | 교차로ID | 교차로 ID | 20386 |
| eqmnId | 장비ID | 장비ID | CIB1132038600 |
| msgCreatMin | 메시지 생성 분 |  | 389097 |
| msgCreatDs | 메시지 생성 시간 |  | 275 |
| ntBssgRmdrCs | 북쪽\_버스신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| ntBcsgRmdrCs | 북쪽\_자전거신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| ntLtsgRmdrCs | 북쪽\_좌회전신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| ntPdsgRmdrCs | 북쪽\_보행신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| ntStsgRmdrCs | 북쪽\_직진신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| ntUtsgRmdrCs | 북쪽\_유턴신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| etBssgRmdrCs | 동쪽\_버스신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| etBcsgRmdrCs | 동쪽\_자전거신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| etLtsgRmdrCs | 동쪽\_좌회전신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| etPdsgRmdrCs | 동쪽\_보행신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| etStsgRmdrCs | 동쪽\_직진신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| etUtsgRmdrCs | 동쪽\_유턴신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| stBssgRmdrCs | 남쪽\_버스신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| stBcsgRmdrCs | 남쪽\_자전거신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| stLtsgRmdrCs | 남쪽\_좌회전신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| stPdsgRmdrCs | 남쪽\_보행신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| stStsgRmdrCs | 남쪽\_직진신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| stUtsgRmdrCs | 남쪽\_유턴신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| dataId | 데이터ID | 데이터ID | SPAT-CIB1132038600-1790554725-86949 |
| wtBcsgRmdrCs | 서쪽\_자전거신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| wtLtsgRmdrCs | 서쪽\_좌회전신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| wtPdsgRmdrCs | 서쪽\_보행신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| wtStsgRmdrCs | 서쪽\_직진신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| wtUtsgRmdrCs | 서쪽\_유턴신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| neBssgRmdrCs | 북동\_버스신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| neBcsgRmdrCs | 북동\_자전거신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| neLtsgRmdrCs | 북동\_좌회전신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| nePdsgRmdrCs | 북동\_보행신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | 414 |
| neStsgRmdrCs | 북동\_직진신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| neUtsgRmdrCs | 북동\_유턴신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| seBssgRmdrCs | 남동\_버스신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| seBcsgRmdrCs | 남동\_자전거신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| seLtsgRmdrCs | 남동\_좌회전신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| sePdsgRmdrCs | 남동\_보행신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| seStsgRmdrCs | 남동\_직진신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | 354 |
| seUtsgRmdrCs | 남동\_유턴신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| swBssgRmdrCs | 남서\_버스신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| swBcsgRmdrCs | 남서\_자전거신호\_잔여\_센티초 | 해당 방향 신호 잔여 시간(1/10초) | NULL |
| etBssgStatNm | 동쪽\_버스신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| ntUtsgStatNm | 북쪽\_유턴신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| ntPdsgStatNm | 북쪽\_보행신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| ntLtsgStatNm | 북쪽\_좌회전신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| seBssgStatNm | 남동\_버스신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| ntBcsgStatNm | 북쪽\_자전거신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| ntBssgStatNm | 북쪽\_버스신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| ntStsgStatNm | 북쪽\_직진신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| wtBssgStatNm | 서쪽\_버스신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| etLtsgStatNm | 동쪽\_좌회전신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| etBcsgStatNm | 동쪽\_자전거신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| nwUtsgStatNm | 북서\_유턴신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| nwStsgStatNm | 북서\_직진신호\_상태\_명 | 해당 방향 신호 상태 명 | protected-Movement-Allowed |
| nwPdsgStatNm | 북서\_보행신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| nwLtsgStatNm | 북서\_좌회전신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| nwBcsgStatNm | 북서\_자전거신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| nwBssgStatNm | 북서\_버스신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| swUtsgStatNm | 남서\_유턴신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| swStsgStatNm | 남서\_직진신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| swPdsgStatNm | 남서\_보행신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| swLtsgStatNm | 남서\_좌회전신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| swBcsgStatNm | 남서\_자전거신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| swBssgStatNm | 남서\_버스신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| seUtsgStatNm | 남동\_유턴신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| seStsgStatNm | 남동\_직진신호\_상태\_명 | 해당 방향 신호 상태 명 | protected-Movement-Allowed |
| sePdsgStatNm | 남동\_보행신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| seLtsgStatNm | 남동\_좌회전신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| seBcsgStatNm | 남동\_자전거신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| neUtsgStatNm | 북동\_유턴신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| neStsgStatNm | 북동\_직진신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| nePdsgStatNm | 북동\_보행신호\_상태\_명 | 해당 방향 신호 상태 명 | stop-And-Remain |
| neLtsgStatNm | 북동\_좌회전신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| neBcsgStatNm | 북동\_자전거신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| neBssgStatNm | 북동\_버스신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| wtUtsgStatNm | 서쪽\_유턴신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| wtStsgStatNm | 서쪽\_직진신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| wtPdsgStatNm | 서쪽\_보행신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| wtLtsgStatNm | 서쪽\_좌회전신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| wtBcsgStatNm | 서쪽\_자전거신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| stPdsgStatNm | 남쪽\_보행신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| stLtsgStatNm | 남쪽\_좌회전신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| stBcsgStatNm | 남쪽\_자전거신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| stBssgStatNm | 남쪽\_버스신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| etUtsgStatNm | 동쪽\_유턴신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| etStsgStatNm | 동쪽\_직진신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| etPdsgStatNm | 동쪽\_보행신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| stUtsgStatNm | 남쪽\_유턴신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |
| stStsgStatNm | 남쪽\_직진신호\_상태\_명 | 해당 방향 신호 상태 명 | NULL |

출력인자 목록

샘플 URL

메시지 설명


| 구분 | 내용 |
| --- | --- |
| 샘플URL | https://t-data.seoul.go.kr/apig/apiman-gateway/tapi/v2xSignalPhaseTimingFusionCurrentInfo/1.0 |
| 샘플 미리보기 | \[{"dataId":"SPAT-CIB1132038600-1790554725-86949","trsmDy":28,"trsmUtcTime":1.790571447594E12,"trsmYear":"2026","trsmMt":"09","trsmTm":"135727","trsmMs":"594","itstId":"20386","eqmnId":"CIB1132038600","msgCreatMin":389097.0,"msgCreatDs":275.0,"ntBssgRmdrCs":null,"ntBcsgRmdrCs":null,"ntLtsgRmdrCs":null,"ntPdsgRmdrCs":null,"ntStsgRmdrCs":null,"ntUtsgRmdrCs":null,"etBssgRmdrCs":null,"etBcsgRmdrCs":null,"etLtsgRmdrCs":null,"etPdsgRmdrCs":null,"etStsgRmdrCs":null,"etUtsgRmdrCs":null,"stBssgRmdrCs":null,"stBcsgRmdrCs":null,"stLtsgRmdrCs":null,"stPdsgRmdrCs":null,"stStsgRmdrCs":null,"stUtsgRmdrCs":null,"wtBssgRmdrCs":null,"wtBcsgRmdrCs":null,"wtLtsgRmdrCs":null,"wtPdsgRmdrCs":null,"wtStsgRmdrCs":null,"wtUtsgRmdrCs":null,"neBssgRmdrCs":null,"neBcsgRmdrCs":null,"neLtsgRmdrCs":null,"nePdsgRmdrCs":414.0,"neStsgRmdrCs":null,"neUtsgRmdrCs":null,"seBssgRmdrCs":null,"seBcsgRmdrCs":null,"seLtsgRmdrCs":null,"sePdsgRmdrCs":null,"seStsgRmdrCs":354.0,"seUtsgRmdrCs":null,"swBssgRmdrCs":null,"swBcsgRmdrCs":null,"swLtsgRmdrCs":null,"swPdsgRmdrCs":null,"swStsgRmdrCs":null,"swUtsgRmdrCs":null,"nwBssgRmdrCs":null,"nwBcsgRmdrCs":null,"nwLtsgRmdrCs":null,"nwPdsgRmdrCs":null,"nwStsgRmdrCs":354.0,"nwUtsgRmdrCs":null,"ntStsgStatNm":null,"ntBssgStatNm":null,"ntBcsgStatNm":null,"ntLtsgStatNm":null,"ntPdsgStatNm":null,"ntUtsgStatNm":null,"etBssgStatNm":null,"etBcsgStatNm":null,"etLtsgStatNm":null,"etPdsgStatNm":null,"etStsgStatNm":null,"etUtsgStatNm":null,"stBssgStatNm":null,"stBcsgStatNm":null,"stLtsgStatNm":null,"stPdsgStatNm":null,"stStsgStatNm":null,"stUtsgStatNm":null,"wtBssgStatNm":null,"wtBcsgStatNm":null,"wtLtsgStatNm":null,"wtPdsgStatNm":null,"wtStsgStatNm":null,"wtUtsgStatNm":null,"neBssgStatNm":null,"neBcsgStatNm":null,"neLtsgStatNm":null,"nePdsgStatNm":"stop-And-Remain","neStsgStatNm":null,"neUtsgStatNm":null,"seBssgStatNm":null,"seBcsgStatNm":null,"seLtsgStatNm":null,"sePdsgStatNm":null,"seStsgStatNm":"protected-Movement-Allowed","seUtsgStatNm":null,"swBssgStatNm":null,"swBcsgStatNm":null,"swLtsgStatNm":null,"swPdsgStatNm":null,"swStsgStatNm":null,"swUtsgStatNm":null,"nwBssgStatNm":null,"nwBcsgStatNm":null,"nwLtsgStatNm":null,"nwPdsgStatNm":null,"nwStsgStatNm":"protected-Movement-Allowed","nwUtsgStatNm":null,"rgtrId":"v2x","regDt":"2026-09-28T04:57:27.000+00:00"}\] |

서울시 OPEN API 샘플URL

목록으로


![위로 가기](https://t-data.seoul.go.kr/assets/images/go_to_top.svg)
