"""Eight-site virtual OD pilot on existing OA-21208, no invented connections.

Undirected links (no one-way attribute supplied), original LNKG_LEN metre weights.
Target-road crossings require a polygon-supported transverse link or an explicit
OVRP/SBWY_NTW/TNL marker. CRSWK/BLDG alone never authorize a road crossing.
No signal waits, slope/steps, indoor access rights or historical conditions known.
Only a route GeoJSON and a map are saved, not a numbered analysis dataset.
"""
from collections import defaultdict, Counter
import heapq
import json
from pathlib import Path
import time

import numpy as np
import pandas as pd
import shapely
from shapely.geometry import shape, Point, LineString, mapping
from shapely.strtree import STRtree
from shapely.ops import substring
from pyproj import Transformer
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

import analyze_crossing_accident_environment as base

OUT=base.ROOT/'outputs'
BACK=Transformer.from_crs(5186,4326,always_xy=True)


def emit(k,v):base.emit(k,v)


def sites(a):
    rep=base.read('40');ss=[]
    for label,term,road in [('미아사거리역','미아사거리역','도봉로'),
       ('경동시장교차로','경동시장교차로','왕산로'),
       ('청량리전통시장','청량리전통시장','왕산로'),
       ('도화동 아카데미약국','아카데미약국','도화길')]:
        r=rep[rep.지점명.str.contains(term)].iloc[0]
        ss.append({'name':label,'lon':float(r.경도),'lat':float(r.위도),'road':road,'basis':'40번 공식 지역 중심'})
    for label,ident,road in [('길음역·길음로','2023045727','길음로'),
          ('구로동로 온누리부동산','2024169846','구로동로'),
          ('강서로18길 R0005','2022069837','강서로18길'),
          ('동작구 성대로 계령약국','2022101553','성대로')]:
        r=a[a.구분번호.eq(ident)].iloc[0]
        ss.append({'name':label,'lon':float(r.accident_longitude),'lat':float(r.accident_latitude),
                   'road':road,'basis':'67번 사고점 '+ident})
    order=['미아사거리역','경동시장교차로','청량리전통시장','도화동 아카데미약국',
           '길음역·길음로','구로동로 온누리부동산','동작구 성대로 계령약국','강서로18길 R0005']
    return sorted(ss,key=lambda r:order.index(r['name']))


def network():
    d=pd.read_csv(next((base.RAW/'pedestrian_network').glob('*.csv')),dtype=str,keep_default_na=False)
    n=d[d.NODE_TYPE.eq('NODE')].copy().reset_index(drop=True)
    l=d[d.NODE_TYPE.eq('LINK')].copy().reset_index(drop=True)
    n['id']=pd.to_numeric(n.NODE_ID).astype('int64');l['id']=pd.to_numeric(l.LNKG_ID).astype('int64')
    assert n.id.is_unique and l.id.is_unique
    npg=base.projected(shapely.from_wkt(n.NODE_WKT.to_numpy()))
    g=base.projected(shapely.from_wkt(l.LNKG_WKT.to_numpy()))
    lookup=dict(zip(n.id,range(len(n))))
    f=pd.to_numeric(l.BGNG_LNKG_ID).astype('int64').map(lookup)
    t=pd.to_numeric(l.END_LNKG_ID).astype('int64').map(lookup)
    weight=pd.to_numeric(l.LNKG_LEN,errors='coerce').to_numpy()
    ok=f.notna()&t.notna()&np.isfinite(weight)&(weight>0)&shapely.is_valid(g)&~shapely.is_empty(g)
    # Code meanings are not retained in the local codebook. Do not invent a bit
    # interpretation or classify EXPN_CAR_RD from its English abbreviation.
    # This is the supplied pedestrian-service graph, not verified access rights.
    rejected=l.loc[~ok,['LNKG_ID','BGNG_LNKG_ID','END_LNKG_ID']].reset_index(drop=True)
    reject_geoms=g[~np.asarray(ok)]
    ids=np.flatnonzero(ok);fi=f[ok].to_numpy(int);ti=t[ok].to_numpy(int)
    mismatch=np.maximum(shapely.distance(shapely.get_point(g[ids],0),npg[fi]),
                        shapely.distance(shapely.get_point(g[ids],-1),npg[ti]))
    # Exact identity is present in this export; never snap mismatched endpoints.
    good=mismatch<=.001
    ids=ids[good];fi=fi[good];ti=ti[good]
    l=l.iloc[ids].reset_index(drop=True);g=g[ids];w=weight[ids]
    flagged=l[['OVRP','SBWY_NTW','TNL']].eq('1').any(axis=1).to_numpy()
    adj=[[] for _ in range(len(n))]
    for j,(u,v) in enumerate(zip(fi,ti)):
        adj[u].append((v,j));adj[v].append((u,j))
    xy=shapely.get_coordinates(npg)
    graph=base.coo_matrix((np.ones(len(fi)*2),(np.r_[fi,ti],np.r_[ti,fi])),shape=(len(n),len(n)))
    _,component=base.connected_components(graph,directed=False)
    emit('GRAPH',{'source_nodes':len(n),'source_links':len(d)-len(n),'valid_edges':len(l),
       'unresolved_endpoints':int((f.isna()|t.isna()).sum()),'endpoint_mismatches':int((~good).sum()),
       'assumption':'undirected, no direction/access-right attributes; no synthetic links',
       'codes_retained':l.LNKG_TYPE_CD.value_counts().to_dict(),'length':'original LNKG_LEN metres'})
    return n,l,npg,g,w,fi,ti,flagged,adj,xy,component,rejected,reject_geoms


def tangent(line,p):
    s=line.project(p);left=line.interpolate(max(0,s-5));right=line.interpolate(min(line.length,s+5))
    v=np.array([right.x-left.x,right.y-left.y]);return v/np.linalg.norm(v)


def road_crossings(target,g,tree,polys,ptree,flagged):
    """Only transverse crossings, excluding parallel/merely coincident links."""
    hit=tree.query(target,predicate='intersects')
    cross=set();ground=set();polyids={}
    for j in hit:
        line=g[j];inter=line.intersection(target)
        if inter.is_empty:continue
        p=inter.centroid
        rv=tangent(target,p);lv=tangent(line,p)
        if abs(np.dot(rv,lv))>np.cos(np.deg2rad(45)):continue
        cross.add(int(j));matches=[]
        for pi in ptree.query(line,predicate='intersects'):
            poly=polys[pi]
            if not poly.buffer(-.25).is_empty and line.intersection(poly.buffer(-.25)).length>=2 and inter.distance(poly)<.001:
                matches.append(int(pi))
        if matches:ground.add(int(j));polyids[int(j)]=matches
    allowed=ground|{j for j in cross if flagged[j]}
    return cross,allowed,ground,polyids


def endpoints(center,target,rgeoms,g,ltree,flagged,cross):
    basep=target.interpolate(target.project(center));v=tangent(target,basep)
    desired=center
    # Caller supplies a locally selected target segment for each station.
    p=target.interpolate(target.project(desired));v=tangent(target,p);normal=np.array([-v[1],v[0]])
    origin=np.array([p.x,p.y]);ray=LineString([origin-normal*55,origin+normal*55])
    near=ltree.query(ray,predicate='intersects')
    # Other parallel carriageways: representative points must be outside the
    # road centreline envelope, rather than on a median between directions.
    offsets=[0.]
    for line in rgeoms:
        if line.distance(p)>45:continue
        q=line.interpolate(line.project(p));rv=tangent(line,q)
        if abs(np.dot(v,rv))<np.cos(np.deg2rad(25)):continue
        delta=np.array([q.x,q.y])-origin
        if abs(delta@v)<=15:offsets.append(float(delta@normal))
    low,high=min(offsets)-3,max(offsets)+3
    chosen=[]
    for side in [-1,1]:
        candidates=[]
        for j in near:
            if flagged[j] or int(j) in cross:continue
            inter=g[j].intersection(ray)
            if inter.geom_type not in ['Point','MultiPoint']:continue
            points=[inter] if inter.geom_type=='Point' else list(inter.geoms)
            for q in points:
                delta=np.array([q.x,q.y])-origin;across=float(delta@normal)
                if abs(np.dot(tangent(g[j],q),v))<np.cos(np.deg2rad(30)):continue
                if side<0 and across>=low or side>0 and across<=high:continue
                candidates.append((abs(across),int(j),q))
        if not candidates:return None,p,{'status':'양측의평행보행링크미확보','side':side}
        _,j,q=min(candidates,key=lambda x:(x[0],x[1]))
        chosen.append((j,q))
    return chosen,p,{'status':'가상OD·기존링크위·평행방향·도로중심선외측',
         'road_envelope_offsets_m':[low+3,high-3],
         'point_offsets_m':[(np.array([q.x,q.y])-origin).tolist() for _,q in chosen]}


def shortest(A,B,adj,w,g,fi,ti,blocked,allowed,flagged,restricted):
    # State 1 means at least one verified/grade-marked TARGET-road crossing.
    ja,pa=A;jb,pb=B
    if ja in blocked or jb in blocked or restricted and (flagged[ja] or flagged[jb]):return None,[],[],[]
    sa=g[ja].project(pa);sb=g[jb].project(pb)
    seeds=[(int(fi[ja]),w[ja]*sa/g[ja].length,substring(g[ja],0,sa)),
           (int(ti[ja]),w[ja]*(1-sa/g[ja].length),substring(g[ja],sa,g[ja].length))]
    goals={int(fi[jb]):(w[jb]*sb/g[jb].length,substring(g[jb],0,sb)),
           int(ti[jb]):(w[jb]*(1-sb/g[jb].length),substring(g[jb],sb,g[jb].length))}
    dist={};parent={};roots={};heap=[]
    for k,d,geom in seeds:
        state=(k,0)
        if d<dist.get(state,np.inf):dist[state]=d;roots[state]=geom;heapq.heappush(heap,(d,k,0))
    best=np.inf;end=None
    while heap:
        d,k,seen=heapq.heappop(heap);state=(k,seen)
        if d!=dist.get(state):continue
        if d>=best:break
        if seen and k in goals and d+goals[k][0]<best:
            best=d+goals[k][0];end=state
        for nxt,j in adj[k]:
            if j in blocked or restricted and flagged[j]:continue
            ns=(nxt,int(seen or j in allowed));nd=d+w[j]
            if nd<dist.get(ns,np.inf):
                dist[ns]=nd;parent[ns]=(state,j);heapq.heappush(heap,(nd,*ns))
    if end is None:return None,[],[],[]
    state=end;path=[];nodes=[end[0]]
    while state in parent:
        previous,j=parent[state];path.append(j);nodes.append(previous[0]);state=previous
    path=path[::-1];nodes=nodes[::-1]
    geoms=[roots[state]]+[g[j] for j in path]+[goals[end[0]][1]]
    return best,[ja]+path+[jb],nodes,[gg for gg in geoms if gg.geom_type=='LineString' and gg.length>1e-8]


def plot_geom(ax,g,**kw):
    if g.is_empty:return
    if g.geom_type in ['MultiLineString','MultiPolygon','GeometryCollection']:
        for part in g.geoms:plot_geom(ax,part,**kw)
    elif g.geom_type=='Polygon':
        coords=np.asarray(g.exterior.coords);ax.fill(coords[:,0],coords[:,1],**kw)
    elif g.geom_type=='LineString':
        coords=np.asarray(g.coords);ax.plot(coords[:,0],coords[:,1],**kw)


def main():
    started=time.monotonic();OUT.mkdir(exist_ok=True)
    a=base.read('67');ss=sites(a)
    geo=json.loads((base.DATA/'08_서울_자치구_경계.geojson').read_text(encoding='utf-8-sig'))
    seoul=shapely.union_all([base.projected(shape(f['geometry'])) for f in geo['features']])
    r=base.roads(seoul);rg=r.geometry.to_numpy()
    n,l,npg,g,w,fi,ti,flagged,adj,xy,component,rejected,reject_geoms=network();ltree=STRtree(g)
    rejected_tree=STRtree(reject_geoms)
    pf=base.read('56');ok=pf.polygon_valid.eq('True')&pf.MGRNU_duplicate.eq('False')
    pf=pf[ok].reset_index(drop=True);polys=shapely.from_wkt(pf.geometry_wkt_5186.to_numpy());ptree=STRtree(polys)
    cw=base.read('54');clon=pd.to_numeric(cw.경도,errors='coerce');clat=pd.to_numeric(cw.위도,errors='coerce')
    cw=cw[clon.between(126,128)&clat.between(37,38)].reset_index(drop=True)
    cp=base.projected(shapely.points(pd.to_numeric(cw.경도),pd.to_numeric(cw.위도)));ctree=STRtree(cp)
    features=[];rows=[];maps=[]
    plt.rcParams['font.family']='Malgun Gothic';plt.rcParams['axes.unicode_minus']=False
    fig,axes=plt.subplots(4,2,figsize=(19,27));colors=['#d73027','#4575b4','#7b3294']
    for site,ax in zip(ss,axes.flat):
        x,y=base.TX.transform(site['lon'],site['lat']);center=Point(x,y)
        named=r[r.ROAD_NAME.eq(site['road'])].copy();local=named[shapely.distance(named.geometry.to_numpy(),center)<1200]
        if local.empty:raise ValueError('Target road not found: '+site['name'])
        tg=local.geometry.to_numpy();tgtree=STRtree(tg)
        centerline=tg[tgtree.nearest(center)];p=centerline.interpolate(centerline.project(center));v=tangent(centerline,p)
        cross=set();allowed=set();ground=set();blocked=set();pm=defaultdict(set)
        for line in tg:
            c,al,gr,mi=road_crossings(line,g,ltree,polys,ptree,flagged)
            cross|=c;allowed|=al;ground|=gr
            blocked|=c-al
            for j,pis in mi.items():pm[j].update(pis)
        allowed-=blocked;ground-=blocked
        target_union=shapely.union_all(tg)
        rejected_near=rejected_tree.query(center,predicate='dwithin',distance=150)
        features.append({'type':'Feature','geometry':mapping(base.projected(center,BACK)),
            'properties':{'kind':'site_anchor',**site,'unresolved_link_within150m_n':len(rejected_near)}})
        site_rows=[];pathgeoms=[];odpoints=[];used_pairs=set();used_stations=[]
        for pair,offset in enumerate([-40,0,40],1):
            candidates=sorted([z for z in range(-120,121,10) if abs(z-offset)<=80],key=lambda z:(abs(z-offset),abs(z),z))
            pairnodes=None;attempted=[]
            # Nearby stations are substituted using geometry availability alone,
            # never route distance or the desired direction of a finding.
            for actualoffset in candidates:
                attempted.append(actualoffset)
                desired=Point(np.array([p.x,p.y])+v*actualoffset);target=tg[tgtree.nearest(desired)]
                pairnodes,station,evidence=endpoints(desired,target,tg,g,ltree,flagged,cross)
                if pairnodes is not None and all(station.distance(q)>=25 for q in used_stations):break
                pairnodes=None
            ident=f"{ss.index(site)+1}-{pair}"
            if pairnodes is None:
                row={'site':site['name'],'pair':ident,'status':'양측평행링크또는독립지점미확보','mode':'both',
                     'attempted_offsets_m':attempted,'unresolved_link_within150m_n':len(rejected_near)}
                rows.append(row);site_rows.append(row);continue
            used_stations.append(station);evidence['attempted_offsets_m']=attempted
            evidence['actual_station_offset_m']=actualoffset
            A,B=pairnodes;direct=float(A[1].distance(B[1]));odpoints.extend([(pair,'A',A[1]),(pair,'B',B[1])])
            pairkey=tuple((j,round(q.x,3),round(q.y,3)) for j,q in pairnodes)
            if pairkey in used_pairs:
                row={'site':site['name'],'pair':ident,'status':'독립지점쌍미확보·기존쌍중복','mode':'both'}
                rows.append(row);site_rows.append(row);continue
            used_pairs.add(pairkey)
            for endpoint,(j,q) in zip(['A','B'],pairnodes):
                features.append({'type':'Feature','geometry':mapping(base.projected(q,BACK)),
                    'properties':{'kind':'virtual_OD','site':site['name'],'pair':ident,'endpoint':endpoint,
                      'LNKG_ID':int(l.iloc[j].id),'link_fraction':g[j].project(q)/g[j].length,
                      'selection':evidence,'center_basis':site['basis'],'graph_component':int(component[fi[j]])}})
            rawdistance,rawpath,_,rawgeoms=shortest(A,B,adj,w,g,fi,ti,set(),cross,flagged,False)
            rawunverified=sum(j in blocked for j in rawpath)
            for restricted in [False,True]:
                mode='지하철망·육교·터널표기제외' if restricted else '일반'
                distance,path,pnodes,pathparts=shortest(A,B,adj,w,g,fi,ti,blocked,allowed,flagged,restricted)
                row={'site':site['name'],'pair':ident,'mode':mode,'straight_m':direct,
                     'A_LNKG_ID':int(l.iloc[A[0]].id),'B_LNKG_ID':int(l.iloc[B[0]].id),
                     'station_target_offset_m':offset,'station_actual_offset_m':actualoffset,
                     'status':'경로없음' if distance is None else '모형상연결·현장통행미확인',
                     'raw_network_route_m':rawdistance,'raw_network_unverified_target_crossings_n':rawunverified,
                     'unresolved_link_within150m_n':len(rejected_near),
                     'OD_target_road_distances_m':[float(A[1].distance(target_union)),float(B[1].distance(target_union))],
                     'excluded_unverified_target_road_crossing_links':len(blocked)}
                if distance is None:
                    row['status']='망연결단절' if component[fi[A[0]]]!=component[fi[B[0]]] else '횡단시설근거부족·경로미확정'
                    rows.append(row);site_rows.append(row);continue
                pathunion=shapely.union_all(pathparts);pids=sorted({pi for j in path for pi in pm.get(j,[])})
                # Grade-free comparison must also consider the source/target link.
                row['shorter_unverified_alternative']=rawdistance is not None and rawdistance<distance-1
                row.update({'route_m':distance,'additional_m':distance-direct,'detour_ratio':distance/direct,
                   'time_1mps_s':distance,'time_07mps_s':distance/.7,'LINK_IDs':[int(l.iloc[j].id) for j in path],
                   'target_ground_crossing_link_n':sum(j in ground for j in path),
                   'target_unverified_crossing_link_n':sum(j in blocked for j in path),
                   'target_polygon_MGRNUs':pf.iloc[pids].MGRNU.tolist(),
                   'crossing_evidence':'횡단보도면형·차도교차방향' if any(j in ground for j in path) else '입체시설표기만·실제시설미확인',
                   'route_crswk_flag_n':int(l.iloc[path].CRSWK.eq('1').sum()),
                   'route_bldg_flag_n':int(l.iloc[path].BLDG.eq('1').sum()),
                   'route_ovrp_flag_n':int(l.iloc[path].OVRP.eq('1').sum()),
                   'route_subway_flag_n':int(l.iloc[path].SBWY_NTW.eq('1').sum()),
                   'route_tunnel_flag_n':int(l.iloc[path].TNL.eq('1').sum()),
                   'route_expn_car_rd_flag_n':int(l.iloc[path].EXPN_CAR_RD.eq('1').sum()),
                   'stair_use':'속성없음·확인불가','indoor_use':'BLDG불일치로확정불가',
                   'permission_codes':l.iloc[path].LNKG_TYPE_CD.unique().tolist(),
                   'route_unique_node_n':len(set(pnodes)),'route_node_n':len(pnodes)})
                # Facility points are corroboration, not nearest-point snapping.
                ci=ctree.query(pathunion,predicate='dwithin',distance=5)
                row['facility_point_5m_MGRNUs']=cw.iloc[ci].횡단보도관리번호.tolist()
                row['route_polygon_intersection_m']={pf.iloc[pi].MGRNU:float(pathunion.intersection(polys[pi]).length) for pi in pids}
                route_pis=ptree.query(pathunion,predicate='intersects')
                row['all_route_polygon_intersection_m']={pf.iloc[pi].MGRNU:float(pathunion.intersection(polys[pi]).length)
                           for pi in route_pis if pathunion.intersection(polys[pi]).length>=2}
                row['target_facility_records']=cw[cw.횡단보도관리번호.isin(row['target_polygon_MGRNUs'])][
                        ['횡단보도관리번호','횡단보도종류','보행신호등_설치상태']].to_dict('records')
                if row['route_unique_node_n']<row['route_node_n']:row['status']='반복노드경로·공간적추가확인필요'
                if row['shorter_unverified_alternative']:row['status']='짧은미확인횡단연결있음·우회량잠정'
                if distance<direct-.1:row['status']='길이정합성추가확인필요'
                rows.append(row);site_rows.append(row);pathgeoms.append((pair,restricted,pathunion))
                features.append({'type':'Feature','geometry':mapping(base.projected(pathunion,BACK)),
                    'properties':{'kind':'route',**row,'caveat':'가상수요·무방향그래프·대기시간제외·장애물/통행권한/계단미확인'}})
        # Show actual road, network, observed crash points and painted facilities.
        visible=[center]+[q for _,_,q in odpoints]+[gg for _,_,gg in pathgeoms]
        bounds=shapely.union_all(visible).bounds;pad=35
        extent=shapely.box(bounds[0]-pad,bounds[1]-pad,bounds[2]+pad,bounds[3]+pad)
        for j in STRtree(rg).query(extent,predicate='intersects'):plot_geom(ax,rg[j],color='#909090',lw=2,alpha=.6)
        for j in ltree.query(extent,predicate='intersects'):plot_geom(ax,g[j],color='#bbbbbb',lw=.5,alpha=.6)
        for j in rejected_tree.query(extent,predicate='intersects'):
            plot_geom(ax,reject_geoms[j],color='#e69f00',lw=1,linestyle=':',alpha=.8)
            features.append({'type':'Feature','geometry':mapping(base.projected(reject_geoms[j],BACK)),
                'properties':{'kind':'unresolved_network_link','site':site['name'],**rejected.iloc[j].to_dict()}})
        for j in ptree.query(extent,predicate='intersects'):
            plot_geom(ax,polys[j],color='#00a878',alpha=.45)
            features.append({'type':'Feature','geometry':mapping(base.projected(polys[j],BACK)),
                'properties':{'kind':'crosswalk_polygon','site':site['name'],'MGRNU':pf.iloc[j].MGRNU}})
        crash=shapely.points(pd.to_numeric(a.x_5186),pd.to_numeric(a.y_5186));ins=shapely.intersects(crash,extent)
        ax.scatter(pd.to_numeric(a.loc[ins,'x_5186']),pd.to_numeric(a.loc[ins,'y_5186']),s=7,c='#333333',alpha=.35)
        for pair,restricted,gg in pathgeoms:
            plot_geom(ax,gg,color=colors[pair-1],lw=1.8 if restricted else 3,
                       linestyle='--' if restricted else '-',alpha=.85)
        for pair,endpoint,point in odpoints:
            ax.scatter(point.x,point.y,c=colors[pair-1],s=24,edgecolors='white',zorder=6)
            ax.annotate(f'{pair}{endpoint}',(point.x,point.y),fontsize=9)
        ax.set_xlim(extent.bounds[0],extent.bounds[2]);ax.set_ylim(extent.bounds[1],extent.bounds[3]);ax.set_aspect('equal')
        ax.ticklabel_format(useOffset=False,style='plain');ax.tick_params(labelsize=7)
        ax.set_title(site['name']+' / '+site['road'],fontsize=13)
        ax.set_xlabel('EPSG:5186 동서(m)');ax.set_ylabel('남북(m)')
        emit('SITE_RESULTS',[{k:rr.get(k) for k in ['pair','mode','status','straight_m','route_m',
             'additional_m','detour_ratio','raw_network_route_m','target_polygon_MGRNUs']} for rr in site_rows])
    fig.suptitle('가상 횡단 수요 8곳 / 녹색: 횡단보도 면형 · 회색: 기존 망 · 점: 사고\n빨강/파랑/보라: 지점쌍 1/2/3 · 실선: 일반 · 점선: 입체시설 표기 제외\n주황 점선: 노드참조 미해결 링크 / 계단·통행권한·현장 통행 미확인, 신호대기 제외',fontsize=16)
    fig.tight_layout(rect=[0,0,1,.955]);image=OUT/'pedestrian_crossing_access_pilot.png';fig.savefig(image,dpi=160);plt.close(fig)
    output=OUT/'pedestrian_crossing_access_pilot.geojson'
    output.write_text(json.dumps({'type':'FeatureCollection','name':'eight_site_virtual_crossing_pilot',
       'assumptions':{'virtual_demand':True,'signal_wait_included':False,'stair_attributes_available':False,
       'directed':False,'no_synthetic_connections':True,'OD_method':'existing-link interior points; fractional original length, no cross-link connectors',
       'permission_codes':'local code definitions unavailable; service graph connectivity is not verified access permission',
       'source_reference':'OA-21208 baseline2020, work timestamp2026-12-10; polygons2021; facilities2026-03-20'},
       'results':rows,'features':features},ensure_ascii=False,default=lambda v:v.item() if isinstance(v,np.generic) else str(v)),encoding='utf-8')
    emit('SAVED',{'geojson':str(output),'map':str(image),'seconds':round(time.monotonic()-started)})


if __name__=='__main__':main()
