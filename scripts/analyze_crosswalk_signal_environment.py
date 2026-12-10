"""One-pass selected SPaT analysis for the unchanged 49 crosswalk targets.

Reuses the Seoksu pilot's state/run/window implementation verbatim via its
in-memory extraction interface. Produces only 52 (crosswalks) and 53 (windows).
No spatial rematching, API calls, changes to 49-51, or persistent intermediate data.
"""
from collections import Counter
import contextlib
import hashlib
import io
import json
import math
from pathlib import Path
import tempfile
import time

import numpy as np
import pandas as pd

import extend_crosswalk_signal_analysis as pilot

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data'
TARGET=DATA/'49_서울_횡단보도_횡단거리_신호연결.csv'
SOURCE=DATA/'raw/traffic_signals/20261209_서울_신호제어기_신호및잔여시간.csv'
OUT52=DATA/'52_서울_횡단보도별_보행신호_운영시간_20261209.csv'
OUT53=DATA/'53_서울_횡단보도별_보행속도_비교_20261209.csv'
DTYPE=np.dtype([('t','<f8'),('eq','<u2'),('state','u1'),('remaining','<f8')])
STATES=['protected-Movement-Allowed','permissive-Movement-Allowed','protected-clearance',
        'permissive-clearance','stop-And-Remain']
STATE_PREFIX=['protected_movement','permissive_movement','protected_clearance','permissive_clearance','stop_remain']
SPEEDS=[1.,.85,.7]
FULFILL='lower_bound_covers_required'
BELOW='upper_bound_below_required'
UNCERTAIN='sampling_interval_uncertain'


def jdump(obj):
    def clean(v):
        if isinstance(v,dict):return {str(k):clean(x) for k,x in v.items()}
        if isinstance(v,(tuple,list)):return [clean(x) for x in v]
        if isinstance(v,(np.integer,)):return int(v)
        if isinstance(v,(np.floating,float)):
            return float(v) if math.isfinite(v) else None
        return v
    return json.dumps(clean(obj),ensure_ascii=False,separators=(',',':'))


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def bins(frame,value,lower,upper):
    result=[]
    for hour,g in frame.groupby('hour_KST'):
        result.append({'hour_KST':int(hour),'n':len(g),'mid_median':float(g[value].median()),
                       'lower_median':float(g[lower].median()),'upper_median':float(g[upper].median()),
                       'mid_min':float(g[value].min()),'mid_max':float(g[value].max())})
    useful=[r for r in result if r['n']>=3]
    span=max(r['mid_median'] for r in useful)-min(r['mid_median'] for r in useful) if len(useful)>=2 else np.nan
    separated=max(r['lower_median'] for r in useful)-min(r['upper_median'] for r in useful) if len(useful)>=2 else np.nan
    return result,len(useful),span,separated


def process_target(target,raw,source_order_backwards):
    """Run exactly the existing pilot boundaries, gaps, and CTI window grouping."""
    original_extractor=pilot.extract_target
    pilot.extract_target=lambda:raw
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            summary,runs,windows=pilot.analyze_signal(save=False)
    finally:
        pilot.extract_target=original_extractor
    itst,direction=target.ITST_ID,target.PDSG_DIRECTION
    runs['ITST_ID']=itst;runs['direction']=direction
    if len(windows):
        windows['ITST_ID']=itst;windows['direction']=direction
    row=target.to_dict()
    row.update(raw_observation_rows=len(raw),valid_window_count=len(windows),
               complete_state_run_count=len(runs),invalid_timestamp_rows=summary['invalid_timestamps'],
               source_order_backward_steps=source_order_backwards,
               timestamp_duplicate_rows=sum(x['timestamp_duplicates'] for x in summary['equipment']),
               conflicting_timestamp_groups=sum(x['conflicts'] for x in summary['equipment']),
               observation_gap_count=sum(x['gaps_over_2s'] for x in summary['equipment']),
               max_observation_gap_seconds=max((x['max_gap_seconds'] for x in summary['equipment']),default=np.nan),
               observation_start_KST=min((x['observed_start_KST'] for x in summary['equipment']),default=''),
               observation_end_KST=max((x['observed_end_KST'] for x in summary['equipment']),default=''),
               equipment_observation_json=jdump(summary['equipment']),
               state_counts_json=jdump(raw.WT_PDSG_STAT_NM.fillna('').value_counts().to_dict()),
               fully_observed_day=False,gap_threshold_seconds=2.,
               CTI_assumption='Movement-Allowed states=WALK; clearance states=FDW; Seoul physical indications unverified',
               interval_estimator='midpoints between observed state transitions; lower/upper from adjacent samples',
               analysis_scope='individual polygon and whole network link measured scopes, not confirmed bounds on full pedestrian route')
    times=pd.to_numeric(raw.TRSM_UTC_TIME,errors='coerce')
    hh=pd.to_datetime(times,unit='ms',utc=True,errors='coerce').dt.tz_convert('Asia/Seoul').dt.hour
    row['observation_rows_by_hour_json']=jdump(hh.value_counts().sort_index().to_dict())
    specs=list(zip(STATES,STATE_PREFIX))+[(s,'other_'+str(i)) for i,s in enumerate(sorted(set(runs.raw_state)-set(STATES)))]
    hourly_states=[]
    for state,prefix in specs:
        current=runs[runs.raw_state.eq(state)]
        state_info=next((x for x in summary['raw_state_summary'] if x['state']==state),None)
        row[prefix+'_raw_state']=state
        row[prefix+'_record_count']=int(raw.WT_PDSG_STAT_NM.eq(state).sum())
        row[prefix+'_complete_run_count']=len(current)
        row[prefix+'_censored_run_count']=state_info['excluded_runs'] if state_info else 0
        for label,column in [('mid','duration_midpoint_seconds'),('lower','duration_lower_seconds'),('upper','duration_upper_seconds')]:
            values=current[column]
            for stat in ['median','min','max','mean']:
                row[f'{prefix}_{label}_{stat}_seconds']=float(getattr(values,stat)()) if len(values) else np.nan
        for hour,g in current.groupby('hour_KST'):
            hourly_states.append({'raw_state':state,'hour_KST':int(hour),'n':len(g),
                'mid_median':float(g.duration_midpoint_seconds.median()),'mid_mean':float(g.duration_midpoint_seconds.mean()),
                'lower_median':float(g.duration_lower_seconds.median()),'upper_median':float(g.duration_upper_seconds.median())})
    row['hourly_state_statistics_json']=jdump(hourly_states)
    row['clearance_raw_state_observed']=bool(raw.WT_PDSG_STAT_NM.isin(['protected-clearance','permissive-clearance']).any())
    stopped=runs[runs.raw_state.eq('stop-And-Remain')]
    hs,nh,sp,sep=bins(stopped,'duration_midpoint_seconds','duration_lower_seconds','duration_upper_seconds')
    row.update(hourly_stop_statistics_json=jdump(hs),stop_hours_ge3=nh,stop_hourly_median_span_seconds=sp,
               stop_hourly_bounds_separation_seconds=sep,
               stop_p90_mid_seconds=float(stopped.duration_midpoint_seconds.quantile(.9)) if len(stopped) else np.nan,
               stop_meaning_scope='raw stop-And-Remain duration; proxy for waiting burden, not measured pedestrian waiting')
    if not len(windows):
        row['hourly_window_statistics_json']='[]'
        row['window_hours_ge3']=0
        return row,pd.DataFrame()
    # Drop the pilot's hardcoded Seoksu distance comparisons before recomputing.
    windows=windows[[c for c in windows if not c.startswith(('polygon_','network_'))]].copy()
    for c in ['MGRNU','MAP_ITST_NM','자치구','A004_KND_C','kind_label','facility_group','LNKG_ID','LNKG_TYPE_CD']:
        windows[c]=target[c]
    windows['window_number']=np.arange(1,len(windows)+1)
    windows['walk_mid_seconds_assumed_CTI']=windows.pop('walk_seconds_assumed_CTI')
    contribution=windows.pop('clearance_seconds_observed_assumed_CTI')
    windows['clearance_encoded_contribution_seconds']=contribution
    windows['clearance_mid_seconds_assumed_CTI']=contribution.where(windows.clearance_state_observed,np.nan)
    windows['clearance_missing_interpretation']='not observed is not proof of physical clearance=0 seconds'
    windows['whole_link_LNKG_LEN_original']=target.network_LNKG_LEN_original
    windows['network_distance_basis']='projected length of whole API WKT, consistent with the Seoksu pilot; original LNKG_LEN retained'
    windows['polygon_distance_basis']='API centerline clipped within historic polygon; not verified curb-to-curb distance'
    windows['other_signal_states_or_gaps_in_window']=False
    # Preserve exact raw-state durations, including the phase preceding/following
    # each window when those state runs themselves have both observed boundaries.
    raw_state_parts=[];stop_before=[];stop_after=[]
    for _,w in windows.iterrows():
        start=pd.Timestamp(w.start_KST);end=pd.Timestamp(w.end_KST)
        eqruns=runs[runs.EQMN_ID.eq(w.EQMN_ID)]
        a=pd.to_datetime(eqruns.start_boundary_midpoint_KST,utc=True,format='mixed')
        b=pd.to_datetime(eqruns.end_boundary_midpoint_KST,utc=True,format='mixed')
        inside=eqruns[(a>=start)&(b<=end)]
        raw_state_parts.append(jdump([{'state':r.raw_state,'mid_s':r.duration_midpoint_seconds,
            'lower_s':r.duration_lower_seconds,'upper_s':r.duration_upper_seconds} for r in inside.itertuples()]))
        before=eqruns[eqruns.raw_state.eq('stop-And-Remain')&(b==start)]
        after=eqruns[eqruns.raw_state.eq('stop-And-Remain')&(a==end)]
        stop_before.append(float(before.iloc[0].duration_midpoint_seconds) if len(before) else np.nan)
        stop_after.append(float(after.iloc[0].duration_midpoint_seconds) if len(after) else np.nan)
    windows['raw_state_durations_in_window_json']=raw_state_parts
    windows['fully_bounded_stop_before_mid_seconds']=stop_before
    windows['fully_bounded_stop_after_mid_seconds']=stop_after
    for key,column in [('combined_mid','combined_midpoint_seconds'),('combined_lower','combined_lower_seconds'),
                       ('combined_upper','combined_upper_seconds'),('walk_mid','walk_mid_seconds_assumed_CTI'),
                       ('clearance_observed_mid','clearance_mid_seconds_assumed_CTI')]:
        for stat in ['median','min','max','mean']:
            row[key+'_'+stat+'_seconds']=float(getattr(windows[column],stat)()) if windows[column].notna().any() else np.nan
    row['windows_with_encoded_clearance_count']=int(windows.clearance_state_observed.sum())
    hw,nh,sp,sep=bins(windows,'combined_midpoint_seconds','combined_lower_seconds','combined_upper_seconds')
    row.update(hourly_window_statistics_json=jdump(hw),window_hours_ge3=nh,
               window_hourly_median_span_seconds=sp,window_hourly_bounds_separation_seconds=sep)
    row['stop_to_allowed_median_ratio']=(row['stop_remain_mid_median_seconds']/row['combined_mid_median_seconds']
                                        if len(stopped) and row['combined_mid_median_seconds']>0 else np.nan)
    for scope,distance in [('polygon',float(target.polygon_crossing_line_length_m)),
                           ('network',float(target.network_projected_length_m))]:
        windows[scope+'_distance_m']=distance
        windows[scope+'_required_speed_mid_mps']=distance/windows.combined_midpoint_seconds
        windows[scope+'_required_speed_lower_mps']=distance/windows.combined_upper_seconds
        windows[scope+'_required_speed_upper_mps']=distance/windows.combined_lower_seconds.replace(0,np.nan)
        for stat in ['median','min','max','mean']:
            row[scope+'_required_speed_mid_'+stat+'_mps']=float(getattr(windows[scope+'_required_speed_mid_mps'],stat)())
        for speed in SPEEDS:
            name=str(speed).replace('.','_');prefix=f'{scope}_speed_{name}'
            required=distance/speed
            windows[prefix+'_required_seconds']=required
            windows[prefix+'_margin_mid_seconds']=windows.combined_midpoint_seconds-required
            windows[prefix+'_margin_lower_seconds']=windows.combined_lower_seconds-required
            windows[prefix+'_margin_upper_seconds']=windows.combined_upper_seconds-required
            outcomes=np.where(windows.combined_lower_seconds>=required,FULFILL,
                              np.where(windows.combined_upper_seconds<required,BELOW,UNCERTAIN))
            windows[prefix+'_comparison']=outcomes
            row[prefix+'_required_seconds']=required
            row[prefix+'_mid_margin_median_seconds']=float(windows[prefix+'_margin_mid_seconds'].median())
            for status in [FULFILL,BELOW,UNCERTAIN]:
                row[prefix+'_'+status+'_count']=int((outcomes==status).sum())
                row[prefix+'_'+status+'_fraction']=float((outcomes==status).mean())
        for slow in ['0_85','0_7']:
            flag=(windows[f'{scope}_speed_1_0_comparison'].eq(FULFILL)&windows[f'{scope}_speed_{slow}_comparison'].eq(BELOW))
            windows[f'{scope}_covers_1_0_but_below_{slow}']=flag
            row[f'{scope}_covers_1_0_but_below_{slow}_count']=int(flag.sum())
            row[f'{scope}_covers_1_0_but_below_{slow}_fraction']=float(flag.mean())
    for speed in SPEEDS:
        name=str(speed).replace('.','_')
        different=windows[f'polygon_speed_{name}_comparison']!=windows[f'network_speed_{name}_comparison']
        row[f'distance_scopes_differ_speed_{name}_count']=int(different.sum())
        row[f'distance_scopes_differ_speed_{name}_fraction']=float(different.mean())
    assert np.allclose(windows.walk_mid_seconds_assumed_CTI+windows.clearance_encoded_contribution_seconds,
                       windows.combined_midpoint_seconds)
    return row,windows


def main():
    if OUT52.exists() or OUT53.exists():
        raise FileExistsError('52 or 53 exists; use saved results instead of scanning the source again')
    targets=pd.read_csv(TARGET,dtype=str,keep_default_na=False)
    assert len(targets)==205 and targets.MGRNU.is_unique
    protected=[TARGET,DATA/'50_서울_석수역_WT_상태구간_20261209.csv',DATA/'51_서울_석수역_WT_합산시간_시험분석_20261209.csv']
    fingerprints={p:sha(p) for p in protected}
    source_stat=SOURCE.stat()
    ids=set(targets.ITST_ID)
    pair_dirs={itst:list(g.PDSG_DIRECTION) for itst,g in targets.groupby('ITST_ID')}
    directions=sorted(set(targets.PDSG_DIRECTION))
    cols=['ITST_ID','EQMN_ID','TRSM_UTC_TIME']+[f'{d}_PDSG_{suffix}' for d in directions for suffix in ['STAT_NM','RMDR_CS']]
    equipment_labels={};state_labels={'':0};state_reverse={0:''}
    backward=Counter();previous={};counts=Counter();selected=0;scanned=0;begun=time.monotonic()
    summaries=[];allwindows=[]
    with tempfile.TemporaryDirectory(prefix='selected_signal_',dir=DATA) as temp:
        paths={(r.ITST_ID,r.PDSG_DIRECTION):Path(temp)/f'{i:03d}.bin' for i,r in enumerate(targets.itertuples())}
        for no,chunk in enumerate(pd.read_csv(SOURCE,usecols=cols,dtype=str,chunksize=250000),1):
            scanned+=len(chunk)
            subset=chunk[chunk.ITST_ID.isin(ids)]
            selected+=len(subset)
            for itst,g in subset.groupby('ITST_ID',sort=False):
                eq=g.EQMN_ID.fillna('<MISSING>')
                for value in eq.unique():
                    if value not in equipment_labels:equipment_labels[value]=len(equipment_labels)
                tt=pd.to_numeric(g.TRSM_UTC_TIME,errors='coerce').to_numpy(dtype=float)
                for direction in pair_dirs[itst]:
                    key=(itst,direction)
                    labels=g[direction+'_PDSG_STAT_NM'].fillna('')
                    for value in labels.unique():
                        if value not in state_labels:
                            code=len(state_labels);state_labels[value]=code;state_reverse[code]=value
                    assert len(state_labels)<256 and len(equipment_labels)<65536
                    a=np.empty(len(g),dtype=DTYPE);a['t']=tt;a['eq']=eq.map(equipment_labels).to_numpy(dtype='uint16')
                    a['state']=labels.map(state_labels).to_numpy(dtype='uint8')
                    a['remaining']=pd.to_numeric(g[direction+'_PDSG_RMDR_CS'],errors='coerce').to_numpy(dtype=float)
                    for code in np.unique(a['eq']):
                        times=a['t'][(a['eq']==code)&np.isfinite(a['t'])]
                        if not len(times):continue
                        prevkey=(key,int(code));seq=np.r_[previous[prevkey],times] if prevkey in previous else times
                        backward[key]+=int((np.diff(seq)<0).sum());previous[prevkey]=times[-1]
                    with paths[key].open('ab') as f:a.tofile(f)
                    counts[key]+=len(a)
            if no%20==0:
                print(f'단일 스트리밍 {scanned:,}행; 대상 교차로 원본행 {selected:,}; {time.monotonic()-begun:.1f}초',flush=True)
        print('STREAM_COMPLETE',scanned,'SELECTED_SOURCE_ROWS',selected,'DIRECTION_RECORDS',sum(counts.values()),flush=True)
        equipment_reverse={v:k for k,v in equipment_labels.items()}
        for i,target in targets.iterrows():
            key=(target.ITST_ID,target.PDSG_DIRECTION)
            if key not in counts:
                raise ValueError(f'Missing target observations: {key}')
            aa=np.fromfile(paths[key],dtype=DTYPE)
            raw=pd.DataFrame({'ITST_ID':target.ITST_ID,'EQMN_ID':[equipment_reverse[int(v)] for v in aa['eq']],
                'TRSM_UTC_TIME':aa['t'],'WT_PDSG_STAT_NM':[state_reverse[int(v)] for v in aa['state']],
                'WT_PDSG_RMDR_CS':aa['remaining']})
            summary,windows=process_target(target,raw,backward[key])
            summaries.append(summary)
            if len(windows):allwindows.append(windows)
            if (i+1)%20==0:
                print(f'상태 구간·관측창 {i+1}/205; 누적 유효 관측창 {sum(len(v) for v in allwindows):,}; {time.monotonic()-begun:.1f}초',flush=True)
    a=pd.DataFrame(summaries);b=pd.concat(allwindows,ignore_index=True)
    assert len(a)==205 and a.MGRNU.is_unique
    assert int(a.valid_window_count.sum())==len(b)
    assert a.valid_window_count.groupby(a.MGRNU).sum().to_dict()==b.MGRNU.value_counts().reindex(a.MGRNU,fill_value=0).to_dict()
    assert all(sha(p)==value for p,value in fingerprints.items())
    final_stat=SOURCE.stat();assert (source_stat.st_size,source_stat.st_mtime_ns)==(final_stat.st_size,final_stat.st_mtime_ns)
    a.to_csv(OUT52,index=False,encoding='utf-8-sig',mode='x')
    b.to_csv(OUT53,index=False,encoding='utf-8-sig',mode='x')
    print('SAVED',len(a),len(b),'SECONDS',time.monotonic()-begun,flush=True)
    print('VALID_WINDOWS_DISTRIBUTION',a.valid_window_count.describe().to_json(),flush=True)


if __name__=='__main__':
    main()
