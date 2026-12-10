"""Extend spatially supported signal links and run the Seoksu WT pilot.

Uses the previous geometry functions, without rerunning their sample verification.
--extract-only streams selected required columns and retains ITST_ID 2534.
"""
from pathlib import Path
import argparse
import json
import time
import math
from collections import Counter
import os
from shapely.geometry import Point
import pandas as pd
import numpy as np

import analyze_crosswalk_geometry as spatial

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data'
SUBSET=DATA/'raw/traffic_signals/석수역_2534_WT_신호관측_20261209.csv'


def geometry_context():
    a,l,m,o,x,_=spatial.load()
    overlay=spatial.overlay(a,l)
    _,groups=spatial.candidates(a,l,m,x,overlay)
    mask=a.facility_group.isin(groups)&a.polygon_valid&~a.MGRNU_duplicate&a.csv_point_polygon_distance_m.le(5)
    mask &= a.apply(lambda p:not str(p.CSS_CDE).strip() or str(p.CSS_CDE).strip()==str(p.facility_group).strip(),axis=1)
    base=overlay[overlay.clear_geometry_candidate].copy()
    inter=base[base.pi.isin(a.index[mask])].copy()
    assert len(base)==1553 and int(mask.sum())==6850
    return a,l,m,o,x,overlay,groups,inter


def old_filter_counts(a,l,m,x,overlay,groups,inter):
    rows=[]
    for _,r in overlay[overlay.clear_geometry_candidate].iterrows():
        p=a.loc[r.pi]; mm=groups.get(p.facility_group)
        vals={
            'unique_valid_single_stage':not p.MGRNU_duplicate and p.polygon_valid and p.A004_KND_C in ['001','003'],
            'group_and_5m':mm is not None and p.csv_point_polygon_distance_m<=5,
            'aspect_ratio_2':p.axis_long_m/p.axis_short_m>=2,
            'all_group_polygons_present':set(x.loc[x.교차로관리번호.eq(p.facility_group),'횡단보도관리번호'])==set(a.loc[a.facility_group.eq(p.facility_group),'MGRNU']),
            'other_stage_labels_single':not str(p.CSV_kind).startswith(('이단','삼단')) and not str(p.XLSX_kind).startswith(('이단','삼단')),
            'both_ped_light':p.CSV_ped_light=='Y' and p.XLSX_ped_light=='유',
            'CSS_agrees':not str(p.CSS_CDE).strip() or str(p.CSS_CDE).strip()==str(p.facility_group).strip()}
        if mm is not None:
            dx=p.geometry.centroid.x-mm.x;dy=p.geometry.centroid.y-mm.y
            bearing=math.degrees(math.atan2(dx,dy))%360
            sec=int(math.floor((bearing+22.5)/45))%8
            deviation=abs((bearing-sec*45+180)%360-180)
            te=spatial.angle_diff(l.loc[r.li,'line_angle_deg'],(bearing+90)%180)
            others=[]
            for _,q in a[a.facility_group.eq(p.facility_group)].iterrows():
                qb=math.degrees(math.atan2(q.geometry.centroid.x-mm.x,q.geometry.centroid.y-mm.y))%360
                if int(math.floor((qb+22.5)/45))%8==sec:
                    others.append(q.MGRNU)
            vals.update(old_angle_limits=deviation<=12.5 and te<=15 and math.hypot(dx,dy)>=5,
                        observed_direction=float(mm[spatial.SIGNALS[sec]+'_state_records'])>0,
                        one_group_member_sector=len(others)==1)
        else:
            vals.update(old_angle_limits=False,observed_direction=False,one_group_member_sector=False)
        rows.append({'pi':int(r.pi),**vals})
    f=pd.DataFrame(rows).set_index('pi')
    report={}
    for label,ids in [('all_distance_candidates',set(f.index)),('intersection',set(inter.pi))]:
        ff=f.loc[sorted(ids)];remain=pd.Series(True,index=ff.index);cut=[]
        for col in ff:
            before=int(remain.sum());remain &= ff[col]
            cut.append({'condition':col,'excluded_sequential':before-int(remain.sum()),'remaining':int(remain.sum()),'fails_independently':int((~ff[col]).sum())})
        report[label]=cut
    print('OLD_FILTERS',json.dumps(report,ensure_ascii=False),flush=True)
    metrics=[]
    for _,r in inter.iterrows():
        p=a.loc[r.pi];mm=groups[p.facility_group]
        dx=p.geometry.centroid.x-mm.x;dy=p.geometry.centroid.y-mm.y
        rb=math.degrees(math.atan2(dx,dy))%360
        normal=(l.loc[r.li,'line_angle_deg']+90)%180
        if math.cos(math.radians(normal-rb))<0:normal+=180
        poly_normal=(p.axis_angle_deg+90)%180
        if math.cos(math.radians(poly_normal-rb))<0:poly_normal+=180
        side=lambda v:int(math.floor((v+22.5)/45))%8
        metrics.append({'pi':r.pi,'stage':p.kind_label,'radial_angle':rb,'normal_angle':normal%360,
                        'radial_normal_error':abs((rb-normal+180)%360-180),
                        'normal_poly_error':abs((normal-poly_normal+180)%360-180),
                        'normal_bin_agrees_poly':side(normal)==side(poly_normal),
                        'normal_bin_agrees_radial':side(normal)==side(rb),
                        'normal_bin_margin':22.5-abs((normal-side(normal)*45+180)%360-180),
                        'point_distance_m':p.csv_point_polygon_distance_m})
    metrics=pd.DataFrame(metrics)
    print('INTERSECTION',len(inter),'unique_mgrnu',inter.MGRNU.nunique(),'STAGES',metrics.stage.value_counts().to_dict(),flush=True)
    print('GEOMETRY_DISTRIBUTIONS',metrics.describe(percentiles=[.1,.25,.5,.75,.9,.95]).to_json(),flush=True)
    print('BIN_AGREEMENT',metrics[['normal_bin_agrees_poly','normal_bin_agrees_radial']].sum().to_dict(),flush=True)
    return report,metrics


def expand_spatial(save=False):
    a,l,m,o,x,overlay,groups,inter=geometry_context()
    old_counts,metrics=old_filter_counts(a,l,m,x,overlay,groups,inter)
    # Estimate positional uncertainty from this exact intersection, not a target
    # sample size. Keep the existing 5m location and 15deg radial-normal limits.
    positional_p95=float(inter.pi.map(a.csv_point_polygon_distance_m).quantile(.95))
    csv_by_id=o.set_index('MGRNU')
    attr_by_id={key:g for key,g in a.groupby('MGRNU')}
    x_groups={key:g for key,g in x.groupby('교차로관리번호')}
    exclusions=Counter();accepted=[];angles=[]
    def sector(v):return int(math.floor((v+22.5)/45))%8
    def directed_normal(axis,bearing):
        value=(axis+90)%180
        if math.cos(math.radians(value-bearing))<0:value+=180
        return value%360
    def signed_delta(v,b):return abs((v-b+180)%360-180)
    for _,r in inter.iterrows():
        p=a.loc[r.pi];mm=groups[p.facility_group];line=l.loc[r.li]
        if p.CSV_ped_light!='Y' or p.XLSX_ped_light!='유':
            exclusions['보행등 속성 부재·불일치']+=1;continue
        dx=p.geometry.centroid.x-mm.x;dy=p.geometry.centroid.y-mm.y
        radius=math.hypot(dx,dy);bearing=math.degrees(math.atan2(dx,dy))%360
        normal=directed_normal(line.line_angle_deg,bearing)
        poly_normal=directed_normal(p.axis_angle_deg,bearing)
        residual=signed_delta(normal,bearing)
        angles.append(residual)
        if radius<5 or residual>15:
            exclusions['중심점–횡단면 위치와 선형 법선 불일치(기존 15도)']+=1;continue
        sec=sector(normal);direction=spatial.SIGNALS[sec]
        if sector(poly_normal)!=sec or sector(bearing)!=sec:
            exclusions['선형·면형·중심 상대방향의 8방위 불일치']+=1;continue
        normal_margin=22.5-signed_delta(normal,sec*45)
        radial_margin=22.5-signed_delta(bearing,sec*45)
        position_angle=math.degrees(math.atan2(positional_p95,radius))
        if normal_margin<=r.angle_delta_deg or radial_margin<=position_angle:
            exclusions['관측 형상·위치 오차 범위에서 방향 섹터 변경 가능']+=1;continue
        if float(mm[direction+'_state_records'])<=0:
            exclusions['해당 방향 PDSG 관측 없음']+=1;continue
        rivals=[];unknown=False
        for _,current in x_groups[p.facility_group].iterrows():
            otherid=current.횡단보도관리번호
            if otherid==p.MGRNU:continue
            source=csv_by_id.loc[otherid] if otherid in csv_by_id.index else None
            # A facility explicitly unlit in both sources cannot be a rival PDSG
            # crossing. Inconsistent lighting is retained as a possible rival.
            if current.보행등유무=='무' and source is not None and source.CSV_ped_light=='N':continue
            gg=attr_by_id.get(otherid)
            if gg is not None and len(gg)==1 and gg.iloc[0].polygon_valid:
                q=gg.iloc[0].geometry.centroid;qx,qy=q.x,q.y
                uncertainty=positional_p95
            elif source is not None and pd.notna(source.경도) and pd.notna(source.위도):
                qx,qy=spatial.TX.transform(float(source.경도),float(source.위도));uncertainty=5.
            else:
                unknown=True;break
            qdx,qdy=qx-mm.x,qy-mm.y;qr=math.hypot(qdx,qdy)
            qb=math.degrees(math.atan2(qdx,qdy))%360
            allowance=math.degrees(math.atan2(uncertainty,qr))
            if qr<5 or signed_delta(qb,sec*45)<=22.5+allowance:
                rivals.append(otherid)
        if unknown or rivals:
            exclusions['동일 방향 복수 시설 또는 위치 불명 경쟁 시설']+=1;continue
        accepted.append({**r.to_dict(),'ITST_ID':mm.ITST_ID,'MAP_name':mm.MAP_ITST_NM,'district':mm.MAP_district,
                        'direction':direction,'facility_group':p.facility_group,'point_distance_m':p.csv_point_polygon_distance_m,
                        'bearing':bearing,'normal_bearing':normal,'radial_normal_error':residual,
                        'normal_margin':normal_margin,'radial_margin':radial_margin,
                        'position_uncertainty_angle':position_angle,'positional_p95_m':positional_p95,
                        'HOL':p.HOL,'VEL':p.VEL})
    chosen=pd.DataFrame(accepted)
    if len(chosen):
        dup=chosen.duplicated(['ITST_ID','direction'],keep=False)
        exclusions['교차로·방향별 복수 적격 후보']+=int(dup.sum())
        chosen=chosen[~dup].copy()
    assert sum(exclusions.values())+len(chosen)==len(inter)
    summary={'intersection':len(inter),'old_filters':old_counts,'positional_uncertainty_p95_m':positional_p95,
             'new_exclusions_sequential':dict(exclusions),'accepted':len(chosen),
             'by_district':chosen.district.value_counts().to_dict() if len(chosen) else {},
             'stage_types':chosen.kind.value_counts().to_dict() if len(chosen) else {},
             'selected_examples':chosen[['MGRNU','ITST_ID','MAP_name','direction','inside_m','radial_normal_error','normal_margin','radial_margin','kind']].head(20).to_dict('records') if len(chosen) else []}
    print('EXPANSION_RESULT',json.dumps(summary,ensure_ascii=False,default=str),flush=True)
    if save:
        destination=DATA/'49_서울_횡단보도_횡단거리_신호연결.csv'
        original=pd.read_csv(destination,dtype=str,keep_default_na=False)
        added=[]
        keys=set(zip(original.MGRNU,original.ITST_ID,original.PDSG_DIRECTION))
        for _,r in chosen.iterrows():
            if (r.MGRNU,r.ITST_ID,r.direction) in keys:continue
            p=a.loc[r.pi];ll=l.loc[r.li];mm=m[m.ITST_ID.eq(r.ITST_ID)].iloc[0]
            row={key:'' for key in original.columns}
            row.update(MGRNU=r.MGRNU,ITST_ID=r.ITST_ID,MAP_ITST_NM=r.MAP_name,자치구=r.district,
                facility_group=r.facility_group,facility_name=p.facility_name,A004_KND_C=p.A004_KND_C,kind_label=p.kind_label,
                LNKG_ID=r.LNKG_ID,LNKG_TYPE_CD=r.LNKG_TYPE_CD,LNKG_TYPE_MEANING_VERIFIED='False',
                PDSG_DIRECTION=r.direction,PDSG_STATE_FIELD=r.direction+'_PDSG_STAT_NM',PDSG_REMAINDER_FIELD=r.direction+'_PDSG_RMDR_CS',
                PDSG_STATE_RECORDS=str(int(mm[r.direction+'_state_records'])),polygon_crossing_line_length_m=f'{r.inside_m:.6f}',
                distance_scope='API centerline within historic marked-crosswalk polygon; not verified curb-to-curb distance',
                network_LNKG_LEN_original=ll.LNKG_LEN,network_projected_length_m=f'{r.link_m:.6f}',inside_fraction=f'{r.inside_fraction:.6f}',
                line_polygon_angle_difference_deg=f'{r.angle_delta_deg:.6f}',radial_bearing_grid_north_deg=f'{r.bearing:.6f}',
                line_tangent_error_deg=f'{r.radial_normal_error:.6f}',legacy_point_to_polygon_m=f'{r.point_distance_m:.6f}',
                signal_link_basis='same MGRNU/group; unique MAP; line/polygon/radial direction consensus stable under measured uncertainty; unique lit crossing; observed PDSG',
                signal_link_scope='spatial inference; no direct signal-group-to-MGRNU master or field verification',
                HOL_original=p.HOL,VEL_original=p.VEL,analysis_crs='EPSG:5186',
                polygon_clipped_line_wkt_5186=ll.geometry.intersection(p.geometry).wkt,api_reference_year='2020',
                shp_archive_file_timestamp='2021-08-09; not a guaranteed survey date',facility_csv_reference_date=p.데이터기준일자,
                facility_xlsx_filename_date='2026-08-24',signal_observation_date='2026-12-09',field_verified='False',signal_time_sufficiency_assessed='False')
            row.update(line_normal_bearing_deg=f'{r.normal_bearing:.6f}',sector_margin_deg=f'{r.normal_margin:.6f}',
                       positional_uncertainty_p95_m=f'{positional_p95:.6f}',kind_scope='individual polygon span; stage label is not a complete pedestrian route or signal phase count')
            added.append(row)
        combined=pd.concat([original,pd.DataFrame(added)],ignore_index=True).fillna('')
        pd.testing.assert_frame_equal(combined.iloc[:len(original)][original.columns].reset_index(drop=True),original,check_dtype=False)
        assert not combined.duplicated(['MGRNU','ITST_ID','PDSG_DIRECTION']).any()
        tmp=destination.with_suffix('.tmp')
        combined.to_csv(tmp,index=False,encoding='utf-8-sig');os.replace(tmp,destination)
        print('49_SAVED',len(combined),'ADDED',len(added),'PRESERVED',len(original),flush=True)
    return summary,chosen


def analyze_signal(save=True):
    raw=extract_target()
    raw['t']=pd.to_numeric(raw.TRSM_UTC_TIME,errors='coerce')
    invalid=int(raw.t.isna().sum())
    raw=raw[raw.t.notna()].copy()
    runs=[];windows=[];metadata=[]
    walk={'protected-Movement-Allowed','permissive-Movement-Allowed'}
    clearance={'protected-clearance','permissive-clearance'}
    for eq,g in raw.groupby('EQMN_ID'):
        g=g.sort_values('t',kind='stable').reset_index(drop=True)
        duplicated=int(g.t.duplicated().sum())
        conflict_times=set()
        for t,rows in g[g.t.duplicated(keep=False)].groupby('t'):
            if len(rows[['WT_PDSG_STAT_NM','WT_PDSG_RMDR_CS']].drop_duplicates())>1:conflict_times.add(t)
        g=g.drop_duplicates('t').reset_index(drop=True)
        t=g.t.to_numpy(dtype='int64');ss=g.WT_PDSG_STAT_NM.fillna('').to_numpy()
        conflict=np.isin(t,list(conflict_times))
        dt=np.diff(t)/1000
        breaks=np.r_[True,(dt>2)|conflict[1:]|conflict[:-1]|(ss[1:]=='')|(ss[:-1]=='')]
        block=np.cumsum(breaks)
        starts=np.r_[0,np.flatnonzero((ss[1:]!=ss[:-1])|breaks[1:])+1]
        ends=np.r_[starts[1:]-1,len(t)-1]
        def local(ms):return str(pd.to_datetime(ms,unit='ms',utc=True).tz_convert('Asia/Seoul'))
        for start,end in zip(starts,ends):
            left=start>0 and block[start-1]==block[start] and ss[start-1]!='' and ss[start-1]!=ss[start]
            right=end+1<len(t) and block[end+1]==block[end] and ss[end+1]!='' and ss[end+1]!=ss[end]
            valid=bool(left and right and ss[start])
            lo=(t[end]-t[start])/1000
            upper=(t[end+1]-t[start-1])/1000 if valid else np.nan
            a=(int(t[start-1])+int(t[start]))/2 if left else np.nan
            b=(int(t[end])+int(t[end+1]))/2 if right else np.nan
            runs.append({'ITST_ID':'2534','EQMN_ID':eq,'direction':'WT','raw_state':ss[start],
                'block_id':int(block[start]),'first_observed_KST':local(int(t[start])),
                'last_observed_KST':local(int(t[end])),'start_boundary_midpoint_KST':local(a) if left else '',
                'end_boundary_midpoint_KST':local(b) if right else '',
                'hour_KST':pd.to_datetime(a if left else t[start],unit='ms',utc=True).tz_convert('Asia/Seoul').hour,
                'duration_lower_seconds':lo,'duration_midpoint_seconds':(b-a)/1000 if valid else np.nan,
                'duration_upper_seconds':upper,'record_count':int(end-start+1),'fully_bounded':valid,
                'boundary_reason':'observed_state_transitions' if valid else 'gap_or_observation_edge_or_missing_state',
                'physical_signal_meaning_verified':False})
        # Form an allowed-movement window across raw protected/permissive changes;
        # require STOP on both sides and no gap anywhere within the window.
        category=np.array(['WALK' if s in walk else 'CLEARANCE' if s in clearance else 'STOP' if s=='stop-And-Remain' else 'OTHER' for s in ss])
        allowed=np.isin(category,['WALK','CLEARANCE'])
        ast=np.r_[0,np.flatnonzero((allowed[1:]!=allowed[:-1])|breaks[1:])+1]
        aen=np.r_[ast[1:]-1,len(t)-1]
        for start,end in zip(ast,aen):
            if not allowed[start]:continue
            valid=(start>0 and end+1<len(t) and block[start-1]==block[start] and block[end+1]==block[end]
                   and category[start-1]=='STOP' and category[end+1]=='STOP' and category[start]=='WALK')
            if not valid:continue
            a=(int(t[start-1])+int(t[start]))/2;b=(int(t[end])+int(t[end+1]))/2
            amounts=Counter()
            for k in range(start,end+1):
                left=a if k==start else (int(t[k-1])+int(t[k]))/2
                right=b if k==end else (int(t[k])+int(t[k+1]))/2
                amounts[category[k]]+=(right-left)/1000
            row={'ITST_ID':'2534','EQMN_ID':eq,'direction':'WT','start_KST':local(a),'end_KST':local(b),
                 'hour_KST':pd.to_datetime(a,unit='ms',utc=True).tz_convert('Asia/Seoul').hour,
                 'walk_seconds_assumed_CTI':amounts['WALK'],'clearance_seconds_observed_assumed_CTI':amounts['CLEARANCE'],
                 'clearance_state_observed':bool(amounts['CLEARANCE']),
                 'combined_lower_seconds':(t[end]-t[start])/1000,'combined_midpoint_seconds':(b-a)/1000,
                 'combined_upper_seconds':(t[end+1]-t[start-1])/1000,
                 'raw_states_sequence':' -> '.join(dict.fromkeys(ss[start:end+1])),
                 'assumption':'CTI 4501 v01.01 4.3.3.3.3.8-11: protected/permissive Movement Allowed=WALK; protected/permissive clearance=FDW; Seoul mapping unverified',
                 'sufficiency_conclusion':'hypothetical arithmetic comparison only; not a finding of actual crossing-time deficiency'}
            for scope,distance in [('polygon',38.269968),('network',46.459235)]:
                row[scope+'_distance_m']=distance
                for speed in (.7,.85,1.):
                    name=str(speed).replace('.','_')
                    required=distance/speed
                    row[f'{scope}_need_{name}_seconds']=required
                    row[f'{scope}_margin_{name}_mid_seconds']=(b-a)/1000-required
                    row[f'{scope}_comparison_{name}']=('lower_bound_covers_required' if row['combined_lower_seconds']>=required
                        else 'upper_bound_below_required' if row['combined_upper_seconds']<required else 'sampling_interval_uncertain')
            windows.append(row)
        metadata.append({'equipment':eq,'unique_records':len(g),'timestamp_duplicates':duplicated,'conflicts':len(conflict_times),
            'gaps_over_2s':int((dt>2).sum()),'max_gap_seconds':float(dt.max()),'observed_start_KST':local(int(t[0])),
            'observed_end_KST':local(int(t[-1])),'median_interval_seconds':float(np.median(dt))})
    rr=pd.DataFrame(runs);complete=rr[rr.fully_bounded].copy();ww=pd.DataFrame(windows)
    if save:
        complete.to_csv(DATA/'50_서울_석수역_WT_상태구간_20261209.csv',index=False,encoding='utf-8-sig')
        ww.to_csv(DATA/'51_서울_석수역_WT_합산시간_시험분석_20261209.csv',index=False,encoding='utf-8-sig')
    state_summary=[]
    states=['protected-Movement-Allowed','protected-clearance','stop-And-Remain','permissive-Movement-Allowed','permissive-clearance']
    states+=sorted(set(rr.raw_state)-set(states))
    for state in states:
        allpart=rr[rr.raw_state.eq(state)];good=allpart[allpart.fully_bounded]
        state_summary.append({'state':state,'record_count':int(raw.WT_PDSG_STAT_NM.eq(state).sum()),
            'all_runs':len(allpart),'complete_runs':len(good),'excluded_runs':len(allpart)-len(good),
            'duration_midpoint_seconds':good.duration_midpoint_seconds.describe().to_dict(),
            'mean_lower':good.duration_lower_seconds.mean(),'mean_upper':good.duration_upper_seconds.mean()})
    hourly_states=complete.groupby(['hour_KST','raw_state']).duration_midpoint_seconds.agg(['count','mean','median','min','max']).reset_index()
    hourly_windows=ww.groupby('hour_KST').combined_midpoint_seconds.agg(['count','mean','median','min','max']).reset_index()
    comparison=[]
    for scope in ['polygon','network']:
        for speed in (.7,.85,1.):
            name=str(speed).replace('.','_')
            comparison.append({'distance_scope':scope,'speed_mps':speed,'required_seconds':float(ww[f'{scope}_need_{name}_seconds'].iloc[0]),
                'mean_margin_seconds':float(ww[f'{scope}_margin_{name}_mid_seconds'].mean()),
                'comparison_counts':ww[f'{scope}_comparison_{name}'].value_counts().to_dict()})
    summary={'rows':len(raw),'invalid_timestamps':invalid,'equipment':metadata,'raw_state_summary':state_summary,
        'complete_combined_windows':len(ww),'combined_window_seconds':ww.combined_midpoint_seconds.describe().to_dict(),
        'hourly_states':hourly_states.to_dict('records'),'hourly_windows':hourly_windows.to_dict('records'),'speed_comparison':comparison}
    print('SIGNAL_PILOT_RESULT',json.dumps(summary,ensure_ascii=False,default=str),flush=True)
    return summary,complete,ww


def extract_target():
    if SUBSET.exists():
        return pd.read_csv(SUBSET,dtype=str)
    cols=['ITST_ID','EQMN_ID','TRSM_UTC_TIME','REG_DT','WT_PDSG_STAT_NM','WT_PDSG_RMDR_CS']
    source=DATA/'raw/traffic_signals/20261209_서울_신호제어기_신호및잔여시간.csv'
    kept=[];total=0;begun=time.monotonic()
    for no,chunk in enumerate(pd.read_csv(source,usecols=cols,dtype=str,chunksize=250000),1):
        match=chunk[chunk.ITST_ID.eq('2534')]
        if len(match):
            kept.append(match.copy())
        total+=len(chunk)
        if no%20==0:
            print(f'원본 순차 검색 {total:,}행; 석수역 보존 {sum(len(x) for x in kept):,}행; {time.monotonic()-begun:.1f}초',flush=True)
    target=pd.concat(kept,ignore_index=True)
    assert set(target.ITST_ID)=={'2534'}
    target.to_csv(SUBSET,index=False,encoding='utf-8-sig',mode='x')
    print('TARGET_EXTRACTED',len(target),'SOURCE_SCANNED',total,flush=True)
    return target


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--extract-only',action='store_true')
    p.add_argument('--diagnose',action='store_true')
    p.add_argument('--expand',action='store_true')
    p.add_argument('--preview-expansion',action='store_true')
    p.add_argument('--signal-pilot',action='store_true')
    args=p.parse_args()
    if args.extract_only:
        extract_target()
    if args.diagnose:
        a,l,m,o,x,overlay,groups,inter=geometry_context()
        old_filter_counts(a,l,m,x,overlay,groups,inter)
    if args.expand or args.preview_expansion:
        expand_spatial(save=args.expand)
    if args.signal_pilot:
        analyze_signal()


if __name__=='__main__':
    main()
