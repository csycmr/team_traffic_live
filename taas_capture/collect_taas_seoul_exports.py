"""Collect official TAAS regional Excel exports through existing public controls.

Used inside collect_seoul_jaywalking.py's persistent Playwright session. Does not
construct unsupported age/sector intersections or overwrite existing files.
"""
import json
from pathlib import Path
from openpyxl import load_workbook


def collect_outside_crossing(page, context, root, year, collection_date='20261211'):
    return _collect_public_pedestrian_export(page,context,root,year,collection_date,
        condition='36',query_label='횡단보도외횡단중 사고',file_scope='횡단보도외횡단중')


def collect_all_pedestrian(page, context, root, year, collection_date='20261211'):
    """Official condition 38; existing UI, Excel and raw JSON workflow reused.

    Captured 2022-2025 populations: 7844/7808/7670/7511. Do not force future
    query counts to those numbers; preserve actual official responses instead.
    """
    return _collect_public_pedestrian_export(page,context,root,year,collection_date,
        condition='38',query_label='보행자 사고',file_scope='보행자사고')


def _collect_public_pedestrian_export(page, context, root, year, collection_date,
                                     *,condition,query_label,file_scope):
    assert condition in ['36','38']
    folder=Path(root)/'data/raw/accidents'
    destination=folder/f'TAAS_서울_{file_scope}_전체연령_{year}_조회{collection_date}.xlsx'
    if destination.exists():
        meta=json.loads(destination.with_suffix('.query.json').read_text(encoding='utf-8'))
        return {'year':year,'file':str(destination),'total':meta['reported_total'],'existing':True}
    for popup in context.pages[1:]:popup.close()
    expected={'ptsRafYearStart':str(year),'ptsRafYearEnd':str(year),'ptsRafSido':'11','ptsRafSigungu':'01'}
    for attempt in range(4):
        for selector,value in expected.items():
            if page.locator('#'+selector).input_value()!=value:
                page.locator('#'+selector).select_option(value)
                page.wait_for_timeout(1200)
        page.wait_for_function('jQuery.active === 0',timeout=30000)
        controls=page.locator('select:visible').evaluate_all('es=>Object.fromEntries(es.map(e=>[e.id,e.value]))')
        if all(controls.get(k)==v for k,v in expected.items()):break
    else:raise RuntimeError('Dependent year/region controls did not stabilize: '+str(controls))
    page.locator('#ptsRafSimpleCondition').select_option(condition)
    for field in page.locator('input[name="ACDNT_GAE_CODE"]:visible').all():field.check()
    page.wait_for_timeout(500)
    controls=page.locator('select:visible').evaluate_all('es=>Object.fromEntries(es.map(e=>[e.id,e.value]))')
    assert controls['ptsRafSido']=='11' and controls['ptsRafSigungu']=='01'
    assert controls['ptsRafYearStart']==controls['ptsRafYearEnd']==str(year),controls
    assert controls['ptsRafSimpleCondition']==condition
    with page.expect_response(lambda r:'selectAccidentInfo.do' in r.url and r.request.method=='POST',timeout=60000) as pending:
        page.get_by_role('link',name='검색',exact=True).first.click()
    response=pending.value
    assert response.status==200
    request=response.request.post_data_json
    assert request['legaldongCode']=='11%' and request['searchSimpleCondition']==condition
    assert request['startAcdntYear']==request['endAcdntYear']==str(year)
    assert set(request['acdntGaeCode'].split(','))=={'01','02','03','04'}
    body=response.json();total=int(body['resultValue']['paginationInfo']['totalRecordCount'])
    with page.expect_popup(timeout=60000) as pending:
        page.get_by_role('link',name='목록보기',exact=True).click()
    listing=pending.value
    listing.get_by_role('button',name='Excel 출력').wait_for(state='visible',timeout=60000)
    conditions=listing.locator('body').inner_text().split('구분번호')[0]
    assert query_label in conditions and '서울특별시' in conditions
    with listing.expect_download(timeout=60000) as pending:
        listing.get_by_role('button',name='Excel 출력').click()
    download=pending.value
    assert Path(download.suggested_filename).suffix=='.xlsx'
    assert not destination.exists()
    download.save_as(destination)
    wb=load_workbook(destination,read_only=True,data_only=True)
    ws=wb.active;rows=ws.iter_rows(values_only=True);header=next(rows)
    ids=[]
    for row in rows:
        if not row[0]:continue
        ids.append(str(row[0]))
        assert str(row[0]).startswith(str(year)) and str(row[3]).startswith('서울특별시')
    wb.close()
    assert len(ids)==len(set(ids))==total
    records=body['resultValue']['accidentInfoList']
    assert len(records)==total
    assert {str(r['serial_no']) for r in records}==set(ids)
    metadata={'source_url':page.url,'query_label':query_label,
        'age_scope':'전체 연령; 별도 연령 필터 미적용','ui_conditions':controls,'download_conditions_text':conditions,
        'request':request,'official_response':body,'reported_total':total,'download_rows':len(ids),'response_record_count':len(records),
        'download_name':download.suggested_filename,'download_columns':list(header),'collection_date':collection_date,
        'position_scope':'The official response contains all cases despite pagination metadata; original x_crdnt/y_crdnt and serial_no/acdnt_no are retained without coordinate conversion'}
    with destination.with_suffix('.query.json').open('x',encoding='utf-8') as f:json.dump(metadata,f,ensure_ascii=False,indent=2)
    listing.close()
    return {'year':year,'file':str(destination),'total':total,'bytes':destination.stat().st_size}


def export_current_annual_stat(stat, root, age_scope='65세이상', collection_date='20261211'):
    """Export public table 7261/7294 after actual UI region/year selection."""
    assert age_scope in ['65세이상','전체연령']
    assert stat.locator('#startYear').input_value()=='2022'
    assert stat.locator('#endYear').input_value()=='2025'
    assert stat.locator('#startMonth').input_value()=='01'
    assert stat.locator('#endMonth').input_value()=='12'
    selections=stat.locator('input[name="dTermsTree01_checkbox"]:checked').evaluate_all('es=>es.map(e=>e.value)')
    assert selections==['960_1100_서울'],selections
    report=next(f for f in stat.frames if 'TypicalAnalysis.jsp' in f.url)
    report.wait_for_function("document.body.innerText.includes('2022') && document.body.innerText.includes('(부상신고자[명])') && !document.body.innerText.includes('조회 중 입니다.')",timeout=60000)
    for label in ['연도','사고건수','사망자수','부상자수','중상자수','경상자수','부상신고자수']:
        assert report.locator('[id="chkBox_'+label+'"]').is_checked(),label
    original_text=report.locator('body').inner_text()
    assert all(str(y) in original_text for y in range(2022,2026))
    if age_scope=='65세이상':assert '65세 이상' in original_text
    conditions=stat.locator('body').inner_text().split('[검색조건]')[-1]
    assert '서울' in conditions
    destination=Path(root)/'data/raw/accidents'/f'TAAS_서울_횡단보도외횡단중_{age_scope}_연도별집계_2022-2025_조회{collection_date}.xlsx'
    assert not destination.exists()
    with stat.expect_download(timeout=60000) as pending:
        report.get_by_title('엑셀(xlsx)',exact=True).click()
    download=pending.value
    assert Path(download.suggested_filename).suffix=='.xlsx'
    download.save_as(destination)
    metadata={'source_url':stat.url,'table_id':'7261' if age_scope=='65세이상' else '7294','table_title':'(횡단보도외횡단중 보행노인) 교통사고' if age_scope=='65세이상' else '(횡단보도외횡단중 보행자) 교통사고',
        'region_condition':selections,'official_condition_text':conditions,
        'start_year':'2022','end_year':'2025','start_month':'01','end_month':'12',
        'age_definition':'보행노인 교통사고: 65세 이상 노인 보행자가 다치거나 사망한 교통사고' if age_scope=='65세이상' else '전체 연령 보행자; 별도 연령 필터 미적용',
        'metrics':['사고건수','사망자수','부상자수','중상자수','경상자수','부상신고자수'],
        'data_resolution':'공식 연도별 집계; 건별 구분번호·좌표 없음; 자체 교차필터를 적용하지 않음',
        'original_report_text':original_text,'download_name':download.suggested_filename,'collection_date':collection_date}
    with destination.with_suffix('.query.json').open('x',encoding='utf-8') as f:json.dump(metadata,f,ensure_ascii=False,indent=2)
    return {'file':str(destination),'bytes':destination.stat().st_size,'resolution':'official annual aggregate'}
