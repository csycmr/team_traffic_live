"""Update the verified market match, then compare current zone geometry with hotspots and cameras."""
from pathlib import Path
import json
import pandas as pd
from pyproj import Transformer
from shapely.geometry import shape, Point
from shapely.ops import transform
from shapely.validation import make_valid

DATA = Path(__file__).resolve().parents[1] / 'data'
CSV = DATA / '35_서울_노인보호구역_경찰청.csv'
GEO = DATA / '36_서울_노인보호구역_경찰청_경계.geojson'
master = pd.read_csv(DATA / '04_보호구역_마스터.csv', dtype=str).fillna('')
z = pd.read_csv(CSV, dtype=str, keep_default_na=False)
g = json.loads(GEO.read_text(encoding='utf-8-sig'))
# Exact name, district, and street (the old list omits house number).
a = master.loc[master['시설ID'].eq('Z186')]
b = z.loc[z['관리번호'].eq('112302029185')]
assert len(a) == len(b) == 1
assert a.iloc[0]['시설명'] == b.iloc[0]['시설명'] == '청량리청과물시장'
assert a.iloc[0]['자치구코드'] == b.iloc[0]['자치구코드'] == '11230'
assert a.iloc[0]['위치'] == '왕산로33길' and '왕산로33길 6' in b.iloc[0]['도로명주소']
assert a.iloc[0]['지정연도'] == '2024' and a.iloc[0]['명단2025'] == '1'
assert not ((z['시설ID']=='Z186') & (z['관리번호']!='112302029185')).any()
assert b.iloc[0]['시설ID'] in ('', 'Z186')
changes = {'시설ID':'Z186', '지정연도_기존명단':'2024', '명단매칭방식':'시설명+도로명(번지생략)', '명단후보':''}
for k,v in changes.items(): z.loc[b.index,k]=v
f = [f for f in g['features'] if str(f['properties']['관리번호'])=='112302029185']
assert len(f)==1
f[0]['properties'].update(changes)
assert z['관리번호'].is_unique and z.loc[z['시설ID']!='','시설ID'].is_unique
assert len(z)==195 and len(g['features'])==190
assert all(shape(f['geometry']).is_valid for f in g['features'])
z.to_csv(CSV,index=False,encoding='utf-8-sig')
GEO.write_text(json.dumps(g,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
cohort=z[z['시설ID'].isin([f'Z{i:03}' for i in range(179,197)])]
print('신규 지정 2023~2024:',len(cohort),'경계 확보:',sum(cohort['경계보유']=='1'))
print(z['명단매칭방식'].value_counts().to_string())

project=Transformer.from_crs(4326,5181,always_xy=True).transform
zones=[(f['properties'], transform(project,shape(f['geometry']))) for f in g['features']]
h=pd.read_csv(DATA/'03_다발지역_서울.csv',dtype={'다발지역FID':str})
h=h[h['사고연도']==2025].copy()
old=pd.read_csv(DATA/'06_다발지역_보호구역_연결.csv',dtype={'다발지역FID':str})
old=old[old['사고연도']==2025].set_index('다발지역FID')
results=[]
for _,r in h.iterrows():
    point=transform(project,Point(r['경도'],r['위도']))
    poly=transform(project,make_valid(shape(json.loads(r['다발지역폴리곤']))))
    hits=[p['시설명'] for p,q in zones if q.intersects(poly)]
    phits=[p['시설명'] for p,q in zones if q.covers(point)]
    dist, nearest=min((q.distance(point),p['시설명']) for p,q in zones)
    results.append({'FID':r['다발지역FID'],'지점':r['지점명'],'기존중첩':int(old.loc[r['다발지역FID'],'경계중첩']), '신규폴리곤중첩':int(bool(hits)), '중심점포함':int(bool(phits)), '신규중첩시설':';'.join(hits), '중심점최근접거리m':round(dist,1),'최근접시설':nearest})
a=pd.DataFrame(results)
print('\n[사고다발지역] 전체',len(a))
print(pd.crosstab(a['기존중첩'],a['신규폴리곤중첩']).to_string())
print('중심점 포함:',a['중심점포함'].sum())
print('\n[중첩 변화 지점]')
print(a[a['기존중첩']!=a['신규폴리곤중첩']].to_string(index=False))

c=pd.read_csv(DATA/'31_서울_무인교통단속카메라.csv',dtype=str).fillna('')
c=c[(c['집계포함']=='1') & c['단속_잠정분류'].str.contains('과속|신호',regex=True)].copy()
c['latitude']=pd.to_numeric(c['latitude'],errors='coerce');c['longitude']=pd.to_numeric(c['longitude'],errors='coerce')
c=c.dropna(subset=['latitude','longitude']);c=c[c['latitude'].between(37,38)&c['longitude'].between(126,128)]
pts=[transform(project,Point(x,y)) for x,y in zip(c['longitude'],c['latitude'])]
records=[]; unique=set()
for p,q in zones:
    inside={i for i,pt in enumerate(pts) if q.covers(pt)}
    unique.update(inside)
    records.append({'시설명':p['시설명'],'자치구코드':p['자치구코드'],'시설ID':p['시설ID'],'카메라기록수':len(inside)})
b=pd.DataFrame(records)
print('\n[최신 경계 내부 카메라] 전체 비교 카메라 기록',len(c))
print('경계 보유 시설',len(b),'카메라 기록 있는 시설',sum(b['카메라기록수']>0),'없는 시설',sum(b['카메라기록수']==0),'중복 제거 내부 카메라 기록',len(unique))
print(b.groupby('자치구코드')['카메라기록수'].agg(경계시설수='size',카메라기록있는시설수=lambda s:(s>0).sum()).to_string())
print('\n[내부 카메라 기록의 잠정 보호구역 분류]')
print(c.iloc[sorted(unique)]['보호구역_잠정분류'].value_counts().to_string())
print('\n주의: 2026년 현재 경계와 카메라 자료, 2025년 사고다발지역. 공간 중첩은 개별 사고 위치 또는 실제 단속 범위가 아님.')

