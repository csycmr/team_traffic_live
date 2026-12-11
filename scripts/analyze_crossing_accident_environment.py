"""Existing-data exploration of Seoul outside-crosswalk accidents, 2022-2025.

No network calls, source edits, road routing, or exposure-based accident rates.
Road candidates: nearest+5m, at most 20m. Sensitivities: 10/20/30m.
Opposite directions share an unordered endpoint pair; direction is never inferred.
Primary numeric comparisons are fixed before inspection; Holm within each family.
"""
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile
import argparse
import json
import math
import re
import struct
import time
import warnings

import numpy as np
import pandas as pd
import openpyxl
from pyproj import CRS, Transformer
import shapely
from shapely.geometry import LineString, MultiLineString, Point, shape, box
from shapely.strtree import STRtree
from scipy import stats
from scipy.special import expit
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from fetch_crosswalk_network import dbf_table
from analyze_crosswalk_geometry import angle, angle_diff

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'data'
RAW = DATA/'raw'
TX = Transformer.from_crs(4326, 5186, always_xy=True)
START = time.monotonic()
PRIMARY = ['crosswalk_point_distance_m','road_lanes_direction_consensus',
           'road_limit_kmh_consensus','speed2025_annual_kmh',
           'camera_speed_distance_m','camera_signal_distance_m']


def emit(label, value):
    print(label, json.dumps(value, ensure_ascii=False, default=lambda v: v.item() if isinstance(v,np.generic) else str(v)), flush=True)


def read(prefix):
    return pd.read_csv(next(DATA.glob(prefix+'_*')), dtype=str, keep_default_na=False)


def projected(g, tx=TX):
    return shapely.transform(g, tx.transform, interleaved=False)


def key(v):
    return str(v).strip().replace('\ufeff','').removesuffix('.0')


def normname(v):
    return re.sub(r'\s+', '',str(v)).replace(' ','')


def accidents():
    old = read('45'); frames=[]; raw=[]
    for year in range(2022,2026):
        base=f'TAAS_서울_횡단보도외횡단중_전체연령_{year}_조회20261211'
        f=RAW/'accidents'/base
        with warnings.catch_warnings():
            warnings.simplefilter('ignore',UserWarning)
            ex=pd.read_excel(f.with_suffix('.xlsx'),dtype=str,keep_default_na=False)
        d=json.loads(f.with_suffix('.query.json').read_text(encoding='utf-8-sig'))
        rs=d['official_response']['resultValue']['accidentInfoList']
        assert len(ex)==d['reported_total']==len(rs)
        assert ex.구분번호.is_unique and len({r['serial_no'] for r in rs})==len(rs)
        for r in rs:
            raw.append({'구분번호':str(r['serial_no']), **{'TAAS_'+c:r.get(c) for c in
                ['acdnt_no','x_crdnt','y_crdnt','acdnt_pos','route_nm','road_div','road_no',
                 'occrrnc_time_code','dfk_dc','legaldong_code','hhdgw_at']}})
        frames.append(ex)
    ex=pd.concat(frames,ignore_index=True)
    assert len(ex)==4001 and ex.구분번호.is_unique and old.구분번호.is_unique
    joined=ex.merge(old,on='구분번호',how='left',validate='one_to_one',suffixes=('','_45'),indicator=True)
    assert joined._merge.eq('both').all()
    mismatches={c:int((joined[c]!=joined[c+'_45']).sum()) for c in ex if c!='구분번호'}
    assert not any(mismatches.values()), mismatches
    # Preserve every original 45 column and add the raw-position subset by serial.
    a=ex[['구분번호']].merge(old,on='구분번호',validate='one_to_one').merge(pd.DataFrame(raw),on='구분번호',validate='one_to_one')
    a['elderly_flag']=a.고령보행사고_포함.eq('1')
    a['severe_accident']=(pd.to_numeric(a.사망자수)+pd.to_numeric(a.중상자수))>0
    a['fatal_accident']=pd.to_numeric(a.사망자수)>0
    a['night']=a.주야.eq('야간')
    a['accident_year']=pd.to_numeric(a.사고연도)
    emit('JOIN',{'n':len(a),'matched_45':len(a),'attributes_mismatches':mismatches,
                 'elderly_by_year':a.groupby('사고연도').elderly_flag.sum().to_dict(),
                 'official_elderly_by_year':{'2022':345,'2023':333,'2024':337,'2025':315}})
    t=Transformer.from_crs(5179,5186,always_xy=True)
    x,y=t.transform(pd.to_numeric(a.TAAS_x_crdnt),pd.to_numeric(a.TAAS_y_crdnt))
    pts=shapely.points(x,y);a['x_5186']=x;a['y_5186']=y
    back=Transformer.from_crs(5186,4326,always_xy=True)
    a['accident_longitude'],a['accident_latitude']=back.transform(x,y)
    geo=json.loads((DATA/'08_서울_자치구_경계.geojson').read_text(encoding='utf-8-sig'))
    gs=[projected(shape(f['geometry'])) for f in geo['features']]
    names=[f['properties']['자치구명'] for f in geo['features']]
    tree=STRtree(gs);p,h=tree.query(pts,predicate='covered_by')
    hits=defaultdict(list)
    for i,j in zip(p,h):hits[int(i)].append(names[j])
    a['coordinate_district_hits']=[';'.join(hits[i]) for i in range(len(a))]
    a['coordinate_district_matches']=[a.iloc[i].자치구명 in hits[i] for i in range(len(a))]
    union=shapely.union_all(gs)
    a['coordinate_distance_to_seoul_m']=shapely.distance(pts,union)
    a['coordinate_valid_seoul100m']=np.isfinite(x)&np.isfinite(y)&(a.coordinate_distance_to_seoul_m<=100)
    emit('ACCIDENT_CRS',{'interpretation':'EPSG:5179 -> EPSG:5186; validated against existing district polygons',
         'inside_city_n':sum(bool(v) for v in hits.values()),'own_district_n':int(a.coordinate_district_matches.sum()),
         'outside_city_distance':a.coordinate_distance_to_seoul_m.describe().to_dict(),
         'lonlat_bounds':[a.accident_longitude.min(),a.accident_latitude.min(),a.accident_longitude.max(),a.accident_latitude.max()]})
    return a,pts,union


def roads(seoul):
    path=RAW/'road_network/국가표준_노드링크_원본.zip'
    # Select geographic records in one sequential SHP pass. No ZIP extraction.
    ids=[];geoms=[];record_count=0
    with ZipFile(path) as z:
        source=CRS.from_wkt(z.read('MOCT_LINK.prj').decode())
        to_source=Transformer.from_crs(5186,source,always_xy=True)
        buffered=seoul.buffer(2000)
        region=projected(buffered,to_source);bounds=region.bounds
        shapely.prepare(buffered)
        tx=Transformer.from_crs(source,5186,always_xy=True)
        with z.open('MOCT_LINK.shp') as f:
            header=f.read(100)
            while True:
                rh=f.read(8)
                if not rh:break
                _,words=struct.unpack('>ii',rh);b=f.read(words*2)
                if len(b)!=words*2:raise ValueError('SHP record truncation')
                kind=struct.unpack_from('<i',b)[0]
                if kind in [3,13,23]:
                    xmin,ymin,xmax,ymax=struct.unpack_from('<dddd',b,4)
                    if not (xmax<bounds[0] or xmin>bounds[2] or ymax<bounds[1] or ymin>bounds[3]):
                        nparts,npoints=struct.unpack_from('<ii',b,36)
                        starts=np.frombuffer(b,dtype='<i4',count=nparts,offset=44).tolist()+[npoints]
                        xy=np.frombuffer(b,dtype='<f8',count=npoints*2,offset=44+4*nparts).reshape(-1,2)
                        ls=[LineString(xy[starts[j]:starts[j+1]]) for j in range(nparts) if starts[j+1]-starts[j]>=2]
                        if ls:
                            g=ls[0] if len(ls)==1 else MultiLineString(ls)
                            g=projected(g,tx)
                            if buffered.intersects(g):
                                ids.append(record_count);geoms.append(g)
                record_count+=1
                if record_count%250000==0:
                    emit('ROAD_READ_PROGRESS',{'national_read':record_count,'selected':len(ids),'seconds':round(time.monotonic()-START)})
        dbf=z.read('MOCT_LINK.dbf');count,hlen,rlen=struct.unpack_from('<IHH',dbf,4)
        assert count==record_count
        head=bytearray(dbf[:hlen]);struct.pack_into('<I',head,4,len(ids))
        small=bytes(head)+b''.join(dbf[hlen+i*rlen:hlen+(i+1)*rlen] for i in ids)
        attrs,_,_,deleted,retained=dbf_table(small)
        assert not deleted
        stamp=z.getinfo('MOCT_LINK.shp').date_time
    attrs['geometry']=geoms
    attrs['source_record_index']=ids
    assert attrs.LINK_ID.is_unique
    attrs['corridor']=[ '|'.join(sorted([r.F_NODE,r.T_NODE]))+'|'+r.ROAD_NAME for r in attrs.itertuples()]
    emit('ROADS',{'national_records':count,'seoul_plus2km_links':len(attrs),'source_prj':source.to_wkt(),
                 'zip_shp_timestamp':stamp,'updatedate_range':[attrs.UPDATEDATE.min(),attrs.UPDATEDATE.max()],
                 'road_use_counts':attrs.ROAD_USE.value_counts().to_dict()})
    return attrs


def road_join(a,pts,r):
    geoms=r.geometry.to_numpy();tree=STRtree(geoms)
    nearest=tree.nearest(pts);dist=shapely.distance(pts,geoms[nearest])
    a['road_nearest_distance_m']=dist
    for c in ['LINK_ID','F_NODE','T_NODE','LANES','MAX_SPD','ROAD_RANK','ROAD_TYPE','ROAD_NO','ROAD_NAME','ROAD_USE','UPDATEDATE']:
        a['nearest_'+c]=r.iloc[nearest][c].to_numpy()
    lists=[];groups=[];statuses=[];trusted=[]
    consensus={x:[] for x in ['LANES','MAX_SPD','ROAD_RANK','ROAD_TYPE','ROAD_NAME']}
    direction_ambiguous=[]
    for i,p in enumerate(pts):
        ix=tree.query(p,predicate='dwithin',distance=min(20,float(dist[i])+5))
        ix=sorted(ix,key=lambda j:(p.distance(geoms[j]),r.iloc[j].LINK_ID))
        cs=r.iloc[ix];gc=cs.corridor.nunique()
        valid=bool(len(cs) and gc==1 and dist[i]<=20 and a.iloc[i].coordinate_valid_seoul100m)
        lists.append(ix);groups.append(r.iloc[nearest[i]].corridor)
        trusted.append(valid);direction_ambiguous.append(len(cs)>1)
        statuses.append('20m초과' if dist[i]>20 else ('복수도로구간후보' if gc>1 else '단일도로구간후보'))
        for c in consensus:
            vals=cs[c].unique()
            value=vals[0] if valid and len(vals)==1 else np.nan
            if c in ['LANES','MAX_SPD']:
                value=pd.to_numeric(value,errors='coerce')
                if not np.isfinite(value) or value<=0:value=np.nan
            consensus[c].append(value)
    a['road_candidate_LINK_IDs_json']=[json.dumps(r.iloc[ix].LINK_ID.tolist()) for ix in lists]
    a['road_candidate_count']=[len(ix) for ix in lists]
    a['road_corridor_candidate_count']=[r.iloc[ix].corridor.nunique() for ix in lists]
    a['road_match_status']=statuses;a['road_primary_match']=trusted
    a['road_direction_unidentified']=True
    a['road_multiple_candidates']=direction_ambiguous
    a['nearest_corridor_key']=groups
    for src,dst in [('LANES','road_lanes_direction_consensus'),('MAX_SPD','road_limit_kmh_consensus'),
                    ('ROAD_RANK','road_rank_consensus'),('ROAD_TYPE','road_type_consensus'),('ROAD_NAME','road_name_consensus')]:
        a[dst]=consensus[src]
    a['taas_nearest_road_name_agrees']=[normname(x)==normname(y) and bool(normname(x)) for x,y in zip(a.TAAS_route_nm,a.nearest_ROAD_NAME)]
    emit('ROAD_MATCH',{'distance_quantiles':a.road_nearest_distance_m.quantile([0,.25,.5,.75,.9,.95,1]).to_dict(),
          'within_threshold_n':{str(t):int((dist<=t).sum()) for t in [5,10,20,30,50]},
          'primary_n':sum(trusted),'status':dict(Counter(statuses)),
          'primary_valid_lanes':int(a.road_lanes_direction_consensus.notna().sum()),
          'primary_valid_limit':int(a.road_limit_kmh_consensus.notna().sum()),
          'raw_road_name_agreement_n':int(a.taas_nearest_road_name_agrees.sum())})
    return lists,nearest


def road_name_quality(a,r):
    """Mark conflicts with the raw accident road name, including parallel roads.

    A national-route alias is accepted only when its explicit route number
    matches ROAD_NO. Other differing names remain uncertain, including possible
    renaming between source years. No manual name correction is performed.
    """
    roadno=dict(zip(r.LINK_ID,r.ROAD_NO))
    a['nearest_ROAD_NO']=[roadno.get(str(v),'') for v in a.nearest_LINK_ID]
    quality=[]
    for _,row in a.iterrows():
        raw=normname(row.TAAS_route_nm);matched=normname(row.nearest_ROAD_NAME)
        if not raw or raw in ['-','미상','기타','이면도로','일반도로']:
            quality.append('원시도로명정보부족');continue
        if raw==matched:
            quality.append('도로명일치');continue
        route=re.fullmatch(r'일반국도(\d+)호선',raw)
        number=str(row.nearest_ROAD_NO).strip().lstrip('0')
        if route and route.group(1).lstrip('0')==number:
            quality.append('국도번호일치');continue
        quality.append('도로명불일치')
    a['road_name_match_status']=quality
    conflict=a.road_name_match_status.eq('도로명불일치')
    if 'road_geometric_unique_match' not in a:a['road_geometric_unique_match']=a.road_primary_match
    a.loc[conflict&a.road_primary_match,'road_match_status']='원시도로명불일치'
    a.loc[conflict,'road_primary_match']=False
    invalid=~a.road_primary_match
    for col in ['road_lanes_direction_consensus','road_limit_kmh_consensus','road_rank_consensus',
                'road_type_consensus','road_name_consensus','same_link_crossing_polygon_distance_m',
                'same_link_crossing_projected_along_m','same_link_bracketing_polygon_spacing_m']:
        if col in a:a.loc[invalid,col]=np.nan
    if 'same_link_nearest_crossing_MGRNU' in a:a.loc[invalid,'same_link_nearest_crossing_MGRNU']=''
    for col in [c for c in a if c.startswith('speed2025_') and c.endswith('_kmh')]:
        a.loc[invalid,col]=np.nan
    lookup=pd.read_csv(RAW/'road_network/서울_표준링크정보.csv',dtype=str,keep_default_na=False)
    for code,label,dst in [('도로등급코드','도로등급코드명','road_rank_label'),('도로유형코드','도로유형코드명','road_type_label')]:
        assert lookup.groupby(code)[label].nunique().max()==1
        mapping=dict(zip(lookup[code],lookup[label]))
        src='road_rank_consensus' if '등급' in code else 'road_type_consensus'
        a[dst]=a[src].map(mapping)
    emit('ROAD_NAME_QUALITY',{'status':dict(Counter(quality)),
           'geometry_unique_n':int(a.road_geometric_unique_match.sum()),'primary_after_name_check_n':int(a.road_primary_match.sum()),
           'primary_by_age':a.groupby('elderly_flag').road_primary_match.sum().to_dict()})


def crs_alignment_check(a,r):
    # Nearest-road name agreement is independent of the coarse city-boundary check.
    # Compare the legacy Bessel UTM-K alternative without moving any source point.
    geoms=r.geometry.to_numpy();tree=STRtree(geoms);result={}
    for epsg in [5179,5178]:
        tx=Transformer.from_crs(epsg,5186,always_xy=True)
        x,y=tx.transform(pd.to_numeric(a.TAAS_x_crdnt),pd.to_numeric(a.TAAS_y_crdnt))
        points=shapely.points(x,y);ix=tree.nearest(points)
        names=r.iloc[ix].ROAD_NAME.to_numpy()
        agreement=[normname(x)==normname(y) and bool(normname(x)) for x,y in zip(a.TAAS_route_nm,names)]
        result[str(epsg)]={'same_raw_road_name_n':sum(agreement),'n':len(a),
                         'median_nearest_road_m':float(np.median(shapely.distance(points,geoms[ix])))}
    emit('CRS_ROAD_ALIGNMENT',result)


def crosswalks(a,pts,r,nearest):
    cw=read('54');lon=pd.to_numeric(cw.경도,errors='coerce');lat=pd.to_numeric(cw.위도,errors='coerce')
    ok=lon.between(126,128)&lat.between(37,38);cw=cw[ok].reset_index(drop=True)
    x,y=TX.transform(lon[ok].to_numpy(),lat[ok].to_numpy());cp=shapely.points(x,y)
    tree=STRtree(cp);ix=tree.nearest(pts)
    a['crosswalk_point_distance_m']=shapely.distance(pts,cp[ix])
    for c in ['횡단보도관리번호','횡단보도종류','보행신호등_설치상태','데이터기준일자']:
        a['nearest_crosswalk_'+c]=cw.iloc[ix][c].to_numpy()
    polygons=read('56');valid=polygons.polygon_valid.eq('True')&polygons.MGRNU_duplicate.eq('False')
    polygons=polygons[valid].reset_index(drop=True)
    pg=shapely.from_wkt(polygons.geometry_wkt_5186.to_numpy())
    tree=STRtree(pg);pi=tree.nearest(pts)
    a['crosswalk_polygon_distance_m']=shapely.distance(pts,pg[pi])
    a['nearest_polygon_MGRNU']=polygons.iloc[pi].MGRNU.to_numpy()
    p0,p1=tree.query(r.geometry.to_numpy(),predicate='intersects')
    crossing=defaultdict(list)
    for ri,ci in zip(p0,p1):
        line=r.iloc[ri].geometry;poly=pg[ci]
        if line.geom_type!='LineString':continue
        inter=line.intersection(poly)
        if inter.length<2:continue
        center=poly.centroid;pos=line.project(center)
        left=line.interpolate(max(0,pos-5));right=line.interpolate(min(line.length,pos+5))
        bearing=angle(right.x-left.x,right.y-left.y)
        if angle_diff(bearing,float(polygons.iloc[ci].axis_angle_deg))<45:continue
        if float(polygons.iloc[ci].장단축비)<1.2:continue
        crossing[int(ri)].append(int(ci))
    nd=[];along=[];interval=[];counts=[];mids=[]
    for i,p in enumerate(pts):
        ri=int(nearest[i]);line=r.iloc[ri].geometry
        cis=crossing.get(ri,[])
        counts.append(len(cis))
        if not a.iloc[i].road_primary_match or not cis or line.geom_type!='LineString':
            nd.append(np.nan);along.append(np.nan);interval.append(np.nan);mids.append('');continue
        ci=min(cis,key=lambda j:p.distance(pg[j]))
        nd.append(p.distance(pg[ci]));mids.append(polygons.iloc[ci].MGRNU)
        pos=line.project(p);positions=sorted(line.project(pg[j].centroid) for j in cis)
        along.append(min(abs(v-pos) for v in positions))
        before=[v for v in positions if v<=pos];after=[v for v in positions if v>pos]
        interval.append(min(after)-max(before) if before and after else np.nan)
    a['same_link_crossing_polygon_candidate_n']=counts
    a['same_link_crossing_polygon_distance_m']=nd
    a['same_link_crossing_projected_along_m']=along
    a['same_link_bracketing_polygon_spacing_m']=interval
    a['same_link_nearest_crossing_MGRNU']=mids
    emit('CROSSWALKS',{'facility_valid_points':len(cw),'valid_unique_polygons':len(pg),
         'road_polygon_crossing_pairs':sum(len(v) for v in crossing.values()),
         'accidents_with_same_link_crossing_candidate':int(pd.Series(nd).notna().sum()),
         'bracketing_interval_n':int(pd.Series(interval).notna().sum()),
         'point_distance_quantiles':a.crosswalk_point_distance_m.quantile([.25,.5,.75,.9,.95,1]).to_dict()})


def cameras(a,pts,seoul):
    # Reuse the project's normalized, inclusion-flagged version of the requested raw API.
    c=read('31');c=c[c.집계포함.eq('1')].copy()
    lon=pd.to_numeric(c.longitude,errors='coerce');lat=pd.to_numeric(c.latitude,errors='coerce')
    valid=lon.between(126,128)&lat.between(37,38);c=c[valid].reset_index(drop=True)
    x,y=TX.transform(lon[valid].to_numpy(),lat[valid].to_numpy());cp=shapely.points(x,y)
    inside=shapely.covered_by(cp,seoul)
    c=c[inside].reset_index(drop=True);cp=cp[inside]
    for label,word in [('speed','과속'),('signal','신호')]:
        mask=c.단속_잠정분류.str.contains(word,regex=False).to_numpy();gps=cp[mask];sub=c[mask].reset_index(drop=True)
        tree=STRtree(gps);ix=tree.nearest(pts)
        a['camera_'+label+'_distance_m']=shapely.distance(pts,gps[ix])
        a['camera_'+label+'_manage_no']=sub.iloc[ix].mnlssRegltCameraManageNo.to_numpy()
        a['camera_'+label+'_institution']=sub.iloc[ix].institutionNm.to_numpy()
    emit('CAMERAS',{'inside_city_records':len(c),'type_counts':c.단속_잠정분류.value_counts().to_dict(),
         'reference_dates':c.referenceDate.value_counts().to_dict()})


def speed_data():
    """Monthly sums/counts by service link; no intermediate files.

    ~01시 means the interval ending at 01:00. Day=06-18, night=18-06
    is our fixed definition, distinct from TAAS's original 주야 field.
    Nonpositive values are excluded from the main speed mean; 0-included
    sensitivity is retained because source documentation does not define 0.
    """
    acc={};meta={};quality=Counter();dates=set();seen_days_links=set()
    files=sorted((RAW/'traffic_speed').glob('2025년 *월 서울시 차량통행속도.xlsx'),
                 key=lambda f:int(re.search(r'2025년 (\d+)월',f.name).group(1)))
    assert len(files)==12
    for f in files:
        month=int(re.search(r'2025년 (\d+)월',f.name).group(1));count=0;seen_days_links.clear()
        wb=openpyxl.load_workbook(f,read_only=True,data_only=True)
        sheet=wb.active;it=sheet.iter_rows(values_only=True);header=next(it)
        assert header[3]=='링크아이디' and len(header)==36
        for row in it:
            if row[0] is None:continue
            day=int(row[0]);lid=key(row[3]);dates.add(day)
            assert day//10000==2025 and day//100%100==month
            ident=(day,lid)
            if ident in seen_days_links:raise ValueError('Duplicate speed date/link; review before aggregating')
            seen_days_links.add(ident)
            if lid not in acc:acc[lid]=np.zeros((12,3,5),dtype=float)
            # [positive sum, positive count, zero count, missing count, negative count]
            sums=acc[lid][month-1]
            for hour,value in enumerate(row[12:36]):
                bands=[0,1 if 6<=hour<18 else 2]
                try:v=float(value)
                except (ValueError,TypeError):v=np.nan
                if not math.isfinite(v):j=3;quality['missing_or_nonnumeric_cells']+=1
                elif v<0:j=4;quality['negative_cells']+=1
                elif v==0:j=2;quality['zero_cells']+=1
                else:j=1;quality['positive_cells']+=1
                for b in bands:
                    sums[b,j]+=1
                    if j==1:sums[b,0]+=v
            meta.setdefault(lid,{'road':str(row[2]),'start':str(row[4]),'end':str(row[5]),'direction':str(row[6]),
                      'length':row[7],'lanes':row[8]})
            count+=1
            if count%50000==0:emit('SPEED_PROGRESS',{'month':month,'rows':count,'seconds':round(time.monotonic()-START)})
        wb.close();quality['rows']+=count
        emit('SPEED_MONTH_COMPLETE',{'month':month,'rows':count,'links':len({k[1] for k in seen_days_links}),
                                   'seconds':round(time.monotonic()-START)})
    emit('SPEED_SOURCE',{'links':len(acc),'dates':len(dates),'min_date':min(dates),'max_date':max(dates),
                       'quality':dict(quality),'annual_method':'equal mean of 12 monthly positive-hour means',
                       'day':'06:00-18:00','night':'18:00-06:00','zero_definition':'unconfirmed; excluded from main; sensitivity retained'})
    return acc,meta


def join_speeds(a,r,lists,speeds,meta):
    mapping=pd.read_csv(RAW/'road_network/서울_표준링크정보.csv',dtype=str,keep_default_na=False)
    mapping=mapping.map(lambda v:v.replace('\ufeff','').strip() if isinstance(v,str) else v)
    candidates=defaultdict(set)
    for _,row in mapping.iterrows():
        sid=key(row['링크ID']);std=key(row['표준링크ID'])
        if sid and sid not in ['-','0']:candidates[std].add(sid)
    road_ids=set(r.LINK_ID);direct=road_ids&set(speeds)
    emit('SPEED_ID_MATCH',{'service_link_n':len(speeds),'direct_national_ids':len(direct),
         'direct_name_agreement_n':sum(normname(r.loc[r.LINK_ID.eq(k),'ROAD_NAME'].iloc[0])==normname(meta[k]['road']) for k in direct),
         'mapping_rows':len(mapping),'mapping_standard_unique':mapping.표준링크ID.nunique(),
         'mapping_to_available_speed_standard_n':sum(bool(v&set(speeds)) for k,v in candidates.items() if k in road_ids)})
    results=[]
    for i,ix in enumerate(lists):
        rec={'speed_service_LINK_IDs_json':'[]','speed_service_link_n':0,'speed2025_month_n':0,
             'speed2025_positive_hour_n':0,'speed2025_zero_hour_n':0,
             'speed_period_interpretation':'동년도2025' if a.iloc[i].accident_year==2025 else '2025년 도로환경 참고값'}
        # Preserve the geometrically unique candidate's speed reference even
        # when the raw road name conflicts. The geometry/name gate below keeps
        # it out of the primary numeric speed fields, retaining the raw reference.
        geometric=a.iloc[i].get('road_geometric_unique_match',a.iloc[i].road_primary_match)
        if not geometric:
            results.append(rec);continue
        service=set();ambig=False
        for ri in ix:
            std=r.iloc[ri].LINK_ID
            linked=candidates.get(std,set())
            if len(linked)>1:ambig=True;continue
            if linked:service|=linked&set(speeds)
            elif std in speeds:service.add(std)
        rec['speed_mapping_ambiguous']=ambig
        rec['speed_service_LINK_IDs_json']=json.dumps(sorted(service))
        rec['speed_service_link_n']=len(service)
        if not service or ambig:
            results.append(rec);continue
        z=sum((speeds[s] for s in service),start=np.zeros((12,3,5)))
        valid=z[:,:,1]>0
        monthly=np.divide(z[:,:,0],z[:,:,1],out=np.full((12,3),np.nan),where=valid)
        alternative=np.divide(z[:,:,0],z[:,:,1]+z[:,:,2],out=np.full((12,3),np.nan),where=z[:,:,1]+z[:,:,2]>0)
        rec['speed2025_month_n']=int(valid[:,0].sum())
        rec['speed2025_positive_hour_n']=int(z[:,0,1].sum())
        rec['speed2025_zero_hour_n']=int(z[:,0,2].sum())
        rec['speed2025_partial_annual_kmh']=float(np.nanmean(monthly[:,0])) if valid[:,0].any() else np.nan
        for b,label in enumerate(['annual','day','night']):
            rec['speed2025_'+label+'_kmh']=float(monthly[:,b].mean()) if valid[:,b].all() else np.nan
            rec['speed2025_'+label+'_zero_included_kmh']=float(alternative[:,b].mean()) if np.isfinite(alternative[:,b]).all() else np.nan
        rec['speed2025_month_min_kmh']=float(np.nanmin(monthly[:,0]))
        rec['speed2025_month_max_kmh']=float(np.nanmax(monthly[:,0]))
        results.append(rec)
    for col in pd.DataFrame(results):a[col]=pd.DataFrame(results)[col]
    emit('SPEED_ACCIDENT_MATCH',{'all_years_reference_n':int(a.speed2025_annual_kmh.notna().sum()),
          'same_year2025_n':int((a.accident_year.eq(2025)&a.speed2025_annual_kmh.notna()).sum())})


def describe(s):
    s=pd.to_numeric(s,errors='coerce').replace([np.inf,-np.inf],np.nan).dropna()
    return {'valid_n':len(s),'median':s.median(),'q25':s.quantile(.25),'q75':s.quantile(.75),
            'min':s.min(),'max':s.max()}


def median(s):
    s=pd.to_numeric(s,errors='coerce').dropna()
    return s.median() if len(s) else np.nan


def speed_geometry_quality(a,r):
    """Cross-check the service/standard bridge with actual existing geometries.

    The spatial-link CSV encodes lon.lat with an extra dot between coordinates.
    Read that syntax explicitly; use detailed interpolation only as a fallback.
    Require >=80% of each candidate standard line within a 20m service-line
    corridor. This is a correspondence check, not proof of accident direction.
    Unfiltered speed references are retained in *_before_geometry_check columns.
    """
    used=set(s for raw in a.loc[a.road_primary_match,'speed_service_LINK_IDs_json'] for s in json.loads(raw))
    spatial=pd.read_csv(RAW/'road_network/서울_공간링크정보.csv',dtype=str,keep_default_na=False)
    spatial.columns=[c.replace('\ufeff','') for c in spatial.columns]
    spatial=spatial.map(lambda v:v.replace('\ufeff','') if isinstance(v,str) else v)
    service={}
    for _,row in spatial[spatial.링크ID.isin(used)].iterrows():
        coords=re.findall(r'(1[12]\d\.\d+)\.(\d{2}\.\d+)',row['GEOMETRY좌표'])
        if len(coords)>=2:
            g=projected(LineString([(float(x),float(y)) for x,y in coords]))
            lid=row['링크ID']
            if lid in service and not service[lid].equals_exact(g,.01):
                raise ValueError('Ambiguous service geometry ID')
            service[lid]=g
    detail=pd.read_csv(RAW/'road_network/서울_서비스링크_보간점.csv',dtype=str,keep_default_na=False)
    for lid,g in detail[detail.링크ID.isin(used-set(service))].groupby('링크ID'):
        full=g[g.Vertex사용구분코드.eq('02')]
        if len(full)<2:full=g[g.Vertex사용구분코드.eq('01')]
        full=full.assign(order=pd.to_numeric(full.Vertex순서)).sort_values('order')
        if len(full)>=2:service[lid]=projected(LineString(np.c_[pd.to_numeric(full.X좌표),pd.to_numeric(full.Y좌표)]))
    geom=dict(zip(r.LINK_ID,r.geometry));cache={};coverage=[];statuses=[]
    for _,row in a.iterrows():
        if not row.road_primary_match:
            coverage.append(np.nan);statuses.append('도로연결불확실');continue
        sids=json.loads(row.speed_service_LINK_IDs_json)
        stds=json.loads(row.road_candidate_LINK_IDs_json)
        identity=(tuple(sorted(sids)),tuple(sorted(stds)))
        if not sids:
            coverage.append(np.nan);statuses.append('속도연결없음');continue
        if identity not in cache:
            if any(s not in service for s in sids):cache[identity]=np.nan
            else:
                corridor=shapely.union_all([service[s] for s in sids]).buffer(20)
                ratios=[geom[s].intersection(corridor).length/geom[s].length for s in stds if s in geom and geom[s].length>0]
                cache[identity]=min(ratios) if len(ratios)==len(stds) else np.nan
        value=cache[identity];coverage.append(value)
        statuses.append('형상대응확인' if np.isfinite(value) and value>=.8 else ('형상미확인' if not np.isfinite(value) else '형상대응부족'))
    a['speed_geometry_min_standard_coverage']=coverage
    a['speed_geometry_match_status']=statuses
    valid=a.speed_geometry_match_status.eq('형상대응확인')
    for col in [c for c in a if c.startswith('speed2025_') and c.endswith('_kmh')]:
        if col+'_before_geometry_check' not in a:a[col+'_before_geometry_check']=a[col]
        a.loc[~valid,col]=np.nan
    emit('SPEED_GEOMETRY_MATCH',{'used_service_ids':len(used),'service_geometry_ids':len(service),
       'status':dict(Counter(statuses)),'retained_all_years_speed_n':int(a.speed2025_annual_kmh.notna().sum()),
       'retained2025_n':int((a.accident_year.eq(2025)&a.speed2025_annual_kmh.notna()).sum()),
       'coverage_quantiles':pd.Series(coverage).quantile([0,.25,.5,.75,1]).to_dict()})


def holm(rows):
    order=sorted([i for i,r in enumerate(rows) if np.isfinite(r.get('p_value',np.nan))],key=lambda i:rows[i]['p_value'])
    last=0
    for rank,i in enumerate(order):
        last=max(last,min(1,rows[i]['p_value']*(len(order)-rank)))
        rows[i]['p_holm']=last


def adjusted_severity(a):
    """One fixed model, all years: age, night, lanes, limit, distance, year.

    Cluster-robust sandwich covariance by the undirected matched road segment.
    These are associations within observed accident cases, not incidence risks.
    """
    g=a[a.road_lanes_direction_consensus.notna()&a.road_limit_kmh_consensus.notna()].copy()
    names=['intercept','elderly_flag','night','directional_lanes_per1',
           'limit_per10kmh','log2_1plus_crosswalk_distance','year2023','year2024','year2025']
    x=np.c_[np.ones(len(g)),g.elderly_flag.astype(float),g.night.astype(float),
            g.road_lanes_direction_consensus,g.road_limit_kmh_consensus/10,
            np.log2(1+g.crosswalk_point_distance_m),g.accident_year.eq(2023).astype(float),
            g.accident_year.eq(2024).astype(float),g.accident_year.eq(2025).astype(float)]
    y=g.severe_accident.to_numpy(float);beta=np.zeros(x.shape[1])
    for iteration in range(50):
        p=expit(x@beta);h=x.T@((p*(1-p))[:,None]*x);score=x.T@(y-p)
        step=np.linalg.solve(h,score);beta+=step
        if max(abs(step))<1e-9:break
    else:raise ValueError('Adjusted severity model did not converge')
    p=expit(x@beta);assert max(abs(x.T@(y-p)))<1e-5
    bread=np.linalg.inv(x.T@((p*(1-p))[:,None]*x))
    labels,groups=pd.factorize(g.nearest_corridor_key)
    scores=np.zeros((len(groups),x.shape[1]));np.add.at(scores,labels,x*(y-p)[:,None])
    factor=len(groups)/(len(groups)-1)*(len(g)-1)/(len(g)-x.shape[1])
    cov=bread@(scores.T@scores)@bread*factor;se=np.sqrt(np.diag(cov))
    records=[]
    for j,name in enumerate(names):
        records.append({'section':'adjusted_severity_logistic','variable':name,
          'population_n':len(g),'road_cluster_n':len(groups),'severe_n':int(y.sum()),
          'effect_name':'adjusted_odds_ratio','effect':math.exp(beta[j]),
          'effect_ci_low':math.exp(beta[j]-1.96*se[j]),'effect_ci_high':math.exp(beta[j]+1.96*se[j]),
          'p_value':2*stats.norm.sf(abs(beta[j]/se[j])),
          'interpretation':'고정모형: 고령포함+야간+방향차로수+제한속도+log2(1+횡단시설직선거리)+연도; 도로구간 군집강건 표준오차'})
    substantive=records[1:6];holm(substantive)
    return records


def comparisons(a):
    out=[];tests=[]
    extras=['road_nearest_distance_m','crosswalk_polygon_distance_m','same_link_crossing_polygon_distance_m',
            'same_link_crossing_projected_along_m','same_link_bracketing_polygon_spacing_m']
    for col in PRIMARY+extras:
        sub=a[a.accident_year.eq(2025)] if col.startswith('speed2025') else a
        for flag,g in sub.groupby('elderly_flag'):
            out.append({'section':'group_numeric','variable':col,'group':'고령포함' if flag else '나머지',
                        'population_n':len(g),**describe(g[col])})
        if col in PRIMARY:
            x=pd.to_numeric(sub.loc[sub.elderly_flag,col],errors='coerce').dropna()
            y=pd.to_numeric(sub.loc[~sub.elderly_flag,col],errors='coerce').dropna()
            if min(len(x),len(y))>=20:
                u,p=stats.mannwhitneyu(x,y,alternative='two-sided')
                tests.append({'section':'age_group_test','variable':col,'test':'Mann-Whitney U',
                   'elderly_valid_n':len(x),'other_valid_n':len(y),'p_value':p,
                   'effect_name':'rank_biserial_elderly_minus_other','effect':2*u/(len(x)*len(y))-1})
    cats=['night','road_rank_consensus','road_type_consensus','road_match_status']
    for col in cats:
        for flag,g in a.groupby('elderly_flag'):
            for label,n in g[col].fillna('미확인').value_counts(dropna=False).items():
                out.append({'section':'group_category','variable':col,'group':'고령포함' if flag else '나머지',
                    'category':str(label),'count':n,'population_n':len(g),'pct':100*n/len(g)})
        if col=='night':
            tab=pd.crosstab(a.elderly_flag,a[col]);od,p=stats.fisher_exact(tab)
            tests.append({'section':'age_group_test','variable':col,'test':'Fisher exact',
                          'p_value':p,'effect_name':'odds_ratio_night_elderly_vs_other','effect':od})
    holm(tests);out+=tests
    secondary=[]
    for col in ['same_link_crossing_polygon_distance_m','same_link_crossing_projected_along_m','same_link_bracketing_polygon_spacing_m']:
        x=a.loc[a.elderly_flag,col].dropna();y=a.loc[~a.elderly_flag,col].dropna()
        if min(len(x),len(y))>=20:
            u,p=stats.mannwhitneyu(x,y)
            secondary.append({'section':'secondary_accessibility_test','variable':col,'test':'Mann-Whitney U',
              'elderly_valid_n':len(x),'other_valid_n':len(y),'p_value':p,
              'effect_name':'rank_biserial_elderly_minus_other','effect':2*u/(len(x)*len(y))-1})
    holm(secondary);out+=secondary
    # Fixed, interpretable bands, not selected to optimize significance.
    bands={
      'crosswalk_point_distance_m':pd.cut(a.crosswalk_point_distance_m,[-np.inf,25,50,100,np.inf],right=False),
      'road_lanes_direction_consensus':pd.cut(a.road_lanes_direction_consensus,[-np.inf,2,3,np.inf],right=False),
      'road_limit_kmh_consensus':pd.cut(a.road_limit_kmh_consensus,[-np.inf,40,60,np.inf],right=False),
      'camera_speed_distance_m':pd.cut(a.camera_speed_distance_m,[-np.inf,100,300,np.inf],right=False),
      'camera_signal_distance_m':pd.cut(a.camera_signal_distance_m,[-np.inf,100,300,np.inf],right=False),
      'speed2025_annual_kmh':pd.cut(a.speed2025_annual_kmh,[-np.inf,20,30,np.inf],right=False),
      'night':a.night.astype(str),'road_rank_consensus':a.road_rank_consensus.fillna('미확인'),
      'road_type_consensus':a.road_type_consensus.fillna('미확인')}
    for col,band in bands.items():
        sub=a[a.accident_year.eq(2025)] if col.startswith('speed2025') else a
        labels=band.loc[sub.index].astype(str).replace('nan','미확인')
        for (flag,cat),g in sub.groupby([sub.elderly_flag,labels],dropna=False):
            severe=int(g.severe_accident.sum());fatal=int(g.fatal_accident.sum())
            ci=stats.binomtest(severe,len(g)).proportion_ci(method='wilson')
            out.append({'section':'severity_by_environment','variable':col,'category':str(cat),
                'group':'고령포함' if flag else '나머지','population_n':len(g),
                'severe_n':severe,'severe_pct':100*severe/len(g),
                'severe_pct_ci_low':100*ci.low,'severe_pct_ci_high':100*ci.high,
                'fatal_n':fatal,'fatal_pct':100*fatal/len(g)})
    severity_tests=[]
    for col in PRIMARY+['night']:
        sub=a[a.accident_year.eq(2025)] if col.startswith('speed2025') else a
        for flag,g in sub.groupby('elderly_flag'):
            if col=='night':
                tab=pd.crosstab(g.severe_accident,g.night)
                od,p=stats.fisher_exact(tab)
                rec={'p_value':p,'effect_name':'odds_ratio_severe_night_vs_day','effect':od,'test':'Fisher exact'}
            else:
                x=pd.to_numeric(g.loc[g.severe_accident,col],errors='coerce').dropna()
                y=pd.to_numeric(g.loc[~g.severe_accident,col],errors='coerce').dropna()
                if min(len(x),len(y))<20:continue
                u,p=stats.mannwhitneyu(x,y)
                rec={'p_value':p,'effect_name':'rank_biserial_severe_minus_nonsevere','effect':2*u/(len(x)*len(y))-1,
                     'test':'Mann-Whitney U','severe_valid_n':len(x),'nonsevere_valid_n':len(y),
                     'severe_median':x.median(),'nonsevere_median':y.median()}
            severity_tests.append({'section':'severity_association_test','variable':col,
                  'group':'고령포함' if flag else '나머지',**rec})
    holm(severity_tests);out+=severity_tests
    for flag,g in a.groupby('elderly_flag'):
        out.append({'section':'overall_severity','group':'고령포함' if flag else '나머지','population_n':len(g),
           'severe_n':int(g.severe_accident.sum()),'severe_pct':100*g.severe_accident.mean(),
           'fatal_n':int(g.fatal_accident.sum()),'fatal_pct':100*g.fatal_accident.mean(),
           'death_persons':int(pd.to_numeric(g.사망자수).sum()),'seriously_injured_persons':int(pd.to_numeric(g.중상자수).sum())})
    for t in [10,20,30]:
        # Distance sensitivity retains candidate attributes only as nearest-link reference.
        for flag,g in a[a.road_nearest_distance_m<=t].groupby('elderly_flag'):
            out.append({'section':'road_distance_sensitivity','category':str(t)+'m이하',
                'group':'고령포함' if flag else '나머지','population_n':len(g),
                'severe_pct':100*g.severe_accident.mean(),**describe(g.crosswalk_point_distance_m)})
    known=a[a.road_lanes_direction_consensus.notna()&a.road_limit_kmh_consensus.notna()]
    for flag,g in known.groupby('elderly_flag'):
        for far in [False,True]:
            for wide in [False,True]:
                for fast in [False,True]:
                    sub=g[g.crosswalk_point_distance_m.ge(50).eq(far)&g.road_lanes_direction_consensus.ge(3).eq(wide)&g.road_limit_kmh_consensus.ge(50).eq(fast)]
                    out.append({'section':'environment_cooccurrence','group':'고령포함' if flag else '나머지',
                        'crosswalk_point50m_plus':far,'directional_lanes3_plus':wide,'limit50_plus':fast,
                        'population_n':len(sub),'eligible_group_n':len(g),
                        'severe_n':int(sub.severe_accident.sum()),'fatal_n':int(sub.fatal_accident.sum()),
                        'severe_pct':100*sub.severe_accident.mean() if len(sub) else np.nan})
    out+=adjusted_severity(a)
    for label,sub in [('최근접도로10m이내',a[a.road_nearest_distance_m.le(10)]),
                      ('도시고속국도제외',a[~a.road_rank_label.fillna('').str.contains('고속')])]:
        for row in adjusted_severity(sub):
            row['section']='adjusted_severity_sensitivity';row['category']=label;out.append(row)
    return out


def clusters(a,pts,out):
    pairs=cKDTree(np.c_[a.x_5186,a.y_5186]).query_pairs(50,output_type='ndarray')
    n=len(a)
    graph=coo_matrix((np.ones(len(pairs)*2),(np.r_[pairs[:,0],pairs[:,1]],np.r_[pairs[:,1],pairs[:,0]])),shape=(n,n))
    _,labels=connected_components(graph,directed=False)
    a['spatial50m_connected_group']=labels
    counts=pd.Series(labels).value_counts();a['spatial50m_group_accident_n']=[counts[v] for v in labels]
    for label,g in a.groupby('spatial50m_connected_group'):
        if len(g)<3:continue
        centroid=shapely.union_all(pts[g.index]).centroid
        radius=max(p.distance(centroid) for p in pts[g.index])
        road=g.nearest_ROAD_NAME.value_counts().index[0]
        out.append({'section':'repeat_location_50m_connected','location_group':label,
          'location':g.TAAS_acdnt_pos.iloc[0],'district':g.자치구명.mode().iloc[0],
          'road_name':road,'population_n':len(g),'elderly_n':int(g.elderly_flag.sum()),
          'years_n':g.accident_year.nunique(),'severe_n':int(g.severe_accident.sum()),
          'fatal_n':int(g.fatal_accident.sum()),'severe_pct':100*g.severe_accident.mean(),
          'cluster_radius_m':radius,'crosswalk_distance_median':g.crosswalk_point_distance_m.median(),
          'directional_lanes_median':median(g.road_lanes_direction_consensus),
          'limit_median':median(g.road_limit_kmh_consensus),
          'road_primary_n':int(g.road_primary_match.sum()),'night_n':int(g.night.sum()),
          'speed2025_reference_median':median(g.speed2025_annual_kmh),
          'camera_speed_distance_median':g.camera_speed_distance_m.median(),
          'camera_signal_distance_median':g.camera_signal_distance_m.median(),
          'crosswalk_point50m_plus_n':int(g.crosswalk_point_distance_m.ge(50).sum()),
          'directional_lanes3_plus_n':int(g.road_lanes_direction_consensus.ge(3).sum()),
          'limit50_plus_n':int(g.road_limit_kmh_consensus.ge(50).sum()),
          'compound_three_n':int((g.crosswalk_point_distance_m.ge(50)&g.road_lanes_direction_consensus.ge(3)&g.road_limit_kmh_consensus.ge(50)).sum()),
          'accident_ids_json':json.dumps(g.구분번호.tolist()),
          'interpretation':'50m 이내 점들의 연결군; 연결사슬 전체는 50m 초과 가능; 공식 사고다발지역 아님'})


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--spatial-only-probe',action='store_true');args=parser.parse_args()
    outputs=[DATA/'65_서울_횡단보도외횡단사고_도로환경_결합.csv',DATA/'66_서울_횡단보도외횡단사고_환경별_비교분석.csv']
    if any(p.exists() for p in outputs):raise FileExistsError('Preserve existing outputs; choose next available numbers explicitly')
    a,pts,seoul=accidents();r=roads(seoul)
    crs_alignment_check(a,r)
    candidates,nearest=road_join(a,pts,r)
    road_name_quality(a,r)
    crosswalks(a,pts,r,nearest);cameras(a,pts,seoul)
    if args.spatial_only_probe:
        emit('SPATIAL_PROBE_COMPLETE',{'rows':len(a),'seconds':round(time.monotonic()-START)});return
    speeds,meta=speed_data();join_speeds(a,r,candidates,speeds,meta)
    speed_geometry_quality(a,r)
    out=comparisons(a);clusters(a,pts,out)
    a['distance_interpretation']='직선거리/도로선형 투영거리; 보행 접근·우회거리 아님'
    a['environment_reference']='국가표준 링크 ZIP 2026-11-30; 횡단시설 CSV 2026-03-20/면형 2021 포장; 속도2025; 카메라 기준일 상이'
    a['age_flag_caveat']='45번 고령포함 플래그1331 유지; 공식1330과 2023년1건차 미보정'
    a['road_match_interpretation']='최근접+5m/20m 이내 단일 무방향노드쌍; 원시도로명 불일치 제외; 사고 진행방향 미상; 차로수는 방향별'
    summary=pd.DataFrame(out)
    for p,d in zip(outputs,[a,summary]):
        with p.open('x',encoding='utf-8-sig',newline='') as f:d.to_csv(f,index=False)
    emit('SAVED',[{'file':p.name,'bytes':p.stat().st_size,'rows':len(d)} for p,d in zip(outputs,[a,summary])])
    for section in ['overall_severity','group_numeric','age_group_test','severity_association_test']:
        emit(section,summary[summary.section.eq(section)].dropna(axis=1,how='all').to_dict('records'))
    emit('COMPLETE_SECONDS',round(time.monotonic()-START))


if __name__=='__main__':main()
