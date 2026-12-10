"""Collect OA-21209 tbTraficCrsng without printing credential-bearing URLs.

Run: python scripts/fetch_crosswalk_network.py
Reinspect saved CSV, without API calls: add --inspect-existing.
Preserves all source fields and NODE/LINK rows. Never opens raw SPaT history.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from io import BytesIO
import json
import os
from pathlib import Path
import struct
import subprocess
import time
from urllib.parse import quote
from zipfile import ZipFile
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd
from dotenv import load_dotenv
from pyproj import CRS, Geod
import requests
from shapely import wkt

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / 'data/raw/crosswalks'
OUTPUT = FOLDER / '서울_대로변_횡단보도_공간정보_API_20261210.csv'
REPORT = ROOT / 'data/pedestrian_signal_audit/CROSSWALK_NETWORK_RESULTS.md'
SERVICE = 'tbTraficCrsng'
PAGE_SIZE = 1000


class SafeError(Exception):
    """Only literal, credential-free diagnostics may enter this exception."""


def git_env_status():
    tracked = subprocess.run(['git', 'ls-files', '-z', '--', '.env'], cwd=ROOT, capture_output=True)
    ignored = subprocess.run(['git', 'check-ignore', '-q', '.env'], cwd=ROOT, capture_output=True)
    if tracked.returncode != 0 or ignored.returncode not in (0, 1):
        raise SafeError('Git .env 추적 여부 확인 실패')
    if tracked.stdout:
        raise SafeError('.env가 Git 추적 중이므로 인증키 수집 작업을 중단함')
    return {'tracked': False, 'ignored': ignored.returncode == 0}


def fetch():
    if OUTPUT.exists():
        raise SafeError('대상 CSV가 이미 있음. 보존을 위해 --inspect-existing 사용 필요')
    load_dotenv(ROOT / '.env', override=True)
    key = os.getenv('SEOUL_CROSSWALK_API_KEY', '').strip()
    if not key:
        raise SafeError('SEOUL_CROSSWALK_API_KEY 설정 필요')
    rows, pages, total = [], [], None
    start = 1
    with requests.Session() as session:
        while total is None or start <= total:
            end = start + PAGE_SIZE - 1 if total is None else min(start + PAGE_SIZE - 1, total)
            payload = None
            for attempt in range(3):
                try:
                    response = session.get(
                        f'http://openapi.seoul.go.kr:8088/{quote(key, safe="")}/json/{SERVICE}/{start}/{end}/',
                        timeout=(15, 90), allow_redirects=False)
                    if response.status_code != 200:
                        if response.status_code >= 500 and attempt < 2:
                            time.sleep(attempt + 1)
                            continue
                        raise SafeError(f'HTTP 상태 오류: {response.status_code}; 요청 범위 {start}-{end}')
                    payload = response.json()
                    break
                except (requests.RequestException, ValueError):
                    if attempt == 2:
                        raise SafeError(f'API 연결 또는 JSON 해석 실패: 범위 {start}-{end}') from None
                    time.sleep(attempt + 1)
            body = payload.get(SERVICE) if isinstance(payload, dict) else None
            if not isinstance(body, dict) or body.get('RESULT', {}).get('CODE') != 'INFO-000':
                # Do not print response messages, request objects or exception URLs.
                raise SafeError(f'API 성공 응답 구조 아님: 범위 {start}-{end}')
            current_total = int(body['list_total_count'])
            if total is None:
                total = current_total
            if current_total != total:
                raise SafeError('수집 중 list_total_count 변경: 일관된 스냅샷 아님')
            batch = body.get('row', [])
            expected = max(0, min(end, total) - start + 1)
            if not isinstance(batch, list) or len(batch) != expected:
                raise SafeError(f'페이지 건수 불일치: 범위 {start}-{end}')
            if any(not isinstance(row, dict) for row in batch):
                raise SafeError('API 행 구조 오류')
            rows.extend(batch)
            pages.append((start, min(end, total), len(batch)))
            print(f'[페이지 {len(pages)}] {len(rows):,}/{total:,}건', flush=True)
            start = end + 1
            time.sleep(.3)
    if not rows or len(rows) != total:
        raise SafeError('최종 전체 건수 불일치 또는 빈 수집')
    fields = list(dict.fromkeys(k for row in rows for k in row))
    FOLDER.mkdir(parents=True, exist_ok=True)
    # Exclusive creation protects an existing source/previous successful download.
    with OUTPUT.open('x', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return total, pages


def md_table(columns, rows):
    return '\n'.join(['| ' + ' | '.join(columns) + ' |', '| ' + ' | '.join(['---']*len(columns)) + ' |'] +
                     ['| ' + ' | '.join(str(v).replace('|', '/') for v in row) + ' |' for row in rows])


def distribution(series):
    numeric = pd.to_numeric(series, errors='coerce')
    return numeric.describe(percentiles=[.01, .25, .5, .75, .95, .99]).to_dict()


def valid_id(series):
    numeric = pd.to_numeric(series, errors='coerce')
    return numeric.notna() & np.isfinite(numeric) & (numeric > 0) & (numeric % 1 == 0)


def dbf_table(blob):
    """Read DBF attributes in-memory; no extraction or source changes."""
    count, header_len, record_len = struct.unpack_from('<IHH', blob, 4)
    fields = []
    for p in range(32, header_len - 1, 32):
        if blob[p] == 13:
            break
        fields.append((blob[p:p+11].split(b'\0')[0].decode('ascii'), chr(blob[p+11]), blob[p+16]))
    if len(blob) < header_len + count * record_len:
        raise SafeError('시설물 DBF 레코드 길이 불일치')
    rows, deleted, indices = [], 0, []
    for index in range(count):
        base = header_len + index * record_len
        if blob[base:base+1] == b'*':
            deleted += 1
            continue
        pos, row = base + 1, {}
        for name, kind, length in fields:
            row[name] = blob[pos:pos+length].decode('cp949').strip().rstrip('\x00')
            pos += length
        rows.append(row)
        indices.append(index)
    return pd.DataFrame(rows), fields, count, deleted, indices


def shp_summary(blob):
    """Read record types and vertex coordinates; do not estimate crossing lengths."""
    types, positions, pos = [], [], 100
    while pos < len(blob):
        _, words = struct.unpack_from('>ii', blob, pos)
        end = pos + 8 + words * 2
        if end > len(blob) or words < 2:
            raise SafeError('시설물 SHP 레코드 구조 오류')
        kind = struct.unpack_from('<i', blob, pos + 8)[0]
        types.append(kind)
        if kind == 5:
            parts, points = struct.unpack_from('<ii', blob, pos + 44)
            xy = np.frombuffer(blob, dtype='<f8', count=points*2, offset=pos+52+4*parts).reshape(-1, 2)
            positions.append(bool(points and np.isfinite(xy).all()))
        elif kind == 1:
            positions.append(bool(np.isfinite(struct.unpack_from('<dd', blob, pos+12)).all()))
        else:
            positions.append(False)
        pos = end
    return types, positions


def facility_sections():
    sections = ['## 2. 시설물 ZIP와 HWPX 확인']
    hwpx = FOLDER / '서울_교통안전시설물_횡단보도_정의서.hwpx'
    with ZipFile(hwpx) as z:
        root = ET.fromstring(z.read('Contents/section0.xml'))
        text = '\n'.join(''.join(x.itertext()) for x in root.iter() if x.tag.endswith('}t'))
    required = ['MGRNU', 'HOL', 'VEL', 'XGEO', 'CSS_CDE']
    sections.append('HWPX 본문을 직접 확인했다. 테이블 A004_A의 MGRNU는 횡단보도관리번호, HOL은 가로길이, VEL은 세로길이, XGEO는 SDO_GEOMETRY 공간데이터, CSS_CDE는 교차로코드다. HOL·VEL은 NUMBER(3,1)로 정의되어 있으나 어느 축이 보행 횡단거리인지와 길이 단위는 이 정의서에 명시되어 있지 않다. 두 길이를 임의로 횡단거리로 선택하지 않았다.')
    sections.append(md_table(['정의서 필드', '본문에 존재'], [[field, field in text] for field in required]))
    with ZipFile(FOLDER / '서울_교통안전시설물_횡단보도정보.zip') as outer:
        nested = [name for name in outer.namelist() if name.endswith('.zip')]
        sections.append('외부 ZIP에는 A004_A 횡단보도 ZIP와 A057_L 부착대 ZIP 및 추가 HWPX가 있다. 부착대 A057_L은 횡단보도 폴리곤과 구분했으며 횡단거리 자료로 사용하지 않았다.')
        for name in nested:
            if not Path(name).name.startswith('A004_A'):
                continue
            with ZipFile(BytesIO(outer.read(name))) as z:
                attrs, fields, count, deleted, indices = dbf_table(z.read('A004_A.dbf'))
                types, spatial = shp_summary(z.read('A004_A.shp'))
                crs = CRS.from_wkt(z.read('A004_A.prj').decode())
                sections.append(f'A004_A DBF는 헤더 {count:,}행, 삭제 표시 {deleted:,}행, 분석 대상 {len(attrs):,}행이다. SHP는 {len(types):,}레코드이며 DBF와 레코드 수가 같은지 확인했다. .cpg는 EUC-KR, .prj는 {crs.name}, EPSG 식별 결과는 {crs.to_epsg()}이다. 원본은 디스크에 해제하거나 변경하지 않았다.')
                if len(types) != count:
                    raise SafeError('SHP와 DBF 레코드 수 불일치')
                rows = []
                for field in required:
                    if field == 'XGEO':
                        present = sum(spatial[i] for i in indices)
                        rows.append([field, 'DBF 열 없음; 대응 공간은 .shp에 분리 저장', len(attrs)-present,
                                     f'{100*(len(attrs)-present)/len(attrs):.2f}%', f'유효 좌표 보유 도형 {present:,}건'])
                    elif field in attrs:
                        miss = attrs[field].str.strip().str.upper().isin(['', 'NULL', 'NONE', 'NAN'])
                        nums = pd.to_numeric(attrs[field].mask(miss), errors='coerce')
                        rows.append([field, '제공', int(miss.sum()), f'{100*miss.mean():.2f}%',
                                     (f'숫자 해석 불가 {int((~miss & nums.isna()).sum()):,} ({100*(~miss & nums.isna()).mean():.2f}%); '
                                      f'0값 {int(nums.eq(0).sum()):,}, 양수 {int(nums.gt(0).sum()):,}')
                                     if field in ['HOL','VEL'] else f'비결측 고유값 {attrs.loc[~miss,field].nunique():,}'])
                    else:
                        rows.append([field, '미제공', len(attrs), '100.00%', '정의서와 실제 스키마 차이'])
                sections.append(md_table(['필드', '실제 제공 방식', '공백/NULL 결측 수 (공간은 도형 미보유)', '결측률', '추가 점검'], rows))
                sections.append('XGEO라는 DBF 열이 없는 것을 공간정보 100% 결측으로 해석하지 않았다. SHP의 Polygon(5) 도형과 유한한 꼭짓점 좌표 보유 여부를 실제 확인했다. 아래 결과는 좌표 보유 검사이며 폴리곤의 위상적 타당성이나 실제 횡단 선형을 확정한 것은 아니다. 도형 유형: ' + json.dumps(dict(Counter(types)), ensure_ascii=False) + '.')
                unusable = []
                for field in ['HOL', 'VEL']:
                    numbers = pd.to_numeric(attrs[field], errors='coerce')
                    bad_values = dict(Counter(attrs.loc[numbers.isna(), field]))
                    unusable.append([field, int(numbers.isna().sum()), f'{100*numbers.isna().mean():.2f}%',
                                     bad_values, f'{100*numbers.gt(0).mean():.2f}%'])
                sections.append('공백/NULL 결측과 숫자로 사용할 수 없는 원문값은 구분해야 한다. HOL·VEL의 공백 결측은 0건이지만 아래 숫자 해석 불가값은 모두 ****이다. 이 표기만으로 원래 값이 NULL이었는지 DBF 숫자 폭 초과였는지 확정할 수 없다. 분석상 숫자 결측으로 처리해야 하며 0값과도 구분한다.')
                sections.append(md_table(['필드', '숫자로 사용 불가 수', '숫자 사용 불가율', '원문값 빈도', '전체 중 양수 비율'], unusable))
                sections.append('HOL·VEL 분포는 다음과 같다. 결측·해석 불가·0값을 구분했으며 0을 실제 길이로 사용하지 않는다.')
                sections.append(md_table(['필드', '유효 숫자 수', '0', '양수', '최소', '중앙값', '최대'],
                    [[field, int(pd.to_numeric(attrs[field], errors='coerce').notna().sum()),
                      int(pd.to_numeric(attrs[field], errors='coerce').eq(0).sum()),
                      int(pd.to_numeric(attrs[field], errors='coerce').gt(0).sum()),
                      pd.to_numeric(attrs[field], errors='coerce').min(), pd.to_numeric(attrs[field], errors='coerce').median(),
                      pd.to_numeric(attrs[field], errors='coerce').max()] for field in ['HOL','VEL']]))
                good_mgr = attrs.MGRNU.ne('')
                sections.append(f'MGRNU의 비공백 중복 초과 행은 {int(attrs.loc[good_mgr,"MGRNU"].duplicated().sum()):,}개다. CSS_CDE의 0값은 {int(pd.to_numeric(attrs.CSS_CDE,errors="coerce").eq(0).sum()):,}개로, 비공백이라는 이유만으로 유효 교차로 키라고 단정하지 않는다.')
                old_csv = pd.read_csv(FOLDER / '서울특별시 자치구 횡단보도 정보.csv', encoding='cp949', dtype=str)
                old_xlsx = pd.read_excel(FOLDER / '서울시 교차로 및 횡단보도 시설·위치정보_20260824.xlsx', dtype=str)
                ids = set(attrs.loc[good_mgr,'MGRNU'])
                sections.append(md_table(['기존 자료', 'MGRNU와 횡단보도관리번호의 고유 숫자/문자열 일치 수', '기존 고유 번호 수'],
                    [['CSV', len(ids & set(old_csv.횡단보도관리번호)), old_csv.횡단보도관리번호.nunique()],
                     ['XLSX', len(ids & set(old_xlsx.횡단보도관리번호)), old_xlsx.횡단보도관리번호.nunique()]]))
                joined = attrs[['MGRNU','CSS_CDE']].merge(old_xlsx[['횡단보도관리번호','교차로관리번호']],
                    left_on='MGRNU', right_on='횡단보도관리번호', how='inner', validate='many_to_one')
                has_code = ~joined.CSS_CDE.str.upper().isin(['','NULL','NONE','NAN'])
                sections.append(f'공통 횡단보도 번호로 대조한 {len(joined):,}행 중 CSS_CDE 비결측은 {int(has_code.sum()):,}행, 기존 XLSX 교차로관리번호와 문자열까지 같은 것은 {int((has_code & joined.CSS_CDE.eq(joined.교차로관리번호)).sum()):,}행이다. 숫자 변환·앞자리 0 제거로 임의 보정하지 않았고 C-ITS ITST_ID에 직접 연결하지 않았다.')
    return sections


def analyze(total, pages, env):
    df = pd.read_csv(OUTPUT, dtype=str, keep_default_na=False)
    sections = ['# 대로변 횡단보도 네트워크 수집·시설물 점검 결과',
                '수집일: 2026-12-10. 원본 변수명·WKT·LNKG_LEN과 NODE/LINK 행을 그대로 보존했다. 인증키와 인증키가 포함된 URL·응답 오류 메시지는 출력하거나 저장하지 않았다.',
                '## 1. OpenAPI 전체 수집',
                f'[공식 데이터 OA-21209](https://data.seoul.go.kr/dataList/OA-21209/S/1/datasetView.do), 서비스 tbTraficCrsng. 공식 설명은 2020년 기준 위치·길이 자료이고 좌표계는 WGS84다. 페이지 갱신일과 실제 시설 현황 기준일을 구분해야 한다.',
                f'API list_total_count: {total if total is not None else "재점검 모드: API 재호출 안 함"}. CSV 실제 저장: {len(df):,}행. 페이지당 최대 1,000행. ' +
                (f'{len(pages)}개 페이지의 전체 건수 불변·요청 범위별 행 수·최종 합계를 확인했다. 건수 기준 수집 누락은 0건이다.' if pages else '재점검 모드에서는 기존 수집의 API 건수 검증을 새로 수행하지 않았다.'),
                '원본 열: ' + ', '.join(df.columns) + '.',
                md_table(['NODE_TYPE', '건수'], Counter(df.NODE_TYPE).most_common())]
    if total is not None and len(df) != total:
        raise SafeError('저장 CSV와 전체 건수 불일치')
    if pages:
        sections.append(md_table(['START', 'END', '수집 행'], pages))
    id_rows, geom_rows = [], []
    geod = Geod(ellps='WGS84')
    lengths, differences = [], []
    for kind, id_col, type_col, wkt_col in [('NODE','NODE_ID','NODE_TYPE_CD','NODE_WKT'),('LINK','LNKG_ID','LNKG_TYPE_CD','LNKG_WKT')]:
        part = df[df.NODE_TYPE.eq(kind)]
        good = valid_id(part[id_col])
        ids = pd.to_numeric(part.loc[good,id_col])
        id_rows.append([kind, id_col, int(good.sum()), int((~good).sum()), int(ids.duplicated().sum()), int(ids.nunique())])
        sections.append(md_table([kind+' 유형 코드', '건수'], Counter(part[type_col]).most_common()))
        geometry_types, missing, malformed, invalid, bounds_out = Counter(), 0, 0, 0, 0
        for row in part.to_dict('records'):
            raw = row[wkt_col]
            if not raw:
                missing += 1
                continue
            try:
                geom = wkt.loads(raw)
                geometry_types[geom.geom_type] += 1
                if not geom.is_valid or geom.is_empty:
                    invalid += 1
                xmin,ymin,xmax,ymax = geom.bounds
                if not (126.75 <= xmin <= xmax <= 127.2 and 37.4 <= ymin <= ymax <= 37.75):
                    bounds_out += 1
                if kind == 'LINK' and geom.geom_type == 'LineString' and geom.is_valid and not geom.is_empty:
                    line_m = geod.geometry_length(geom)
                    value = float(row['LNKG_LEN'])
                    lengths.append(line_m)
                    differences.append(abs(line_m-value))
            except (ValueError, TypeError, IndexError):
                malformed += 1
        geom_rows.append([kind, missing, malformed, invalid, bounds_out, dict(geometry_types)])
    sections.extend([md_table(['구분','유효 ID 필드','양의 정수 ID 행','ID 결측/무효','유효 ID 중복 초과 행','유효 고유 ID'], id_rows),
                     f'완전히 동일한 전체 필드 중복 행: {int(df.duplicated().sum())}개. NODE 행의 LNKG_ID=0 및 LINK 행의 NODE_ID=0은 비적용 필드이며 유효 ID 중복 집계에서 제외했다.',
                     md_table(['구분','WKT 공백','해석 실패','빈/위상 무효 도형','서울 사각범위 밖','도형 유형'], geom_rows)])
    link = df[df.NODE_TYPE.eq('LINK')]
    sections.append('### 링크 길이 분포')
    sections.append(md_table(['NODE_TYPE', 'LNKG_LEN 숫자 수', '0값', '최소', '중앙값', '최대'],
        [[kind, int(pd.to_numeric(group.LNKG_LEN, errors='coerce').notna().sum()),
          int(pd.to_numeric(group.LNKG_LEN, errors='coerce').eq(0).sum()),
          pd.to_numeric(group.LNKG_LEN, errors='coerce').min(),
          pd.to_numeric(group.LNKG_LEN, errors='coerce').median(),
          pd.to_numeric(group.LNKG_LEN, errors='coerce').max()] for kind, group in df.groupby('NODE_TYPE')]))
    sections.append('LNKG_LEN 원시값의 분포다. NODE 행에 채워진 0값을 링크 길이 통계에 섞지 않았다. 코드의 의미는 공식 코드표가 확인되지 않아 코드 자체로 보고했다.')
    rows = []
    for code, group in [('전체',link), *list(link.groupby('LNKG_TYPE_CD'))]:
        numbers = pd.to_numeric(group.LNKG_LEN, errors='coerce')
        desc = distribution(group.LNKG_LEN)
        rows.append([code, len(group), int(numbers.isna().sum()), int(numbers.eq(0).sum()), int(numbers.lt(0).sum())] +
                    [round(float(desc[k]), 6) for k in ['min','1%','25%','50%','75%','95%','99%','max','mean']])
    sections.append(md_table(['유형','건수','결측/숫자 해석 불가','0값','음수','최소','P1','P25','중앙값','P75','P95','P99','최대','평균'], rows))
    if differences:
        sections.append(f'단위 교차 점검: WGS84 링크 WKT를 타원체 거리(m)로 계산해 {len(differences):,}건을 대조했다. LNKG_LEN과의 차이 절댓값 중앙값 {np.median(differences):.6f}, P95 {np.quantile(differences,.95):.6f}, 최대 {max(differences):.6f}다. 미터와의 수치 일치 정도를 확인하는 진단이며, 링크가 신호의 개별 횡단보도 또는 실제 보행 동선 전체라는 검증을 대신하지 못한다. 기존 원시 길이값은 수정하지 않았다.')
    node_ids = set(pd.to_numeric(df.loc[df.NODE_TYPE.eq('NODE') & valid_id(df.NODE_ID),'NODE_ID']))
    ends = pd.concat([pd.to_numeric(link.BGNG_LNKG_ID,errors='coerce'),pd.to_numeric(link.END_LNKG_ID,errors='coerce')])
    sections.append(f'시작·종료 노드 참조 원시 필드는 BGNG_LNKG_ID·END_LNKG_ID다. 링크 끝점 참조 {len(ends):,}건 중 이번 NODE_ID 집합에서 찾을 수 없는 참조는 {int((~ends.isin(node_ids)).sum()):,}건, 고유 참조는 {ends[~ends.isin(node_ids)].nunique():,}개다. 이는 횡단보도 부분 네트워크의 범위 차이일 수 있어 페이지 유실로 단정하지 않았다.')
    sections.extend(facility_sections())
    sections.extend(['## 3. 횡단거리 활용과 기존 자료 결합 가능성',
                     'A004_A의 MGRNU는 기존 횡단보도관리번호와 대조할 수 있고 CSS_CDE로 T-GIS 교차로 그룹을 조사할 수 있다. 그러나 C-ITS ITST_ID와 같은 식별체계라는 근거는 없다. 앞선 공간 분석에서 MAP 2691=구세군회관앞, 시설 교차로 2691=남산체육관인 반례가 확인되었으므로 번호가 같다는 이유로 연결하지 않는다.',
                     '신규 네트워크 API는 NODE_ID·LNKG_ID와 WGS84 점/선형 WKT·LNKG_LEN을 제공하므로, 기존 48번 MAP 중심점 및 시설 폴리곤과 공간 대조할 수 있다. 다만 API에는 MGRNU·CSS_CDE·ITST_ID가 없어 직접 키 결합이 불가능하다. 2020년 기준 네트워크와 2026년 시설·신호 사이의 설치·변경 차이, 인접 교차로, 다단 횡단보도, 방향별 복수 선형을 검토해야 한다. 최근접 링크를 무조건 귀속시키지 않는다.',
                     'HOL·VEL의 가로/세로 정의만으로 보행 방향의 횡단거리를 확정할 수 없다. 결측·0값·양수값의 실제 비율을 위 표로 확인한 뒤, 원본 입력지침과 도형/보행 방향을 추가 검증해야 한다. 폴리곤이 있다는 사실만으로 긴 변이나 짧은 변을 횡단거리로 정하지 않았다. LNKG_LEN 역시 유효한 횡단보도 링크와 신호 방향의 연결이 확인된 후에만 신호시간과 결합할 수 있다. 이번 작업에서는 횡단거리 추정이나 시간 부족 판단을 하지 않았다.',
                     '## 4. 인증키·원본 보존·실행 기록',
                     f'.env Git 추적 여부: {env["tracked"]}; ignore 적용: {env["ignored"]}. .env 내용·인증키는 출력하지 않았다. API 예외에서는 원래 요청 URL과 서버 오류 본문을 노출하지 않도록 처리했다. 기존 분석 코드는 변경하지 않았고 원본 ZIP·HWPX는 메모리에서 읽었으며 18GB 신호 원본은 열지 않았다. commit·push하지 않았다.',
                     '수집 CSV: data/raw/crosswalks/서울_대로변_횡단보도_공간정보_API_20261210.csv. 재현 스크립트: scripts/fetch_crosswalk_network.py. 기존 수집 파일이 있으면 덮어쓰지 않으며 --inspect-existing으로 네트워크 호출 없이 재점검할 수 있다. 별도 중간 CSV나 전체 응답 JSON은 만들지 않았다.'])
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text('\n\n'.join(sections)+'\n', encoding='utf-8')
    print(md_table(['구분','건수'], Counter(df.NODE_TYPE).most_common()))
    print('CSV:', OUTPUT)
    print('보고서:', REPORT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inspect-existing', action='store_true')
    args = parser.parse_args()
    env = git_env_status()
    print('.env: Git 미추적; ignore 적용:', env['ignored'], flush=True)
    if args.inspect_existing:
        analyze(None, [], env)
    else:
        total, pages = fetch()
        analyze(total, pages, env)


if __name__ == '__main__':
    try:
        main()
    except SafeError as exc:
        raise SystemExit(f'ERROR: {exc}') from None
    except Exception as exc:
        # Unexpected library errors must not leak credential-bearing requests.
        raise SystemExit(f'ERROR: 내부 처리 실패 ({type(exc).__name__}); 인증정보를 포함한 상세 예외는 출력하지 않음') from None
