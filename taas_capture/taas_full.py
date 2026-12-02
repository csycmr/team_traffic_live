"""TAAS normal UI: 190 elderly zones, 2022–2025, inside and 100 m buffer.
Run from project root. Keep checkpoint directory private until reviewed.
"""
import time
import argparse
import csv
import hashlib
import json
from pathlib import Path
from xml.sax.saxutils import escape
from pyproj import Transformer
from shapely.geometry import shape, LineString
from shapely.ops import transform, split, unary_union
from shapely import wkt

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent if BASE.name in ('taas_capture', 'scripts') else BASE
SOURCE = ROOT / 'data' / '36_서울_노인보호구역_경찰청_경계.geojson'
OUT = BASE / 'FULL_2022_2025_100m_v1'
URL = 'https://taas.koroad.or.kr/gis/mcm/mcl/initMap.do?menuId=GIS_PAE_PTA'
TARGET = 'selectSpotPeriodAccidentInfo.do'
PAIRS = ((2022, 2025), (2023, 2024))
DATE_IDS = ('spaBeforeBeforeSearchTime','spaBeforeAfterSearchTime','spaAfterBeforeSearchTime','spaAfterAfterSearchTime')
REQ_IDS = ('beforeBeforePeriod','beforeAfterPeriod','afterBeforePeriod','afterAfterPeriod')

def project(g, a, b):
    return transform(Transformer.from_crs(a,b,always_xy=True).transform, g)

def parts(g):
    if g.geom_type == 'Polygon':
        return [g]
    if g.geom_type == 'MultiPolygon':
        return list(g.geoms)
    raise RuntimeError(f'Unsupported geometry: {g.geom_type}')

def hole_free(g, depth=0):
    if depth > 30:
        raise RuntimeError('Unable to split polygon holes')
    out = []
    for p in parts(g):
        if not p.interiors:
            out.append(p)
            continue
        from shapely.geometry import Polygon
        q = Polygon(p.interiors[0]).representative_point()
        a,b,c,d = p.bounds
        pieces = list(split(p, LineString([(a-1,q.y),(c+1,q.y)])).geoms)
        if len(pieces)<2:
            pieces = list(split(p, LineString([(q.x,b-1),(q.x,d+1)])).geoms)
        if len(pieces)<2:
            raise RuntimeError('Hole split failed')
        for piece in pieces:
            out.extend(hole_free(piece,depth+1))
    if any(not p.is_valid or p.interiors or p.is_empty for p in out):
        raise RuntimeError('Invalid split output')
    if g.symmetric_difference(unary_union(out)).area > 0.001:
        raise RuntimeError('Polygon split changed area')
    return out

def load():
    data=json.loads(SOURCE.read_text(encoding='utf-8-sig'))
    facilities=[]
    for f in data['features']:
        prop=f['properties']; g=shape(f['geometry'])
        if not g.is_valid: raise RuntimeError('Invalid source geometry')
        local=project(g,4326,5181)
        if not local.is_valid: raise RuntimeError('Invalid projected geometry')
        outer=local.buffer(100,quad_segs=8)
        if not outer.covers(local): raise RuntimeError('Buffer does not contain source')
        # Keep original coordinates for simple inside polygons.
        inside=parts(g) if all(not p.interiors for p in parts(g)) else [project(p,5181,4326) for p in hole_free(local)]
        if str(prop['관리번호']) == '116202023623':
            inside = [
                p for p in inside
                if project(p,4326,5181).area >= 0.000001
            ]
        buffered=[project(p,5181,4326) for p in hole_free(outer)]
        facilities.append((str(prop['관리번호']),prop,{'inside':inside,'buffer100':buffered}))
    facilities.sort(key=lambda f:f[0])
    if len(facilities)!=190 or len({f[0] for f in facilities})!=190:
        raise RuntimeError('Expected 190 unique police management numbers')
    return facilities

def atomic_json(path, obj):
    tmp = path.with_suffix('.tmp')

    tmp.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2),
        encoding='utf-8'
    )

    for attempt in range(10):
        try:
            tmp.replace(path)
            return
        except PermissionError:
            if attempt == 9:
                raise
            print('파일 잠금 해제 대기:', path.name, flush=True)
            time.sleep(2)

def dates(pair):
    a,b=pair
    return dict(zip(DATE_IDS,[f'{a}-01-01',f'{a}-12-31',f'{b}-01-01',f'{b}-12-31']))

def configure(page,pair):
    page.goto(URL,wait_until='domcontentloaded',timeout=60000)
    page.get_by_role('link',name='전후사고 비교분석').click()
    page.get_by_role('link',name='특정지점 분석').click()
    page.locator('#spaPolygon03').get_by_role('radio').check()
    for checkbox in page.locator('#ptsSpaCh1AccidentContent input[name="ACDNT_GAE_CODE"]').all(): checkbox.check()
    page.locator('#ptsSpaSimpleCondition').select_option('42')
    ds=dates(pair)
    actual=page.evaluate('''dates => {
      for (const [id,value] of Object.entries(dates)) {
        const f=$('#'+id); if(!f.length || !f.hasClass('hasDatepicker')) throw Error('Missing '+id);
        const [y,m,d]=value.split('-').map(Number); f.datepicker('setDate',new Date(y,m-1,d));
      }
      return Object.fromEntries(Object.keys(dates).map(id=>[id,$.datepicker.formatDate('yy-mm-dd',$('#'+id).datepicker('getDate'))]));
    }''',ds)
    if actual!=ds: raise RuntimeError(f'Date mismatch {actual}')

def kml(poly,name):
    p=project(poly,4326,3857)
    if p.geom_type!='Polygon' or not p.is_valid or p.interiors: raise RuntimeError('Unsupported KML geometry')
    coords=' '.join(f'{x:.9f},{y:.9f}' for x,y in p.exterior.coords)
    return (f'<kml xmlns="http://earth.google.com/kml/2.0"><Folder><name>OpenLayers export</name><Placemark><name>{escape(name)}</name><description>No description available</description><Polygon><outerBoundaryIs><LinearRing><coordinates>{coords}</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark></Folder></kml>').encode()

def query(context,poly,pair,name):
    page=context.new_page(); alerts=[]
    def dialog(d):
        alerts.append(d.message); print('TAAS:',d.message,flush=True); d.accept()
    page.on('dialog',dialog)
    try:
        configure(page,pair)
        with page.expect_response(lambda r: TARGET in r.url and r.request.method=='POST',timeout=60000) as pending:
            page.locator('#polygonFileSpotPeriodAnalysis').set_input_files({'name':name+'.kml','mimeType':'application/vnd.google-earth.kml+xml','buffer':kml(poly,name)})
        response=pending.value
        if response.status!=200: raise RuntimeError(f'HTTP {response.status}')
        p=response.request.post_data_json
        expected=dict(zip(REQ_IDS,[v.replace('-','') for v in dates(pair).values()]))
        if any(p.get(k)!=v for k,v in expected.items()) or p.get('searchSimpleCondition')!='42' or set(p.get('acdntGaeCode','').split(','))!={'01','02','03','04'} or p.get('zoneYn') is not False:
            raise RuntimeError('Unexpected search conditions')
        actual=wkt.loads(p['spaPolygon']); target=project(poly,4326,5179)
        distance=target.hausdorff_distance(actual)
        if distance>1 or actual.geom_type!='Polygon' or not actual.is_valid:
            raise RuntimeError(f'Geometry mismatch {distance:.3f}m')
        value=response.json()['resultValue']; total=int(value['paginationInfo']['totalRecordCount']); records=value.get('accidentInfoList') or []
        if value.get('areaFlag')!='0' or len(records)!=total:
            raise RuntimeError(f'Rejected or incomplete response: total={total}, received={len(records)}, areaFlag={value.get("areaFlag")}. Pagination not verified; stop.')
        if any('검색 결과가 없습니다' not in a for a in alerts): raise RuntimeError(f'Unexpected dialog: {alerts}')
        rows={}
        for r in records:
            year=int(r['acdnt_year']); no=r.get('acdnt_no')
            if year not in pair or not no: raise RuntimeError('Invalid accident year or ID')
            key=hashlib.sha256(str(no).encode()).hexdigest()
            row={'year':year,'severity':r['acdnt_gae_code'],'deaths':int(r['dprs_cnt']),'serious':int(r['sep_cnt']),'minor':int(r['slp_cnt']),'reported':int(r['inj_aplcnt_cnt'])}
            if key in rows: raise RuntimeError('Duplicate accident within response')
            rows[key]=row
        print(f'{name}: {total}건, 공간 차이 {distance:.3f}m',flush=True)
        page.wait_for_timeout(3000)
        return rows
    finally: page.close()

def merge(dest,src):
    for k,v in src.items():
        if k in dest and dest[k]!=v: raise RuntimeError('Conflicting accident record')
        dest[k]=v

def cache_path(fid,area,pair,i):
    return OUT/fid/f'{area}_{pair[0]}_{pair[1]}_P{i:03}.json'

def get_records(fid,area,polys,pair,context=None):
    result={}
    for i,poly in enumerate(polys,1):
        path=cache_path(fid,area,pair,i)
        fingerprint=hashlib.sha256(poly.wkb).hexdigest()
        if path.exists():
            data=json.loads(path.read_text(encoding='utf-8'))
            if data['geometry']!=fingerprint: raise RuntimeError(f'Checkpoint geometry changed: {path}')
            records=data['records']
        elif context is None: return None
        else:
            records=query(context,poly,pair,f'{fid}_{path.stem}')
            path.parent.mkdir(parents=True,exist_ok=True)
            atomic_json(path,{'geometry':fingerprint,'records':records})
        merge(result,records)
    return result

def summarize(facilities):
    summary=[]; global_rows={y:{'inside':{},'buffer100':{}} for y in range(2022,2026)}
    complete=0
    for fid,prop,areas in facilities:
        facility_rows=[]; sets={}
        for pair in PAIRS:
            a=get_records(fid,'inside',areas['inside'],pair)
            b=get_records(fid,'buffer100',areas['buffer100'],pair)
            if a is None or b is None: break
            if not a.keys()<=b.keys(): raise RuntimeError(f'{fid} {pair}: inside not subset of buffer')
            for k in a:
                if a[k]!=b[k]: raise RuntimeError(f'{fid}: inconsistent accident details')
            for y in pair:
                ai={k:v for k,v in a.items() if v['year']==y}; bi={k:v for k,v in b.items() if v['year']==y}
                sets[y]=(ai,bi)
                row={'관리번호':fid,'시설ID':prop.get('시설ID',''),'시설명':prop['시설명'],'자치구코드':prop['자치구코드'],'지정연도':prop.get('지정연도_기존명단',''),'사고연도':y}
                for label,items in [('내부',ai),('100m포함',bi),('인접외부',{k:v for k,v in bi.items() if k not in ai})]:
                    row[label+'_사고건수']=len(items)
                    for field,kr in [('deaths','사망자수'),('serious','중상자수'),('minor','경상자수'),('reported','부상신고자수')]: row[label+'_'+kr]=sum(v[field] for v in items.values())
                facility_rows.append(row)
        if len(facility_rows)!=4: continue
        complete+=1; summary.extend(sorted(facility_rows,key=lambda r:r['사고연도']))
        for y,(a,b) in sets.items():
            merge(global_rows[y]['inside'],a); merge(global_rows[y]['buffer100'],b)
    if summary:
        path=OUT/'summary.csv'; tmp=path.with_suffix('.tmp')
        with tmp.open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(summary[0]));writer.writeheader();writer.writerows(summary)
        tmp.replace(path)
    totals=[]
    for y,s in global_rows.items():
        a,b=s['inside'],s['buffer100']; totals.append({'year':y,'inside':len(a),'buffer100':len(b),'outside':len(b.keys()-a.keys())})
    atomic_json(OUT/'totals.json',{'complete_facilities':complete,'target_facilities':len(facilities),'totals':totals})
    print(f'완료 시설 {complete}/{len(facilities)}, 결과 {len(summary)}행',flush=True)
    return complete

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--dry-run',action='store_true');parser.add_argument('--limit',type=int,default=None);args=parser.parse_args()
    if args.limit is not None and args.limit<1: parser.error('--limit must be positive')
    facilities=load()
    print('시설:',len(facilities),'내부 폴리곤:',sum(len(f[2]['inside']) for f in facilities),'100m 폴리곤:',sum(len(f[2]['buffer100']) for f in facilities))
    if args.dry_run: return
    OUT.mkdir(parents=True,exist_ok=True)
    manifest={'source_sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(),'pairs':PAIRS,'buffer_m':100,'version':1}
    manifest=json.loads(json.dumps(manifest)); mp=OUT/'manifest.json'
    if mp.exists() and json.loads(mp.read_text(encoding='utf-8'))!=manifest: raise RuntimeError('Source or configuration changed; use a separate output directory')
    atomic_json(mp,manifest)
    from playwright.sync_api import sync_playwright
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=False); context=browser.new_context()
            try:
                for i,(fid,prop,areas) in enumerate(facilities[:args.limit],1):
                    print(f'[{i}/190] {fid} {prop["시설명"]}',flush=True)
                    for pair in PAIRS:
                        a=get_records(fid,'inside',areas['inside'],pair,context)
                        b=get_records(fid,'buffer100',areas['buffer100'],pair,context)
                        if not a.keys()<=b.keys(): raise RuntimeError(f'{fid} {pair}: inside not subset of buffer')
            finally: browser.close()
    finally:
        summarize(facilities)
    print('저장:',OUT)

if __name__=='__main__': main()
