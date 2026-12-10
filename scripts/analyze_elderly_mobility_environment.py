"""Reuse existing seasonal arrivals and spatial inputs; write only CSV 63/64.

No trip paths, pedestrian exposure rates, annual extrapolation, or composite score.
District resident/accident measures are never apportioned to administrative dongs.
The previous exploratory Yongshin code correspondence is explicitly retained.
"""
from pathlib import Path
import calendar
import hashlib
import json
import re
import time
import zipfile

import numpy as np
import pandas as pd
import shapely
from shapely.geometry import shape
from shapely.strtree import STRtree

from analyze_crosswalk_risk_protection import PROJECT, project, memberships

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data'
P63=DATA/'63_서울_고령보행이동_지역별_분석.csv'
P64=DATA/'64_서울_고령보행이동_사고위험_횡단환경_비교.csv'
MONTHS=[1,4,7,10]
CODE_MAP={'11230515':'11230536','11230533':'11230536'}


def read(n,**kw):return pd.read_csv(next(DATA.glob(n+'_*.csv')),low_memory=False,**kw)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def emit(label,value):print(label,json.dumps(value,ensure_ascii=False,default=str),flush=True)
def ratio(a,b,scale=100):return a/b*scale if pd.notna(b) and b>0 else np.nan


def main():
    started=time.monotonic()
    if P63.exists() or P64.exists():raise FileExistsError('Preserve existing 63/64')
    source_paths=[next(DATA.glob(n+'_*.csv')) for n in ['01','03','27','28','29','35','40','41','45','54','55','60','61','62']]
    bp=DATA/'raw/boundaries/HangJeongDong_ver20250401.txt'
    pop_path=DATA/'raw/population/202512_서울_행정동별_70세이상_주민등록인구.csv'
    zp=DATA/'36_서울_노인보호구역_경찰청_경계.geojson'
    source_paths.extend([bp,pop_path,zp])
    hashes={p:sha(p) for p in source_paths}
    features=[f for f in json.loads(bp.read_text(encoding='utf-8-sig'))['features'] if f['properties']['sido']=='11']
    props=[f['properties'] for f in features]
    codes=[p['adm_cd2'][:8] for p in props];index={c:i for i,c in enumerate(codes)}
    assert len(codes)==426 and len(index)==426
    geoms=[project(shape(f['geometry'])) for f in features]
    assert all(g.is_valid for g in geoms)
    monthly=np.zeros((4,426,9,3));hourly=np.zeros((426,24,9,3));weekly=np.zeros((426,7,9,3))
    weekday_days=np.zeros(7,dtype=int);seen_dates=set();raw_codes=set();mode_totals={};raw_rows=0
    # metrics: male+female 70+, source all-age total_cnt, male+female 60s.
    usecols=['d_admdong_cd','time_cd','move_trans','male_70_cnt','feml_70_cnt','total_cnt','male_60_cnt','feml_60_cnt']
    for mi,month in enumerate(MONTHS):
        path=DATA/f'raw/elderly_mobility/seoul_trans_admdong1_in_2025{month:02d}.zip'
        with zipfile.ZipFile(path) as z:
            daily=sorted(n for n in z.namelist() if re.fullmatch(r'seoul_trans_admdong1_in_2025'+f'{month:02d}'+r'\d{2}\.csv',n))
            assert len(daily)==calendar.monthrange(2025,month)[1]
            for name in daily:
                date=pd.Timestamp(re.search(r'(2025\d{4})\.csv',name)[1]);assert date not in seen_dates
                seen_dates.add(date);weekday_days[date.dayofweek]+=1
                with z.open(name) as stream:
                    d=pd.read_csv(stream,usecols=usecols,dtype={'d_admdong_cd':str})
                d=d[d.d_admdong_cd.str.startswith('11')].copy();raw_rows+=len(d)
                raw_codes.update(d.d_admdong_cd.unique())
                d['code']=d.d_admdong_cd.replace(CODE_MAP)
                if not d.code.isin(index).all():raise ValueError('Unexpected Seoul code; do not silently reallocate')
                ci=d.code.map(index).to_numpy(dtype=int);mode=d.move_trans.to_numpy(dtype=int)-1
                assert mode.min()>=0 and mode.max()<9
                tc=d.time_cd.astype(int).to_numpy();hour=np.where(tc>=100,tc//100,tc)
                assert hour.min()>=0 and hour.max()<24
                vals=[(d.male_70_cnt+d.feml_70_cnt).to_numpy(),d.total_cnt.to_numpy(),(d.male_60_cnt+d.feml_60_cnt).to_numpy()]
                assert all(np.isfinite(v).all() and (v>=0).all() for v in vals)
                for k,values in enumerate(vals):
                    grouped=np.bincount(ci*9+mode,weights=values,minlength=426*9).reshape(426,9)
                    monthly[mi,:,:,k]+=grouped;weekly[:,date.dayofweek,:,k]+=grouped
                    hourly[:,:,:,k]+=np.bincount((ci*24+hour)*9+mode,weights=values,minlength=426*24*9).reshape(426,24,9)
        emit('MONTH_COMPLETE',{'month':month,'days':len(daily),'elapsed_s':round(time.monotonic()-started,1)})
    assert len(seen_dates)==123
    # Identify the original walking code by exact reconciliation to existing 27/28,
    # rather than assigning an undocumented meaning to the other eight codes.
    ages=read('27');old=read('28');expected=old.groupby('월')['70세이상_도보이동량'].sum().reindex(MONTHS).to_numpy()
    bymode=monthly[:,:,:,0].sum(axis=1)
    candidates=[i for i in range(9) if np.allclose(bymode[:,i],expected,rtol=0,atol=.02)]
    assert len(candidates)==1;walk=candidates[0]
    expected_all=old.groupby('월')['70세이상_전체이동량'].sum().reindex(MONTHS).to_numpy()
    assert np.allclose(monthly[:,:,:,0].sum(axis=(1,2)),expected_all,rtol=0,atol=.02)
    for mi,m in enumerate(MONTHS):
        for gu in sorted(set(p['sgg'] for p in props)):
            ids=[i for i,p in enumerate(props) if p['sgg']==gu]
            r=old[old['월'].eq(m)&old.자치구코드.eq(int(gu))].iloc[0]
            assert abs(monthly[mi,ids,walk,0].sum()-r['70세이상_도보이동량'])<.02
    emit('RECONCILED',{'walk_move_trans':walk+1,'days':123,'raw_Seoul_rows':raw_rows,'raw_dong_codes':len(raw_codes),'geometry_dongs':426,'walk70_arrivals':bymode[:,walk].sum()})
    # Region definitions preserve the two spatial resolutions and a city control.
    regions=[]
    for i,p in enumerate(props):regions.append({'spatial_level':'행정동','region_code':codes[i],'region_name':p['adm_nm'].split(' ',2)[2],'district_code':p['sgg'],'district_name':p['sggnm'],'indices':[i]})
    for gu in sorted(set(p['sgg'] for p in props)):
        ids=[i for i,p in enumerate(props) if p['sgg']==gu]
        regions.append({'spatial_level':'자치구','region_code':gu,'region_name':props[ids[0]]['sggnm'],'district_code':gu,'district_name':props[ids[0]]['sggnm'],'indices':ids})
    regions.append({'spatial_level':'서울전체','region_code':'11','region_name':'서울특별시','district_code':'','district_name':'','indices':list(range(426))})
    mobility=[]
    for reg in regions:
        ids=reg['indices'];base={k:v for k,v in reg.items() if k!='indices'}
        def add(kind,key,values,days):
            a=values[walk,0];all70=values[:,0].sum();allwalk=values[walk,1]
            mobility.append({**base,'row_type':kind,'period_key':str(key),'sample_days':days,
                'estimated_walk70_arrivals':a,'estimated_allmode70_arrivals':all70,'estimated_allage_walk_arrivals':allwalk,
                'estimated_walk60s_arrivals':values[walk,2],'walk_share_within70_pct':ratio(a,all70),
                'share70_among_allage_walk_arrivals_pct':ratio(a,allwalk),'walk70_arrivals_per_sample_day':a/days,
                'estimated_walk70_departures':np.nan,'departure_scope':'No 70+ mode-specific origin data in the holdings',
                'code_scope':'Prior exploratory Yongshin recode 11230515/11230533 to 11230536; official correspondence not verified' if '11230536' in [codes[i] for i in ids] else '2025-04-01 boundary codes',
                'movement_scope':'Estimated arrival movements, not unique people, routes or crosswalk use',
                'period_scope':'2025 Jan/Apr/Jul/Oct, 123 days; not an annual total','walking_mode_code':walk+1})
        add('period_total','2025_01_04_07_10',monthly[:,ids,:,:].sum(axis=(0,1)),123)
        for mi,m in enumerate(MONTHS):add('month',m,monthly[mi,ids,:,:].sum(axis=0),calendar.monthrange(2025,m)[1])
        for h in range(24):add('arrival_hour',h,hourly[ids,h,:,:].sum(axis=0),123)
        for w in range(7):add('day_of_week_Mon0',w,weekly[ids,w,:,:].sum(axis=0),int(weekday_days[w]))
    out63=pd.DataFrame(mobility)
    total=out63[out63.row_type.eq('period_total')].set_index('region_code')
    cw=read('60',dtype={'횡단보도관리번호':str});panel=read('01');allocation=read('41');acc=read('45');rep=read('40');hot=read('03');zones=read('35')
    acc=acc[acc.고령보행사고_포함.eq(1)].copy()
    # Existing accident inclusion flag can cover multiple victims; the represented
    # victim's age is not always the age of the elderly pedestrian in the record.
    # Facility point memberships are exclusive only for points in exactly one dong.
    def point_codes(lon,lat):
        lon=pd.to_numeric(lon,errors='coerce');lat=pd.to_numeric(lat,errors='coerce');ok=lon.between(126,128)&lat.between(37,38)
        result=np.full(len(lon),'',dtype=object);state=np.full(len(lon),'invalid_coordinate',dtype=object)
        ix=np.flatnonzero(ok.to_numpy());x,y=PROJECT.transform(lon[ok].to_numpy(),lat[ok].to_numpy());ps=shapely.points(x,y)
        hits,_=memberships(ps,geoms)
        for k,hh in enumerate(hits):
            if len(hh)==1:result[ix[k]]=codes[hh[0]];state[ix[k]]='unique_geometry_match'
            elif not hh:state[ix[k]]='outside_known_dong_geometry'
            else:state[ix[k]]='multiple_boundary_matches'
        return result,state
    cw['_dong'],cw['_assignment']=point_codes(cw.경도,cw.위도)
    hot=hot[hot.사고연도.eq(2025)].copy().reset_index(drop=True);hot['_dong'],hs=point_codes(hot.경도,hot.위도)
    repmap=rep.set_index('2025_다발지역FID')['최근연속확인횟수'].to_dict();hot['_repeat']=hot.다발지역FID.map(repmap).ge(3)
    zones['_dong'],zs=point_codes(zones.시설경도,zones.시설위도)
    zone_features=json.loads(zp.read_text(encoding='utf-8-sig'))['features']
    zg=[project(shape(f['geometry'])) for f in zone_features];zone_union=shapely.union_all(zg)
    ztree=STRtree(zg)
    pop=pd.read_csv(pop_path,encoding='cp949',thousands=',')
    pop['district_code']=pop.행정구역.str.extract(r'\((\d{5})\d{5}\)')[0]
    pop70=pop.set_index('district_code')['2025년12월_계_연령구간인구수'].astype(float).to_dict()
    alloc=allocation.set_index('자치구코드');p25=panel[panel.사고연도.eq(2025)].set_index('자치구코드')
    def bool_col(s):return s.astype(str).str.lower().eq('true')
    def facility_stats(g):
        n=len(g);d={'crosswalk_n':n,'crosswalk_kind_counts_json':json.dumps(g.횡단보도종류.value_counts().to_dict(),ensure_ascii=False)}
        sig=g.보행신호등_설치상태.eq('설치')
        for label,name in [('보행신호등','ped_signal'),('음향신호기','audio')]:
            st=g[label+'_설치상태'];yes=int(st.eq('설치').sum());no=int(st.eq('미설치').sum());unknown=int(st.eq('미상').sum())
            d.update({name+'_yes':yes,name+'_no':no,name+'_unknown':unknown,name+'_pct_all':ratio(yes,n)})
        for label,name in [('고원식횡단보도','raised'),('보행자작동신호기','pushbutton')]:
            st=g[label+'_설치상태'];yes=int(st.eq('설치').sum());no=int(st.eq('미설치').sum());unknown=int(st.eq('미상').sum())
            d.update({name+'_yes':yes,name+'_no':no,name+'_unknown':unknown,name+'_pct_all':ratio(yes,n),name+'_pct_known':ratio(yes,yes+no),name+'_unknown_pct':ratio(unknown,n)})
        for label,name in [('음향신호기','audio'),('보행자작동신호기','pushbutton')]:
            st=g[label+'_설치상태'];d[name+'_given_signal_denominator']=int(sig.sum());d[name+'_yes_given_signal']=int((sig&st.eq('설치')).sum());d[name+'_unknown_given_signal']=int((sig&st.eq('미상')).sum());d[name+'_pct_given_signal']=ratio(d[name+'_yes_given_signal'],sig.sum())
        for src,dst in [('known_zone_inside','crosswalk_known_zone_inside_n'),('known_zone_outside100m','crosswalk_known_zone_adjacent_n'),('latest2025_hotspot_inside','crosswalk_latest_hotspot_n'),('repeat3plus_no_known_zone_polygon_overlap','crosswalk_repeat3plus_no_zone_overlap_n'),('camera_speed_signal_within100m','crosswalk_camera_near100m_n')]:d[dst]=int(bool_col(g[src]).sum())
        d['crosswalk_dong_unassigned_n']=int(g._dong.eq('').sum());return d
    rows=[]
    for reg in regions:
        level=reg['spatial_level'];code=reg['region_code'];gu=reg['district_code'];ids=reg['indices'];geometry=shapely.union_all([geoms[i] for i in ids])
        row={k:v for k,v in reg.items() if k!='indices'};row['row_type']='region_total'
        row.update(total.loc[code][['estimated_walk70_arrivals','estimated_allmode70_arrivals','estimated_allage_walk_arrivals','estimated_walk60s_arrivals','walk_share_within70_pct','share70_among_allage_walk_arrivals_pct','walk70_arrivals_per_sample_day']].to_dict())
        if level=='행정동':c=cw[cw._dong.eq(code)];h=hot[hot._dong.eq(code)];z=zones[zones._dong.eq(code)]
        elif level=='자치구':c=cw[cw.시군구명.eq(reg['region_name'])];h=hot[hot.자치구명.eq(reg['region_name'])];z=zones[zones.자치구코드.eq(int(code))]
        else:c=cw;h=hot;z=zones
        row.update(facility_stats(c));row['admin_area_km2']=geometry.area/1e6
        row['crosswalks_per_km2']=ratio(len(c),row['admin_area_km2'],1)
        row['zone_inventory_n']=len(z);row['zone_known_boundary_inventory_n']=int(z.경계보유.eq(1).sum())
        row['zone_union_intersection_area_m2']=geometry.intersection(zone_union).area
        row['zone_union_area_pct']=ratio(row['zone_union_intersection_area_m2'],geometry.area)
        row['zone_boundary_intersect_count_nonadditive']=len(ztree.query(geometry,predicate='intersects'))
        row['hotspot_latest_center_n']=len(h);row['hotspot_repeat3plus_center_n']=int(h._repeat.sum())
        row['hotspot_latest_FIDs_json']=json.dumps(h.다발지역FID.astype(str).tolist())
        row['resident70_202512']=pop70.get(code if level=='자치구' else '11000' if level=='서울전체' else '',np.nan)
        if level=='자치구':
            row['resident65_2025']=alloc.loc[int(code),'2025_고령인구'];row['living_population65_2025_annualmean']=alloc.loc[int(code),'2025_고령생활인구_연평균']
            ca=acc[acc.자치구명.eq(reg['region_name'])];source=p25.loc[int(code)]
        elif level=='서울전체':
            row['resident65_2025']=allocation['2025_고령인구'].sum();row['living_population65_2025_annualmean']=allocation['2025_고령생활인구_연평균'].sum();ca=acc;source=None
        else:ca=None;source=None
        if ca is not None:
            a25=ca[ca.사고연도.eq(2025)]
            row['ped65_accident_records_2025_sample_months']=int(a25.사고월.isin(MONTHS).sum())
            for label,frame in [('2025',a25),('2022_2025',ca)]:
                row['ped65_accident_records_'+label]=len(frame);row['ped65_fatal_pedestrian_records_'+label]=int((frame['피해운전자 연령대'].eq('65세 이상')&frame['피해운전자 상해정도'].eq('사망')).sum())
                row['ped65_records_represented_victim_not65_'+label]=int(frame['피해운전자 연령대'].ne('65세 이상').sum())
                row['ped65_record_total_deaths_'+label]=int(frame.사망자수.sum());row['ped65_record_total_serious_'+label]=int(frame.중상자수.sum())
                row['ped65_crossing_accident_records_'+label]=int(frame.사고유형_소분류.eq('횡단중').sum())
            row['panel_ped65_accidents_2025']=float(source.고령보행자_사고건수) if source is not None else p25.고령보행자_사고건수.sum()
            row['panel_ped65_deaths_2025']=float(source.고령보행자_사망자수) if source is not None else p25.고령보행자_사망자수.sum()
            row['panel_ped65_deaths_2022_2025']=panel[panel.자치구코드.eq(int(code))].고령보행자_사망자수.sum() if level=='자치구' else panel.고령보행자_사망자수.sum()
            assert row['ped65_accident_records_2025']==row['panel_ped65_accidents_2025']
            row['accident_scope']='Existing elderly-accident inclusion flag; represented victim can be another person; total casualties are accident-level; panel elderly deaths are primary age-specific damage measure'
        else:row['accident_scope']='No geocoded/dong accident detail; district counts not allocated to dongs; hotspots are selected areas, not all accidents'
        a=hourly[ids, :,walk,0].sum(axis=0);w=weekly[ids,:,walk,0].sum(axis=0)
        row['peak_arrival_hour']=int(a.argmax());row['walk70_hour_10_15_pct']=ratio(a[10:16].sum(),a.sum());row['walk70_hour_07_09_pct']=ratio(a[7:10].sum(),a.sum());row['walk70_hour_17_19_pct']=ratio(a[17:20].sum(),a.sum())
        row['walk70_weekday_daily_mean']=w[:5].sum()/weekday_days[:5].sum();row['walk70_weekend_daily_mean']=w[5:].sum()/weekday_days[5:].sum();row['weekend_to_weekday_walk70_ratio']=ratio(row['walk70_weekend_daily_mean'],row['walk70_weekday_daily_mean'],1)
        moves=row['estimated_walk70_arrivals']
        for metric in ['crosswalk_n','ped_signal_yes','audio_yes_given_signal','raised_yes','pushbutton_yes','zone_inventory_n','zone_union_intersection_area_m2']:
            row[metric+'_per_million_sample_walk70_arrivals']=ratio(row[metric],moves,1e6)
        row['code_scope']=total.loc[code,'code_scope'];rows.append(row)
    out64=pd.DataFrame(rows)
    for level in ['행정동','자치구']:
        ix=out64.index[out64.spatial_level.eq(level)]
        for col in ['estimated_walk70_arrivals','resident70_202512','resident65_2025','panel_ped65_accidents_2025','zone_inventory_n','hotspot_latest_center_n']:
            out64.loc[ix,col+'_rank_desc']=out64.loc[ix,col].rank(ascending=False,method='min')
        out64.loc[ix,'resident70_rank_minus_walk70_rank']=out64.loc[ix,'resident70_202512_rank_desc']-out64.loc[ix,'estimated_walk70_arrivals_rank_desc']
        out64.loc[ix,'resident65_rank_minus_walk70_rank']=out64.loc[ix,'resident65_2025_rank_desc']-out64.loc[ix,'estimated_walk70_arrivals_rank_desc']
        for col in ['estimated_walk70_arrivals','resident70_202512','resident65_2025','zone_inventory_n','panel_ped65_accidents_2025','ped65_accident_records_2025_sample_months']:
            out64.loc[ix,col+'_share_within_level_pct']=out64.loc[ix,col]/out64.loc[ix,col].sum(min_count=1)*100
        for denom,name in [('estimated_walk70_arrivals','walk70'),('resident70_202512','resident70'),('resident65_2025','resident65')]:
            out64.loc[ix,'zone_share_to_'+name+'_share_ratio']=out64.loc[ix,'zone_inventory_n_share_within_level_pct']/out64.loc[ix,denom+'_share_within_level_pct'].replace(0,np.nan)
            out64.loc[ix,'accident65_share_to_'+name+'_share_ratio']=out64.loc[ix,'panel_ped65_accidents_2025_share_within_level_pct']/out64.loc[ix,denom+'_share_within_level_pct'].replace(0,np.nan)
        out64.loc[ix,'accidents65_per10000_resident65_2025']=out64.loc[ix,'panel_ped65_accidents_2025']/out64.loc[ix,'resident65_2025']*1e4
        out64.loc[ix,'samplemonth_accident65_share_to_walk70_share_ratio']=out64.loc[ix,'ped65_accident_records_2025_sample_months_share_within_level_pct']/out64.loc[ix,'estimated_walk70_arrivals_share_within_level_pct'].replace(0,np.nan)
    extra=[]
    def corrrow(frame,level,a,b,control=None):
        cols=[a,b]+([control] if control else []);t=frame[cols].dropna().rank()
        if control:
            X=np.column_stack([np.ones(len(t)),t[control]])
            ra=t[a]-X@np.linalg.lstsq(X,t[a],rcond=None)[0];rb=t[b]-X@np.linalg.lstsq(X,t[b],rcond=None)[0];rho=ra.corr(rb)
        else:rho=t[a].corr(t[b])
        extra.append({'row_type':'partial_spearman' if control else 'spearman','spatial_level':level,'metric_x':a,'metric_y':b,'control_metric':control,'pair_n':len(t),'rho':rho,'interpretation_scope':'Exploratory area-level association, not an accident probability or causal effect'})
    for level in ['행정동','자치구']:
        g=out64[out64.spatial_level.eq(level)]
        ys=['hotspot_latest_center_n','hotspot_repeat3plus_center_n','zone_inventory_n','zone_union_intersection_area_m2','crosswalk_n','crosswalks_per_km2','ped_signal_pct_all','audio_pct_given_signal','raised_pct_known','raised_unknown_pct']
        if level=='자치구':ys+=['resident70_202512','resident65_2025','panel_ped65_accidents_2025','ped65_accident_records_2025_sample_months','panel_ped65_deaths_2022_2025']
        for y in ys:corrrow(g,level,'estimated_walk70_arrivals',y)
        if level=='자치구':
            for popcol in ['resident70_202512','resident65_2025']:
                for y in ['panel_ped65_accidents_2025','ped65_accident_records_2025_sample_months','zone_inventory_n','hotspot_latest_center_n']:
                    corrrow(g,level,popcol,y);corrrow(g,level,'estimated_walk70_arrivals',y,popcol)
        n=int(np.ceil(len(g)*.1));top=g.nlargest(n,'estimated_walk70_arrivals');rest=g.drop(top.index)
        extra.append({'row_type':'top_decile_comparison','spatial_level':level,'region_n':len(g),'top_region_n':n,
            'top_walk70_share_pct':ratio(top.estimated_walk70_arrivals.sum(),g.estimated_walk70_arrivals.sum()),
            'top_hotspot_centers_n':top.hotspot_latest_center_n.sum(),'all_hotspot_centers_n':g.hotspot_latest_center_n.sum(),
            'top_repeat3plus_centers_n':top.hotspot_repeat3plus_center_n.sum(),'all_repeat3plus_centers_n':g.hotspot_repeat3plus_center_n.sum(),
            'top_zone_inventory_n':top.zone_inventory_n.sum(),'all_zone_inventory_n':g.zone_inventory_n.sum(),
            'top_audio_given_signal_pct':ratio(top.audio_yes_given_signal.sum(),top.audio_given_signal_denominator.sum()),
            'other_audio_given_signal_pct':ratio(rest.audio_yes_given_signal.sum(),rest.audio_given_signal_denominator.sum()),
            'top_crosswalk_n':top.crosswalk_n.sum(),'top_zone_area_m2':top.zone_union_intersection_area_m2.sum(),
            'top_region_codes_json':json.dumps(top.region_code.tolist())})
    out64=pd.concat([out64,pd.DataFrame(extra)],ignore_index=True)
    for frame in [out63,out64]:
        frame['age_scope']='Movement/residents70: 70+; population/pedestrian accidents65: 65+; not interchangeable'
        frame['spatial_scope']='2025-04-01 administrative dongs; district facility counts use source district; dong facilities use unique point-in-polygon'
        frame['time_scope']='Grouped source time_cd (0700/0720/0740 into 07 etc.); code23 peaks in source; processing/time assignment definition not locally documented, so no inference of actual late-night walking'
    out64['temporal_scope']='Movement:2025 Jan/Apr/Jul/Oct; residents70:2025-12; accidents:2022-2025; facilities:2026-03-20; zone boundaries:collected2026-12-02'
    out64['zone_scope']='195 inventory sites; 190 known polygons; zero known area does not rule out a missing boundary; areas are not pedestrian route coverage'
    out64['facility_scope']='Installation records, not operational quality, legal eligibility, accessibility or safety; unknown distinct from absent'
    # Independent controls already supplied by the project; never write inputs.
    assert abs(total.loc['11','estimated_walk70_arrivals']-read('29')['70세이상_도보이동량'].sum())<.02
    assert out64.query("row_type=='region_total' and spatial_level=='자치구'").crosswalk_n.sum()==40282
    assert out64.query("row_type=='region_total' and spatial_level=='자치구'").zone_inventory_n.sum()==195
    assert len(hot)==71 and hot._repeat.sum()==18 and (hot._dong!='').all()
    assert (out64.query("row_type=='region_total' and spatial_level=='행정동'").resident70_202512.isna()).all()
    assert hashes=={p:sha(p) for p in source_paths}
    out63.to_csv(P63,index=False,encoding='utf-8-sig',mode='x');out64.to_csv(P64,index=False,encoding='utf-8-sig',mode='x')
    emit('SAVED',{'63_rows':len(out63),'64_rows':len(out64),'elapsed_s':round(time.monotonic()-started,1),'crosswalk_assignment':cw._assignment.value_counts().to_dict(),'zone_anchor_assignment':pd.Series(zs).value_counts().to_dict()})
    emit('CORRELATIONS',out64[out64.row_type.isin(['spearman','partial_spearman'])][['row_type','spatial_level','metric_x','metric_y','control_metric','pair_n','rho']].to_dict('records'))
    emit('DECILES',[r for r in extra if r['row_type']=='top_decile_comparison'])


if __name__=='__main__':main()
