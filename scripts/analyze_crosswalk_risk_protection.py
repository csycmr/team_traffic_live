"""Existing-data spatial analysis for crosswalks, TAAS polygons, zones, cameras.

Uses the project's EPSG:5181 polygon/point convention, current 190 zone boundaries,
and the existing 40 repeat-place correspondence. No imports of mutating scripts.
Writes only 60-62; city cohort counts deduplicate points; regional rows may overlap.
"""
from pathlib import Path
from collections import defaultdict
import hashlib
import json
import math
import time

import numpy as np
import pandas as pd
from pyproj import Transformer
import shapely
from shapely.geometry import shape,Point
from shapely.strtree import STRtree

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data'
PATH60=DATA/'60_서울_횡단보도_사고위험_보호구역_공간결합.csv'
PATH61=DATA/'61_서울_사고다발지역_횡단환경_분석.csv'
PATH62=DATA/'62_서울_노인보호구역_안팎_횡단환경_분석.csv'
PROJECT=Transformer.from_crs(4326,5181,always_xy=True)


def encode(value):
    return json.dumps(value,ensure_ascii=False,separators=(',',':'),default=lambda v:int(v) if isinstance(v,np.integer) else float(v) if isinstance(v,np.floating) else str(v))


def hash_file(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def read(prefix,**kwargs):
    return pd.read_csv(next(DATA.glob(prefix+'_*.csv')),**kwargs)


def project(g):return shapely.transform(g,PROJECT.transform,interleaved=False)


def fid(value):
    return str(int(float(value))) if pd.notna(value) and str(value).strip() not in ['','nan'] else ''


def memberships(points,regions):
    """Boundary-inclusive point memberships, no repeated point within one region."""
    hits=STRtree(regions).query(points,predicate='intersects')
    per_point=[[] for _ in range(len(points))];per_region=[[] for _ in range(len(regions))]
    for p,r in zip(*hits):per_point[int(p)].append(int(r));per_region[int(r)].append(int(p))
    return per_point,[np.asarray(sorted(set(v)),dtype=int) for v in per_region]


def main():
    begun=time.monotonic()
    if any(p.exists() for p in [PATH60,PATH61,PATH62]):raise FileExistsError('Preserve existing 60-62 outputs')
    paths=[next(DATA.glob(prefix+'_*.csv')) for prefix in ['03','31','35','40','41','43','54','55']]
    paths.append(DATA/'36_서울_노인보호구역_경찰청_경계.geojson')
    before={p:hash_file(p) for p in paths}
    cw=read('54',dtype=str,keep_default_na=False)
    hot=read('03',dtype={'다발지역FID':str});rep=read('40',dtype=str);severity=read('43',dtype=str)
    allocation=read('41',dtype=str);zone_inventory=read('35',dtype=str)
    cameras=read('31',dtype=str,keep_default_na=False)
    features=json.loads((DATA/'36_서울_노인보호구역_경찰청_경계.geojson').read_text(encoding='utf-8-sig'))['features']
    assert len(cw)==40282 and cw.횡단보도관리번호.is_unique
    assert len(hot)==1554 and hot.다발지역FID.is_unique and len(features)==190
    lon=pd.to_numeric(cw.경도,errors='coerce');lat=pd.to_numeric(cw.위도,errors='coerce')
    point_valid=lon.between(126,128)&lat.between(37,38)
    original_indices=np.flatnonzero(point_valid.to_numpy());v=cw.loc[point_valid].copy().reset_index(drop=True)
    xx,yy=PROJECT.transform(lon[point_valid].to_numpy(),lat[point_valid].to_numpy())
    points=shapely.points(xx,yy)
    invalid_hot=0;hot_geoms=[]
    for raw in hot.다발지역폴리곤:
        if not isinstance(raw,str) or not raw.strip():raise ValueError('Missing hotspot polygon: review existing fallback scale explicitly')
        g=shape(json.loads(raw))
        if not g.is_valid:g=shapely.make_valid(g);invalid_hot+=1
        g=project(g)
        assert not g.is_empty
        hot_geoms.append(g)
    zone_props=[f['properties'] for f in features]
    zone_geoms=[project(shape(f['geometry'])) for f in features]
    assert all(g.is_valid and not g.is_empty for g in zone_geoms)
    zone_buffers=[g.buffer(100) for g in zone_geoms]
    zone_union=shapely.union_all(zone_geoms)
    hp,hr=memberships(points,hot_geoms)
    zp,zr=memberships(points,zone_geoms)
    bp,br=memberships(points,zone_buffers)
    inside_zone=np.array([bool(x) for x in zp])
    adjacent_zone=np.array([bool(x) for x in bp])&~inside_zone
    ring_indices=[r[~inside_zone[r]] for r in br]
    hot_inside=np.array([bool(x) for x in hp])
    latest_indices=set(hot.index[hot.사고연도.eq(2025)])
    latest_inside=np.array([any(h in latest_indices for h in hits) for hits in hp])
    rep_by_fid={fid(r['2025_다발지역FID']):r for _,r in rep.iterrows()}
    assert len(rep_by_fid)==71 and sum(int(r['최근연속확인횟수'])>=3 for r in rep_by_fid.values())==18
    severity_by_fid={fid(r['2025_다발지역FID']):r for _,r in severity.iterrows()}
    latest_streak={i:int(rep_by_fid[str(hot.loc[i,'다발지역FID'])]['최근연속확인횟수']) for i in latest_indices}
    streak=np.array([max((latest_streak.get(h,0) for h in hits),default=0) for hits in hp])
    cumulative=np.array([max((int(rep_by_fid[str(hot.loc[h,'다발지역FID'])]['누적확인횟수']) for h in hits if h in latest_indices),default=0) for hits in hp])
    overlap_zone=[];overlap_area=[]
    ztree=STRtree(zone_geoms)
    for g in hot_geoms:
        overlap_zone.append([int(i) for i in ztree.query(g,predicate='intersects')])
        overlap_area.append(g.intersection(zone_union).area/g.area if g.area else np.nan)
    latest_uncovered={i for i in latest_indices if not overlap_zone[i]}
    repeat_uncovered=np.array([any(i in latest_uncovered and latest_streak[i]>=3 for i in hits) for hits in hp])
    latest_covered=np.array([any(i in latest_indices and bool(overlap_zone[i]) for i in hits) for hits in hp])
    latest_notcovered=np.array([any(i in latest_uncovered for i in hits) for hits in hp])
    # Keep the project's existing inclusion flag; do not treat coincident devices
    # as duplicates or assume a camera's enforcement footprint.
    raw_camera_n=len(cameras)
    cameras=cameras[cameras.집계포함.eq('1')].copy()
    cx=pd.to_numeric(cameras.longitude,errors='coerce');cy=pd.to_numeric(cameras.latitude,errors='coerce')
    cvalid=cx.between(126,128)&cy.between(37,38)
    cameras=cameras[cvalid].reset_index(drop=True);cx=cx[cvalid];cy=cy[cvalid]
    cxx,cyy=PROJECT.transform(cx.to_numpy(),cy.to_numpy());cpoints=shapely.points(cxx,cyy)
    speed=cameras.단속_잠정분류.str.contains('과속|신호',regex=True).to_numpy()
    cp_hot,cr_hot=memberships(cpoints,hot_geoms)
    cp_zone,cr_zone=memberships(cpoints,zone_geoms)
    cp_buffer,cr_buffer=memberships(cpoints,zone_buffers)
    camera_inside_zone=np.array([bool(x) for x in cp_zone]);camera_adjacent=np.array([bool(x) for x in cp_buffer])&~camera_inside_zone
    camera_hot=np.array([bool(x) for x in cp_hot]);camera_latest=np.array([any(h in latest_indices for h in hits) for hits in cp_hot])
    cr_ring=[r[~camera_inside_zone[r]] for r in cr_buffer]
    near_all=[[] for _ in range(len(points))];near_speed=[[] for _ in range(len(points))]
    camera_tree=STRtree(cpoints)
    close=camera_tree.query(points,predicate='dwithin',distance=100)
    for i,j in zip(*close):
        near_all[int(i)].append(int(j))
        if speed[j]:near_speed[int(i)].append(int(j))
    nearest=camera_tree.nearest(points)
    nearest_dist=shapely.distance(points,cpoints[nearest])
    speed_points=cpoints[speed];speed_tree=STRtree(speed_points)
    nearest_speed_dist=shapely.distance(points,speed_points[speed_tree.nearest(points)])
    cam_near=np.array([bool(x) for x in near_speed])
    print('SPATIAL_READY',len(points),len(hot_geoms),len(zone_geoms),len(cameras),'seconds',round(time.monotonic()-begun,1),flush=True)
    v['historical_hotspot_inside']=hot_inside;v['latest2025_hotspot_inside']=latest_inside
    v['latest2025_max_consecutive']=streak;v['latest2025_max_cumulative']=cumulative
    v['repeat3plus_no_zone_polygon_overlap']=repeat_uncovered
    v['known_zone_inside']=inside_zone;v['known_zone_outside100m']=adjacent_zone
    v['known_zone_band']=np.where(inside_zone,'확보경계 내부',np.where(adjacent_zone,'확보경계 밖 100m 이내','확보경계에서 100m 초과'))
    v['camera_speed_signal_within100m']=cam_near
    v['camera_all_100m_count']=[len(x) for x in near_all];v['camera_speed_signal_100m_count']=[len(x) for x in near_speed]
    v['camera_nearest_record_distance_m']=nearest_dist;v['camera_nearest_speed_signal_distance_m']=nearest_speed_dist
    all_indices=np.arange(len(v));all_camera_indices=np.arange(len(cameras))

    def stats(indices,cam_indices=None,area_m2=np.nan):
        camera_available=cam_indices is not None
        idx=np.unique(np.asarray(indices,dtype=int));ci=np.unique(np.asarray(cam_indices if camera_available else [],dtype=int));g=v.iloc[idx]
        n=len(g);out={'crosswalk_n':n,'crosswalk_ids_json':encode(g.횡단보도관리번호.tolist()),'crosswalk_kind_counts_json':encode(g.횡단보도종류.value_counts().to_dict())}
        signal=g.보행신호등_설치상태.eq('설치')
        for label,prefix in [('보행신호등','ped_signal'),('음향신호기','audio'),('고원식횡단보도','raised'),('보행자작동신호기','pushbutton')]:
            st=g[label+'_설치상태'];y=int(st.eq('설치').sum());no=int(st.eq('미설치').sum());u=int(st.eq('미상').sum())
            out.update({prefix+'_yes':y,prefix+'_no':no,prefix+'_unknown':u,prefix+'_pct_all':100*y/n if n else np.nan,
                prefix+'_pct_known':100*y/(y+no) if y+no else np.nan,prefix+'_unknown_pct':100*u/n if n else np.nan})
            if prefix in ['audio','pushbutton']:
                y1=int((st.eq('설치')&signal).sum());u1=int((st.eq('미상')&signal).sum());n1=int(signal.sum())
                out.update({prefix+'_signal_denominator':n1,prefix+'_yes_given_signal':y1,prefix+'_unknown_given_signal':u1,
                            prefix+'_pct_given_signal':100*y1/n1 if n1 else np.nan})
        out['camera_speed_signal_near100m_crosswalk_n']=int(g.camera_speed_signal_within100m.sum())
        out['camera_speed_signal_near100m_crosswalk_pct']=100*g.camera_speed_signal_within100m.mean() if n else np.nan
        out['known_zone_inside_crosswalk_n']=int(g.known_zone_inside.sum())
        out['known_zone_adjacent_crosswalk_n']=int(g.known_zone_outside100m.sum())
        out['camera_record_n']=len(ci);out['camera_speed_signal_record_n']=int(speed[ci].sum())
        out['camera_parking_record_n']=int(cameras.iloc[ci].단속_잠정분류.eq('불법주정차').sum())
        out['camera_other_record_n']=int(cameras.iloc[ci].단속_잠정분류.eq('기타').sum())
        out['camera_record_indices_json']=encode(ci.tolist())
        out['camera_speed_signal_per100_crosswalks']=100*speed[ci].sum()/n if n else np.nan
        out['area_m2']=area_m2;out['camera_speed_signal_per_ha']=speed[ci].sum()/(area_m2/10000) if area_m2>0 else np.nan
        if not camera_available:
            for key in ['camera_record_n','camera_speed_signal_record_n','camera_parking_record_n','camera_other_record_n','camera_speed_signal_per100_crosswalks','camera_speed_signal_per_ha']:out[key]=np.nan
            out['camera_record_indices_json']='null'
        return out

    # Direct standardization to each exposed cohort's composition; common support
    # only. Not a causal model or test of regulatory compliance.
    metrics={
      'ped_signal_pct_all':(np.ones(len(v),bool),v.보행신호등_설치상태.eq('설치').to_numpy()),
      'audio_pct_given_signal':(v.보행신호등_설치상태.eq('설치').to_numpy(),v.음향신호기_설치상태.eq('설치').to_numpy()),
      'raised_pct_known':(v.고원식횡단보도_설치상태.ne('미상').to_numpy(),v.고원식횡단보도_설치상태.eq('설치').to_numpy()),
      'raised_unknown_pct':(np.ones(len(v),bool),v.고원식횡단보도_설치상태.eq('미상').to_numpy()),
      'pushbutton_pct_given_signal':(v.보행신호등_설치상태.eq('설치').to_numpy(),v.보행자작동신호기_설치상태.eq('설치').to_numpy()),
      'camera_speed_signal_near100m_crosswalk_pct':(np.ones(len(v),bool),cam_near)}
    stratum_codes={name:pd.factorize(values,sort=True)[0] for name,values in {
        '같은 자치구':v.시군구명,'같은 횡단보도 종류':v.횡단보도종류,
        '같은 자치구·횡단보도 종류':v.시군구명+'|'+v.횡단보도종류}.items()}
    control_cache={}
    def standardized(indices,control_name,control_mask,strata_name='같은 자치구·횡단보도 종류'):
        ai=np.asarray(indices,dtype=int);codes=stratum_codes[strata_name];nc=int(codes.max())+1;rows=[]
        for metric,(denom,num) in metrics.items():
            cachekey=(control_name,strata_name,metric)
            if cachekey not in control_cache:
                bd=control_mask&denom;bn=bd&num
                control_cache[cachekey]=(np.bincount(codes[bd],minlength=nc),np.bincount(codes[bn],minlength=nc))
            bden,bnum=control_cache[cachekey]
            ad=ai[denom[ai]];an=ai[(denom&num)[ai]]
            aden=np.bincount(codes[ad],minlength=nc);anum=np.bincount(codes[an],minlength=nc)
            support=(aden>0)&(bden>0);total=aden[support].sum()
            actual=100*anum[support].sum()/total if total else np.nan
            expected=100*np.sum(aden[support]*bnum[support]/bden[support])/total if total else np.nan
            rows.append({'metric':metric,'strata':strata_name,'common_strata_n':int(support.sum()),'exposed_denominator':len(ad),
                         'common_support_denominator':int(total),'common_support_pct':100*total/len(ad) if len(ad) else np.nan,
                         'exposed_pct_common':actual,'control_standardized_to_exposed_pct':expected,
                         'difference_pp':actual-expected,'standardization_scope':'observational composition comparison; common support only'})
        return rows

    # 60 retains all input rows, including unlocatable ones as unknown, not outside.
    spatial_rows=[]
    for i in range(len(v)):
        h=hp[i];zh=zp[i];bh=[j for j in bp[i] if not inside_zone[i]]
        spatial_rows.append({'_original_index':int(original_indices[i]),'spatial_coordinate_valid':True,
            'historical_hotspot_inside':bool(hot_inside[i]),'historical_hotspot_record_count':len(h),
            'historical_hotspot_FIDs_json':encode([str(hot.loc[j,'다발지역FID']) for j in h]),
            'historical_selection_years_json':encode(sorted(set(int(hot.loc[j,'사고연도']) for j in h))),
            'historical_distinct_selection_years':len(set(hot.loc[j,'사고연도'] for j in h)),
            'latest2025_hotspot_inside':bool(latest_inside[i]),'latest2025_hotspot_FIDs_json':encode([str(hot.loc[j,'다발지역FID']) for j in h if j in latest_indices]),
            'latest2025_max_consecutive':int(streak[i]),'latest2025_max_cumulative':int(cumulative[i]),
            'repeat3plus_no_known_zone_polygon_overlap':bool(repeat_uncovered[i]),
            'known_zone_inside':bool(inside_zone[i]),'known_zone_outside100m':bool(adjacent_zone[i]),
            'known_zone_band':v.loc[i,'known_zone_band'],'known_zone_ids_inside_json':encode([str(zone_props[j]['관리번호']) for j in zh]),
            'known_zone_ids_adjacent_json':encode([str(zone_props[j]['관리번호']) for j in bh]),
            'known_zone_inside_count':len(zh),'known_zone_adjacent_count':len(bh),
            'camera_all_100m_count':len(near_all[i]),'camera_speed_signal_100m_count':len(near_speed[i]),
            'camera_nearest_record_distance_m':float(nearest_dist[i]),'camera_nearest_speed_signal_distance_m':float(nearest_speed_dist[i]),
            'camera_speed_signal_within100m':bool(cam_near[i])})
    out60=cw.copy();out60['_original_index']=np.arange(len(cw))
    out60=out60.merge(pd.DataFrame(spatial_rows),on='_original_index',how='left',validate='one_to_one').drop(columns='_original_index')
    out60['spatial_coordinate_valid']=out60.spatial_coordinate_valid.eq(True)
    out60.loc[~out60.spatial_coordinate_valid,'known_zone_band']='좌표 미상: 위치 분류 불가'
    out60['zone_coverage_scope']='190개 확보 경계만 분석; 미확보 5곳 주변 보호 여부는 미확정'
    out60['camera_proximity_scope']='100m 물리적 근접; 횡단보도 직접 단속 또는 단속 유효 범위 아님'
    out60['temporal_scope']='사고선정 2012~2025/최근비교2025; 시설2026-03-20; 보호경계·카메라수집2026-12-02'
    print('CROSSWALK_JOINED',len(out60),'seconds',round(time.monotonic()-begun,1),flush=True)
    out61=[];out62=[]
    current_reference=~latest_inside;historic_reference=~hot_inside
    # Region rows retain source accident counts; do not sum overlapping regional
    # counts to estimate unique crashes or victims.
    hot_by_fid=hot.set_index('다발지역FID')
    for i,r in hot.iterrows():
        row={'row_type':'hotspot_record',**r.drop(labels=['다발지역폴리곤']).to_dict()}
        zi=overlap_zone[i];g=hot_geoms[i]
        row.update(zone_polygon_overlap=bool(zi),zone_overlap_fraction=overlap_area[i],
            overlapping_zone_ids_json=encode([str(zone_props[j]['관리번호']) for j in zi]),
            overlapping_zone_names_json=encode([zone_props[j]['시설명'] for j in zi]),
            nearest_known_zone_distance_m=min(g.distance(z) for z in zone_geoms),
            source_damage_scope='source hotspot record counts; not deduplicated across overlapping regions or periods')
        row.update(stats(hr[i],cr_hot[i],g.area))
        if i in latest_indices:
            rp=rep_by_fid[str(r.다발지역FID)]
            row.update(consecutive_selection_count=int(rp['최근연속확인횟수']),cumulative_selection_count=int(rp['누적확인횟수']),
                prior_zone_overlap_40=int(rp['최신보호구역_경계중첩']))
            prior=sorted(set(fid(rp.get(f'{year}_대응FID','')) for year in range(2021,2026))-{''})
            row['matched_2021_2025_FIDs_json']=encode(prior)
            row['repeat_damage_scope']='Selection periods may overlap; never sum accident or casualty counts across matched selections'
            source43=severity_by_fid[str(r.다발지역FID)]
            for col in ['사고건수','사상자수','사망자수','중상자수']:assert int(float(source43[col]))==int(r[col])
            if zi:row['repeated_region_group']='보호경계 중첩'
            else:row['repeated_region_group']='3회이상 연속·확보경계 비중첩' if int(rp['최근연속확인횟수'])>=3 else '확보경계 비중첩'
        for result in standardized(hr[i],'2025외부' if i in latest_indices else '전기간외부',current_reference if i in latest_indices else historic_reference):
            metric=result['metric'];row['matched_'+metric+'_expected_pct']=result['control_standardized_to_exposed_pct'];row['matched_'+metric+'_difference_pp']=result['difference_pp'];row['matched_'+metric+'_common_denominator']=result['common_support_denominator']
        out61.append(row)
    cohorts=[('2012_2025_경계합집합_내부',hot_inside,camera_hot),('2012_2025_경계합집합_외부',~hot_inside,~camera_hot),
             ('2025_경계합집합_내부',latest_inside,camera_latest),('2025_경계합집합_외부',~latest_inside,~camera_latest),
             ('2025_보호경계중첩지역_합집합',latest_covered,np.array([any(h in latest_indices and bool(overlap_zone[h]) for h in hits) for hits in cp_hot])),
             ('2025_확보보호경계비중첩지역_합집합',latest_notcovered,np.array([any(h in latest_uncovered for h in hits) for hits in cp_hot])),
             ('2025_3회이상연속_확보경계비중첩_합집합',repeat_uncovered,np.array([any(h in latest_uncovered and latest_streak[h]>=3 for h in hits) for hits in cp_hot]))]
    for label,n in [('최근연속1회',1),('최근연속2회',2),('최근연속3회이상',3)]:
        mask=(streak==n) if n<3 else (streak>=3)
        c_mask=np.array([max((latest_streak.get(h,0) for h in hits),default=0) for hits in cp_hot]);c_mask=(c_mask==n) if n<3 else (c_mask>=3)
        cohorts.append((label,mask,c_mask))
    for name,mask,c_mask in cohorts:out61.append({'row_type':'deduplicated_cohort','cohort':name,'count_scope':'each crosswalk/camera record once within cohort; cohorts may overlap',**stats(np.flatnonzero(mask),np.flatnonzero(c_mask))})
    for name,A,B in [('전기간 내부 대 외부',hot_inside,~hot_inside),('2025 내부 대 외부',latest_inside,~latest_inside),('2025 3회이상 대 2025외부',streak>=3,~latest_inside),('3회이상·비중첩 대 2025외부',repeat_uncovered,~latest_inside)]:
        for strata in stratum_codes:
            for r in standardized(np.flatnonzero(A),name,B,strata):out61.append({'row_type':'composition_standardized_comparison','comparison':name,**r})
    for grouping,column in [('district','시군구명'),('crosswalk_kind','횡단보도종류')]:
        for value in sorted(v[column].unique()):
            for label,mask in [('2025다발지역내부',latest_inside),('2025다발지역외부',~latest_inside),('전기간내부',hot_inside),('전기간외부',~hot_inside)]:
                ids=np.flatnonzero(mask&v[column].eq(value).to_numpy())
                out61.append({'row_type':grouping+'_cohort','group_value':value,'cohort':label,**stats(ids)})
    for _,r in allocation.iterrows():
        ids=np.flatnonzero(v.시군구명.eq(r.자치구명));sub=v.iloc[ids]
        out61.append({'row_type':'district_risk_allocation_context',**r.to_dict(),**stats(ids),
                      'crosswalks_latest_hotspot_n':int(sub.latest2025_hotspot_inside.sum()),
                      'crosswalks_repeat3plus_n':int(sub.latest2025_max_consecutive.ge(3).sum()),
                      'crosswalks_known_zone_inside_n':int(sub.known_zone_inside.sum())})
    # Zone-specific pairs: adjacent band excludes the interiors of ALL known zones.
    pair_rows=[]
    for i,props in enumerate(zone_props):
        common={'row_type':'zone_band','zone_id':str(props['관리번호']),'시설명':props['시설명'],'자치구코드':str(props['자치구코드']),
            'facility_id':props.get('시설ID',''),'zone_scope':'only 190 known boundaries; adjacent excludes all zone interiors',
            'zone_collection_date':props.get('수집일','2026-12-02')}
        hot_hits=[j for j,g in enumerate(hot_geoms) if g.intersects(zone_geoms[i])]
        latest_hits=[j for j in hot_hits if j in latest_indices]
        common['hotspot_2025_FIDs_json']=encode([str(hot.loc[j,'다발지역FID']) for j in latest_hits])
        common['hotspot_2025_polygon_overlap_count']=len(latest_hits)
        common['repeat3plus_2025_polygon_overlap_count']=sum(latest_streak[j]>=3 for j in latest_hits)
        key=str(props['관리번호'])
        inside=stats(zr[i],cr_zone[i],zone_geoms[i].area)
        ring_geom=zone_buffers[i].difference(zone_union)
        adjacent=stats(ring_indices[i],cr_ring[i],ring_geom.area)
        adjacent['within100m_but_other_zone_inside_crosswalk_n']=int(np.isin(br[i],np.flatnonzero(inside_zone)).sum())-len(zr[i])
        out62.extend([{**common,'band':'확보경계 내부',**inside},{**common,'band':'경계 밖100m·다른보호경계내부제외',**adjacent}])
        pair_rows.append({'zone_id':key,'시설명':props['시설명'],**{'inside_'+k:val for k,val in inside.items()},**{'adjacent_'+k:val for k,val in adjacent.items()}})
    zone_cohorts=[('확보경계 내부',inside_zone,camera_inside_zone),('확보경계 밖100m·내부우선',adjacent_zone,camera_adjacent),('확보경계100m밖·전체보호여부미확정',~(inside_zone|adjacent_zone),~(camera_inside_zone|camera_adjacent))]
    for name,mask,cm in zone_cohorts:out62.append({'row_type':'deduplicated_cohort','band':name,'count_scope':'each crosswalk and included camera once',**stats(np.flatnonzero(mask),np.flatnonzero(cm))})
    for strata in stratum_codes:
        for r in standardized(np.flatnonzero(inside_zone),'보호경계 인접외부',adjacent_zone,strata):out62.append({'row_type':'composition_standardized_comparison','comparison':'보호경계 내부 대 인접외부',**r})
    paired=pd.DataFrame(pair_rows)
    for metric in metrics:
        ok=paired['inside_'+metric].notna()&paired['adjacent_'+metric].notna()
        diff=paired.loc[ok,'inside_'+metric]-paired.loc[ok,'adjacent_'+metric]
        out62.append({'row_type':'equal_zone_paired_comparison','metric':metric,'paired_zone_n':int(ok.sum()),
            'inside_equal_zone_mean_pct':paired.loc[ok,'inside_'+metric].mean(),'adjacent_equal_zone_mean_pct':paired.loc[ok,'adjacent_'+metric].mean(),
            'paired_mean_difference_pp':diff.mean(),'paired_median_difference_pp':diff.median(),
            'inside_higher_zone_n':int((diff>1e-9).sum()),'inside_lower_zone_n':int((diff<-1e-9).sum()),'same_zone_n':int((diff.abs()<=1e-9).sum()),
            'small_denominator_scope':'each available pair weighted equally; many zone denominators are small'})
    missing_zones=zone_inventory[~zone_inventory['관리번호'].isin([str(p['관리번호']) for p in zone_props])]
    out62.append({'row_type':'coverage_scope','known_zone_n':190,'inventory_zone_n':len(zone_inventory),'unavailable_boundary_zone_n':len(missing_zones),
        'unavailable_boundary_zone_names_json':encode(missing_zones.시설명.tolist()),'unlocatable_crosswalk_n':int((~point_valid).sum()),
        'unprotected_interpretation':'outside known boundaries is not proof of absence of protection around the five missing boundaries'})
    out61=pd.DataFrame(out61);out62=pd.DataFrame(out62)
    for frame in [out61,out62]:
        frame['temporal_scope']='hotspots 2012-2025 (threshold changed 2021), current facilities 2026-03-20, zone/camera collection 2026-12-02'
        frame['camera_scope']='existing included records; physical placement/proximity, not direct crosswalk enforcement'
        frame['zone_coverage_scope']='190 known boundaries; five unavailable boundaries not classified as absence of protection'
    assert len(out60)==40282 and out60.횡단보도관리번호.is_unique
    assert len(out61[out61.row_type.eq('hotspot_record')])==1554
    assert len(out62[out62.row_type.eq('zone_band')])==380
    assert inside_zone.sum()+adjacent_zone.sum()+(~(inside_zone|adjacent_zone)).sum()==len(v)
    assert before=={p:hash_file(p) for p in paths}
    out60.to_csv(PATH60,index=False,encoding='utf-8-sig',mode='x')
    out61.to_csv(PATH61,index=False,encoding='utf-8-sig',mode='x')
    out62.to_csv(PATH62,index=False,encoding='utf-8-sig',mode='x')
    print('SAVED',len(out60),len(out61),len(out62),'SECONDS',round(time.monotonic()-begun,1),flush=True)
    print('SCOPE',encode({'historical_year_counts':hot.사고연도.value_counts().sort_index().to_dict(),'hotspot_geometry_repair_n':invalid_hot,
        'unlocatable_crosswalks':int((~point_valid).sum()),'camera_raw':raw_camera_n,'camera_included_valid':len(cameras),'camera_speed_signal':int(speed.sum()),
        'latest_region_overlap_n':sum(bool(overlap_zone[i]) for i in latest_indices),'repeat3plus_region_n':sum(latest_streak[i]>=3 for i in latest_indices),
        'repeat3plus_no_overlap_n':sum(latest_streak[i]>=3 and not overlap_zone[i] for i in latest_indices)}),flush=True)
    cols=['cohort','crosswalk_n','ped_signal_pct_all','audio_signal_denominator','audio_pct_given_signal','raised_pct_all','raised_unknown_pct','raised_pct_known','pushbutton_pct_given_signal','camera_speed_signal_record_n','camera_speed_signal_near100m_crosswalk_pct']
    print('HOTSPOT_COHORTS',out61[out61.row_type.eq('deduplicated_cohort')][cols].to_json(orient='records',force_ascii=False),flush=True)
    print('HOTSPOT_STANDARDIZED',out61[out61.row_type.eq('composition_standardized_comparison')&out61.strata.eq('같은 자치구·횡단보도 종류')][['comparison','metric','common_support_denominator','exposed_pct_common','control_standardized_to_exposed_pct','difference_pp']].to_json(orient='records',force_ascii=False),flush=True)
    print('ZONE_COHORTS',out62[out62.row_type.eq('deduplicated_cohort')][['band']+cols[1:]].to_json(orient='records',force_ascii=False),flush=True)
    print('ZONE_PAIRED',out62[out62.row_type.eq('equal_zone_paired_comparison')][['metric','paired_zone_n','inside_equal_zone_mean_pct','adjacent_equal_zone_mean_pct','paired_mean_difference_pp','paired_median_difference_pp','inside_higher_zone_n','inside_lower_zone_n','same_zone_n']].to_json(orient='records',force_ascii=False),flush=True)


if __name__=='__main__':main()
