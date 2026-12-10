"""Read-only source analysis of Seoul pedestrian SPaT history.

Run from any directory: python scripts/analyze_pedestrian_signals.py
Only the requested fields are parsed, in chunks. Compact temporary binary records
are partitioned by intersection/equipment, sorted one partition at a time, then
removed. No source is changed. Raw state runs are diagnostics, NOT green phases
or complete cycles. 47 is deliberately gated off until a pedestrian state codebook
and phase/cycle rules have been independently verified.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import tempfile
import time

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DIRS = ('NT', 'ET', 'ST', 'WT', 'NE', 'SE', 'SW', 'NW')
STATES = [f'{d}_PDSG_STAT_NM' for d in DIRS]
REMAINS = [f'{d}_PDSG_RMDR_CS' for d in DIRS]
COLS = ['ITST_ID', 'EQMN_ID', 'REG_DT', 'TRSM_UTC_TIME', *STATES, *REMAINS]
DTYPE = np.dtype([('t', '<i8'), ('h', '<u8'), ('s', 'u1', (8,)), ('r', '<f4', (8,))])
NAT = np.iinfo(np.int64).min
SOURCE_URL = 'https://t-data.seoul.go.kr/dataprovide/trafficdataviewopenapi.do?data_id=10381'
DIRECTION_URL = 'https://t-data.seoul.go.kr/dataprovide/download.do?id=10000'


def save_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str), encoding='utf-8')


def read_csv(path, **kwargs):
    return pd.read_csv(path, usecols=COLS, dtype={c: 'string' for c in COLS}, **kwargs)


def sample(path, rows):
    df = read_csv(path, nrows=rows)
    results = {'rows': len(df), 'scope': 'file prefix only; not representative of all intersections',
               'columns': COLS, 'missing': df.isna().sum().to_dict(),
               'states': {c: df[c].value_counts(dropna=False).astype(int).to_dict() for c in STATES}}
    # Test the hypothesis on successive same-state countdowns without transitions.
    evidence = []
    for key, g in df.groupby(['ITST_ID', 'EQMN_ID'], dropna=False, sort=False):
        t = pd.to_numeric(g.TRSM_UTC_TIME, errors='coerce').astype(float)
        dt = t.diff() / 1000
        for d, s, r in zip(DIRS, STATES, REMAINS):
            remain = pd.to_numeric(g[r], errors='coerce').astype(float)
            dec = -remain.diff()
            ok = (dt.between(.5, 1.5) & (g[s] == g[s].shift()).fillna(False)
                  & remain.between(0, 35999) & remain.shift().between(0, 35999) & (dec > 0))
            ratio = (dec[ok] / dt[ok]).dropna()
            if len(ratio):
                evidence.append({'ITST_ID': key[0], 'EQMN_ID': key[1], 'direction': d,
                                 'pairs': len(ratio), 'median_raw_units_per_second': float(ratio.median()),
                                 'median_interval_seconds': float(dt[ok].median()),
                                 'median_abs_error_seconds_at_0_1': float((dec[ok] / 10 - dt[ok]).abs().median())})
    results['countdown_unit_evidence'] = evidence
    results['unit_definition'] = {'seconds_per_unit': .1, 'source': SOURCE_URL,
                                  'note': 'field label says centiseconds, value description explicitly says 1/10 second'}
    return results


def facility_audit(folder, signal_ids):
    tables = {}
    csvs, excels = [], []
    for p in sorted(folder.glob('*.csv')):
        for enc in ('utf-8-sig', 'cp949'):
            try:
                d = pd.read_csv(p, encoding=enc, dtype=str)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ValueError(f'Unsupported CSV encoding: {p}')
        csvs.append(d)
        tables[p.name] = {'rows': len(d), 'encoding': enc, 'columns': list(d.columns),
                         'missing': d.isna().sum().to_dict()}
    for p in sorted(folder.glob('*.xlsx')):
        for sheet, d in pd.read_excel(p, sheet_name=None, dtype=str).items():
            excels.append(d)
            info = {'rows': len(d), 'columns': list(d.columns), 'missing': d.isna().sum().to_dict()}
            if '교차로관리번호' in d:
                ids = set(d['교차로관리번호'].dropna().str.strip())
                overlap = sorted(ids & signal_ids)
                info.update(unique_intersection_management_ids=len(ids),
                            numeric_id_overlap_count=len(overlap), numeric_id_overlap=overlap,
                            signal_ids_without_numeric_overlap=sorted(signal_ids - ids))
            tables[p.name + ':' + sheet] = info
    if csvs and excels:
        a = pd.concat(csvs, ignore_index=True)
        b = pd.concat(excels, ignore_index=True)
        if '횡단보도관리번호' in a and '횡단보도관리번호' in b:
            aa, bb = a['횡단보도관리번호'].dropna(), b['횡단보도관리번호'].dropna()
            tables['crosswalk_id_audit'] = {'csv_unique': aa.nunique(), 'xlsx_unique': bb.nunique(),
                'csv_duplicate_id_rows': int(aa.duplicated().sum()),
                'xlsx_duplicate_id_rows': int(bb.duplicated().sum()),
                'shared_unique_ids': len(set(aa) & set(bb))}
    return {'tables': tables, 'intersection_identity_verified': False,
            'reason': 'Numeric overlap is only a candidate. Signal source has no name or coordinate; no authoritative crosswalk between ITST_ID and facility management ID was found.',
            'individual_crosswalk_mapping_verified': False,
            'mapping_requirements': ['authoritative ITST_ID/name/coordinate master and facility ID correspondence',
                'signal group/direction to crosswalk mapping or surveyed endpoints and traffic approach geometry',
                'coordinate reference system of XLSX X/Y; verified crossing lengths'],
            'direction_definition_source': DIRECTION_URL,
            'direction_note': 'NT is the crossing to the right of the north entering vehicle (west side), not simply a north-side crossing. Diagonal/multiple crossings require geometry.'}


def analyze(args):
    started = time.monotonic()
    source = args.input.resolve()
    before = source.stat()
    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    audit = out / 'pedestrian_signal_audit'
    audit.mkdir(exist_ok=True)
    sample_result = sample(source, args.sample_rows)
    # Convert pd.NA keys to ordinary strings for stable JSON.
    sample_result['states'] = {c: {str(k): int(v) for k, v in counts.items()}
                               for c, counts in sample_result['states'].items()}
    save_json(audit / 'sample.json', sample_result)
    if args.sample_only:
        print(json.dumps(sample_result, ensure_ascii=False, default=str), flush=True)
        return
    stats = defaultdict(Counter)
    equipments = defaultdict(set)
    reg_bounds = {}
    previous = {}
    partitions = {}
    labels = {'': 0}
    state_counts = {d: Counter() for d in DIRS}
    missing = Counter()
    total = 0
    with tempfile.TemporaryDirectory(prefix='pedestrian_signal_', dir=out) as tmp:
        for chunk_no, df in enumerate(read_csv(source, chunksize=args.chunksize), 1):
            missing.update({c: int(v) for c, v in df.isna().sum().items()})
            total += len(df)
            # Missing IDs are isolated as a diagnostic group, never invented IDs.
            df[['ITST_ID', 'EQMN_ID']] = df[['ITST_ID', 'EQMN_ID']].fillna('<MISSING>')
            any_state = df[STATES].notna().any(axis=1)
            any_remain = df[REMAINS].notna().any(axis=1)
            for d, s in zip(DIRS, STATES):
                state_counts[d].update({str(k): int(v) for k, v in df[s].value_counts().items()})
            for key, g in df.groupby(['ITST_ID', 'EQMN_ID'], sort=False):
                itst, eq = key
                st = stats[itst]
                equipments[itst].add(eq)
                st['record_count'] += len(g)
                st['pedestrian_state_rows'] += int(any_state.loc[g.index].sum())
                st['pedestrian_any_field_rows'] += int((any_state | any_remain).loc[g.index].sum())
                regs = pd.to_datetime(g.REG_DT, errors='coerce')
                st['invalid_reg_dt_rows'] += int(regs.isna().sum())
                if regs.notna().any():
                    lo, hi = regs.min(), regs.max()
                    old = reg_bounds.get(itst, (lo, hi))
                    reg_bounds[itst] = (min(lo, old[0]), max(hi, old[1]))
                times = pd.to_numeric(g.TRSM_UTC_TIME, errors='coerce').to_numpy(dtype=float, na_value=np.nan)
                valid = np.isfinite(times) & (times == np.floor(times)) & (times > 0) & (times < 4102444800000)
                st['invalid_trsm_time_rows'] += int((~valid).sum())
                a = np.zeros(len(g), dtype=DTYPE)
                a['t'] = NAT
                a['t'][valid] = times[valid].astype('int64')
                # Fingerprint only selected analytical fields, not unrelated vehicle signals.
                a['h'] = pd.util.hash_pandas_object(g[COLS], index=False).to_numpy(dtype='uint64')
                for j, (d, s, r) in enumerate(zip(DIRS, STATES, REMAINS)):
                    vals = g[s].fillna('')
                    for val in vals.unique():
                        if val not in labels:
                            if len(labels) >= 255:
                                raise ValueError('Too many state labels for compact record format')
                            labels[val] = len(labels)
                    a['s'][:, j] = vals.map(labels).to_numpy(dtype='uint8')
                    raw = pd.to_numeric(g[r], errors='coerce').to_numpy(dtype=float, na_value=np.nan)
                    a['r'][:, j] = raw
                    st[d + '_state_records'] += int(g[s].notna().sum())
                    st[d + '_remainder_records'] += int(g[r].notna().sum())
                    st[d + '_both_records'] += int((g[s].notna() & g[r].notna()).sum())
                    st[d + '_remainder_parse_errors'] += int((g[r].notna().to_numpy() & np.isnan(raw)).sum())
                    st[d + '_remainder_ge_36000'] += int((raw >= 36000).sum())
                    st[d + '_remainder_negative'] += int((raw < 0).sum())
                good_t = a['t'][valid]
                if len(good_t):
                    seq = np.r_[previous[key], good_t] if key in previous else good_t
                    st['source_order_backward_steps'] += int((np.diff(seq) < 0).sum())
                    previous[key] = good_t[-1]
                if key not in partitions:
                    partitions[key] = Path(tmp) / f'{len(partitions):06d}.bin'
                with partitions[key].open('ab') as f:
                    a.tofile(f)
            print(f'chunk={chunk_no} rows={total:,} intersections={len(stats)} elapsed_s={time.monotonic()-started:.1f}', flush=True)
        # Exact time diagnostics use sorted UNIQUE timestamps, so reversed input and
        # chunk boundaries do not manufacture gaps. One equipment partition in RAM.
        raw_runs = []
        interval_hist = Counter()
        labels_rev = {v: k for k, v in labels.items()}
        for key, p in partitions.items():
            itst, eq = key
            st = stats[itst]
            a = np.fromfile(p, dtype=DTYPE)
            st['selected_field_duplicate_fingerprint_rows'] += len(a) - len(np.unique(a['h']))
            a = a[a['t'] != NAT]
            a.sort(order='t')
            t, indices, counts = np.unique(a['t'], return_index=True, return_counts=True)
            st['equipment_duplicate_timestamp_rows'] += int((counts - 1).sum())
            conflict = np.zeros(len(t), dtype=bool)
            for k in np.flatnonzero(counts > 1):
                conflict[k] = len(np.unique(a['h'][indices[k]:indices[k] + counts[k]])) > 1
            st['equipment_conflicting_timestamp_groups'] += int(conflict.sum())
            a = a[indices]
            if not len(a):
                continue
            lo, hi = int(t[0]), int(t[-1])
            st['trsm_start_ms'] = min(st.get('trsm_start_ms', lo), lo)
            st['trsm_end_ms'] = max(st.get('trsm_end_ms', hi), hi)
            dt = np.diff(t) / 1000
            interval_hist.update({str(k): int(v) for k, v in Counter(np.round(dt, 3)).items()})
            gaps = dt > args.gap_seconds
            st['equipment_gap_count'] += int(gaps.sum())
            st['equipment_gap_elapsed_seconds'] += float(dt[gaps].sum())
            st['equipment_max_gap_seconds'] = max(st.get('equipment_max_gap_seconds', 0), float(dt.max()) if len(dt) else 0)
            st['equipment_unique_timestamps'] += len(t)
            # Raw-label runs only. A boundary is trusted only at an observed state
            # change with <= gap threshold, no missing states or time conflicts.
            for j, d in enumerate(DIRS):
                ss = a['s'][:, j]
                breaks = ((ss[1:] != ss[:-1]) | gaps | conflict[1:] | conflict[:-1])
                starts = np.r_[0, np.flatnonzero(breaks) + 1]
                ends = np.r_[starts[1:] - 1, len(t) - 1]
                accum = defaultdict(Counter)
                for b, e in zip(starts, ends):
                    code = int(ss[b])
                    if code == 0:
                        continue
                    c = accum[code]
                    c['raw_runs'] += 1
                    left = (b > 0 and not conflict[b] and not conflict[b-1]
                            and 0 < t[b]-t[b-1] <= args.gap_seconds*1000
                            and ss[b-1] != 0 and ss[b-1] != code)
                    right = (e+1 < len(t) and not conflict[e] and not conflict[e+1]
                             and 0 < t[e+1]-t[e] <= args.gap_seconds*1000
                             and ss[e+1] != 0 and ss[e+1] != code)
                    if left and right:
                        c['bounded_raw_runs'] += 1
                        c['duration_lower_sum_seconds'] += (t[e]-t[b])/1000
                        c['duration_upper_sum_seconds'] += (t[e+1]-t[b-1])/1000
                    else:
                        c['censored_raw_runs'] += 1
                for code, c in accum.items():
                    n = c['bounded_raw_runs']
                    raw_runs.append({'ITST_ID': itst, 'EQMN_ID': eq, 'direction': d,
                        'raw_state': labels_rev[code], **c,
                        'mean_duration_lower_seconds': c['duration_lower_sum_seconds']/n if n else None,
                        'mean_duration_upper_seconds': c['duration_upper_sum_seconds']/n if n else None,
                        'physical_signal_meaning_verified': False, 'complete_cycles_counted': 0})
        run_frame = pd.DataFrame(raw_runs)
        for column in ('raw_runs', 'bounded_raw_runs', 'censored_raw_runs'):
            if column in run_frame:
                run_frame[column] = run_frame[column].fillna(0).astype('int64')
        run_frame.to_csv(audit / 'raw_state_run_diagnostics.csv', index=False, encoding='utf-8-sig')
    rows = []
    for itst, st in sorted(stats.items()):
        bounds = reg_bounds.get(itst, ('', ''))
        row = {'ITST_ID': itst, 'equipment_count': len(equipments[itst]),
               'EQMN_IDs': '|'.join(sorted(equipments[itst])), **st,
               'REG_DT_start_unzoned': str(bounds[0]), 'REG_DT_end_unzoned': str(bounds[1]),
               'pedestrian_signal_recorded': bool(st['pedestrian_state_rows']),
               'gap_threshold_seconds': args.gap_seconds,
               'record_missing_assessment': 'gap_detected' if st['equipment_gap_count'] else 'no_gap_above_threshold_in_observed_span',
               'full_day_coverage_verified': False, 'facility_id_identity_verified': False}
        for side in ('start', 'end'):
            ms = st.get(f'trsm_{side}_ms')
            row[f'TRSM_{side}_UTC'] = str(pd.to_datetime(ms, unit='ms', utc=True)) if ms else ''
        rows.append(row)
    summary = pd.DataFrame(rows).fillna(0)
    summary.to_csv(out / '46_서울_보행신호_교차로별_관측현황.csv', index=False, encoding='utf-8-sig')
    facility = facility_audit(args.crosswalk_dir, set(stats) - {'<MISSING>'})
    save_json(audit / 'facility_join_audit.json', facility)
    after = source.stat()
    equipment_intersections = defaultdict(list)
    for itst, eqs in equipments.items():
        for eq in eqs:
            equipment_intersections[eq].append(itst)
    report = {'source': str(source), 'source_bytes': before.st_size,
        'source_size_mtime_unchanged': (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns),
        'rows': total, 'unique_intersections': len(set(stats) - {'<MISSING>'}),
        'unique_equipment': len(set().union(*equipments.values()) - {'<MISSING>'}),
        'equipment_ids_with_multiple_intersection_ids': {eq: sorted(ids) for eq, ids in equipment_intersections.items() if len(ids) > 1 and eq != '<MISSING>'},
        'intersections_with_pedestrian_states': sum(bool(v['pedestrian_state_rows']) for k,v in stats.items() if k != '<MISSING>'),
        'direction_state_counts': {d: dict(c) for d,c in state_counts.items()},
        'missing_fields': dict(missing), 'interval_seconds_histogram': dict(interval_hist),
        'elapsed_seconds': time.monotonic()-started, 'chunksize': args.chunksize,
        'gap_threshold_seconds': args.gap_seconds,
        'gap_definition': 'Successive unique valid equipment timestamps separated by more than threshold; evidence of observation interruption, not proof of lost packets. No guaranteed expected cadence or full-day schedule.',
        'duplicate_definition': 'Duplicate timestamp counts exact; selected-field duplicate count uses pandas uint64 fingerprint (collision theoretically possible). Conflicting timestamps are excluded from trusted run boundaries.',
        'time_note': 'TRSM is epoch milliseconds. REG_DT is retained without assigning timezone. API examples show different local packet clock and UTC registration clock; do not infer sensor delay from naive subtraction.',
        'unit_definition': sample_result['unit_definition'],
        'state_semantics_verified': False,
        'output_47_created': False,
        'reason_47_withheld': 'API gives raw state names but no verified pedestrian green/flashing-green mapping or complete-cycle rules. Raw state intervals are not walkable green durations.',
        'run_method': 'Sorted by intersection/equipment and UTC millisecond; same timestamp collapsed for diagnostics, conflicting records censor boundaries. Missing states, gaps and file edges censor runs. Lower/upper duration bounds account for sampling intervals. No phase cycle is called complete.',
        'remaining_time_note': 'Values >=36000 are flagged without inventing sentinel meanings; never summed or treated as green durations.',
        'facility_identity_verified': False, 'crossing_sufficiency_conclusion': None}
    save_json(audit / 'summary.json', report)
    print(json.dumps({k:v for k,v in report.items() if k not in ('interval_seconds_histogram','missing_fields')}, ensure_ascii=False, default=str), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=ROOT / 'data/raw/traffic_signals/20261209_서울_신호제어기_신호및잔여시간.csv')
    parser.add_argument('--crosswalk-dir', type=Path, default=ROOT / 'data/raw/crosswalks')
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'data')
    parser.add_argument('--chunksize', type=int, default=100000)
    parser.add_argument('--sample-rows', type=int, default=10000)
    parser.add_argument('--sample-only', action='store_true')
    parser.add_argument('--gap-seconds', type=float, default=2.0)
    args = parser.parse_args()
    if args.chunksize <= 0 or args.sample_rows <= 0 or args.gap_seconds <= 0:
        parser.error('chunk size, sample size and gap threshold must be positive')
    analyze(args)


if __name__ == '__main__':
    main()
