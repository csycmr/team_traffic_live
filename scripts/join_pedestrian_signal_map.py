"""Join existing observation summary to C-ITS MAP; explore five facility samples.

Does not open the SPaT raw history. Writes only new 48 CSV and one results report.
No nearest-point assignment, crossing length estimate or signal timing inference.
"""
from pathlib import Path
import json
import math

import numpy as np
import pandas as pd
from pyproj import Transformer
from shapely.geometry import Point, shape

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
RAW = DATA / 'raw/traffic_signals'
DIRS = ['NT', 'ET', 'ST', 'WT', 'NE', 'SE', 'SW', 'NW']
# Manually reviewed name+location candidates, NOT confirmed signal/crosswalk links.
SAMPLES = [('2691', '5674'), ('1', '2651'), ('1014', '2211'), ('101', '1997'), ('77', '1765')]
SIDE = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW']
SIDE_TO_SIGNAL = dict(zip(SIDE, ['ET', 'SE', 'ST', 'SW', 'WT', 'NW', 'NT', 'NE']))
TRANSFORM = Transformer.from_crs(4326, 5186, always_xy=True)
REPORT = DATA / 'pedestrian_signal_audit/MAP_SPATIAL_RESULTS.md'


def table(columns, rows):
    def cell(v):
        if pd.isna(v):
            return ''
        return str(v).replace('|', '/').replace('\n', ' ')
    return '\n'.join(['| ' + ' | '.join(columns) + ' |',
                      '| ' + ' | '.join(['---'] * len(columns)) + ' |'] +
                     ['| ' + ' | '.join(cell(v) for v in row) + ' |' for row in rows])


def proportion(n, denominator):
    return f'{n:,}/{denominator:,} ({100*n/denominator:.2f}%)'


def main():
    signal_path = DATA / '46_서울_보행신호_교차로별_관측현황.csv'
    sig = pd.read_csv(signal_path, dtype=str)
    maps = pd.read_csv(RAW / '서울_교차로_MAP정보.csv', dtype=str)
    lanes = pd.read_csv(RAW / '서울_교차로_MAP차로정보.csv', dtype=str)
    links = pd.read_csv(RAW / '서울_교차로_MAP신호연결정보.csv', dtype=str)
    for frame in (sig, maps, lanes, links):
        frame['ITST_ID'] = frame.ITST_ID.str.strip()
    assert sig.ITST_ID.is_unique and maps.ITST_ID.is_unique
    boundary = json.loads((DATA / '08_서울_자치구_경계.geojson').read_text(encoding='utf-8'))
    # This file also contains a city-wide union feature; do not count it as a gu.
    polygons = [(f['properties']['자치구명'], shape(f['geometry']))
                for f in boundary['features'] if f['properties']['자치구명'] != '서울 전체']
    assert len(polygons) == 25
    lat = pd.to_numeric(maps.MAP_CTPT_INT_LAT, errors='coerce')
    lon = pd.to_numeric(maps.MAP_CTPT_INT_LOT, errors='coerce')
    maps['MAP_coordinate_in_seoul_bbox'] = lat.between(37.4, 37.75) & lon.between(126.75, 127.2)
    maps['MAP_coordinate_status'] = 'outside_seoul_bbox'
    maps['MAP_district'] = ''
    maps['MAP_district_match_count'] = 0
    for i in maps.index[maps.MAP_coordinate_in_seoul_bbox]:
        names = [n for n, polygon in polygons if polygon.covers(Point(lon[i], lat[i]))]
        maps.loc[i, 'MAP_district_match_count'] = len(names)
        if len(names) == 1:
            maps.loc[i, 'MAP_district'] = names[0]
            maps.loc[i, 'MAP_coordinate_status'] = 'inside_seoul_district'
        else:
            maps.loc[i, 'MAP_coordinate_status'] = ('outside_district_polygons' if not names else 'district_boundary_ambiguous')
    maps.loc[lat.isna() | lon.isna(), 'MAP_coordinate_status'] = 'missing_or_unparseable'
    map_cols = {c: 'MAP_' + c for c in ['ITST_NM', 'LANE_WIDTH', 'LIMIT_SPED_TYPE_NM',
                                       'LIMIT_SPED', 'ITST_ENG_NM', 'RGTR_ID', 'REG_DT']}
    maps = maps.rename(columns=map_cols)
    combined = sig.merge(maps, on='ITST_ID', how='left', validate='one_to_one', indicator='_map_merge')
    combined['MAP_matched'] = combined.pop('_map_merge').eq('both')
    combined['spatial_analysis_eligible'] = combined.MAP_matched & combined.MAP_coordinate_status.eq('inside_seoul_district')
    combined.loc[~combined.MAP_matched, 'MAP_coordinate_status'] = 'no_map_match'
    ped = combined.pedestrian_signal_recorded.str.lower().eq('true')
    assert len(combined) == len(sig) and combined.ITST_ID.is_unique
    # All original 46 fields are preserved; the inherited facility identity flag
    # concerns T-GIS and remains separate from the C-ITS MAP match.
    pd.testing.assert_frame_equal(combined[sig.columns], sig, check_dtype=False)
    output = DATA / '48_서울_보행신호_교차로_공간정보.csv'
    combined.to_csv(output, index=False, encoding='utf-8-sig')

    csv = pd.read_csv(DATA / 'raw/crosswalks/서울특별시 자치구 횡단보도 정보.csv', encoding='cp949', dtype=str)
    xlsx = pd.read_excel(DATA / 'raw/crosswalks/서울시 교차로 및 횡단보도 시설·위치정보_20260824.xlsx', dtype=str)
    assert csv.횡단보도관리번호.is_unique and xlsx.횡단보도관리번호.is_unique
    cross = xlsx.merge(csv, on='횡단보도관리번호', how='left', suffixes=('_xlsx', '_csv'), validate='one_to_one', indicator=True)
    cross['lon'] = pd.to_numeric(cross.경도, errors='coerce')
    cross['lat'] = pd.to_numeric(cross.위도, errors='coerce')
    cross['x'], cross['y'] = TRANSFORM.transform(cross.lon, cross.lat)
    # Projection is applied to CSV WGS84 longitude/latitude. XLSX X/Y are never
    # assumed to be in EPSG:5186, and are not used for this matching exploration.
    cv = cross.lon.between(126.75, 127.2) & cross.lat.between(37.4, 37.75)
    common_ids = set(xlsx.횡단보도관리번호) & set(csv.횡단보도관리번호)
    city = maps[maps.MAP_coordinate_in_seoul_bbox].copy()
    city['x'], city['y'] = TRANSFORM.transform(pd.to_numeric(city.MAP_CTPT_INT_LOT), pd.to_numeric(city.MAP_CTPT_INT_LAT))
    text = ['# 보행신호 MAP 공간정보 결합 결과',
            '분석일: 2026-12-10. 신호 관측값은 기존 46번 관측현황에서 가져오고 신규 MAP 자료를 결합했다. 공간 대조에는 기존 횡단보도 자료와 자치구 경계를 사용했다. 18GB 신호 원본은 읽지 않았다. 기존 원본·정제 자료는 변경하지 않았으며 commit·push하지 않았다.',
            '## 1. 신호 관측 교차로와 MAP 결합',
            '서울교통빅데이터플랫폼 C-ITS 계열의 ITST_ID로 1:1 왼쪽 결합했다. 시설 T-GIS 교차로관리번호와의 결합은 아니다. MAP 정보는 2,779행이고 ITST_ID 중복은 없다. 신호 관측 ITST_ID 고유 수는 공간상 고유 교차로 수와 구분한다.',
            table(['항목', '결과'], [
                ['전체 관측 교차로 MAP 결합', proportion(int(combined.MAP_matched.sum()), len(combined))],
                ['보행신호 관측 교차로 MAP 결합', proportion(int(combined.loc[ped, 'MAP_matched'].sum()), int(ped.sum()))],
                ['보행신호 관측 중 서울 좌표 범위 안', proportion(int((ped & combined.MAP_coordinate_in_seoul_bbox.fillna(False)).sum()), int(ped.sum()))],
                ['보행신호 관측 중 자치구 경계 내부, 공간분석 사용', proportion(int((ped & combined.spatial_analysis_eligible).sum()), int(ped.sum()))],
                ['MAP 전체 서울 좌표 범위 이탈', int((~maps.MAP_coordinate_in_seoul_bbox).sum())],
                ['신호 관측 자료 중 서울 좌표 범위 이탈', int((~combined.MAP_coordinate_in_seoul_bbox.fillna(False)).sum())]]),
            '### 좌표와 제외 기준',
            '서울 좌표 범위 점검은 경도 126.75~127.20, 위도 37.40~37.75의 넉넉한 사각 범위를 사용했다. 정상 범위 좌표와 서울 행정구역 내부 여부는 별도 판정이다. 기존 data/08_서울_자치구_경계.geojson의 25개 자치구 폴리곤으로 점 포함 판정을 수행했다. ‘서울 전체’ 합집합 피처는 자치구 판정에서 제외했다. 경계 자료는 SGIS 행정동을 가공한 ver20251231이며 좌표가 소수 5자리로 단순화되어 있어 경계 인접점은 후속 확인 대상이다. 가장 가까운 구에 강제로 배정하지 않았다.',
            '원본 MAP 좌표 문자열을 48번 파일에 그대로 보존했다. 자릿수를 곱하거나 소수점을 이동해 보정하지 않았다. 공간분석에는 spatial_analysis_eligible=True인 행만 사용한다. 좌표 범위 이탈 20건의 전체 목록은 아래와 같다.',
            table(['ITST_ID', '교차로명', '원본 위도', '원본 경도', '46 관측 포함'],
                  [[r.ITST_ID, r.MAP_ITST_NM, r.MAP_CTPT_INT_LAT, r.MAP_CTPT_INT_LOT, r.ITST_ID in set(sig.ITST_ID)]
                   for r in maps[~maps.MAP_coordinate_in_seoul_bbox].itertuples()]),
            '서울 범위 안이지만 자치구 폴리곤 내부가 아닌 관측점도 제외했다. 이 점들은 좌표 오류로 확정한 것이 아니다. 경계 밖 실제 위치·경계 자료 차이 등을 추가 확인해야 한다.',
            table(['ITST_ID', '교차로명', '상태', '보행신호 관측'],
                  [[r.ITST_ID, r.MAP_ITST_NM, r.MAP_coordinate_status, r.pedestrian_signal_recorded]
                   for r in combined[~combined.spatial_analysis_eligible].itertuples()]),
            '### 자치구별 분포',
            'MAP 중심점 기준 분포다. 보행신호 관측은 46번의 pedestrian_signal_recorded=True이며, 신호 상태가 한 번이라도 기록된 ID를 뜻한다. 설치 교차로 전체나 사고 위험의 분포를 뜻하지 않는다. 동일 장비에 여러 ITST_ID가 나타나는 기존 문제는 유지하며 임의 통합하지 않았다.',
            table(['자치구', '전체 신호 관측 ID', '보행신호 관측 ID', '보행신호 공간사용 ID 중 비중'],
                  [[n, int(combined.MAP_district.eq(n).sum()), int((ped & combined.MAP_district.eq(n)).sum()),
                    f'{100*(ped & combined.MAP_district.eq(n)).sum()/(ped & combined.spatial_analysis_eligible).sum():.2f}%']
                   for n in sorted(n for n, _ in polygons)]),
            '48번에는 기존 46번의 모든 열과 MAP 원문 속성, MAP_matched, MAP_coordinate_in_seoul_bbox, MAP_coordinate_status, MAP_district, MAP_district_match_count, spatial_analysis_eligible를 저장했다. MAP_REG_DT는 2026-10-20의 MAP 자료 등록시각이며 신호 관측일 12월 9일과 다르다. 기존 facility_id_identity_verified=False는 T-GIS 시설 ID에 관한 것이므로 유지했다.',
            '## 2. 횡단보도 표본 연결 탐색',
            f'CSV {len(csv):,}행과 XLSX {len(xlsx):,}행을 횡단보도관리번호로 결합했다. 각 자료의 키 중복은 없고 공통 번호는 {len(common_ids):,}개다. XLSX 중 CSV에 없는 번호 {len(xlsx)-len(common_ids):,}개는 위경도를 가져올 수 없다. CSV·XLSX의 기준일도 다르므로 키가 일치해도 속성 갱신 차이가 있을 수 있다.',
            'XLSX의 교차로관리번호·교차로명으로 시설 그룹을 유지한 뒤, CSV의 위경도를 사용했다. 거리·방향 대조를 위해 CSV 위경도를 EPSG:4326에서 EPSG:5186으로 투영했다. XLSX의 X/Y는 좌표계가 별도 확인되지 않아 사용하지 않았다. 아래 거리는 MAP 중심점과 시설 대표점 사이 거리이며 횡단거리나 도로 폭이 아니다.',
            '표본은 구세군회관앞, 이촌역앞, 선사사거리, 수서역, 롯데백화점도곡 5곳을 수동 선정했다. 서울 전체를 대표하는 무작위 표본은 아니다. 120m 안에 시설 대표점이 하나라도 있는 교차로 그룹을 후보로 열거하고, 해당 그룹의 120m 밖 구성원도 함께 검사했다. 120m는 주변 후보를 보는 탐색 창이며 매칭 인정 임계값이 아니다. 후보의 위치와 교차로명을 대조하되 최근접 하나를 자동 귀속시키지 않았다.',
            '### 시설 번호 2691의 반례']
    wrong = cross[cross.교차로관리번호.eq('2691')]
    s2691 = city[city.ITST_ID.eq('2691')].iloc[0]
    text.append(table(['시설 교차로관리번호', '시설 교차로명', '횡단보도관리번호', '구세군 MAP 중심과 거리(m)'],
                      [[r.교차로관리번호, r.교차로명, r.횡단보도관리번호, f'{math.hypot(r.x-s2691.x,r.y-s2691.y):.1f}'] for r in wrong.itertuples()]))
    text.append('MAP ITST_ID 2691은 구세군회관앞이지만 T-GIS 교차로관리번호 2691은 남산체육관이다. 숫자 일치가 공간상 동일 교차로를 보장하지 않는 직접적인 반례다.')
    sample_summary = []
    for itst, reviewed_group in SAMPLES:
        s = city[city.ITST_ID.eq(itst)].iloc[0]
        obs = sig[sig.ITST_ID.eq(itst)].iloc[0]
        observed = [d for d in DIRS if float(obs[d+'_state_records']) > 0]
        z = cross.copy()
        z['dx'], z['dy'] = z.x - s.x, z.y - s.y
        z['center_distance_m'] = np.hypot(z.dx, z.dy)
        candidate_ids = z.loc[cv & z.center_distance_m.le(120), '교차로관리번호'].unique()
        candidates = []
        for group_id in candidate_ids:
            gg = z[z.교차로관리번호.eq(group_id)]
            good = gg[np.isfinite(gg.center_distance_m)]
            candidates.append([group_id, '/'.join(sorted(gg.교차로명.unique())), len(gg), len(good),
                               int(good.center_distance_m.le(120).sum()), f'{good.center_distance_m.min():.1f}',
                               f'{good.center_distance_m.max():.1f}'])
        near_maps = city.assign(distance=np.hypot(city.x-s.x, city.y-s.y))
        near_maps = near_maps[(near_maps.ITST_ID != itst) & near_maps.distance.le(120)].sort_values('distance')
        extras = csv[~csv.횡단보도관리번호.isin(set(xlsx.횡단보도관리번호))].copy()
        ex, ey = TRANSFORM.transform(pd.to_numeric(extras.경도, errors='coerce'), pd.to_numeric(extras.위도, errors='coerce'))
        extras['dx'], extras['dy'] = ex-s.x, ey-s.y
        extras['distance'] = np.hypot(extras.dx, extras.dy)
        extras = extras[extras.distance <= 120].sort_values('distance')
        gg = z[z.교차로관리번호.eq(reviewed_group)].copy()
        bearing = np.degrees(np.arctan2(gg.dx, gg.dy)) % 360
        gg['bearing'] = bearing
        gg['side'] = [SIDE[int(math.floor((v+22.5)/45)) % 8] for v in bearing]
        gg['hypothesis'] = gg.side.map(SIDE_TO_SIGNAL)
        conflict_flags = int((gg.보행등유무_xlsx.map({'유':'Y','무':'N'}) != gg.보행등유무_csv).sum())
        sample_summary.append([itst, s.MAP_ITST_NM, ','.join(observed), reviewed_group, len(gg), len(candidate_ids),
                               int((gg.횡단보도종류_xlsx.str.contains('이단')).sum()),
                               int((~gg.hypothesis.isin(observed)).sum()), conflict_flags])
        text.extend([f'### 표본 {itst}: {s.MAP_ITST_NM}',
                     f'MAP 중심: 위도 {s.MAP_CTPT_INT_LAT}, 경도 {s.MAP_CTPT_INT_LOT}. 보행 상태가 기록된 방향: {", ".join(observed)}.',
                     table(['시설 그룹', '시설 교차로명', '그룹 전체', '위경도 보유', '120m 안', '최소 중심거리(m)', '최대 중심거리(m)'], sorted(candidates, key=lambda row:float(row[5]))),
                     f'이름과 위치를 함께 대조한 그룹 후보는 {reviewed_group}이다. 확정 연결은 아니다. 다른 MAP ID가 120m 안에 있으면 아래에 표시한다. 동일 위치의 별칭 ID일 수도 있으므로 별도 교차로라고 단정하지 않는다.',
                     table(['인접 MAP ID', 'MAP 교차로명', '중심점 간 거리(m)'],
                           [[r.ITST_ID, r.MAP_ITST_NM, f'{r.distance:.1f}'] for r in near_maps.itertuples()]),
                     f'반경 120m의 CSV 횡단보도 중 XLSX 교차로 그룹이 없는 별도 관리번호는 {len(extras)}개다: ' + ', '.join(extras.횡단보도관리번호.tolist()) + '.',
                     table(['그룹 없는 CSV 관리번호', '종류', '보행등', '동쪽 오프셋(m)', '북쪽 오프셋(m)', '중심거리(m)'],
                           [[r.횡단보도관리번호, r.횡단보도종류, r.보행등유무, f'{r.dx:.1f}', f'{r.dy:.1f}', f'{r.distance:.1f}'] for r in extras.itertuples()]),
                     '선택한 시설 그룹의 모든 구성원은 다음과 같다. 방위는 투영좌표계의 북쪽 0도에서 시계방향이며 동서·남북 오프셋은 투영 좌표 기준이다. ‘단순 방위 가설 코드’는 8방위 상대 위치에 공식 우측 규칙을 적용한 탐색값이다. 실제 방향별 매칭으로 사용하지 않았다.',
                     table(['횡단보도관리번호', '종류', '보행등 XLSX/CSV', '동쪽 오프셋(m)', '북쪽 오프셋(m)', '중심거리(m)', '방위각', '8방위 위치', '단순 방위 가설 코드', '기록 방향에 포함'],
                           [[r.횡단보도관리번호, r.횡단보도종류_xlsx, f'{r.보행등유무_xlsx}/{r.보행등유무_csv}',
                             f'{r.dx:.1f}', f'{r.dy:.1f}', f'{r.center_distance_m:.1f}', f'{r.bearing:.1f}',
                             r.side, r.hypothesis, r.hypothesis in observed] for r in gg.itertuples()])])
    text.extend(['### 표본 비교와 전체 확대 여부',
                 table(['MAP ID', '교차로명', '기록 방향', '시설 그룹 후보', '구성원', '주변 그룹 수', '이단 표기 수', '단순 방위 가설이 기록 방향에 없는 구성원', '보행등 속성 불일치'], sample_summary),
                 '구세군회관앞은 시설 그룹 5674의 두 점이 MAP 중심 북측·남측에 있고 ET·WT 기록 방향과 단순 방위 가설이 맞는다. 이 표본에서는 교차로 그룹 수준 연결 후보가 설득력 있다. 다만 공식 신호그룹-횡단보도 대응표나 현장 확인을 대신하지 못한다.',
                 '다른 표본에서는 이단 표기, 보행등이 없는 구성원 및 인접 교차로 그룹이 나타난다. 중심점의 치우침·회전된 도로·이단 횡단보도의 복수 대표점이 방향 해석에 미칠 영향도 배제할 수 없으나 도로 선형과 현장을 확인하지 않아 원인을 확정하지 않았다. 선사사거리에는 4개 구성원이 있으나 상대 위치를 8방위로 나누면 북동측 점이 생겨 기록된 동서남북 코드와 단순 대응되지 않는다. 따라서 방위를 가장 가까운 방향으로 양자화하는 방법의 타당성이 표본 전체에서 확인되지 않았다.',
                 '후보 교차로 그룹과 개별 방향별 횡단보도 확정은 서로 다른 단계다. 이름·공간적으로 그럴듯한 시설 그룹 후보 5개는 보고서에만 남겼으며 48번에는 시설 연결을 확정하여 넣지 않았다. 전체 자료로 횡단보도 매칭을 확대하지 않았다.',
                 '### MAP 차로·신호연결 자료의 범위',
                 f'MAP 차로정보 {len(lanes):,}행, 신호연결정보 {len(links):,}행의 실제 열을 확인했다. 차로정보는 ' + ', '.join(lanes.columns) + '이고, 신호연결정보는 ' + ', '.join(links.columns) + '이다.',
                 '이 파일들에는 횡단보도관리번호·차로/횡단보도 양끝점 좌표가 없다. LANE_TYPE_CD 숫자의 의미나 LANE_ID의 숫자 패턴을 임의로 보행 횡단보도나 방위로 해석하지 않았다. LANE_CNNC_ID와 SIGNLGROUP_CD는 연결 관계 탐색에는 도움이 되지만 이 두 파일만으로 시설 횡단보도 관리번호와 공간적으로 확정 연결할 수 없다.',
                 '구세군회관앞은 차로정보 22행, 신호연결 16행이며 신호그룹 10·20·30·40이 나타난다. 보행 상태는 ET·WT에만 기록되어 있어 이 그룹들이 보행 전용이라는 해석도 성립하지 않는다. 차로 노드 좌표와 공식 차로 유형 정의, 신호그룹별 횡단보도 대응이 추가로 필요하다.',
                 '## 3. 공식 방향 및 상태 정의 확인',
                 '[서울시 신호제어기 잔여시간 공식 설명서](https://t-data.seoul.go.kr/dataprovide/download.do?id=10000)는 1쪽 문서다. 차량 진입 방향을 북10·동20·남30·서40·북동50·남동60·남서70·북서80으로 부여하며, 보행신호는 해당 방향에서 직진하는 차량의 우측 횡단보도에 같은 그룹을 부여한다고 설명한다. 명시적 예시는 북측 진입 차량의 우측인 서측 횡단보도가 NT(10)에 대응한다는 것이다.',
                 table(['보행 코드', '중심 기준 횡단보도 위치의 기하학적 해석'],
                       [['NT(10)', '서측 (공식 명시 예시)'], ['ET(20)', '북측'], ['ST(30)', '동측'], ['WT(40)', '남측'],
                        ['NE(50)', '북서측'], ['SE(60)', '북동측'], ['SW(70)', '남동측'], ['NW(80)', '남서측']]),
                 'NT 이외의 위치 표시는 문서의 우측 규칙을 일반적인 진입 방위에 적용한 기하학적 해석이다. 비정형·회전 교차로의 실제 시그널 그룹을 대표점 방위만으로 확정한 정의가 아니다.',
                 '이 공식 설명서에는 아래 상태명의 점등·점멸·소등 대응표가 없다. 앞서 확보한 현행 API 정의도 상태명 필드를 설명할 뿐 보행 점멸과의 대응은 명시하지 않는다. 따라서 네 상태를 모두 미확인으로 유지했다.',
                 table(['원시 상태명', '보행 점등·점멸·소등 대응'], [[s, '미확인: 공식 설명서에 대응 정의 없음'] for s in
                    ['protected-Movement-Allowed', 'protected-clearance', 'stop-And-Remain', 'permissive-Movement-Allowed']]),
                 '## 남은 문제와 사용 범위',
                 '48번으로 관측 교차로 이름·중심 좌표·자치구별 분포를 분석할 수 있다. 공간상 별칭 ID 통합, 시설 그룹의 확정 연결, 방향별 개별 횡단보도 연결과 실제 보행 점등·점멸 해석은 남아 있다. MAP과 시설자료의 기준일 차이도 확인해야 한다. 도로 진입 방위·차로 노드 좌표, 횡단보도 선형 또는 양끝점, 신호그룹 대응표·현장 확인이 필요하다.',
                 '이번 작업에서는 횡단거리나 신호시간 부족 여부를 추정·판단하지 않았다. 새로 저장한 결과물은 48번 CSV와 이 보고서뿐이며, 재현 코드는 scripts/join_pedestrian_signal_map.py이다. 별도 검증 체계·중간 데이터·전체 시설 매칭 파일을 추가하지 않았다. 1:1 결합, 기존 열 보존, 행 수·고유키·분포 합계는 실행 시 확인했다.'])
    assert int(ped.sum()) == 2363
    assert int((ped & combined.spatial_analysis_eligible).sum()) == sum(int((ped & combined.MAP_district.eq(n)).sum()) for n, _ in polygons)
    REPORT.write_text('\n\n'.join(text) + '\n', encoding='utf-8')
    print(table(['지표', '결과'], [['MAP 결합', int(combined.MAP_matched.sum())],
          ['보행 MAP 결합', int((ped & combined.MAP_matched).sum())],
          ['보행 범위 정상', int((ped & combined.MAP_coordinate_in_seoul_bbox).sum())],
          ['보행 공간사용', int((ped & combined.spatial_analysis_eligible).sum())]]))
    print(table(['표본', '명칭', '기록 방향', '그룹', '시설 점 수', '주변 그룹', '이단', '방위 불일치', '속성 불일치'], sample_summary))
    print(output)
    print(REPORT)


if __name__ == '__main__':
    main()
