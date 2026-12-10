"""Analyze the existing city facility inventory and physical crosswalk geometry.

Writes 54-59 only. Never reads raw signal history or changes existing results.
Long/short rectangle axes are morphology, not city-wide crossing-distance labels.
"""
from pathlib import Path
import hashlib
import json

import numpy as np
import pandas as pd

import analyze_crosswalk_geometry as geometry

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data'
FACILITY=DATA/'raw/crosswalks/서울특별시 자치구 횡단보도 정보.csv'
OUTPUTS={
    54:DATA/'54_서울_횡단보도_시설현황_정제.csv',
    55:DATA/'55_서울_횡단보도_시설설치율_집계.csv',
    56:DATA/'56_서울_횡단보도_면형구조_정제.csv',
    57:DATA/'57_서울_횡단보도_면형구조_집계.csv',
    58:DATA/'58_서울_횡단보도_선형거리후보_보행필요시간.csv',
    59:DATA/'59_서울_횡단보도_거리후보_분포집계.csv'}
FEATURES={'보행등유무':'보행신호등','음향신호기설치여부':'음향신호기',
          '고원식횡단보도유무':'고원식횡단보도','보행자작동신호기유무':'보행자작동신호기'}
GU={'110':'종로구','140':'중구','170':'용산구','200':'성동구','210':'광진구','230':'동대문구',
    '260':'중랑구','290':'성북구','300':'강북구','320':'도봉구','350':'노원구','380':'은평구',
    '410':'서대문구','440':'마포구','470':'양천구','500':'강서구','530':'구로구','540':'금천구',
    '560':'영등포구','590':'동작구','620':'관악구','650':'서초구','680':'강남구','710':'송파구','740':'강동구'}


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def safe_json(obj):
    return json.dumps(obj,ensure_ascii=False,default=lambda v:float(v) if isinstance(v,np.number) else str(v))


def stage(value):
    for text in ['일단','이단','삼단']:
        if str(value).startswith(text):return text
    return '대각선' if '대각선' in str(value) else '기타/미상'


def distribution(series):
    values=pd.to_numeric(series,errors='coerce').replace([np.inf,-np.inf],np.nan).dropna()
    result={'n':len(values),'mean':values.mean(),'min':values.min(),'p01':values.quantile(.01),
            'p10':values.quantile(.1),'p25':values.quantile(.25),'median':values.median(),
            'p75':values.quantile(.75),'p90':values.quantile(.9),'p95':values.quantile(.95),
            'p99':values.quantile(.99),'max':values.max()}
    return result


def aggregate_groups(frame,district,kind):
    yield '서울 전체','전체','전체',frame
    for name,g in frame.groupby(district,dropna=False):yield '자치구',name,'전체',g
    for name,g in frame.groupby(kind,dropna=False):yield '종류','서울 전체',name,g
    for (gu,label),g in frame.groupby([district,kind],dropna=False):yield '자치구·종류',gu,label,g


def facility_analysis():
    df=pd.read_csv(FACILITY,encoding='cp949',dtype=str,keep_default_na=False)
    assert len(df)==40282 and df.횡단보도관리번호.is_unique
    df['종류단수표기']=df.횡단보도종류.map(stage)
    for raw,label in FEATURES.items():
        df[label+'_설치상태']=df[raw].str.strip().str.upper().map({'Y':'설치','N':'미설치'}).fillna('미상')
    df['보행신호등_조건부분모']=df.보행신호등_설치상태.eq('설치')
    df['음향설치_보행신호등미설치_동시기록']=df.음향신호기_설치상태.eq('설치')&df.보행신호등_설치상태.eq('미설치')
    df['작동신호기설치_보행신호등미설치_동시기록']=df.보행자작동신호기_설치상태.eq('설치')&df.보행신호등_설치상태.eq('미설치')
    df['좌표숫자해석가능']=pd.to_numeric(df.경도,errors='coerce').notna()&pd.to_numeric(df.위도,errors='coerce').notna()
    df['분모해석']='보행신호등 설치군은 음향·작동신호기 조건부 현황 분모; 법적 설치대상 판정 아님'
    rows=[]
    for grouping,gu,kind,g in aggregate_groups(df,'시군구명','횡단보도종류'):
        rows.append({'집계구분':grouping,'자치구':gu,'횡단보도종류':kind,'지표':'횡단보도 현황','분모구분':'전체 기록','분모수':len(g),
                     '설치수':np.nan,'미설치수':np.nan,'미상수':np.nan})
        for raw,label in FEATURES.items():
            for denom,sub in [('전체 횡단보도',g),*([('보행신호등 설치 횡단보도',g[g.보행신호등_조건부분모])] if label in ['음향신호기','보행자작동신호기'] else [])]:
                counts=sub[label+'_설치상태'].value_counts()
                y,n,u=(int(counts.get(v,0)) for v in ['설치','미설치','미상'])
                total=len(sub);known=y+n
                rows.append({'집계구분':grouping,'자치구':gu,'횡단보도종류':kind,'지표':label,'원본변수':raw,'분모구분':denom,
                    '분모수':total,'설치수':y,'미설치수':n,'미상수':u,'상태확인수':known,
                    '전체분모_설치기록률_pct':100*y/total if total else np.nan,
                    '상태확인군_설치율_pct':100*y/known if known else np.nan,
                    '미상률_pct':100*u/total if total else np.nan,
                    '미상전부미설치가정_설치율_pct':100*y/total if total else np.nan,
                    '미상전부설치가정_설치율_pct':100*(y+u)/total if total else np.nan,
                    '분모한계':'법정·공학적 설치 대상은 도로속도·폭·교통량·보호구역 등 미보유로 판정 불가',
                    '미상해석':'-·공백·그 외 비Y/N은 미상; 미설치로 합치지 않음',
                    '원본기준일':'2026-03-20'})
        for col in df.columns[:13]:
            missing=g[col].astype(str).str.strip().isin(['','-','NULL','None','nan'])
            rows.append({'집계구분':grouping,'자치구':gu,'횡단보도종류':kind,'지표':'필드 결측/미상','원본변수':col,
                         '분모구분':'전체 기록','분모수':len(g),'미상수':int(missing.sum()),'미상률_pct':100*missing.mean()})
    return df,pd.DataFrame(rows)


def shape_analysis(facilities):
    attrs,links,_,_,_,stamps=geometry.load()
    assert len(attrs)==37324
    attrs['SHP_row_id']=np.arange(1,len(attrs)+1)
    attrs['자치구_SHP']=attrs.GU_CDE.map(GU).fillna('미상')
    attrs['단수표기_SHP']=attrs.kind_label.map(stage)
    attrs['면적_m2']=[g.area if ok else np.nan for g,ok in zip(attrs.geometry,attrs.polygon_valid)]
    attrs['둘레_m']=[g.length if ok else np.nan for g,ok in zip(attrs.geometry,attrs.polygon_valid)]
    attrs['장단축비']=attrs.axis_long_m/attrs.axis_short_m.replace(0,np.nan)
    attrs['회전사각형충전율']=attrs.면적_m2/(attrs.axis_long_m*attrs.axis_short_m)
    attrs['원형도_4piA_P2']=4*np.pi*attrs.면적_m2/(attrs.둘레_m**2)
    attrs['중심X_5186']=[g.centroid.x for g in attrs.geometry]
    attrs['중심Y_5186']=[g.centroid.y for g in attrs.geometry]
    inverse=geometry.Transformer.from_crs(5186,4326,always_xy=True)
    attrs['중심경도'],attrs['중심위도']=inverse.transform(attrs['중심X_5186'],attrs['중심Y_5186'])
    for col in ['HOL','VEL']:
        vals=pd.to_numeric(attrs[col],errors='coerce')
        attrs[col+'_숫자']=vals
        attrs[col+'_값상태']=np.where(vals.isna(),'결측·해석불가',np.where(vals.eq(0),'0값',np.where(vals.gt(0),'양수','음수')))
    result=geometry.overlay(attrs,links)
    candidates=result[result.clear_geometry_candidate].copy()
    assert len(candidates)==1553 and candidates.pi.nunique()==1553
    attrs['API양의중첩보유']=attrs.index.isin(result.pi)
    attrs['기존1553_선형측정후보']=attrs.index.isin(candidates.pi)
    attrs['geometry_wkt_5186']=[g.wkt for g in attrs.geometry]
    attrs['SHP자료시점']='ZIP 내부 2021-08-09 작성·포장 기록; 현장조사일 미확인'
    attrs['형상지표해석']='장축·단축은 형상지표; 실제 보행방향 거리·도색폭으로 확정하지 않음'
    tidy_cols=['SHP_row_id','MGRNU','HISID','GU_CDE','자치구_SHP','CSS_CDE','A004_KND_C','kind_label','단수표기_SHP',
        'polygon_valid','MGRNU_duplicate','면적_m2','둘레_m','axis_long_m','axis_short_m','axis_angle_deg','장단축비',
        '회전사각형충전율','원형도_4piA_P2','HOL','VEL','HOL_숫자','VEL_숫자','HOL_값상태','VEL_값상태',
        'csv_join','CSV_kind','csv_point_polygon_distance_m','API양의중첩보유','기존1553_선형측정후보',
        '중심X_5186','중심Y_5186','중심경도','중심위도','geometry_wkt_5186','SHP자료시점','형상지표해석']
    summaries=[]
    for grouping,gu,kind,g in aggregate_groups(attrs,'자치구_SHP','kind_label'):
        summaries.append({'집계구분':grouping,'자치구':gu,'종류':kind,'분석대상':'SHP 행 현황','지표':'건수',
            '전체행':len(g),'고유관리번호':g.MGRNU.nunique(),'유효도형수':int(g.polygon_valid.sum()),
            '무효도형수':int((~g.polygon_valid).sum()),'중복관리번호행':int(g.MGRNU_duplicate.sum()),
            'API중첩도형수':int(g.API양의중첩보유.sum()),'선형거리후보수':int(g['기존1553_선형측정후보'].sum())})
        for col in ['면적_m2','둘레_m','axis_long_m','axis_short_m','장단축비','회전사각형충전율','원형도_4piA_P2']:
            summaries.append({'집계구분':grouping,'자치구':gu,'종류':kind,'분석대상':'유효 SHP','지표':col,**distribution(g.loc[g.polygon_valid,col])})
        for col in ['HOL','VEL']:
            counts=g[col+'_값상태'].value_counts()
            summaries.append({'집계구분':grouping,'자치구':gu,'종류':kind,'분석대상':'SHP 속성 전체','지표':col+'_값상태',
                '전체행':len(g),'양수수':int(counts.get('양수',0)),'0값수':int(counts.get('0값',0)),
                '숫자해석불가수':int(counts.get('결측·해석불가',0)),
                '숫자해석불가율_pct':100*counts.get('결측·해석불가',0)/len(g)})
            summaries.append({'집계구분':grouping,'자치구':gu,'종류':kind,'분석대상':'양수 속성값만','지표':col,
                             **distribution(g.loc[g[col+'_숫자'].gt(0),col+'_숫자'])})
    for col in ['HOL','VEL']:
        positive=attrs.loc[attrs[col+'_숫자'].gt(0),col+'_숫자']
        for value,count in positive.value_counts().items():
            summaries.append({'집계구분':'양수속성값 빈도','자치구':'서울 전체','종류':'전체','분석대상':'SHP 양수 속성값',
                '지표':col,'속성값':value,'빈도':int(count),'양수값내비율_pct':100*count/len(positive)})
    # Compare the selected candidates AND broader observed overlays. The original
    # selection explicitly conditions on long-axis agreement, so it is circular
    # to call good agreement in 1553 an independent validation of an estimator.
    broad=result[(result.link_polygon_count==1)&(result.polygon_link_count==1)]
    for label,cohort in [('기존1553_선별조건포함',candidates),('선별전_일대일양의중첩',broad),('전체양의중첩쌍',result)]:
        for name,rr in [('전체',cohort),*list(cohort.groupby('kind'))]:
            for axis in ['axis_long_m','axis_short_m']:
                diff=rr[axis]-rr.inside_m
                summaries.append({'집계구분':'형상·선형 비교','자치구':'서울 전체','종류':name,'분석대상':label,
                    '지표':axis,'중첩쌍수':len(rr),'고유도형수':rr.pi.nunique(),
                    '차이평균_m':diff.mean(),'차이중앙값_m':diff.median(),'절대차중앙값_m':diff.abs().median(),
                    '절대차P95_m':diff.abs().quantile(.95),'상대절대차중앙값_pct':(100*diff.abs()/rr.inside_m).median(),
                    '절대차2m이내_pct':100*diff.abs().le(2).mean(),
                    '상대차20pct이내_pct':100*(diff.abs()/rr.inside_m).le(.2).mean(),
                    '해석':'1553은 내부길이/장축 0.8~1.1·각도15도·충전율0.9 등으로 사전선별됨; 독립 검증 아님'})
    candidate_rows=[]
    current=facilities.set_index('횡단보도관리번호')
    for _,r in candidates.iterrows():
        p=attrs.loc[r.pi];l=links.loc[r.li]
        row={'MGRNU':p.MGRNU,'SHP_row_id':p.SHP_row_id,'자치구_SHP':p.자치구_SHP,
            'SHP종류':p.kind_label,'단수표기_SHP':p.단수표기_SHP,'A004_KND_C':p.A004_KND_C,
            'LNKG_ID':r.LNKG_ID,'LNKG_TYPE_CD':r.LNKG_TYPE_CD,'면형내_선형길이_m':r.inside_m,
            '전체API링크_투영길이_m':r.link_m,'API_LNKG_LEN_원문':l.LNKG_LEN,'면형내_전체링크비':r.inside_fraction,
            'axis_long_m':p.axis_long_m,'axis_short_m':p.axis_short_m,'장단축비':p.장단축비,
            '장축차이_m':p.axis_long_m-r.inside_m,'단축차이_m':p.axis_short_m-r.inside_m,
            '선형_장축_방향차_deg':r.angle_delta_deg,'면적_m2':p.면적_m2,'회전사각형충전율':r.rectangle_fill,
            'HOL_원문':p.HOL,'VEL_원문':p.VEL,'CSS_CDE':p.CSS_CDE,'시설교차로명':p.facility_name,
            'SHP중심경도':p.중심경도,'SHP중심위도':p.중심위도,
            '면형내선형_WKT_5186':l.geometry.intersection(p.geometry).wkt,
            '기존CSV위치차_m':p.csv_point_polygon_distance_m,
            '거리해석':'개별 과거 면형 내부 선형; 실제 연석간·다단 전체 동선의 확정거리 아님',
            '선별한계':'기존 1553 선별조건 유지; 장축일치로 선별된 편향과 이단 과대표집 있음',
            '기준시점':'API 설명 2020년; SHP 파일 작성 2021-08-09; 시설 CSV 2026-03-20'}
        if p.MGRNU in current.index:
            f=current.loc[p.MGRNU]
            row.update(기존CSV매칭=True,시설자료자치구=f.시군구명,시설자료종류=f.횡단보도종류,
                       시설자료주소=f.소재지지번주소,현황기준일=f.데이터기준일자)
            for label in FEATURES.values():row[label+'_설치상태']=f[label+'_설치상태']
            row['시설종류표기일치']=p.kind_label==f.횡단보도종류
            row['시설공간연계_5m이내']=bool(p.csv_point_polygon_distance_m<=5)
        else:row.update(기존CSV매칭=False,시설공간연계_5m이내=False)
        for scope,distance in [('면형내',r.inside_m),('전체링크',r.link_m)]:
            for speed in [1.,.85,.7]:row[f'{scope}_필요시간_{str(speed).replace(".","_")}mps_초']=distance/speed
        row['기하학_필요시간추가_0_7대비1_0_초']=r.inside_m/.7-r.inside_m
        candidate_rows.append(row)
    distances=pd.DataFrame(candidate_rows)
    distance_summaries=[]
    for grouping,gu,kind,g in aggregate_groups(distances,'자치구_SHP','SHP종류'):
        distance_summaries.append({'집계구분':grouping,'자치구':gu,'종류':kind,'지표':'후보 건수','n':len(g),
            '면형30m초과수':int(g['면형내_선형길이_m'].gt(30).sum()),'면형40m초과수':int(g['면형내_선형길이_m'].gt(40).sum()),
            '면형30m초과율_pct':100*g['면형내_선형길이_m'].gt(30).mean(),
            '전체링크30m초과수':int(g['전체API링크_투영길이_m'].gt(30).sum()),
            '시설매칭수':int(g.기존CSV매칭.sum()),'시설공간연계5m수':int(g.시설공간연계_5m이내.sum())})
        metrics=['면형내_선형길이_m','전체API링크_투영길이_m','기하학_필요시간추가_0_7대비1_0_초']+[c for c in distances if '_필요시간_' in c]
        for col in metrics:distance_summaries.append({'집계구분':grouping,'자치구':gu,'종류':kind,'지표':col,**distribution(g[col])})
    return attrs[tidy_cols],pd.DataFrame(summaries),distances,pd.DataFrame(distance_summaries)


def print_findings(clean,rates,shapes,shape_stats,distances,distance_stats):
    allrates=rates[(rates.집계구분=='서울 전체')&(rates.지표!='필드 결측/미상')]
    print('FACILITY_TOTALS',allrates.to_json(orient='records',force_ascii=False),flush=True)
    gu_audio=rates[(rates.집계구분=='자치구')&(rates.지표=='음향신호기')&(rates.분모구분=='보행신호등 설치 횡단보도')]
    print('AUDIO_DISTRICT',gu_audio[['자치구','분모수','설치수','미설치수','전체분모_설치기록률_pct']].sort_values('전체분모_설치기록률_pct').to_json(orient='records',force_ascii=False),flush=True)
    print('FACILITY_KINDS',clean.횡단보도종류.value_counts().to_dict(),flush=True)
    print('PHYSICAL_STAGE',shapes.단수표기_SHP.value_counts().to_dict(),flush=True)
    print('PHYSICAL_DISTRIBUTIONS',shape_stats[(shape_stats.집계구분=='서울 전체')].to_json(orient='records',force_ascii=False),flush=True)
    print('AXIS_COMPARISONS',shape_stats[shape_stats.집계구분.eq('형상·선형 비교')].to_json(orient='records',force_ascii=False),flush=True)
    print('CANDIDATE_TOTALS',distance_stats[distance_stats.집계구분.eq('서울 전체')].to_json(orient='records',force_ascii=False),flush=True)
    print('DISTRICT_DISTANCE',distance_stats[(distance_stats.집계구분=='자치구')&(distance_stats.지표=='후보 건수')].sort_values('면형30m초과수',ascending=False).to_json(orient='records',force_ascii=False),flush=True)
    current=distances[distances.시설공간연계_5m이내]
    print('LONG_WITH_FACILITIES',current.sort_values('면형내_선형길이_m',ascending=False)[['MGRNU','자치구_SHP','시설교차로명','면형내_선형길이_m','전체API링크_투영길이_m','보행신호등_설치상태','음향신호기_설치상태','시설자료주소']].head(20).to_json(orient='records',force_ascii=False),flush=True)
    for threshold in [0,30,40]:
        g=current[(current.면형내_선형길이_m>threshold)&current.보행신호등_설치상태.eq('설치')]
        print('CANDIDATE_AUDIO',threshold,len(g),g.음향신호기_설치상태.value_counts().to_dict(),flush=True)


def main():
    if any(p.exists() for p in OUTPUTS.values()):raise FileExistsError('Existing 54-59 outputs must not be overwritten')
    protected=[FACILITY,DATA/'raw/crosswalks/서울_교통안전시설물_횡단보도정보.zip',DATA/'49_서울_횡단보도_횡단거리_신호연결.csv',
        DATA/'50_서울_석수역_WT_상태구간_20261209.csv',DATA/'51_서울_석수역_WT_합산시간_시험분석_20261209.csv']
    original={p:digest(p) for p in protected}
    clean,rates=facility_analysis()
    shapes,shape_stats,distances,distance_stats=shape_analysis(clean)
    assert len(clean)==40282 and len(shapes)==37324 and len(distances)==1553
    assert clean.groupby('시군구명').size().sum()==40282
    for label in FEATURES.values():assert clean[label+'_설치상태'].isin(['설치','미설치','미상']).all()
    assert original=={p:digest(p) for p in protected}
    for number,frame in [(54,clean),(55,rates),(56,shapes),(57,shape_stats),(58,distances),(59,distance_stats)]:
        frame.to_csv(OUTPUTS[number],index=False,encoding='utf-8-sig',mode='x')
        print('SAVED',number,len(frame),OUTPUTS[number].name,flush=True)
    print_findings(clean,rates,shapes,shape_stats,distances,distance_stats)


if __name__=='__main__':main()
