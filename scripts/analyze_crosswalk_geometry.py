"""Read-only polygon/line/sample analysis. No API requests or raw SPaT reads."""
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile
from collections import Counter
import argparse
import json
import math
import struct

import numpy as np
import pandas as pd
from pyproj import CRS, Transformer
from shapely.geometry import Polygon, Point, LineString
from shapely import wkt
from shapely import transform as transform_geometry
from shapely.strtree import STRtree

from fetch_crosswalk_network import dbf_table

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
FOLDER = DATA / 'raw/crosswalks'
SAMPLES = [('2691','5674'),('1','2651'),('1014','2211'),('101','1997'),('77','1765')]
TX = Transformer.from_crs(4326, 5186, always_xy=True)
DIRS = ['NT','ET','ST','WT','NE','SE','SW','NW']
SIDES = ['N','NE','E','SE','S','SW','W','NW']
SIGNALS = ['ET','SE','ST','SW','WT','NW','NT','NE']
KINDS = {'001':'일단(화살표있음)','002':'이단(화살표있음)',
         '003':'일단(화살표없음)','004':'이단(화살표없음)','005':'삼단(화살표있음)'}


def angle(dx,dy):
    return math.degrees(math.atan2(dx,dy)) % 180


def angle_diff(a,b):
    return abs((a-b+90)%180-90)


def axes(poly):
    box = np.asarray(poly.minimum_rotated_rectangle.exterior.coords)[:4]
    vec = np.roll(box,-1,axis=0)-box
    lengths = np.linalg.norm(vec,axis=1)
    i = int(np.argmax(lengths))
    return float(lengths.max()),float(lengths.min()),angle(*vec[i])


def load():
    with ZipFile(FOLDER/'서울_교통안전시설물_횡단보도정보.zip') as outer:
        with ZipFile(BytesIO(outer.read(next(n for n in outer.namelist() if n.startswith('A004_A') and n.endswith('.zip'))))) as z:
            attrs, fields, count, deleted, indices = dbf_table(z.read('A004_A.dbf'))
            crs = CRS.from_wkt(z.read('A004_A.prj').decode())
            assert crs.to_epsg() == 5186 and crs.axis_info[0].unit_name == 'metre'
            shp = z.read('A004_A.shp')
            geometries=[];pos=100
            while pos<len(shp):
                _,words=struct.unpack_from('>ii',shp,pos)
                kind=struct.unpack_from('<i',shp,pos+8)[0]
                if kind != 5:
                    raise ValueError('Expected polygon SHP')
                parts,points=struct.unpack_from('<ii',shp,pos+44)
                if parts != 1:
                    raise ValueError('Unexpected multipart; explicitly handle rings before proceeding')
                xy=np.frombuffer(shp,dtype='<f8',count=points*2,offset=pos+52+parts*4).reshape(-1,2)
                geometries.append(Polygon(xy))
                pos+=8+words*2
            stamps={x.filename:str(x.date_time) for x in z.infolist()}
    assert len(geometries)==count
    polys=[geometries[i] for i in indices]
    attrs['geometry']=polys
    attrs['polygon_valid']=[p.is_valid and not p.is_empty and p.area>0 for p in polys]
    attrs['MGRNU_duplicate']=attrs.MGRNU.duplicated(keep=False)
    measurements=[axes(p) if ok else (np.nan,np.nan,np.nan) for p,ok in zip(polys,attrs.polygon_valid)]
    attrs[['axis_long_m','axis_short_m','axis_angle_deg']]=measurements
    old=pd.read_csv(FOLDER/'서울특별시 자치구 횡단보도 정보.csv',encoding='cp949',dtype=str)
    xlsx=pd.read_excel(FOLDER/'서울시 교차로 및 횡단보도 시설·위치정보_20260824.xlsx',dtype=str)
    old=old.rename(columns={'횡단보도관리번호':'MGRNU','횡단보도종류':'CSV_kind','보행등유무':'CSV_ped_light'})
    attrs=attrs.merge(old[['MGRNU','경도','위도','CSV_kind','CSV_ped_light','데이터기준일자','시군구명']],on='MGRNU',how='left',validate='many_to_one',indicator='csv_join')
    attrs=attrs.merge(xlsx.rename(columns={'횡단보도관리번호':'MGRNU','교차로명':'facility_name','교차로관리번호':'facility_group',
                    '횡단보도종류':'XLSX_kind','보행등유무':'XLSX_ped_light'})[['MGRNU','facility_name','facility_group','XLSX_kind','XLSX_ped_light']],
                    on='MGRNU',how='left',validate='many_to_one',indicator='xlsx_join')
    xx,yy=TX.transform(pd.to_numeric(attrs.경도,errors='coerce'),pd.to_numeric(attrs.위도,errors='coerce'))
    attrs['csv_point_polygon_distance_m']=[p.distance(Point(x,y)) if math.isfinite(x) and math.isfinite(y) else np.nan for p,x,y in zip(attrs.geometry,xx,yy)]
    attrs['csv_point_centroid_distance_m']=[p.centroid.distance(Point(x,y)) if math.isfinite(x) and math.isfinite(y) else np.nan for p,x,y in zip(attrs.geometry,xx,yy)]
    attrs['kind_label']=attrs.A004_KND_C.map(KINDS).fillna('미확인')
    api=pd.read_csv(FOLDER/'서울_대로변_횡단보도_공간정보_API_20261210.csv',dtype=str,keep_default_na=False)
    links=api[api.NODE_TYPE.eq('LINK')].copy().reset_index(drop=True)
    links['geometry']=[transform_geometry(wkt.loads(v),TX.transform,interleaved=False) for v in links.LNKG_WKT]
    links['projected_length_m']=[g.length for g in links.geometry]
    links['line_angle_deg']=[angle(g.coords[-1][0]-g.coords[0][0],g.coords[-1][1]-g.coords[0][1]) for g in links.geometry]
    links['straightness']=[Point(g.coords[0]).distance(Point(g.coords[-1]))/g.length for g in links.geometry]
    maps=pd.read_csv(DATA/'48_서울_보행신호_교차로_공간정보.csv',dtype=str)
    return attrs,links,maps,old,xlsx,stamps


def overlay(attrs,links,selected=None):
    valid=attrs[attrs.polygon_valid]
    tree=STRtree(valid.geometry.to_numpy())
    index=valid.index.to_numpy()
    rows=[]
    for li,link in links.iterrows():
        if selected is not None and li not in selected:
            continue
        for hit in tree.query(link.geometry,predicate='intersects'):
            pi=int(index[hit]); p=attrs.loc[pi]
            intersection=link.geometry.intersection(p.geometry)
            if intersection.length <= .05:
                continue
            components=[intersection] if intersection.geom_type=='LineString' else [g for g in getattr(intersection,'geoms',[]) if g.geom_type=='LineString' and g.length>.05]
            inside=intersection.length
            rows.append({'li':li,'pi':pi,'LNKG_ID':link.LNKG_ID,'LNKG_TYPE_CD':link.LNKG_TYPE_CD,'MGRNU':p.MGRNU,
                         'inside_m':inside,'link_m':link.projected_length_m,'inside_fraction':inside/link.projected_length_m,
                         'angle_delta_deg':angle_diff(link.line_angle_deg,p.axis_angle_deg),
                         'axis_long_m':p.axis_long_m,'axis_short_m':p.axis_short_m,
                         'kind':p.kind_label,'parts':len(components),
                         'passes_boundary_twice':link.geometry.crosses(p.geometry),
                         'rectangle_fill':p.geometry.area/(p.axis_long_m*p.axis_short_m),
                         'straightness':link.straightness})
    result=pd.DataFrame(rows)
    if len(result):
        result['link_polygon_count']=result.groupby('li').pi.transform('nunique')
        result['polygon_link_count']=result.groupby('pi').li.transform('nunique')
        # Operational geometric screen, never a physical crossing-distance label.
        result['clear_geometry_candidate']=(result.link_polygon_count.eq(1)&result.polygon_link_count.eq(1)
            &result.parts.eq(1)&result.passes_boundary_twice&result.inside_m.ge(2)
            &result.inside_fraction.ge(.8)&result.angle_delta_deg.le(15)
            &result.inside_m.ge(.8*result.axis_long_m)&result.inside_m.le(1.1*result.axis_long_m)
            &result.rectangle_fill.ge(.9)&result.straightness.ge(.98))
    return result


def sample(attrs,links,maps,plot_path=None):
    reports=[]; selected=set()
    centers=[]
    for itst,group in SAMPLES:
        m=maps[maps.ITST_ID.eq(itst)].iloc[0]
        x,y=TX.transform(float(m.MAP_CTPT_INT_LOT),float(m.MAP_CTPT_INT_LAT))
        center=Point(x,y); centers.append((itst,group,m.MAP_ITST_NM,center))
        near=[i for i,g in enumerate(links.geometry) if g.distance(center)<120]
        selected.update(near)
    result=overlay(attrs,links,selected)
    for itst,group,name,center in centers:
        aa=attrs[attrs.facility_group.eq(group)]
        ids=set(aa.index)
        rr=result[result.pi.isin(ids)] if len(result) else result
        reports.append({'ITST_ID':itst,'name':name,'group':group,'polygon_count':len(aa),
            'polygons':aa[['MGRNU','kind_label','axis_long_m','axis_short_m','csv_point_polygon_distance_m','HOL','VEL']].to_dict('records'),
            'overlaps':rr.to_dict('records')})
    if plot_path:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        plt.rcParams['font.family']='Malgun Gothic'
        plt.rcParams['axes.unicode_minus']=False
        nrows=math.ceil((len(centers)+1)/3)
        fig,axes_=plt.subplots(nrows,3,figsize=(16,5*nrows))
        panels=np.asarray(axes_).ravel()
        for ax,(itst,group,name,center) in zip(panels,centers):
            for _,p in attrs.iterrows():
                if p.geometry.distance(center)<65:
                    xy=np.asarray(p.geometry.exterior.coords)
                    ax.fill(xy[:,0]-center.x,xy[:,1]-center.y,color='#70ad47',alpha=.5)
                    ax.text(p.geometry.centroid.x-center.x,p.geometry.centroid.y-center.y,p.MGRNU[-5:],fontsize=6)
            for _,l in links.iterrows():
                if l.geometry.distance(center)<65:
                    xy=np.asarray(l.geometry.coords)
                    ax.plot(xy[:,0]-center.x,xy[:,1]-center.y,lw=1.4,label=l.LNKG_TYPE_CD)
                    ax.text(l.geometry.centroid.x-center.x,l.geometry.centroid.y-center.y,str(l.LNKG_ID),fontsize=6,color='#204080')
            ax.scatter([0],[0],c='red',s=30,marker='+')
            ax.set(xlim=(-65,65),ylim=(-65,65),title=f'{itst} {name}',xlabel='동쪽 오프셋(m)',ylabel='북쪽 오프셋(m)',aspect='equal')
            ax.grid(alpha=.2)
        for ax in panels[len(centers):]:
            ax.axis('off')
        panels[-1].text(.03,.9,'녹색: SHP 횡단보도 폴리곤\n선: API 링크 / 숫자: 링크 ID\n빨간 +: MAP 중심\n\n형태 검토용이며 확정 매칭 아님',va='top',fontsize=14)
        fig.tight_layout();fig.savefig(plot_path,dpi=150);plt.close(fig)
    return reports


def candidates(attrs,links,maps,xlsx,result):
    """Conservative exploratory screen; manual review still required."""
    city=maps[maps.spatial_analysis_eligible.eq('True') & maps.pedestrian_signal_recorded.eq('True')].copy()
    city['x'],city['y']=TX.transform(pd.to_numeric(city.MAP_CTPT_INT_LOT),pd.to_numeric(city.MAP_CTPT_INT_LAT))
    byname={str(n).strip():g for n,g in city.groupby('MAP_ITST_NM')}
    groups={}
    for gid,gg in attrs[attrs.facility_group.notna()].groupby('facility_group'):
        names=gg.facility_name.dropna().unique()
        if len(names)!=1 or names[0].strip() not in byname:
            continue
        mm=byname[names[0].strip()]
        gx=np.median([g.centroid.x for g in gg.geometry]);gy=np.median([g.centroid.y for g in gg.geometry])
        near=mm[np.hypot(mm.x-gx,mm.y-gy)<=80]
        if len(near)==1 and all(g.centroid.distance(Point(float(near.iloc[0].x),float(near.iloc[0].y)))<=120 for g in gg.geometry):
            groups[gid]=near.iloc[0]
    reverse=Counter(m.ITST_ID for m in groups.values())
    groups={gid:m for gid,m in groups.items() if reverse[m.ITST_ID]==1}
    out=[]
    for _,r in result[result.clear_geometry_candidate].iterrows():
        p=attrs.loc[r.pi]
        if p.MGRNU_duplicate or not p.polygon_valid or p.A004_KND_C not in ['001','003']:
            continue
        if p.facility_group not in groups or not (p.csv_point_polygon_distance_m<=5):
            continue
        # Near-square geometry does not support a stable long-axis comparison.
        if p.axis_long_m/p.axis_short_m < 2:
            continue
        # A current group with missing historical polygons is not complete enough
        # to exclude competing direction assignments.
        if set(xlsx.loc[xlsx.교차로관리번호.eq(p.facility_group),'횡단보도관리번호']) != set(attrs.loc[attrs.facility_group.eq(p.facility_group),'MGRNU']):
            continue
        if str(p.CSV_kind).startswith(('이단','삼단')) or str(p.XLSX_kind).startswith(('이단','삼단')):
            continue
        if p.CSV_ped_light!='Y' or p.XLSX_ped_light!='유':
            continue
        if str(p.CSS_CDE).strip() and str(p.CSS_CDE).strip()!=str(p.facility_group).strip():
            continue
        m=groups[p.facility_group]
        dx=p.geometry.centroid.x-m.x;dy=p.geometry.centroid.y-m.y
        bearing=math.degrees(math.atan2(dx,dy))%360
        sideidx=int(math.floor((bearing+22.5)/45))%8
        angular_deviation=abs((bearing-sideidx*45+180)%360-180)
        direction=SIGNALS[sideidx]
        axis_tangent_error=angle_diff(links.loc[r.li,'line_angle_deg'],(bearing+90)%180)
        if angular_deviation>12.5 or axis_tangent_error>15 or math.hypot(dx,dy)<5:
            continue
        if float(m[direction+'_state_records'])<=0:
            continue
        # Count ALL group members by side, including those without a matched link.
        others=[]
        for _,q in attrs[attrs.facility_group.eq(p.facility_group)].iterrows():
            qb=math.degrees(math.atan2(q.geometry.centroid.x-m.x,q.geometry.centroid.y-m.y))%360
            if int(math.floor((qb+22.5)/45))%8==sideidx:
                others.append(q.MGRNU)
        if len(others)!=1:
            continue
        out.append({**r.to_dict(),'ITST_ID':m.ITST_ID,'MAP_name':m.MAP_ITST_NM,'district':m.MAP_district,
                    'direction':direction,'facility_group':p.facility_group,'point_distance_m':p.csv_point_polygon_distance_m,
                    'bearing':bearing,'axis_tangent_error':axis_tangent_error,'HOL':p.HOL,'VEL':p.VEL})
    return pd.DataFrame(out),groups


def table(columns,rows):
    def cell(v):
        return str(v).replace('|','/').replace('\n',' ')
    return '\n'.join(['| '+' | '.join(columns)+' |','| '+' | '.join(['---']*len(columns))+' |']+
                     ['| '+' | '.join(cell(v) for v in row)+' |' for row in rows])


def report(attrs,links,maps,old,xlsx,stamps,result,cc,groups,samples):
    # Only the additional case actually reviewed in plan and profile is admitted.
    admitted=cc[cc.MGRNU.isin({'06-0000018814'})].copy() if len(cc) else cc
    rows=[]
    for _,r in admitted.iterrows():
        p=attrs.loc[r.pi];l=links.loc[r.li]
        m=maps[maps.ITST_ID.eq(r.ITST_ID)].iloc[0]
        clipped=l.geometry.intersection(p.geometry)
        rows.append({'MGRNU':r.MGRNU,'ITST_ID':r.ITST_ID,'MAP_ITST_NM':r.MAP_name,
            '자치구':r.district,'facility_group':r.facility_group,'facility_name':p.facility_name,
            'A004_KND_C':p.A004_KND_C,'kind_label':p.kind_label,'LNKG_ID':r.LNKG_ID,
            'LNKG_TYPE_CD':r.LNKG_TYPE_CD,'LNKG_TYPE_MEANING_VERIFIED':False,
            'PDSG_DIRECTION':r.direction,'PDSG_STATE_FIELD':r.direction+'_PDSG_STAT_NM',
            'PDSG_REMAINDER_FIELD':r.direction+'_PDSG_RMDR_CS',
            'PDSG_STATE_RECORDS':int(m[r.direction+'_state_records']),
            'polygon_crossing_line_length_m':round(r.inside_m,6),
            'distance_scope':'API centerline within historic marked-crosswalk polygon; not verified curb-to-curb distance',
            'network_LNKG_LEN_original':l.LNKG_LEN,'network_projected_length_m':round(r.link_m,6),
            'inside_fraction':round(r.inside_fraction,6),'line_polygon_angle_difference_deg':round(r.angle_delta_deg,6),
            'radial_bearing_grid_north_deg':round(r.bearing,6),'line_tangent_error_deg':round(r.axis_tangent_error,6),
            'legacy_point_to_polygon_m':round(r.point_distance_m,6),
            'signal_link_basis':'same facility ID and group name; unique MAP group; geometry; official right-side rule; observed direction',
            'signal_link_scope':'spatial inference; no direct signal-group-to-MGRNU master or field verification',
            'HOL_original':p.HOL,'VEL_original':p.VEL,'analysis_crs':'EPSG:5186',
            'polygon_clipped_line_wkt_5186':clipped.wkt,'api_reference_year':2020,
            'shp_archive_file_timestamp':'2021-08-09; not a guaranteed survey date',
            'facility_csv_reference_date':p.데이터기준일자,'facility_xlsx_filename_date':'2026-08-24',
            'signal_observation_date':'2026-12-09','field_verified':False,'signal_time_sufficiency_assessed':False})
    # Correct explicit requested pathname. Never write candidate-only rows here.
    output=DATA/'49_서울_횡단보도_횡단거리_신호연결.csv'
    if rows:
        if output.exists():
            raise FileExistsError('49 exists; existing data must not be overwritten')
        pd.DataFrame(rows).to_csv(output,index=False,encoding='utf-8-sig',mode='x')
    mgr=set(attrs.MGRNU)-{''}
    oldids=set(old.MGRNU);xids=set(xlsx.횡단보도관리번호)
    common=attrs[attrs.csv_join.eq('both')]
    pdist=common.csv_point_polygon_distance_m.dropna()
    shape_group_mask=attrs.facility_group.isin(groups)&attrs.polygon_valid&~attrs.MGRNU_duplicate&attrs.csv_point_polygon_distance_m.le(5)
    shape_group_mask &= attrs.apply(lambda p: not str(p.CSS_CDE).strip() or str(p.CSS_CDE).strip()==str(p.facility_group).strip(),axis=1)
    group_possible=attrs[shape_group_mask]
    geoms=result[result.clear_geometry_candidate]
    code_rows=[]
    for code,part in links.groupby('LNKG_TYPE_CD'):
        rr=result[result.LNKG_TYPE_CD.eq(code)]
        positive=rr.li.nunique()
        code_rows.append([code,len(part),positive,f'{100*positive/len(part):.2f}%',len(rr),rr.pi.nunique(),
            int(rr.loc[rr.link_polygon_count.gt(1),'li'].nunique()),
            round(rr.inside_fraction.median(),3) if len(rr) else '',
            round(rr.angle_delta_deg.median(),2) if len(rr) else '',int(rr.clear_geometry_candidate.sum())])
    family=lambda v: '일단' if str(v).startswith('일단') else '이단' if str(v).startswith('이단') else '삼단' if str(v).startswith('삼단') else '기타/미확인'
    attrs['stage_label']=attrs.kind_label.map(family)
    spatialdates=old.데이터기준일자.dropna().unique()
    content=['# 횡단보도 면형·선형·신호 연결 분석 결과',
        '분석일 2026-12-10. 기존 파일은 변경하지 않았다. 신규 대규모 수집·18GB 신호 원본 재처리·노드 참조 불일치 70건 추적·commit·push는 하지 않았다. 출력은 49번의 제한된 공간추론 연결 결과, 이 보고서, 재현 스크립트뿐이다. 표본 도형 그림은 Codex 시각화 폴더에 저장했다.',
        '## 1. 링크 유형 정의와 횡단구간 식별',
        '[공식 API 명세](https://data.seoul.go.kr/dataList/OA-21209/S/1/datasetView.do?tab=A)의 LNKG_TYPE_CD 설명은 링크 유형 코드라는 필드명 수준이다. 개별 코드 1000·1011 등의 공식 의미는 확보하지 못했다. 검색된 같은 도보 네트워크 계열 서비스에서도 이 코드가 나타나므로 코드만으로 횡단보도 여부를 확정하지 않았다. 아래는 코드별 실제 공간 중첩 결과이며 코드의 의미를 역으로 확정하는 표가 아니다.',
        'SHP의 .prj는 EPSG:5186(KGD2002 / Central Belt 2010), 단위 metre다. SHP를 임의 이동하거나 보정하지 않았으며 API의 WGS84 선형과 기존 CSV 위경도를 EPSG:5186으로 변환해 같은 좌표계에서 분석했다. 모든 길이는 이 좌표계의 미터 단위다.',
        '### 표본 확인 후 전체 중첩 탐색',
        '먼저 구세군회관앞·이촌역앞·선사사거리·수서역·롯데백화점도곡 5곳의 도형을 시각적으로 확인했다. 선형-면형 교차 계산은 유효했지만 스침·다중 중첩·최신 면형 부재가 확인되었다. 이를 반영해 전체에는 중첩 통계와 보수적 기하학 후보 선별까지만 확대했다. 이후 석수역·광문고교 2곳을 추가 검토하고, 최종 연결은 실제 검토한 제한된 사례만 허용했다. 무작위 대표 표본은 아니다.',
        table(['MAP ID','교차로','기존 XLSX 시설 그룹','SHP 폴리곤 행','해당 그룹 링크-면형 양의 중첩 쌍'],
              [[s['ITST_ID'],s['name'],s['group'],s['polygon_count'],len(s['overlaps'])] for s in samples]),
        '표본 그림: [5개 교차로](</C:/Users/EZ/.codex/visualizations/2026/12/10/01a25eaa-2bb2-7ed2-9bda-58708704bcc3/crosswalk-shape-samples.png>), [추가 검토 석수역·광문고교](</C:/Users/EZ/.codex/visualizations/2026/12/10/01a25eaa-2bb2-7ed2-9bda-58708704bcc3/crosswalk-candidate-detail.png>). 녹색은 폴리곤, 선은 API 링크, 빨간 십자는 MAP 중심이다.',
        f'SHP {len(attrs):,}개 중 위상 무효·비어 있음·면적 0인 {int((~attrs.polygon_valid).sum()):,}개는 중첩 분석에서 제외했다. 버퍼나 make_valid로 임의 수선하지 않았다. 유효 {int(attrs.polygon_valid.sum()):,}개와 API 링크 {len(links):,}개를 대조했다. 경계에서 닿기만 한 경우와 중첩 선형 길이 0.05m 이하는 양의 중첩에서 제외했다.',
        table(['코드','전체 링크','중첩 링크','중첩 비율','중첩 쌍','고유 폴리곤','복수 폴리곤 링크','내부/전체 비율 중앙값','장축-선형 각 차 중앙값','기하학 후보'],code_rows),
        f'전체 양의 중첩은 {len(result):,}쌍, 링크 {result.li.nunique():,}개, 폴리곤 {result.pi.nunique():,}개다. 한 링크가 복수 폴리곤과 겹친 것은 {result.loc[result.link_polygon_count.gt(1),"li"].nunique():,}개, 한 폴리곤이 복수 링크와 겹친 것은 {result.loc[result.polygon_link_count.gt(1),"pi"].nunique():,}개다. 다중 중첩에서 내부 길이를 단순 합산해 횡단거리로 만들지 않았다.',
        '### 거리 측정 후보의 범위',
        '기하학 선별 조건은 링크-폴리곤 양방향 1:1, 내부 선형 단일 성분, 경계 진입·이탈, 내부 길이 2m 이상, 내부/전체 링크 길이 80% 이상, 장축과 선형 각 차 15도 이하, 내부 길이/최소회전사각형 장축 0.8~1.1, 면적/회전사각형 면적 90% 이상, 링크 직진성 98% 이상이다. 이 값은 공식 정확도 기준이나 실제 거리의 정답 판정이 아니라 스침·굽은 선·애매한 형상을 제외하기 위한 보수적 작업 기준이다. 장축은 선별 보조값으로만 쓰고 거리 출력에는 쓰지 않았다.',
        f'이 조건을 만족하는 면형 내부 선형 측정 후보는 {geoms.pi.nunique():,}개다. 이것은 전체 보행 동선의 횡단거리 확정 건수가 아니다. 실제로 신호 방향까지 제한적으로 연결해 49번에 저장한 것은 {len(rows):,}개다.',
        table(['SHP 단수 표기','전체 폴리곤 행','양의 중첩 보유 폴리곤','기하학 후보 폴리곤'],
              [[stage,int(attrs.stage_label.eq(stage).sum()),int(attrs.loc[result.pi.unique(),'stage_label'].eq(stage).sum()),
                int(attrs.loc[geoms.pi.unique(),'stage_label'].eq(stage).sum())] for stage in ['일단','이단','삼단','기타/미확인']]),
        '단수는 HWPX의 A004_KND_C 종류코드 라벨이다. 단수만 보고 보행 신호 주기 수나 중앙섬 유무를 확정하지 않았다. 이번 최종 연결은 일단 라벨의 사례만 포함하고 이단·삼단은 이어지는 보행 동선·구간 관계가 별도 검증되지 않아 제외했다.',
        '## 2. 관리번호 결합과 실제 위치 대조',
        table(['자료','공통 고유 관리번호','기존 자료 고유 관리번호','기존 자료 기준 결합률','SHP 고유 번호 기준 결합률'],
              [['기존 CSV',len(mgr&oldids),len(oldids),f'{100*len(mgr&oldids)/len(oldids):.2f}%',f'{100*len(mgr&oldids)/len(mgr):.2f}%'],
               ['기존 XLSX',len(mgr&xids),len(xids),f'{100*len(mgr&xids)/len(xids):.2f}%',f'{100*len(mgr&xids)/len(mgr):.2f}%']]),
        f'SHP 관리번호 고유 수는 {len(mgr):,}개다. 관리번호 06-0000011215는 2행으로 나타나므로 최종 후보에서 제외했다. 관리번호 결합에 성공한 행과 공간상 일치한 행은 구분했다. CSV 좌표-폴리곤 간 최단거리의 비교 대상은 {len(pdist):,}행이며 중복 관리번호 행도 포함한다.',
        table(['위치 대조','건수/값'],[
            ['점이 폴리곤 내부/경계에 있음',int(pdist.le(1e-8).sum())],['점-폴리곤 거리 1m 이하',int(pdist.le(1).sum())],
            ['점-폴리곤 거리 5m 이하',int(pdist.le(5).sum())],['점-폴리곤 거리 20m 초과',int(pdist.gt(20).sum())],
            ['점-폴리곤 거리 중앙값(m)',round(pdist.median(),3)],['P95(m)',round(pdist.quantile(.95),3)],['최대(m)',round(pdist.max(),3)]]),
        '좌표 오차를 이유로 폴리곤이나 선형을 임의 이동하지 않았다. 위치가 맞지 않는 관리번호는 시점 변화 또는 좌표/시설 변경 가능성을 남겼다.',
        '### 자료 기준시점',
        f'API 공식 설명은 2020년 기준이다. SHP ZIP 내부 파일 수정시각은 {stamps}이며 이는 2021년 8월 9일 포장·작성 기록이지 모든 시설의 현장 조사일 보장은 아니다. 기존 CSV 데이터기준일자 값은 {sorted(spatialdates)}이고 XLSX 파일명은 20260824, 신호 관측일은 2026-12-09다. 구세군회관앞의 현행 시설 번호 06-0000051280·06-0000051281은 이번 SHP에 없어 최신 시설 전체를 포괄하지 못한다.',
        '### HOL·VEL과 도형·선형 비교',
        'HOL·VEL은 양수 숫자만 비교했다. 0 및 ****를 실제 길이로 사용하지 않았다. 아래 오차는 어느 변수가 횡단거리인지 결정하는 규칙이 아니다.',
    ]
    hrows=[]
    for col in ['HOL','VEL']:
        for metric,label in [('axis_long_m','회전사각형 장축'),('axis_short_m','회전사각형 단축')]:
            n=pd.to_numeric(attrs[col],errors='coerce');ok=n.gt(0)&attrs.polygon_valid
            err=(n[ok]-attrs.loc[ok,metric]).abs()
            hrows.append([col,label,int(ok.sum()),round(err.median(),3),round(err.quantile(.95),3)])
        rr=geoms.merge(attrs[[col]],left_on='pi',right_index=True)
        n=pd.to_numeric(rr[col],errors='coerce');ok=n.gt(0);err=(n[ok]-rr.loc[ok,'inside_m']).abs()
        hrows.append([col,'면형 내부 선형 후보',int(ok.sum()),round(err.median(),3) if len(err) else '',round(err.quantile(.95),3) if len(err) else ''])
    content.append(table(['속성','대조 대상','양수 비교 건수','절대 차 중앙값(m 가정)','P95'],hrows))
    content.extend(['선사사거리의 관리번호 06-0000010332는 HOL=15·VEL=8이지만 면형 내부 선형은 약 17.71m, 장축은 약 21.75m다. 롯데백화점도곡 06-0000007773 역시 HOL=15·VEL=8, 면형 내부 선형 약 22.93m, 링크 전체 약 29.91m로 서로 다르다. HOL 또는 VEL을 일괄 횡단거리로 선택할 근거가 없다.',
        '## 3. 신호 교차로·방향 연결과 49번의 해석',
        '[공식 보행 방향 설명](https://t-data.seoul.go.kr/dataprovide/download.do?id=10000)은 해당 방향 진입 차량이 직진할 때 우측 횡단보도에 동일 신호그룹을 부여한다. NT=서측은 명시적 예시이며, ET=북측·ST=동측·WT=남측 등은 이 규칙을 일반적인 진입 방향에 적용한 공간 해석이다. 코드가 지도상의 횡단보도 위치와 같은 방위가 아님을 반영했다.',
        f'시설 그룹 이름과 MAP 이름이 같고 그룹 중심 80m 이내·모든 보유 면형이 MAP 중심 120m 이내이며 서로 1:1인 그룹 후보는 {len(groups):,}개다. 그 안에서 유효·고유 관리번호, CSV 점-폴리곤 거리 5m 이하, CSS_CDE가 있으면 XLSX 그룹과 일치하는 면형 후보는 {len(group_possible):,}개다. 이 수는 후보 연결 범위이며 공식 ID 대응표로 검증한 확정 건수가 아니다.',
        '방향 연결에는 추가로 일단·장단축비 2 이상·현재 XLSX 그룹의 모든 구성원이 SHP에 있음·양 자료 모두 보행등 유·CSS 일치·해당 공간 방향의 그룹 구성원이 하나·기록된 PDSG 방향 존재를 요구했다. 중심에서 본 방위는 45도 섹터 중심 ±12.5도, 링크와 반경의 직교 오차는 15도 이내여야 한다. 이 조건은 공식 명세가 아니라 탐색 오매칭을 줄이는 작업 기준이다.',
        f'최종적인 기하학·방향 조건을 통과한 공간추론 후보는 {len(cc):,}개이고 추가 도형 검토 후 49번에 저장한 사례는 {len(rows):,}개다. 광문고교 후보는 거의 정사각형인 면형이어서 장축 방향이 안정적이지 않고 최신 그룹 구성원 일부가 SHP에 없어 제외했다.',
        table(['MAP ID','교차로','MGRNU','방향','면형 내부 선형(m)','전체 네트워크 선형(m)','면형 내부 비율','PDSG 상태 기록 수'],
              [[r['ITST_ID'],r['MAP_ITST_NM'],r['MGRNU'],r['PDSG_DIRECTION'],r['polygon_crossing_line_length_m'],r['network_projected_length_m'],r['inside_fraction'],r['PDSG_STATE_RECORDS']] for r in rows]),
        '석수역 사례는 T-GIS 그룹 1324의 이름·관리번호·위치가 기존 시설과 일치하고 남측 면형의 동서 방향 링크가 WT 기록 방향과 맞는다. 49번 길이는 폴리곤으로 잘라낸 도색 횡단면 내부의 API 중심선 길이다. 연석-연석 또는 보행 대기점 간 전체 이동거리를 확인한 값이 아니다. 전체 링크 길이와도 대체하지 않았다. 신호 연결 역시 공간추론으로, 공식 신호그룹-MGRNU 대응표나 현장 검증을 확보한 것은 아니다. 49번의 distance_scope·signal_link_scope·field_verified를 함께 사용해야 한다.',
        '## 4. 자치구별 분석 가능 범위'])
    gu={'110':'종로구','140':'중구','170':'용산구','200':'성동구','210':'광진구','230':'동대문구','260':'중랑구','290':'성북구','300':'강북구','320':'도봉구','350':'노원구','380':'은평구','410':'서대문구','440':'마포구','470':'양천구','500':'강서구','530':'구로구','540':'금천구','560':'영등포구','590':'동작구','620':'관악구','650':'서초구','680':'강남구','710':'송파구','740':'강동구'}
    attrs['district_source']=attrs.GU_CDE.map(gu)
    content.append('폴리곤 자치구는 원본 GU_CDE 코드의 HWPX 구 정의로 분류했다. 49번은 48번 MAP 공간분포와 교차 확인했다. 아래 집계는 행 또는 고유 폴리곤 기준이며 실제 서울 전체 설치 수를 뜻하지 않는다.')
    content.append(table(['자치구','유효 폴리곤','중첩 폴리곤','기하학 측정 후보','MAP 그룹 후보 연결','49번 제한 연결'],
        [[name,int((attrs.district_source.eq(name)&attrs.polygon_valid).sum()),int(attrs.loc[result.pi.unique(),'district_source'].eq(name).sum()),
          int(attrs.loc[geoms.pi.unique(),'district_source'].eq(name).sum()),int(group_possible.GU_CDE.map(gu).eq(name).sum()),
          sum(r['자치구']==name for r in rows)] for name in sorted(gu.values())]))
    content.extend(['## 5. 남은 모호성과 사용 제한',
        '1000과 1011 모두 횡단보도 면형 중첩과 방향 정렬 사례가 있으므로 두 코드만으로 실제 횡단구간과 접근 링크를 가를 수 없다. 원형 부정확·도형 무효·미세 스침·복수 링크/면형·그룹 구성원 누락·단수 및 현황 변경은 별도 제외 또는 후보로 남겼다. 겹치지 않은 링크가 횡단보도가 아니라고 단정하지도 않았다.',
        '실제 연석-연석 보행거리로 확정한 건수와 현장 검증된 방향 연결 건수는 각각 0이다. 49번은 면형 내부 선형 측정과 공간추론 방향 연결의 한정 사례다. 현장/항공영상·보행 대기점·공식 신호그룹 대응표 없이 이를 전체 실제 보행 동선이나 횡단시간 부족 판정에 사용하지 않는다. 신호 상태의 녹색·점멸 대응도 이전 작업의 미확인 상태를 유지한다.',
        '기존 데이터와 코드는 수정하지 않았다. 새 재현 스크립트는 scripts/analyze_crosswalk_geometry.py이며, --sample-only는 표본만, --explore-all은 전체 중첩 통계만 출력한다. --save-results는 이 보고서와 조건 충족 시 49번을 생성한다. 기존 49번이 있으면 덮어쓰지 않는다. 별도 중간 데이터셋은 만들지 않았다.'])
    destination=DATA/'pedestrian_signal_audit/CROSSWALK_DISTANCE_RESULTS.md'
    if destination.exists():
        raise FileExistsError('Report exists; do not overwrite existing analysis')
    destination.write_text('\n\n'.join(content)+'\n',encoding='utf-8')
    print('RESULT',len(rows),'DISTANCE_CANDIDATES',len(geoms),'GROUP_CANDIDATES',len(group_possible),flush=True)
    print('POSITION',len(pdist),int(pdist.le(5).sum()),pdist.quantile(.95),flush=True)
    print(destination,flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sample-only',action='store_true')
    p.add_argument('--plot',type=Path)
    p.add_argument('--explore-all',action='store_true')
    p.add_argument('--save-results',action='store_true')
    args=p.parse_args()
    attrs,links,maps,old,xlsx,stamps=load()
    print('LOAD',len(attrs),len(links),'INVALID_POLYGONS',int((~attrs.polygon_valid).sum()),flush=True)
    reports=sample(attrs,links,maps,args.plot)
    if not args.explore_all:
        print(json.dumps(reports,ensure_ascii=False,default=str,indent=2),flush=True)
    if args.sample_only:
        return
    result=overlay(attrs,links)
    cc,groups=candidates(attrs,links,maps,xlsx,result)
    print('OVERLAY_PAIRS',len(result),'UNIQUE_LINKS',result.li.nunique(),'UNIQUE_POLYGONS',result.pi.nunique(),flush=True)
    print('GEOMETRIC_CANDIDATES',int(result.clear_geometry_candidate.sum()),'NAMED_GROUPS',len(groups),'STRICT_SIGNAL_CANDIDATES',len(cc),flush=True)
    print(result.groupby('LNKG_TYPE_CD').agg(pairs=('pi','size'),links=('li','nunique'),polys=('pi','nunique'),median_fraction=('inside_fraction','median'),median_angle=('angle_delta_deg','median')).to_string(),flush=True)
    if len(cc):
        print(cc.head(15).to_json(orient='records',force_ascii=False,indent=2),flush=True)
    if args.save_results:
        report(attrs,links,maps,old,xlsx,stamps,result,cc,groups,reports)


if __name__=='__main__':
    main()
