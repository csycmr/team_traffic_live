"""Existing-source feasibility and nominal sidewalk descriptions, not slope risks.

Both terrain ZIPs contain contours and spot heights, not slope cells/polygons.
No new DEM, elevation interpolation, slope assignment, geocoding or routing.
69 retains all 5,677 sidewalk rows; 70 has source findings and descriptive groups.
Road-name accident counts are contextual, never accident-point sidewalk widths.
"""
from pathlib import Path
from zipfile import ZipFile
import hashlib
import json
import re
import struct

import numpy as np
import pandas as pd
from pyproj import CRS

from fetch_crosswalk_network import dbf_table
import analyze_crossing_accident_environment as base

FOLDER=base.RAW/'pedestrian_environment'
PATH69=base.DATA/'69_서울_보도통계_구간별_정제_2025.csv'
PATH70=base.DATA/'70_서울_보도환경_도로별_기초분석.csv'


def encode(v):return json.dumps(v,ensure_ascii=False,default=lambda x:x.item() if isinstance(x,np.generic) else str(x))


def terrain_sources():
    out=[]
    for filename in ['서울시 경사도.zip','서울시 등고선.zip']:
        with ZipFile(FOLDER/filename) as z:
            assert not any(n.lower().endswith(('.tif','.tiff','.asc','.img')) for n in z.namelist())
            for name in z.namelist():
                if not name.lower().endswith('.dbf'):continue
                attributes,fields,count,deleted,_=dbf_table(z.read(name))
                stem=name[:-4]
                with z.open(stem+'.shp') as source:header=source.read(100)
                crs=CRS.from_wkt(z.read(stem+'.prj').decode('utf-8'))
                typ=struct.unpack_from('<i',header,32)[0]
                assert typ in [1,3] and (z.getinfo(stem+'.shx').file_size-100)//8==count
                assert not any(re.search(r'SLOPE|GRADIENT|PERCENT',c,re.I) for c in attributes)
                primary='CONT' if 'CONT' in attributes else 'NUME'
                heights=pd.to_numeric(attributes[primary],errors='coerce')
                xml=z.read(stem+'.shp.xml').decode('utf-8')
                copies=re.findall(r'<Process[^>]*Date="(\d+)"[^>]*>CopyFeatures',xml)
                row={'section':'terrain_source','source':filename,'layer':stem,'record_n':count,
                     'shape_type':typ,'source_crs_epsg':crs.to_epsg(),'horizontal_unit':'metre',
                     'fields_json':encode(fields),'height_attribute':primary,'height_min':heights.min(),
                     'height_max':heights.max(),'height_finite_n':int(heights.notna().sum()),
                     'height_equals_HEIGHT_n':int(heights.eq(pd.to_numeric(attributes.HEIGHT,errors='coerce')).sum()),
                     'copy_export_dates_json':encode(copies),'population_n':30833,'slope_join_n':0,
                     'slope_join_status':'원본경사값없음·결합미실시',
                     'slope_unit':'도/퍼센트 어느 것도 제공되지 않음',
                     'resolution':'벡터 등고선·표고점; 격자해상도 없음; 폴더명5000을 셀크기로 사용하지 않음',
                     'interpretation':'표고수치의 수직단위·수직정확도·지면/구조물 분류·실측일 미확인; 수평PRJ 단위는 수직단위 근거가 아님; CopyFeatures일은 실측일 아님'}
                if primary=='CONT':
                    vals=np.sort(heights.unique());row['minimum_distinct_height_increment']=np.diff(vals).min()
                out.append(row)
    return out


def parse_width(value):
    raw=str(value).strip()
    if raw=='':return np.nan,np.nan,'결측'
    one=re.fullmatch(r'(\d+(?:\.\d+)?)',raw)
    interval=re.fullmatch(r'(\d+(?:\.\d+)?)\s*~\s*(\d+(?:\.\d+)?)',raw)
    if one:
        x=float(one.group(1));return (x,x,'단일값') if x>0 else (np.nan,np.nan,'비양수')
    if interval:
        lo,hi=map(float,interval.groups())
        return (lo,hi,'범위값') if 0<lo<=hi else (np.nan,np.nan,'범위순서·값불명')
    return np.nan,np.nan,'해석불가·원문보존'


def sidewalks():
    file=FOLDER/'서울_보도통계자료_2025.xlsx'
    d=pd.read_excel(file,sheet_name='특별시도 보도 세부현황(2025)',dtype=str,keep_default_na=False)
    d=d.iloc[:,:14].copy();assert len(d)==5677
    d['source_excel_row']=np.arange(2,len(d)+2)
    parsed=[parse_width(v) for v in d['폭(m)']]
    d[['nominal_width_low_m','nominal_width_high_m','width_parse_status']]=pd.DataFrame(parsed,index=d.index)
    d['length_m']=pd.to_numeric(d['연장(m)'],errors='coerce')
    d['length_valid']=d.length_m.gt(0)&np.isfinite(d.length_m)
    d['area_m2']=pd.to_numeric(d['면적(m2)'],errors='coerce')
    comp=d['횡단구성(6)'].str.strip()
    d['cross_section_group']=np.select([comp.eq('보도'),comp.eq(''),comp.str.contains('자전거|녹지',regex=True)],
                                     ['보도단독표기','구성미상','녹지·자전거등혼합'],default='기타구성')
    gu=json.loads((base.DATA/'08_서울_자치구_경계.geojson').read_text(encoding='utf-8-sig'))
    districts={f['properties']['자치구명'] for f in gu['features']}-{ '서울 전체' }
    d['district']=d.관리기관.where(d.관리기관.isin(districts),'')
    d['district_assignment_status']=np.where(d.district.eq(''),'관리기관이자치구아님·구배분안함','관리기관자치구명')
    d['road_name_key']=d.노선명.map(base.normname)
    d['width_under2m_status']=np.select([d.nominal_width_high_m.lt(2),d.nominal_width_low_m.ge(2),
        d.nominal_width_low_m.lt(2)&d.nominal_width_high_m.ge(2)],
        ['보고폭상한도2m미만','보고폭하한2m이상','보고범위2m걸침'],default='폭미확인')
    d['source_reference']='서울_보도통계자료_2025.xlsx / 특별시도 보도 세부현황(2025) / 2025-12-31'
    d['interpretation']='특별시도 관리구간 기록; 양측·시공연도별 분할 가능; 명목폭, 유효폭 아님; 사고점·개별표준링크에 배정하지 않음'
    return d,districts


def width_summary(g,section,**keys):
    valid=g.nominal_width_low_m.notna();sub=g[valid];length_valid=sub[sub.length_valid]
    lengths=length_valid.length_m;length_sum=lengths.sum()
    single=sub[sub.width_parse_status.eq('단일값')].nominal_width_low_m
    result={'section':section,**keys,'record_n':len(g),'width_valid_n':int(valid.sum()),
       'width_missing_or_unparsed_n':int((~valid).sum()),'single_width_n':len(single),
       'range_width_n':int(g.width_parse_status.eq('범위값').sum()),
       'single_width_median_m':single.median(),'single_width_q25_m':single.quantile(.25),
       'single_width_q75_m':single.quantile(.75),'reported_width_min_m':sub.nominal_width_low_m.min(),
       'reported_width_max_m':sub.nominal_width_high_m.max(),
       'length_valid_n':int(g.length_valid.sum()),'reported_length_sum_m':g.loc[g.length_valid,'length_m'].sum(),
       'length_with_valid_width_m':length_sum,
       'length_weighted_width_lower_m':np.sum(lengths*length_valid.nominal_width_low_m)/length_sum if length_sum else np.nan,
       'length_weighted_width_upper_m':np.sum(lengths*length_valid.nominal_width_high_m)/length_sum if length_sum else np.nan,
       'width_reference':'명목폭; 범위 중간값 미사용; 2m는 기술통계 구간, 법적 적합성 기준 판정 아님'}
    for name,label in [('entire_under2m','보고폭상한도2m미만'),('spans2m','보고범위2m걸침'),('entire_atleast2m','보고폭하한2m이상')]:
        mask=g.width_under2m_status.eq(label)
        result[name+'_n']=int(mask.sum());result[name+'_valid_record_pct']=100*mask.sum()/valid.sum() if valid.sum() else np.nan
        result[name+'_length_m']=g.loc[mask&g.length_valid,'length_m'].sum()
        result[name+'_valid_length_pct']=100*result[name+'_length_m']/length_sum if length_sum else np.nan
    return result


def road_context(a):
    raw=a.copy();raw['road_key']=raw.TAAS_route_nm.map(base.normname)
    primary=a[a.road_primary_match.eq('True')].copy();primary['road_key']=primary.road_name_consensus.map(base.normname)
    results={}
    for source,data in [('raw_exact',raw),('primary_exact',primary)]:
        for key,g in data.groupby(['자치구명','road_key']):
            if not key[1]:continue
            e=g[g.elderly_flag.eq('True')]
            results[(source,*key)]={'accidents_n':len(g),'elderly_accidents_n':len(e),
              'elderly_severe_n':int(e.severe_accident.eq('True').sum()),
              'elderly_fatal_n':int(e.fatal_accident.eq('True').sum()),
              'elderly_sidewalk_accidents_n':int(e.사고유형_소분류.eq('보도통행중').sum()),
              'elderly_sidewalk_severe_n':int((e.사고유형_소분류.eq('보도통행중')&e.severe_accident.eq('True')).sum())}
    return results


def priority_descriptions(districts):
    p=FOLDER/'전국_보행자우선도로_표준데이터.csv'
    d=pd.read_csv(p,encoding='cp949',dtype=str,keep_default_na=False)
    s=d[d.시도명.eq('서울특별시')].copy();out=[]
    for district in ['서울전체']+sorted(districts):
        g=s if district=='서울전체' else s[s.시군구명.eq(district)]
        width=pd.to_numeric(g.도로폭,errors='coerce');length=pd.to_numeric(g.연장거리,errors='coerce')
        out.append({'section':'priority_road_descriptive','district':district,'record_n':len(g),
          'coverage_status':'제공기록있음·전체지정목록완전성미확인' if len(g) else '해당구제공기록없음·미지정확정아님',
          'reported_length_sum_m':length.sum() if len(g) else np.nan,
          'reported_road_width_median_m':width[width>0].median(),
          'road_width_unit_caveat':'도로폭이며 보도폭 아님',
          'reference_dates_json':encode(g.데이터기준일자.value_counts().to_dict()),
          'designation_date_min':g.보행자우선도로지정일자.min() if len(g) else '',
          'designation_date_max':g.보행자우선도로지정일자.max() if len(g) else '',
          'spatial_join_status':'시종점만 제공·선형미확인; 직선으로 도로구간을 만들어 사고귀속하지 않음'})
    return out


def main():
    if PATH69.exists() or PATH70.exists():raise FileExistsError('Preserve existing 69/70; no overwrite')
    paths=list(FOLDER.glob('*.zip'))+[FOLDER/'서울_보도통계자료_2025.xlsx',
          FOLDER/'전국_보행자우선도로_표준데이터.csv',next(base.DATA.glob('67_*.csv'))]
    before={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    out=terrain_sources();d,districts=sidewalks();a=base.read('67');context=road_context(a)
    assert len(a)==30833 and a.elderly_flag.eq('True').sum()==7842
    out.append({'section':'analysis_availability','population_n':len(a),'elderly_n':7842,
       'slope_join_n':0,'slope_join_status':'원본경사값없음·미실시; 도/퍼센트 비교불가, 차이없음이라는 결과 아님',
       'pedestrian_link_grade_status':'격자·수직정확도 부재; 지형표면 및 경로종단경사 산출안함',
       'accident_point_sidewalk_width_join_n':0,
       'accident_point_width_status':'주소구간·방향은 존재하나 좌표/표준링크ID/주소사전 없음; 지오코딩·도로평균폭 사고점배정 안함'})
    for category,g in [('전체기록',d)]+list(d.groupby('cross_section_group')):
        out.append(width_summary(g,'city_sidewalk_width',cross_section=category))
    for (owner,category),g in d.groupby(['관리기관','cross_section_group']):
        out.append(width_summary(g,'district_sidewalk_width',district=owner,cross_section=category))
    for (owner,road),g in d.groupby(['관리기관','road_name_key']):
        row=width_summary(g,'road_sidewalk_context',district=owner,road_name=road,cross_section='전체기록')
        pure=g[g.cross_section_group.eq('보도단독표기')]
        row['pure_sidewalk_record_n']=len(pure)
        row['pure_sidewalk_under2m_n']=int(pure.width_under2m_status.eq('보고폭상한도2m미만').sum())
        row['source_segment_descriptions_json']=encode(g['구간(위치)'].tolist())
        row['accident_context_interpretation']='2022-25 사고의 동일 자치구+도로명 문맥; 폭이 사고지점에 대응함을 뜻하지 않음; 두 매칭군 중복 가능·합산금지'
        for source in ['raw_exact','primary_exact']:
            values=context.get((source,owner,road),{})
            for key in ['accidents_n','elderly_accidents_n','elderly_severe_n','elderly_fatal_n','elderly_sidewalk_accidents_n','elderly_sidewalk_severe_n']:
                row[source+'_'+key]=values.get(key,0) if owner in districts else np.nan
        out.append(row)
    file=FOLDER/'서울_보도통계자료_2025.xlsx'
    total=pd.read_excel(file,sheet_name=0,header=None,dtype=str,keep_default_na=False)
    for _,r in total.iloc[6:].iterrows():
        if r[1] not in districts|{'서울시설공단'}:continue
        out.append({'section':'district_total_sidewalk','district':r[1],
            **{k:pd.to_numeric(r[c],errors='coerce') for c,k in [(2,'total_sidewalk_length_m'),(3,'total_sidewalk_area_m2'),
                (4,'city_road_sidewalk_length_m'),(5,'city_road_sidewalk_area_m2'),(6,'district_road_sidewalk_length_m'),(7,'district_road_sidewalk_area_m2')]},
            'source_reference':'2025-12-31 총괄; 구도 세부폭 미제공; 면적/연장을 유효폭으로 간주하지 않음'})
    out+=priority_descriptions(districts)
    summary=pd.DataFrame(out)
    assert len(d)==5677 and d.source_excel_row.is_unique
    assert d.width_parse_status.eq('해석불가·원문보존').sum()==1
    assert all(hashlib.sha256(p.read_bytes()).hexdigest()==digest for p,digest in before.items())
    for p,frame in [(PATH69,d),(PATH70,summary)]:
        with p.open('x',encoding='utf-8-sig',newline='') as f:frame.to_csv(f,index=False)
    base.emit('SAVED',[{'file':p.name,'rows':len(frame),'bytes':p.stat().st_size} for p,frame in [(PATH69,d),(PATH70,summary)]])
    base.emit('WIDTH_PARSE',d.width_parse_status.value_counts().to_dict())
    base.emit('CITY',summary[summary.section.eq('city_sidewalk_width')].dropna(axis=1,how='all').to_dict('records'))


if __name__=='__main__':main()
