import argparse, json, re
from pathlib import Path
from collections import Counter
import pandas as pd
from shapely import from_wkt, make_valid
from shapely.ops import unary_union, transform
from shapely.geometry import mapping
from pyproj import Transformer

p=argparse.ArgumentParser()
p.add_argument('--raw', type=Path, default=Path('data/raw/safety_zones/경찰청_서울_보호구역_API_20261202.csv'))
p.add_argument('--master', type=Path, default=Path('data/04_보호구역_마스터.csv'))
p.add_argument('--output', type=Path, default=Path('data'))
p.add_argument('--geometry-only', action='store_true')
a=p.parse_args()
a.output.mkdir(parents=True, exist_ok=True)
d=pd.read_csv(a.raw,dtype=str).fillna('')
d=d[(d.fcltTypeCd=='2')&(d.assignType=='2')&(d.useYn=='Y')].copy()
assert d.ptznMngNo.is_unique

def norm(s): return re.sub(r'[^가-힣a-zA-Z0-9]','',s).lower()
def road(s):
    m=re.search(r'([가-힣0-9·.]+(?:로|길))\s*(\d+(?:-\d+)?)',s)
    return norm(m.group(1))+' '+m.group(2).removesuffix('-0') if m else ''
def name(s): return re.sub(r'^(시립|구립)','',norm(s))
if not a.geometry_only:
    m=pd.read_csv(a.master,dtype=str).fillna('');m=m[m['명단2025']=='1']
else: m=pd.DataFrame(columns=['자치구코드','시설명','위치','시설ID','지정연도'])
# A unique address match or exact normalized name with no conflicting full road address.
links={}; candidates={}
for idx,r in d.iterrows():
    pool=m[m['자치구코드']==r.sggCd]
    ra=road(r.roadNmAddr)
    exact=pool[pool['시설명'].map(name)==name(r.trgtFcltNm)]
    addr=pool[pool['위치'].map(road)==ra] if ra else pool.iloc[:0]
    if len(addr)==1 and (len(exact)==0 or exact.index[0]==addr.index[0]):
        match=addr.iloc[0]; reason='도로명주소'
    elif len(exact)==1 and (not ra or not road(exact.iloc[0]['위치']) or ra==road(exact.iloc[0]['위치'])):
        match=exact.iloc[0]; reason='시설명'
    else:
        candidates[idx]=';'.join(pool.loc[pool.index.isin(exact.index.union(addr.index)),'시설ID']);continue
    links[idx]=(match,reason)
counts=Counter(x[0]['시설ID'] for x in links.values())
t=Transformer.from_crs(5181,4326,always_xy=True)
def parts(g,kind):
    if g.geom_type==kind: return [g]
    return [v for c in getattr(g,'geoms',[]) for v in parts(c,kind)]
rows=[];features=[]
for idx,r in d.iterrows():
    g=from_wkt(r.fturGeomVl)
    polys=parts(g,'Polygon'); pts=parts(g,'Point')
    repaired=sum(not v.is_valid for v in polys)
    fixed=[p for v in polys for p in parts(make_valid(v),'Polygon')]
    geom=unary_union(fixed) if fixed else None
    if geom is not None and not geom.is_valid: geom=make_valid(geom)
    if geom is not None: geom=unary_union(parts(geom,'Polygon'))
    if geom is not None and geom.is_empty: geom=None
    point=pts[0] if len(pts)==1 else None
    lon,lat=t.transform(point.x,point.y) if point is not None else (None,None)
    match,reason=links.get(idx,(None,''))
    if match is not None and counts[match['시설ID']]>1: match=None;reason='중복후보'
    props={'관리번호':r.ptznMngNo,'대표관리번호':r.rprsPtznMngNo,'시설명':r.trgtFcltNm,'자치구코드':r.sggCd,'시설세부유형코드':r.fcltDtlTypeCd,'도로명주소':r.roadNmAddr,'지번주소':r.lotnoAddr,'시설ID':match['시설ID'] if match is not None else '', '지정연도_기존명단':match['지정연도'] if match is not None else '', '명단매칭방식':reason or '미확인','명단후보':candidates.get(idx,''),'시설경도':lon,'시설위도':lat,'폴리곤수':len(polys),'보정폴리곤수':repaired,'경계보유':int(geom is not None),'수집일':'2026-12-02'}
    rows.append(props)
    if geom is not None:
        w=transform(t.transform,geom)
        if not w.is_valid:
            print("WGS84 repair",r.trgtFcltNm)
            w=unary_union(parts(make_valid(w),"Polygon"))
        assert w.is_valid and not w.is_empty
        assert 126<w.bounds[0]<128 and 37<w.bounds[1]<38
        features.append({'type':'Feature','properties':props,'geometry':mapping(w)})
out=pd.DataFrame(rows)
out.to_csv(a.output/'35_서울_노인보호구역_경찰청.csv',index=False,encoding='utf-8-sig')
(a.output/'36_서울_노인보호구역_경찰청_경계.geojson').write_text(json.dumps({'type':'FeatureCollection','features':features},ensure_ascii=False,separators=(',',':')),encoding='utf-8')
print('시설',len(out),'경계',len(features),'보정',out['보정폴리곤수'].sum(),'시설점',out['시설경도'].notna().sum())
print(out['명단매칭방식'].value_counts().to_string())
print('미연결:',out.loc[out['시설ID']=='',['시설명','도로명주소','명단후보']].to_string(index=False) if not a.geometry_only else 'geometry-only')
