"""Stream OA-21208 into one original-field CSV; print basic structure only.

Uses fetch_crosswalk_network's safe credential/Git checks and page-loop pattern.
Does not deduplicate, build a graph, write analysis CSVs, or change old inputs.
"""
from __future__ import annotations
import argparse
from collections import Counter
import csv
import hashlib
from html.parser import HTMLParser
from io import BytesIO
import json
import math
import os
from pathlib import Path
import time
from urllib.parse import quote

from dotenv import load_dotenv
import numpy as np
import pandas as pd
from pyproj import Geod
import requests
from shapely import wkt

from fetch_crosswalk_network import SafeError, git_env_status

ROOT=Path(__file__).resolve().parents[1]
OUTPUT=ROOT/'data/raw/pedestrian_network/서울_도보네트워크_공간정보_API_20261211.csv'
SERVICE='TbTraficWlkNet'
SPEC='https://data.seoul.go.kr/dataList/OA-21208/A/1/datasetView.do'
FLAGS=['EXPN_CAR_RD','SBWY_NTW','BRG','TNL','OVRP','CRSWK','PARK','BLDG']


def emit(label,value):print(label,json.dumps(value,ensure_ascii=False,default=lambda v:v.item() if isinstance(v,np.generic) else str(v)),flush=True)


def identifier(value):
    try:
        number=float(value)
        return int(number) if math.isfinite(number) and number>0 and number.is_integer() else None
    except (TypeError,ValueError,OverflowError):return None


class DownloadForm(HTMLParser):
    def __init__(self):super().__init__();self.active=False;self.fields={}
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='form':self.active=a.get('name')=='frmFile'
        if self.active and tag=='input' and a.get('name'):self.fields[a['name']]=a.get('value','')
    def handle_endtag(self,tag):
        if tag=='form':self.active=False


def codebook():
    """Read the official small type-code workbook in memory, without a new file."""
    try:
        with requests.Session() as session:
            r=session.get(SPEC,timeout=(15,45));r.raise_for_status()
            parser=DownloadForm();parser.feed(r.text)
            if not parser.fields:return {'status':'download form unavailable'}
            parser.fields['seq']='1'
            r=session.post('https://datafile.seoul.go.kr/bigfile/iot/inf/nio_download.do?&useCache=false',data=parser.fields,timeout=(15,45))
            r.raise_for_status()
            sheets=pd.read_excel(BytesIO(r.content),sheet_name=None,header=None,dtype=str,keep_default_na=False)
            return {'status':'official workbook read in memory','source':SPEC,
                    'sheets':{name:table.values.tolist() for name,table in sheets.items()}}
    except Exception as exc:return {'status':'official codebook read failed','error_type':type(exc).__name__}


def request_page(session,key,start,end):
    for attempt in range(6):
        try:
            response=session.get(f'http://openapi.seoul.go.kr:8088/{quote(key,safe="")}/json/{SERVICE}/{start}/{end}/',timeout=(15,45),allow_redirects=False)
            status=response.status_code
            if status==429 or status>=500:
                if attempt==5:raise SafeError(f'HTTP 일시 오류 재시도 소진: {status}, 범위 {start}-{end}')
                retry=response.headers.get('Retry-After','')
                delay=min(30,max(1,int(retry))) if retry.isdigit() else min(30,2**attempt)
                emit('RETRY',{'range':[start,end],'attempt':attempt+1,'delay_s':delay,'http_status':status});time.sleep(delay);continue
            if status!=200:raise SafeError(f'HTTP 오류 {status}, 범위 {start}-{end}')
            payload=response.json()
            body=payload.get(SERVICE) if isinstance(payload,dict) else None
            code=(body or payload).get('RESULT',{}).get('CODE','UNKNOWN') if isinstance(body or payload,dict) else 'UNKNOWN'
            if code in ['ERROR-500','ERROR-600','ERROR-601'] and attempt<5:
                time.sleep(min(30,2**attempt));continue
            if not isinstance(body,dict) or code!='INFO-000':
                # Never print server MESSAGE, exceptions, request objects, or URLs.
                safe_code=code if code in ['INFO-100','INFO-200','ERROR-300','ERROR-310','ERROR-335','ERROR-336','ERROR-500','ERROR-600','ERROR-601'] else 'UNKNOWN'
                raise SafeError(f'API 정상 응답 아님: {safe_code}, 범위 {start}-{end}')
            return body
        except (requests.RequestException,ValueError):
            if attempt==5:raise SafeError(f'연결/JSON 해석 재시도 소진: 범위 {start}-{end}') from None
            time.sleep(min(30,2**attempt))
    raise SafeError('API 요청 재시도 종료')


def fetch():
    partial=OUTPUT.with_suffix('.csv.part')
    if OUTPUT.exists() or partial.exists():raise SafeError('기존 CSV 또는 부분 수집 파일을 보존함; 덮어쓰지 않음')
    load_dotenv(ROOT/'.env',override=True)
    key=os.getenv('SEOUL_WALK_NETWORK_API_KEY','').strip()
    if not key:raise SafeError('SEOUL_WALK_NETWORK_API_KEY 설정 필요')
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    total=None;count=0;pages=0;fields=None;begun=time.monotonic()
    with requests.Session() as session,partial.open('x',encoding='utf-8-sig',newline='') as target:
        start=1
        while total is None or start<=total:
            end=start+999 if total is None else min(start+999,total)
            body=request_page(session,key,start,end)
            current=int(body['list_total_count'])
            if total is None:total=current;emit('API_TOTAL',total)
            if current!=total:raise SafeError('수집 중 총 제공 건수가 바뀜; 부분 파일 보존')
            batch=body.get('row',[]);expected=max(0,min(end,total)-start+1)
            if not isinstance(batch,list) or len(batch)!=expected or any(not isinstance(r,dict) for r in batch):raise SafeError(f'페이지 행 수/구조 불일치: 범위 {start}-{end}')
            if fields is None:
                if not batch:raise SafeError('빈 전체 자료')
                fields=list(batch[0]);writer=csv.DictWriter(target,fieldnames=fields);writer.writeheader();emit('SOURCE_FIELDS',fields)
            if any(set(row)!=set(fields) for row in batch):raise SafeError('수집 중 필드 구조 변경')
            writer.writerows(batch);count+=len(batch);pages+=1
            if pages%10==0 or count==total:
                target.flush();emit('PROGRESS',{'pages':pages,'rows':count,'total':total,'elapsed_s':round(time.monotonic()-begun,1)})
            start=end+1;time.sleep(.3)
    if not total or count!=total:raise SafeError('최종 수집 건수 불일치')
    # Windows rename fails rather than overwriting an existing destination.
    if OUTPUT.exists():raise SafeError('완료 직전 대상 경로가 생성됨; 부분 파일 보존')
    partial.rename(OUTPUT)
    return {'api_total':total,'saved_rows':count,'pages':pages,'elapsed_s':round(time.monotonic()-begun,1)}


def inspect():
    old_path=ROOT/'data/raw/crosswalks/서울_대로변_횡단보도_공간정보_API_20261210.csv'
    old=pd.read_csv(old_path,dtype=str,keep_default_na=False)
    old_node={identifier(r.NODE_ID):r.NODE_WKT for r in old.itertuples() if r.NODE_TYPE=='NODE' and identifier(r.NODE_ID) is not None}
    old_link={identifier(r.LNKG_ID):(r.LNKG_WKT,float(r.LNKG_LEN)) for r in old.itertuples() if r.NODE_TYPE=='LINK' and identifier(r.LNKG_ID) is not None}
    kinds=Counter();district=Counter();node_ids=Counter();link_ids=Counter();types={'NODE':Counter(),'LINK':Counter()}
    flag_values={kind:{f:Counter() for f in FLAGS} for kind in ['NODE','LINK']}
    geometry=Counter();invalid_wkt=Counter();empty=Counter();bounds=[math.inf,math.inf,-math.inf,-math.inf]
    dates=Counter();timestamp_min=None;timestamp_max=None;pairs=[];lengths=[];unit_checks=[];geod=Geod(ellps='WGS84')
    shared_nodes=set();shared_links=set();same_node_wkt=set();same_link_wkt=set();same_link_len=set();changed_node_wkt=set();changed_link_wkt=set()
    fingerprints=set();duplicates=0;rows=0;invalid_id=Counter();zero_length=0;negative_length=0
    with OUTPUT.open(encoding='utf-8-sig',newline='') as source:
        reader=csv.DictReader(source);fields=reader.fieldnames
        for r in reader:
            rows+=1;kind=r['NODE_TYPE'];kinds[kind]+=1;district[(r['SGG_NM'],kind)]+=1
            fp=hashlib.blake2b(json.dumps([r[k] for k in fields],ensure_ascii=False,separators=(',',':')).encode(),digest_size=16).digest()
            if fp in fingerprints:duplicates+=1
            else:fingerprints.add(fp)
            if kind not in ['NODE','LINK']:continue
            for f in FLAGS:flag_values[kind][f][r[f]]+=1
            stamp=r.get('WORK_DTTM','');dates[stamp[:10]]+=1
            if stamp:timestamp_min=min(timestamp_min or stamp,stamp);timestamp_max=max(timestamp_max or stamp,stamp)
            is_node=kind=='NODE';ident=identifier(r['NODE_ID'] if is_node else r['LNKG_ID'])
            if ident is None:invalid_id[kind]+=1
            else:(node_ids if is_node else link_ids)[ident]+=1
            types[kind][r['NODE_TYPE_CD'] if is_node else r['LNKG_TYPE_CD']]+=1
            raw=r['NODE_WKT'] if is_node else r['LNKG_WKT']
            geom=None
            try:
                geom=wkt.loads(raw);geometry[(kind,geom.geom_type)]+=1
                if geom.is_empty:empty[kind]+=1
                else:
                    b=geom.bounds;bounds=[min(bounds[0],b[0]),min(bounds[1],b[1]),max(bounds[2],b[2]),max(bounds[3],b[3])]
                if not geom.is_valid:invalid_wkt[kind]+=1
            except Exception:invalid_wkt[kind]+=1
            if is_node:
                if ident in old_node:
                    shared_nodes.add(ident)
                    (same_node_wkt if raw==old_node[ident] else changed_node_wkt).add(ident)
            else:
                pairs.append((identifier(r['BGNG_LNKG_ID']),identifier(r['END_LNKG_ID'])))
                try:
                    length=float(r['LNKG_LEN'])
                    if not math.isfinite(length):raise ValueError()
                    lengths.append(length);zero_length+=length==0;negative_length+=length<0
                    # Deterministic every-100th-link check spans the complete export.
                    if len(pairs)%100==1 and geom is not None and geom.geom_type=='LineString' and not geom.is_empty:
                        unit_checks.append(abs(geod.geometry_length(geom)-length))
                except (ValueError,TypeError):pass
                if ident in old_link:
                    shared_links.add(ident)
                    (same_link_wkt if raw==old_link[ident][0] else changed_link_wkt).add(ident)
                    try:
                        if float(r['LNKG_LEN'])==old_link[ident][1]:same_link_len.add(ident)
                    except (ValueError,TypeError):pass
    n=len(pairs);start=sum(a in node_ids for a,b in pairs);end=sum(b in node_ids for a,b in pairs);both=sum(a in node_ids and b in node_ids for a,b in pairs)
    emit('BASIC',{'rows':rows,'source_fields':fields,'records':dict(kinds),'valid_unique_node_ids':len(node_ids),'valid_unique_link_ids':len(link_ids),
        'invalid_active_ids':dict(invalid_id),'duplicate_node_id_records':sum(node_ids.values())-len(node_ids),'duplicate_link_id_records':sum(link_ids.values())-len(link_ids),
        'identical_csv_value_duplicate_records':duplicates,'duplicates_removed':0,'node_type_codes':dict(types['NODE']),'link_type_codes':dict(types['LINK'])})
    emit('DISTRICTS',[{'district':name,'NODE':district[(name,'NODE')],'LINK':district[(name,'LINK')]} for name in sorted({k[0] for k in district})])
    emit('FACILITY_FLAG_VALUES',{kind:{f:dict(c) for f,c in flags.items()} for kind,flags in flag_values.items()})
    emit('GEOMETRY',{'source_crs':'Official OA-21208: WGS84','types':{str(k):v for k,v in geometry.items()},'invalid_or_unparsed':dict(invalid_wkt),'empty':dict(empty),'wgs84_bounds':bounds})
    emit('LENGTH',{'finite_values':len(lengths),'zero':zero_length,'negative':negative_length,'min':min(lengths),'median':float(np.median(lengths)),'max':max(lengths),
        'geodesic_metre_check_n':len(unit_checks),'absolute_difference_m_median':float(np.median(unit_checks)),'absolute_difference_m_p95':float(np.quantile(unit_checks,.95)),'absolute_difference_m_max':max(unit_checks)})
    emit('ENDPOINTS',{'links':n,'start_found':start,'end_found':end,'both_found':both,'start_pct':100*start/n,'end_pct':100*end/n,'both_pct':100*both/n,'unresolved_endpoint_refs':2*n-start-end})
    emit('TIME_AND_ATTRIBUTES',{'collection_date':'2026-12-11','WORK_DTTM_dates':dict(dates),'WORK_DTTM_min':timestamp_min,'WORK_DTTM_max':timestamp_max,
        'official_description_reference':'2020 baseline; portal daily refresh is not a field-survey date','slope_or_stair_named_fields':[f for f in fields if any(t in f.lower() for t in ['slope','grad','incline','stair','step','경사','계단'])]})
    emit('CROSSWALK_ID_COMPARISON',{'old_node_ids':len(old_node),'old_link_ids':len(old_link),'shared_node_ids':len(shared_nodes),'shared_link_ids':len(shared_links),
        'shared_node_same_original_wkt':len(same_node_wkt),'shared_link_same_original_wkt':len(same_link_wkt),'shared_link_same_length':len(same_link_len),
        'shared_node_changed_wkt_ids':len(changed_node_wkt),'shared_link_changed_wkt_ids':len(changed_link_wkt),
        'crosswalk_endpoint_refs_found_in_full_network':sum(identifier(v) in node_ids for v in old.loc[old.NODE_TYPE.eq('LINK'),['BGNG_LNKG_ID','END_LNKG_ID']].to_numpy().ravel())})


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--inspect-existing',action='store_true');args=parser.parse_args()
    emit('ENV_GIT_STATUS',git_env_status())
    emit('OFFICIAL_TYPE_CODEBOOK',codebook())
    if not args.inspect_existing:emit('COLLECTED',fetch())
    inspect()
    emit('SAVED_FILE',{'path':str(OUTPUT),'bytes':OUTPUT.stat().st_size})


if __name__=='__main__':
    try:main()
    except SafeError as exc:raise SystemExit('ERROR: '+str(exc)) from None
    except Exception as exc:raise SystemExit('ERROR: 내부 처리 실패 ('+type(exc).__name__+'); 인증정보가 포함될 수 있는 상세 예외는 출력하지 않음') from None
