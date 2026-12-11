"""Collect Seoul speed bumps from the official API; print basic structure only."""
from collections import Counter
import csv
import json
import math
import os
from pathlib import Path
import time
from urllib.parse import unquote
import xml.etree.ElementTree as ET

from dotenv import load_dotenv
import requests

from fetch_crosswalk_network import SafeError, git_env_status

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'data/raw/safety_facilities/서울_과속방지턱정보_API_20261211.csv'
URL = 'https://apis.data.go.kr/1741000/speed_bump_info/info'
# Verified in the official page's 개방자치단체코드_영업상태코드.xlsx,
# FILE_000000003594203 / 1. The _ALL code is explicitly 서울특별시 전체.
CODES = {'강남구':'3220000','강동구':'3240000','강북구':'3080000',
 '강서구':'3150000','관악구':'3200000','광진구':'3040000','구로구':'3160000',
 '금천구':'3170000','노원구':'3100000','도봉구':'3090000','동대문구':'3050000',
 '동작구':'3190000','마포구':'3130000','서대문구':'3120000','서초구':'3210000',
 '성동구':'3030000','성북구':'3070000','송파구':'3230000','양천구':'3140000',
 '영등포구':'3180000','용산구':'3020000','은평구':'3110000','종로구':'3000000',
 '중구':'3010000','중랑구':'3060000'}


def emit(name, value):
    print(name, json.dumps(value, ensure_ascii=False), flush=True)


def request(session, key, page=1, code=None, size=100):
    params = {'serviceKey': key, 'pageNo': page, 'numOfRows': size, 'returnType':'json'}
    if code is not None:
        params['cond[OPN_ATMY_GRP_CD::EQ]'] = code
    for attempt in range(6):
        try:
            r = session.get(URL, params=params, timeout=(15, 45), allow_redirects=False)
            if r.status_code == 429 or r.status_code >= 500:
                if attempt == 5:
                    raise SafeError(f'HTTP 재시도 소진: {r.status_code}, 페이지 {page}')
                retry = r.headers.get('Retry-After', '')
                delay = min(30, max(1, int(retry))) if retry.isdigit() else min(30, 2**attempt)
                emit('RETRY', {'page':page,'delay_s':delay,'http_status':r.status_code})
                time.sleep(delay)
                continue
            if r.status_code != 200:
                raise SafeError(f'HTTP 오류 {r.status_code}, 페이지 {page}')
            try:
                obj = r.json()['response']
                status = str(obj['header']['resultCode'])
            except (ValueError, KeyError, TypeError):
                # Gateway XML errors can contain credentials in messages: print code only.
                try:
                    status = ET.fromstring(r.content).findtext('.//returnReasonCode') or 'UNKNOWN'
                except ET.ParseError:
                    status = 'UNKNOWN'
                obj = {}
            if status not in ['0', '00']:
                safe = status if status in ['01','04','05','10','12','20','22','23','29','30','31'] else 'UNKNOWN'
                if safe in ['01','04','05','23'] and attempt < 5:
                    time.sleep(min(30, 2**attempt))
                    continue
                raise SafeError(f'API 오류 코드 {safe}, 페이지 {page}; 서버 메시지와 URL은 출력하지 않음')
            body = obj['body']
            if int(body['pageNo']) != page or int(body['numOfRows']) != size:
                raise SafeError('요청/응답 페이지 조건 불일치')
            return body
        except (requests.RequestException, ValueError):
            if attempt == 5:
                raise SafeError(f'연결/응답 해석 재시도 소진: 페이지 {page}') from None
            time.sleep(min(30, 2**attempt))
    raise SafeError('재시도 종료')


def rows(body):
    value = (body.get('items') or {}).get('item') or []
    return [value] if isinstance(value, dict) else value


def fetch():
    partial = OUTPUT.with_suffix('.csv.part')
    if OUTPUT.exists() or partial.exists():
        raise SafeError('기존 결과 또는 부분 수집 파일을 덮어쓰지 않음')
    load_dotenv(ROOT / '.env', override=True)
    key = unquote(os.getenv('SPEED_BUMP_API_KEY', '').strip())
    if not key:
        raise SafeError('SPEED_BUMP_API_KEY 값이 비어 있음')
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with requests.Session() as session:
        national = request(session, key, size=1)
        emit('NATIONAL_TOTAL', int(national['totalCount']))
        first = request(session, key, code='6110000_ALL')
        total = int(first['totalCount'])
        emit('SEOUL_ALL_QUERY', {'code':'6110000_ALL','totalCount':total})
        queries = [('서울특별시 전체', '6110000_ALL', first)] if total else [
            (name, code, None) for name, code in CODES.items()]
        fields = None
        written = 0
        expected_total = 0
        pages = 0
        with partial.open('x', encoding='utf-8-sig', newline='') as target:
            for name, code, first_body in queries:
                body = first_body or request(session, key, code=code)
                query_total = int(body['totalCount'])
                expected_total += query_total
                emit('QUERY_TOTAL', {'name':name,'totalCount':query_total})
                for page in range(1, max(1, math.ceil(query_total / 100)) + 1):
                    if page > 1:
                        body = request(session, key, page, code)
                    if int(body['totalCount']) != query_total:
                        raise SafeError('수집 중 총 건수가 바뀜; 부분 파일 보존')
                    batch = rows(body)
                    if len(batch) != max(0, min(100, query_total - (page-1)*100)):
                        raise SafeError(f'페이지 행 수 불일치: {name}, {page}')
                    for row in batch:
                        if row.get('CTPV_NM') != '서울특별시':
                            raise SafeError('서울 검색 응답에 다른 시도 기록 포함; 부분 파일 보존')
                        if name != '서울특별시 전체' and row.get('OPN_ATMY_GRP_CD') != code:
                            raise SafeError('자치구 코드 검색 응답 불일치')
                        if fields is None:
                            fields = list(row)
                            writer = csv.DictWriter(target, fieldnames=fields)
                            writer.writeheader()
                            emit('SOURCE_FIELDS', fields)
                        if set(row) != set(fields):
                            raise SafeError('수집 중 원본 필드 구조 변경')
                        writer.writerow(row)
                        written += 1
                    pages += 1
                    if pages % 10 == 0:
                        target.flush()
                        emit('PROGRESS', {'pages':pages,'saved_rows':written})
                    time.sleep(.3)
        if written != expected_total or not written:
            raise SafeError('최종 건수 불일치 또는 서울 제공 기록 없음; 부분 파일 보존')
        if OUTPUT.exists():
            raise SafeError('대상 파일이 생성됨; 덮어쓰지 않음')
        partial.rename(OUTPUT)
        emit('COLLECTED', {'expected':expected_total,'saved_rows':written,'pages':pages})


def inspect():
    with OUTPUT.open(encoding='utf-8-sig', newline='') as source:
        reader = csv.DictReader(source)
        fields = reader.fieldnames
        data = list(reader)
    emit('FIELDS', fields)
    district = Counter(r['SGG_NM'] for r in data)
    emit('DISTRICTS', {name:district[name] for name in CODES})
    emit('OTHER_DISTRICT_VALUES', {k:v for k,v in district.items() if k not in CODES})
    for field in ['SPDMDB_SHP_SE','SPDMDB_MATRL','ROAD_TYPE_SE','SPCFCT_YN',
                  'MTRFC_SEPR_YN','CNTNS_YN','SPDMDB_INSTL_YR','DAT_CRTR_YMD','DAT_UPDT_SE']:
        emit(field, dict(Counter(r[field] for r in data)))
    for field in ['SPDMDB_HGT','SPDMDB_WDT','SPDMDB_PRLG']:
        c = Counter(r[field] for r in data)
        values = []
        for raw in c:
            try:
                n = float(raw)
                if math.isfinite(n):values.extend([n]*c[raw])
            except ValueError:
                pass
        values.sort()
        emit(field, {'raw_value_counts':dict(c),'numeric_count':len(values),
                     'numeric_min':min(values) if values else None,
                     'numeric_max':max(values) if values else None})
    pairs = []
    bad = Counter()
    for r in data:
        try:
            lat, lon = float(r['WGS84_LAT']), float(r['WGS84_LOT'])
            if not math.isfinite(lat) or not math.isfinite(lon):raise ValueError()
            pairs.append((lat,lon))
            if lat == 0 or lon == 0:bad['zero_coordinate_pair'] += 1
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):bad['outside_lonlat_range'] += 1
            if not (37.4 <= lat <= 37.75 and 126.7 <= lon <= 127.3):bad['outside_broad_seoul_range'] += 1
        except (TypeError, ValueError):
            bad['missing_or_nonnumeric_pair'] += 1
    world_valid = sum(-90 <= a <= 90 and -180 <= b <= 180 and a != 0 and b != 0 for a,b in pairs)
    seoul_valid = sum(37.4 <= a <= 37.75 and 126.7 <= b <= 127.3 for a,b in pairs)
    emit('COORDINATES', {'total':len(data),'finite_pairs':len(pairs),'issues':dict(bad),
         'nonzero_world_range_pairs':world_valid,'nonzero_world_range_pct':100*world_valid/len(data),
         'broad_seoul_range_pairs':seoul_valid,'broad_seoul_range_pct':100*seoul_valid/len(data),
         'latitude_minmax':[min(x[0] for x in pairs),max(x[0] for x in pairs)] if pairs else None,
         'longitude_minmax':[min(x[1] for x in pairs),max(x[1] for x in pairs)] if pairs else None,
         'original_coordinates_unchanged':True})
    for field in ['MNG_NO','SPDMDB_MNG_NO']:
        c = Counter(r[field] for r in data if r[field].strip())
        cc = Counter((r['OPN_ATMY_GRP_CD'],r[field]) for r in data if r[field].strip())
        emit(field, {'nonempty_records':sum(c.values()),'unique_values':len(c),
             'duplicate_excess_records':sum(c.values())-len(c),
             'duplicated_values':sum(n>1 for n in c.values()),
             'within_municipality_duplicate_excess_records':sum(cc.values())-len(cc)})
    emit('IDENTICAL_ROW_DUPLICATE_EXCESS', len(data)-len({tuple(r[f] for f in fields) for r in data}))
    for field in ['LAST_MDFCN_PNT','DAT_UPDT_PNT']:
        c = Counter(r[field][:10] for r in data)
        emit(field, dict(c))
    emit('SAVED_FILE', {'path':str(OUTPUT),'bytes':OUTPUT.stat().st_size,'collection_date':'2026-12-11'})


if __name__ == '__main__':
    try:
        emit('ENV_GIT_STATUS', git_env_status())
        fetch()
        inspect()
    except SafeError as exc:
        raise SystemExit('ERROR: '+str(exc)) from None
    except Exception as exc:
        raise SystemExit('ERROR: '+type(exc).__name__+'; 인증정보 보호를 위해 상세 예외 생략') from None
