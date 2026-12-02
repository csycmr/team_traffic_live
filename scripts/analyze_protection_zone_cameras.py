"""Reproduce district camera-record comparison from repository CSVs."""
import csv
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
OUT = DATA / '32_서울_자치구별_보호구역_무인단속카메라.csv'
FIELDS = ['자치구','어린이보호구역수','노인보호구역수','어린이_과속신호_기록수','노인_과속신호_기록수','어린이_불법주정차_기록수','노인_불법주정차_기록수','어린이_100곳당_과속신호_기록수','노인_100곳당_과속신호_기록수','노인_과속신호_기록0건','보호구역기준일','카메라수집일']

def read(name):
    with (DATA / name).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

def main():
    elder = Counter(r['자치구명'] for r in read('04_보호구역_마스터.csv') if r['명단2025']=='1')
    child = Counter(r['자치구'] for r in read('21_서울_어린이보호구역_지정현황_20251231_목록용.csv'))
    cams = read('31_서울_무인교통단속카메라.csv')
    if set(elder)!=set(child) or len(elder)!=25:
        raise ValueError('자치구 불일치')
    counts = Counter()
    for r in cams:
        if r['집계포함']!='1':
            continue
        zone, kind = r['보호구역_잠정분류'], r['단속_잠정분류']
        if zone not in ('어린이','노인'):
            continue
        if r['signguNm'] not in elder:
            raise ValueError('알 수 없는 자치구: '+r['signguNm'])
        if kind in ('과속','신호'):
            counts[r['signguNm'],zone,'과속신호'] += 1
        elif kind=='불법주정차':
            counts[r['signguNm'],zone,kind] += 1
    dates = {r['수집일'] for r in cams}
    if len(dates)!=1:
        raise ValueError('수집일 불일치')
    rows=[]
    for d in elder:
        cs, es = counts[d,'어린이','과속신호'], counts[d,'노인','과속신호']
        rows.append([d,child[d],elder[d],cs,es,counts[d,'어린이','불법주정차'],counts[d,'노인','불법주정차'],f'{100*cs/child[d]:.2f}',f'{100*es/elder[d]:.2f}',int(es==0),'2025-12-31',next(iter(dates))])
    with OUT.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f); w.writerow(FIELDS); w.writerows(rows)
    print(f'{OUT}: {len(rows)}행')
    print('어린이/노인 보호구역:',sum(child.values()),sum(elder.values()))
    print('어린이/노인 과속·신호 기록:',sum(r[3] for r in rows),sum(r[4] for r in rows))
    print('노인 기록 0건 자치구:',sum(r[9] for r in rows))

if __name__=='__main__':
    main()
