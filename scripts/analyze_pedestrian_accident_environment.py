"""All 2022-2025 pedestrian cases; existing local sources only, no incidence rates.

Reuses the 65/66 analysis' road, crosswalk, camera and speed matching unchanged.
Current protection boundaries do not establish historical designation or effects.
Only 67/68 are written; source rows, uncertain matches and age flags are retained.
"""
from collections import Counter, defaultdict
import json
import time

import numpy as np
import pandas as pd
import shapely
from shapely.geometry import shape
from shapely.strtree import STRtree
from pyproj import Transformer
from scipy import stats
from scipy.spatial import cKDTree

import analyze_crossing_accident_environment as base
from analyze_crosswalk_risk_protection import memberships

DATA, RAW = base.DATA, base.RAW
MISSING_BUMP_DISTRICTS = {'도봉구','동작구','마포구','성동구','종로구'}


def encode(value):
    return json.dumps(value, ensure_ascii=False, default=lambda v:v.item() if isinstance(v,np.generic) else str(v))


def load_accidents():
    a=base.read('45');records=[]
    fields=['acdnt_no','x_crdnt','y_crdnt','acdnt_pos','route_nm','road_div','road_no',
            'occrrnc_time_code','dfk_dc','legaldong_code','hhdgw_at','road_stle_code',
            'road_stle_dc','acdnt_code','acdnt_dc']
    for year in range(2022,2026):
        p=RAW/'accidents'/f'TAAS_서울_보행자사고_전체연령_{year}_조회20261211.query.json'
        d=json.loads(p.read_text(encoding='utf-8-sig'))
        for r in d['official_response']['resultValue']['accidentInfoList']:
            records.append({'구분번호':str(r['serial_no']),'사고연도':str(year),
                            **{'TAAS_'+c:r.get(c) for c in fields}})
    a=a.merge(pd.DataFrame(records),on=['사고연도','구분번호'],how='left',validate='one_to_one')
    assert len(a)==30833 and a.TAAS_acdnt_no.notna().all() and a.구분번호.is_unique
    a['elderly_flag']=a.고령보행사고_포함.eq('1')
    a['severe_accident']=(pd.to_numeric(a.사망자수)+pd.to_numeric(a.중상자수))>0
    a['fatal_accident']=pd.to_numeric(a.사망자수)>0
    a['night']=a.주야.eq('야간');a['accident_year']=pd.to_numeric(a.사고연도)
    # Previously verified official query membership, not a complement defining 'inside'.
    outside=base.read('65')
    a['official_outside_crossing_query']=a.구분번호.isin(set(outside.구분번호))
    a['official_intersection_crosswalk_form']=a.TAAS_road_stle_dc.eq('교차로 - 교차로횡단보도내')
    assert a.elderly_flag.sum()==7842 and a.official_outside_crossing_query.sum()==4001
    tx=Transformer.from_crs(5179,5186,always_xy=True)
    x,y=tx.transform(pd.to_numeric(a.TAAS_x_crdnt),pd.to_numeric(a.TAAS_y_crdnt))
    pts=shapely.points(x,y);a['x_5186']=x;a['y_5186']=y
    a['accident_longitude'],a['accident_latitude']=Transformer.from_crs(5186,4326,always_xy=True).transform(x,y)
    geo=json.loads((DATA/'08_서울_자치구_경계.geojson').read_text(encoding='utf-8-sig'))
    geoms=np.array([base.projected(shape(f['geometry'])) for f in geo['features']],dtype=object)
    names=[f['properties']['자치구명'] for f in geo['features']]
    hits,_=memberships(pts,geoms)
    a['coordinate_district_hits']=[';'.join(names[j] for j in h) for h in hits]
    a['coordinate_district_matches']=[a.iloc[i].자치구명 in [names[j] for j in h] for i,h in enumerate(hits)]
    union=shapely.union_all(geoms)
    a['coordinate_distance_to_seoul_m']=shapely.distance(pts,union)
    a['coordinate_valid_seoul100m']=np.isfinite(x)&np.isfinite(y)&a.coordinate_distance_to_seoul_m.le(100)
    base.emit('POPULATION',{'n':len(a),'elderly':int(a.elderly_flag.sum()),
              'outside_query':int(a.official_outside_crossing_query.sum()),
              'intersection_crosswalk_form':int(a.official_intersection_crosswalk_form.sum()),
              'both_official_conditions':int((a.official_outside_crossing_query&a.official_intersection_crosswalk_form).sum())})
    return a,pts,union,geoms,names


def protection(a,pts):
    features=json.loads((DATA/'36_서울_노인보호구역_경찰청_경계.geojson').read_text(encoding='utf-8-sig'))['features']
    z=pd.DataFrame([f['properties'] for f in features]).fillna('')
    gs=np.array([base.projected(shape(f['geometry'])) for f in features],dtype=object)
    assert len(gs)==190 and all(shapely.is_valid(gs))
    union=shapely.union_all(gs);hits,regions=memberships(pts,gs)
    dist=shapely.distance(pts,union);a['zone_current_boundary_distance_m']=dist
    a['zone_current_inside']=[bool(h) for h in hits]
    a['zone_current_band']=np.select([a.zone_current_inside,dist<=50,dist<=100],
           ['확보경계내부','확보경계외부0-50m','확보경계외부50-100m'],default='확보경계100m밖')
    ni=STRtree(gs).nearest(pts)
    a['nearest_zone_id']=z.iloc[ni]['관리번호'].astype(str).to_numpy()
    a['nearest_zone_name']=z.iloc[ni]['시설명'].to_numpy()
    a['zone_current_ids_json']=[encode(z.iloc[h]['관리번호'].astype(str).tolist()) for h in hits]
    a['zone_inventory_years_json']=[encode(z.iloc[h]['지정연도_기존명단'].tolist()) for h in hits]
    timing=[]
    for i,h in enumerate(hits):
        years=pd.to_numeric(z.iloc[h]['지정연도_기존명단'],errors='coerce').dropna()
        yr=a.iloc[i].accident_year
        timing.append('확보경계외부·지정여부미확정' if not h else
            '기존명단연도상선행·과거경계미확인' if (years<yr).any() else
            '동년·지정일자미확인' if (years==yr).any() else
            '명단연도상사고후지정·과거경계미확인' if len(years)==len(h) else '명단지정연도미상포함')
    a['zone_designation_timing_reference']=timing
    inv=base.read('35');missing=inv[~inv.관리번호.isin(set(z.관리번호.astype(str)))]
    assert len(missing)==5
    mx,my=base.TX.transform(pd.to_numeric(missing.시설경도),pd.to_numeric(missing.시설위도))
    mp=shapely.points(mx,my);ix=STRtree(mp).nearest(pts)
    a['missing_boundary_zone_point_distance_m']=shapely.distance(pts,mp[ix])
    a['missing_boundary_zone_point_within100m']=a.missing_boundary_zone_point_distance_m.le(100)
    a['zone_boundary_coverage_caveat']='195곳 중 190곳 현재경계; 외부는 비보호 확정 아님; 5곳 시설점 근접도는 경계 대체 아님'
    base.emit('ZONES',{'bands':a.zone_current_band.value_counts().to_dict(),
                       'inventory_year_timing':dict(Counter(timing))})
    return union,z,gs,regions


def hotspots(a,pts):
    hot=base.read('03');rep=base.read('40')
    h=hot[hot.다발지역FID.isin(set(rep['2025_다발지역FID']))].copy()
    h=h.merge(rep[['2025_다발지역FID','최근연속확인횟수','누적확인횟수']],
       left_on='다발지역FID',right_on='2025_다발지역FID',validate='one_to_one').reset_index(drop=True)
    gs=np.array([base.projected(shape(json.loads(s))) for s in h.다발지역폴리곤],dtype=object)
    hits,regions=memberships(pts,gs)
    a['official_2025_hotspot_FIDs_json']=[encode(h.iloc[ix].다발지역FID.tolist()) for ix in hits]
    a['official_2025_hotspot_inside']=[bool(ix) for ix in hits]
    a['official_hotspot_max_recent_streak']=[max([int(h.iloc[j].최근연속확인횟수) for j in ix],default=0) for ix in hits]
    a['official_repeat3_hotspot_inside']=a.official_hotspot_max_recent_streak.ge(3)
    base.emit('HOTSPOTS',{'latest_regions':len(h),'repeat3_regions':int(pd.to_numeric(h.최근연속확인횟수).ge(3).sum()),
                          'unique_accidents_inside':int(a.official_2025_hotspot_inside.sum())})
    return h,gs,regions


def bump_road_matches(b,points,r):
    geoms=r.geometry.to_numpy();tree=STRtree(geoms);ni=tree.nearest(points)
    distance=shapely.distance(points,geoms[ni]);corridors=[];status=[]
    for i,p in enumerate(points):
        if distance[i]>20:
            corridors.append('');status.append('도로20m초과');continue
        ix=tree.query(p,predicate='dwithin',distance=min(20,float(distance[i])+5))
        cs=r.iloc[ix]
        if cs.corridor.nunique()!=1:
            corridors.append('');status.append('복수도로구간');continue
        raw=base.normname(b.iloc[i].ROAD_NM)
        gu=base.normname(b.iloc[i].SGG_NM)
        if raw.startswith(gu):raw=raw[len(gu):]
        names=set(base.normname(v) for v in cs.ROAD_NAME)
        if raw and raw not in ['미상','기타','-'] and raw not in names:
            corridors.append('');status.append('도로명불일치');continue
        corridors.append(str(r.iloc[ni[i]].corridor));status.append('단일구간·도로명무충돌')
    b['road_match_status']=status;b['corridor']=corridors
    return ni


def bumps(a,pts,seoul,district_geoms,district_names,r):
    source=RAW/'safety_facilities/서울_과속방지턱정보_API_20261211.csv'
    b=pd.read_csv(source,dtype=str,keep_default_na=False)
    lon=pd.to_numeric(b.WGS84_LOT,errors='coerce');lat=pd.to_numeric(b.WGS84_LAT,errors='coerce')
    degree=lon.between(126,128)&lat.between(37,38)
    x,y=base.TX.transform(lon.to_numpy(),lat.to_numpy());bp=shapely.points(x,y)
    citydist=shapely.distance(bp,seoul)
    hits,_=memberships(bp,district_geoms)
    own=[any(district_names[j]==b.iloc[i].SGG_NM for j in h) for i,h in enumerate(hits)]
    # A claimed district may be wrong: keep only points in that district or <=50m
    # from its boundary. This flags positional/source conflicts without moving points.
    gugeo=dict(zip(district_names,district_geoms));own_dist=[]
    for i,p in enumerate(bp):
        g=gugeo.get(b.iloc[i].SGG_NM)
        own_dist.append(p.distance(g) if g is not None else np.inf)
    valid=degree&(citydist<=100)&(np.asarray(own_dist)<=50)
    b['coordinate_valid']=valid
    quality={'source_n':len(b),'degree_range_valid_n':int(degree.sum()),'city100m_n':int((degree&(citydist<=100)).sum()),
             'claimed_district_50m_valid_n':int(valid.sum()),'source_types':b.SPDMDB_SHP_SE.value_counts().to_dict(),
             'excluded_coordinate_by_district':b.loc[~valid,'SGG_NM'].value_counts().to_dict(),
             'source_districts_n':b.SGG_NM.nunique(),'installation_year_missing_n':int(b.SPDMDB_INSTL_YR.eq('').sum())}
    b=b[valid].reset_index(drop=True);bp=bp[np.asarray(valid)]
    b['facility_category']=np.select([b.SPDMDB_SHP_SE.isin(['원호형','사다리꼴']),b.SPDMDB_SHP_SE.eq('가상형')],
                                   ['보고형태상물리적','가상형'],default='기타·미확정')
    bump_road_matches(b,bp,r)
    a['bump_source_district_covered']=~a.자치구명.isin(MISSING_BUMP_DISTRICTS)
    a['bump_coverage_status']=np.where(a.bump_source_district_covered,'해당구자료제공·완전성미확정','해당구미제공·미설치아님')
    for label,category in [('physical','보고형태상물리적'),('virtual','가상형')]:
        take=b.facility_category.eq(category).to_numpy();sub=b[take].reset_index(drop=True);ps=bp[take]
        ix=STRtree(ps).nearest(pts);dist=shapely.distance(pts,ps[ix])
        prefix='bump_'+label
        a[prefix+'_observed_distance_m']=dist
        a[prefix+'_distance_m']=np.where(a.bump_source_district_covered,dist,np.nan)
        for c in ['MNG_NO','SPDMDB_SHP_SE','SPDMDB_INSTL_YR','DAT_CRTR_YMD','ROAD_NM','SGG_NM']:
            a[prefix+'_'+c]=sub.iloc[ix][c].to_numpy()
        year=pd.to_numeric(a[prefix+'_SPDMDB_INSTL_YR'],errors='coerce')
        a[prefix+'_installation_timing']=np.select([year.isna(),year<a.accident_year,year==a.accident_year],
             ['설치연도미상','보고연도상선행·존재확정아님','사고동년·선후미상'],default='보고연도상사고후')
        groups=defaultdict(list)
        for j,k in enumerate(sub.corridor):
            if k:groups[k].append(j)
        sd=[];sid=[]
        for i,p in enumerate(pts):
            js=groups.get(str(a.iloc[i].nearest_corridor_key),[]) if a.iloc[i].road_primary_match and a.iloc[i].bump_source_district_covered else []
            if not js:sd.append(np.nan);sid.append('');continue
            ds=shapely.distance(p,ps[js]);j=js[int(np.argmin(ds))]
            sd.append(float(min(ds)));sid.append(sub.iloc[j].MNG_NO)
        a[prefix+'_same_corridor_distance_m']=sd;a[prefix+'_same_corridor_MNG_NO']=sid
        quality[label]={'valid_coordinate_n':len(sub),'road_matches':sub.road_match_status.value_counts().to_dict(),
              'accidents_same_corridor_n':int(pd.Series(sd).notna().sum())}
    a['bump_distance_interpretation']='확보된 유효좌표 시설까지 직선거리; 5구 미제공; 기타형 제외; 도로연결 별도; 예방효과 아님'
    base.emit('BUMPS',quality)
    return quality


def group_summary(g,section,**kw):
    return {'section':section,**kw,'population_n':len(g),'elderly_n':int(g.elderly_flag.sum()),
       'severe_n':int(g.severe_accident.sum()),'severe_pct':100*g.severe_accident.mean() if len(g) else np.nan,
       'fatal_n':int(g.fatal_accident.sum()),'fatal_pct':100*g.fatal_accident.mean() if len(g) else np.nan,
       'death_persons':int(pd.to_numeric(g.사망자수).sum()),'seriously_injured_persons':int(pd.to_numeric(g.중상자수).sum())}


def groups(a):
    return [('전체',a),('고령포함',a[a.elderly_flag]),('나머지',a[~a.elderly_flag])]


def extended_comparisons(a,z,zregions,h,hregions,quality):
    out=base.comparisons(a)
    for row in out:row['scope']='전체보행사고'
    # Preserve previously published 4001 results rather than refit/select that sample.
    previous=pd.read_csv(next(DATA.glob('66_*.csv')))
    use=previous.section.isin(['overall_severity','group_numeric','adjusted_severity_logistic','age_group_test'])
    for row in previous[use].to_dict('records'):
        row['scope']='기존4001건·66번보존값';out.append(row)
    old=base.read('65')[['구분번호','road_primary_match']]
    check=a[a.official_outside_crossing_query].merge(old,on='구분번호',suffixes=('','_65'),validate='one_to_one')
    changed=check.road_primary_match.ne(check.road_primary_match_65.eq('True'))
    out.append({'section':'previous_4001_comparability','population_n':len(check),'count':int(changed.sum()),
       'details_json':encode(check.loc[changed,['구분번호','TAAS_route_nm','road_name_match_status']].to_dict('records')),
       'interpretation':'좌표·최근접 링크 동일; 현재 재사용 함수는 빈 원시도로명을 불일치가 아닌 정보부족으로 표시. 기존65/66값 보존; 임계거리 변경 없음'})
    numeric=base.PRIMARY+['crosswalk_polygon_distance_m','same_link_crossing_polygon_distance_m',
        'same_link_crossing_projected_along_m','same_link_bracketing_polygon_spacing_m',
        'bump_physical_distance_m','bump_virtual_distance_m','bump_physical_same_corridor_distance_m']
    for group,g in groups(a):
        out.append(group_summary(g,'population',group=group,scope='전체보행사고'))
        for variable in numeric:
            sub=g[g.accident_year.eq(2025)] if variable.startswith('speed2025') else g
            out.append({'section':'numeric_all_groups','group':group,'variable':variable,
                'population_n':len(sub),**base.describe(sub[variable]),'scope':'전체보행사고'})
        for variable in ['사고유형_소분류','도로형태','zone_current_band','zone_designation_timing_reference',
                         'official_outside_crossing_query','official_intersection_crosswalk_form','bump_coverage_status']:
            for label,sub in g.groupby(variable,dropna=False):
                out.append(group_summary(sub,'category_severity',group=group,variable=variable,category=str(label),
                       scope='전체보행사고',category_pct=100*len(sub)/len(g)))
        for district,sub in g.groupby('자치구명'):
            for band,ss in sub.groupby('zone_current_band'):
                out.append(group_summary(ss,'district_zone',group=group,district=district,category=band))
    for (outside,inside),g in a.groupby(['official_outside_crossing_query','official_intersection_crosswalk_form']):
        out.append(group_summary(g,'official_conditions_overlap',outside_query=outside,intersection_crosswalk_form=inside))
    for label,sub in [('공식횡단보도외횡단중조회',a[a.official_outside_crossing_query]),
                      ('공식도로형태_교차로횡단보도내',a[a.official_intersection_crosswalk_form]),
                      ('기타공식분류',a[~a.official_outside_crossing_query&~a.official_intersection_crosswalk_form])]:
        for group,g in groups(sub):
            out.append(group_summary(g,'official_cohort_severity',scope=label,group=group))
            for variable in numeric:
                gg=g[g.accident_year.eq(2025)] if variable.startswith('speed2025') else g
                out.append({'section':'official_cohort_numeric','scope':label,'group':group,'variable':variable,
                            'population_n':len(gg),**base.describe(gg[variable])})
            band=pd.cut(g.road_limit_kmh_consensus,[-np.inf,40,60,np.inf],right=False).astype(str)
            for cat,ss in g.groupby(band):
                out.append(group_summary(ss,'official_cohort_limit_severity',scope=label,group=group,category=cat))
    tests=[]
    for variable in ['bump_physical_distance_m','bump_virtual_distance_m','bump_physical_same_corridor_distance_m']:
        for group,g in groups(a):
            if group=='전체':continue
            for band,sub in g.groupby(pd.cut(g[variable],[-np.inf,50,100,300,np.inf],right=False).astype(str)):
                out.append(group_summary(sub,'bump_distance_severity',group=group,variable=variable,category=band))
            x=g.loc[g.severe_accident,variable].dropna();y=g.loc[~g.severe_accident,variable].dropna()
            if min(len(x),len(y))>=20:
                u,p=stats.mannwhitneyu(x,y)
                tests.append({'section':'bump_severity_tests','group':group,'variable':variable,
                   'severe_valid_n':len(x),'nonsevere_valid_n':len(y),'severe_median':x.median(),
                   'nonsevere_median':y.median(),'p_value':p,'effect_name':'rank_biserial_severe_minus_nonsevere',
                   'effect':2*u/(len(x)*len(y))-1,'test':'Mann-Whitney U; 확보시설 근접도 탐색'})
    base.holm(tests);out+=tests
    for i,ix in enumerate(zregions):
        for group,g in groups(a.iloc[ix]):
            out.append(group_summary(g,'current_zone_cases',group=group,zone_id=str(z.iloc[i].관리번호),
                         location=z.iloc[i].시설명,inventory_designation_year=z.iloc[i]['지정연도_기존명단']))
    for i,ix in enumerate(hregions):
        for group,g in groups(a.iloc[ix]):
            out.append(group_summary(g,'official_hotspot_cases',group=group,hotspot_fid=h.iloc[i].다발지역FID,
                district=h.iloc[i].자치구명,location=h.iloc[i].지점명,
                recent_streak=h.iloc[i].최근연속확인횟수,current_zone_inside_n=int(g.zone_current_inside.sum()),
                current_zone_within100m_n=int(g.zone_current_boundary_distance_m.le(100).sum())))
    for col in ['coordinate_valid_seoul100m','road_primary_match','road_geometric_unique_match',
       'road_lanes_direction_consensus','road_limit_kmh_consensus','same_link_crossing_polygon_distance_m',
       'speed2025_annual_kmh','bump_physical_distance_m','bump_physical_same_corridor_distance_m']:
        for group,g in groups(a):
            sub=g[g.accident_year.eq(2025)] if col.startswith('speed2025') else g
            valid=int(sub[col].sum()) if sub[col].dtype==bool else int(sub[col].notna().sum())
            out.append({'section':'matching_coverage','group':group,'variable':col,'population_n':len(sub),
                       'valid_n':valid,'pct':100*valid/len(sub)})
    out.append({'section':'source_quality','variable':'speed_bumps','details_json':encode(quality)})
    return out


def repeat_places(a,pts,zoneunion,hgeoms,out):
    """Fixed radius, no transitive chains; cases are not exposure denominators."""
    xy=np.c_[a.x_5186,a.y_5186];tree=cKDTree(xy)
    neighbors=tree.query_ball_point(xy,50)
    elder=a.elderly_flag.to_numpy();severe=a.severe_accident.to_numpy();years=a.accident_year.to_numpy()
    candidates=[]
    for i,ix in enumerate(neighbors):
        ix=np.asarray(ix,dtype=int)
        if len(ix)>=5 and elder[ix].sum()>=3 and len(np.unique(years[ix]))>=2:
            candidates.append((int((elder[ix]&severe[ix]).sum()),int(elder[ix].sum()),len(ix),i,ix))
    candidates.sort(key=lambda v:(-v[0],-v[1],-v[2],v[3]))
    centers=[];a['repeat_radius50m_site']=''
    for _,_,_,i,ix in candidates:
        if centers and np.min(np.linalg.norm(xy[centers]-xy[i],axis=1))<=100:continue
        centers.append(i);site=f'R{len(centers):04d}';a.loc[ix,'repeat_radius50m_site']=site
        g=a.iloc[ix];e=g[g.elderly_flag];circle=pts[i].buffer(50)
        row=group_summary(g,'repeat_fixed_radius50m',location_group=site,
             location=a.iloc[i].TAAS_acdnt_pos,district=a.iloc[i].자치구명,
             center_accident_id=a.iloc[i].구분번호,longitude=a.iloc[i].accident_longitude,latitude=a.iloc[i].accident_latitude,
             road_name=a.iloc[i].nearest_ROAD_NAME,years_n=g.accident_year.nunique(),
             elderly_severe_n=int(e.severe_accident.sum()),elderly_fatal_n=int(e.fatal_accident.sum()),
             elderly_current_zone_inside_n=int(e.zone_current_inside.sum()),
             radius_intersects_current_zone=circle.intersects(zoneunion),
             official_repeat3_accident_n=int(g.official_repeat3_hotspot_inside.sum()),
             official_latest_hotspot_accident_n=int(g.official_2025_hotspot_inside.sum()),
             missing_boundary_zone_point_distance_m=float(g.missing_boundary_zone_point_distance_m.min()),
             outside_query_n=int(g.official_outside_crossing_query.sum()),
             intersection_crosswalk_form_n=int(g.official_intersection_crosswalk_form.sum()),
             accident_ids_json=encode(g.구분번호.tolist()),
             interpretation='사고점 중심 고정반경50m; 100m초과 중심간격; 사례수 탐색·공식 다발지역/사고율 아님')
        for col in ['crosswalk_point_distance_m','road_lanes_direction_consensus','road_limit_kmh_consensus',
                    'camera_speed_distance_m','camera_signal_distance_m','bump_physical_distance_m']:
            row[col+'_median']=base.median(g[col]);row[col+'_valid_n']=int(g[col].notna().sum())
        out.append(row)
    base.emit('REPEAT_FIXED_RADIUS',{'selected_nonoverlapping_circles':len(centers)})


def type_environment_summaries(a):
    """Describe the distance/severity reversal without treating distance as causal.

    All supplied official accident subtypes are retained, including small cells.
    The extra fixed model adds subtype indicators to the original model; it is
    a sensitivity check, not an exposure or accident occurrence model.
    """
    out=[]
    variables=['crosswalk_point_distance_m','crosswalk_polygon_distance_m',
       'same_link_crossing_polygon_distance_m','road_lanes_direction_consensus',
       'road_limit_kmh_consensus','speed2025_annual_kmh','camera_speed_distance_m',
       'camera_signal_distance_m','bump_physical_distance_m']
    for category,sub in a.groupby('사고유형_소분류'):
        for group,g in groups(sub):
            for severe,gg in g.groupby('severe_accident'):
                for variable in variables:
                    data=gg[gg.accident_year.eq(2025)] if variable.startswith('speed2025') else gg
                    out.append({'section':'type_severity_environment','category':category,'group':group,
                       'severe_accident':bool(severe),'variable':variable,'population_n':len(data),
                       **base.describe(data[variable])})
    g=a[a.road_lanes_direction_consensus.notna()&a.road_limit_kmh_consensus.notna()].copy()
    dummy=pd.get_dummies(g.사고유형_소분류,dtype=float)
    reference='기타';dummy=dummy.drop(columns=reference)
    names=['intercept','elderly_flag','night','directional_lanes_per1','limit_per10kmh',
           'log2_1plus_crosswalk_distance','year2023','year2024','year2025']+['type_'+c for c in dummy]
    x=np.c_[np.ones(len(g)),g.elderly_flag.astype(float),g.night.astype(float),
       g.road_lanes_direction_consensus,g.road_limit_kmh_consensus/10,
       np.log2(1+g.crosswalk_point_distance_m),g.accident_year.eq(2023).astype(float),
       g.accident_year.eq(2024).astype(float),g.accident_year.eq(2025).astype(float),dummy.to_numpy()]
    y=g.severe_accident.to_numpy(float);beta=np.zeros(x.shape[1])
    for iteration in range(50):
        p=base.expit(x@beta);step=np.linalg.solve(x.T@((p*(1-p))[:,None]*x),x.T@(y-p));beta+=step
        if max(abs(step))<1e-9:break
    else:raise ValueError('Subtype sensitivity did not converge')
    p=base.expit(x@beta);assert max(abs(x.T@(y-p)))<1e-5
    bread=np.linalg.inv(x.T@((p*(1-p))[:,None]*x))
    labels,clusters=pd.factorize(g.nearest_corridor_key);score=np.zeros((len(clusters),x.shape[1]))
    np.add.at(score,labels,x*(y-p)[:,None])
    factor=len(clusters)/(len(clusters)-1)*(len(g)-1)/(len(g)-x.shape[1])
    se=np.sqrt(np.diag(bread@(score.T@score)@bread*factor));rows=[]
    for j,name in enumerate(names):
        rows.append({'section':'adjusted_severity_type_sensitivity','variable':name,
          'population_n':len(g),'road_cluster_n':len(clusters),'effect_name':'adjusted_odds_ratio',
          'effect':np.exp(beta[j]),'effect_ci_low':np.exp(beta[j]-1.96*se[j]),
          'effect_ci_high':np.exp(beta[j]+1.96*se[j]),'p_value':2*stats.norm.sf(abs(beta[j]/se[j])),
          'interpretation':'기존 고정모형+공식 사고유형 소분류; 기타 참조; 도로구간 군집강건 표준오차; 사례내 연관'})
    base.holm(rows[1:6]);out+=rows
    return out


def main():
    started=time.monotonic()
    outputs=[DATA/'67_서울_전체보행사고_공간환경_결합.csv',DATA/'68_서울_전체보행사고_공간환경_비교분석.csv']
    if any(p.exists() for p in outputs):raise FileExistsError('Existing output preserved')
    a,pts,seoul,dgs,dnames=load_accidents()
    r=base.roads(seoul);candidates,nearest=base.road_join(a,pts,r)
    base.road_name_quality(a,r);base.crosswalks(a,pts,r,nearest);base.cameras(a,pts,seoul)
    zu,z,zgs,zregions=protection(a,pts);h,hgs,hregions=hotspots(a,pts)
    quality=bumps(a,pts,seoul,dgs,dnames,r)
    speeds,meta=base.speed_data();base.join_speeds(a,r,candidates,speeds,meta);base.speed_geometry_quality(a,r)
    out=extended_comparisons(a,z,zregions,h,hregions,quality)
    repeat_places(a,pts,zu,hgs,out)
    out+=type_environment_summaries(a)
    a['distance_interpretation']='직선거리/도로선형투영; 실제 보행접근·우회거리 아님'
    a['environment_reference']='현재환경비교: 도로ZIP2026-11-30/시설점2026-03-20/면형2021포장/속도2025/보호경계2026-12-02/카메라·턱 기준일 상이'
    a['age_flag_caveat']='45번 고령포함7842 보존; 대표피해자 연령 아님; 공식외횡단4001 중1331, 공식1330 차이 미보정'
    a['road_match_interpretation']='기존함수재사용: 최근접+5m/20m 이내 단일 무방향노드쌍; 명칭불일치 제외·빈 명칭은 정보부족 표시; 방향미상·차로수 방향별'
    a['official_classification_caveat']='외횡단은 공식조회 포함 여부; 교차로횡단보도내는 공식 도로형태로 모든 횡단보도내 사고 아님; 두 조건 중복 보존'
    summary=pd.DataFrame(out)
    assert len(a)==30833 and a.구분번호.is_unique and a.elderly_flag.sum()==7842
    assert a.loc[~a.bump_source_district_covered,'bump_physical_distance_m'].isna().all()
    assert a.loc[~a.road_primary_match,'road_limit_kmh_consensus'].isna().all()
    assert a.loc[~a.road_primary_match,'speed2025_annual_kmh'].isna().all()
    for p,d in zip(outputs,[a,summary]):
        with p.open('x',encoding='utf-8-sig',newline='') as f:d.to_csv(f,index=False)
    base.emit('SAVED',[{'file':p.name,'rows':len(d),'bytes':p.stat().st_size} for p,d in zip(outputs,[a,summary])])
    base.emit('COMPLETE_SECONDS',round(time.monotonic()-started))


if __name__=='__main__':main()
