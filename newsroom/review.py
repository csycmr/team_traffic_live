"""S04 검수·승인: 원문 근거/본문 해시 확인, 자동 PASS 실패 시 승인 차단."""
import os, json, re, hashlib, hmac
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from sqlalchemy import text
from openai import OpenAI
from pydantic import BaseModel, Field
from newsroom.persistence import checked_facts
from newsroom.photo_markers import strip_markers

CHECKS=["수치·산식·분모를 원자료와 대조","연도·지역·단위 확인","원인·효과·폴리곤 비율 과장 없음","출처 및 원문 대조 범위 확인"]
def decode(v): return json.loads(v) if isinstance(v,str) else v

def context(conn,id,locked=False):
    sql="""SELECT a.*,i.analysis_id AS idea_analysis_id FROM articles a
           JOIN story_ideas i ON a.story_idea_id=i.id WHERE a.id=:id"""
    row=conn.execute(text(sql+(" FOR UPDATE" if locked else "")),{"id":id}).mappings().first()
    if not row: raise ValueError("기사를 찾을 수 없습니다.")
    a=dict(row)
    a["validation_result"]=decode(a["validation_result"]) if a["validation_result"] else None
    a["evidence"]=[]
    edges=conn.execute(text("SELECT evidence_role,analysis_id,source_document_id FROM article_evidence WHERE article_id=:id ORDER BY id"),{"id":id}).mappings().all()
    for edge in edges:
        e=dict(edge); rid=e["analysis_id"] if e["evidence_role"]=="STATISTIC" else e["source_document_id"]
        if e["evidence_role"]=="STATISTIC":
            x=conn.execute(text("SELECT facts_json,source_info_json,verification_status,data_as_of FROM analysis_snapshots WHERE id=:id"),{"id":rid}).mappings().first() if rid else None
        else:
            x=conn.execute(text("SELECT title,source_url,source_org,content_excerpt,verification_status FROM source_documents WHERE id=:id"),{"id":rid}).mappings().first() if rid else None
        e["payload"]=dict(x) if x else None
        if x and e["evidence_role"]=="STATISTIC":
            e["payload"]["facts_json"]=decode(e["payload"]["facts_json"])
            e["payload"]["source_info_json"]=decode(e["payload"]["source_info_json"])
        a["evidence"].append(e)
    return a

def digest(a):
    material=[(e["evidence_role"],e["analysis_id"],e["source_document_id"],e["payload"]) for e in a["evidence"]]
    return hashlib.sha256(json.dumps([a["title"],a["content"],material],sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()

def grounding(a):
    errors=[]; stats=[e for e in a["evidence"] if e["evidence_role"]=="STATISTIC"]
    if len(stats)!=1 or stats[0]["analysis_id"]!=a["idea_analysis_id"]:
        errors.append({"category":"SOURCE","reason":"기사거리와 연결된 통계 근거가 정확히 하나 필요합니다."})
    for e in a["evidence"]:
        p=e["payload"]
        if not p: errors.append({"category":"SOURCE","reason":"연결 근거 누락"})
        elif e["evidence_role"]=="STATISTIC" and (p["verification_status"]!="PASSED" or not checked_facts(p["facts_json"])):
            errors.append({"category":"FACT_SHEET","reason":"검증되지 않은 통계"})
        elif e["evidence_role"]=="CONTEXT" and (p["verification_status"]!="VERIFIED" or not p["content_excerpt"]):
            errors.append({"category":"SOURCE","reason":"원문 미확인 맥락 근거"})
    return errors

def _sentences(text):
    """마침표/줄바꿈 기준으로 문장 단위 분리."""
    return re.split(r'(?<=[.。！？\n])', text)

def numeric(a):
    stats=[e for e in a["evidence"] if e["evidence_role"]=="STATISTIC" and e["payload"]]
    if len(stats)!=1:return []
    f=stats[0]["payload"]["facts_json"]; content=a["title"]+"\n"+strip_markers(a["content"]); out=[]  # 사진 표시의 번호는 수치가 아님
    region=f.get("region","")  # 예: "동대문구"
    LABELS={"accidents":"고령 보행자 사고 건수","accidents_per_10000_residents":"고령인구 1만 명당 사고 건수"}
    for pattern,key,allow in [
        (r"고령\s*보행자\s*사고(?:\s*건수)?\s*(?:는|가|은|:|총)?\s*(\d[\d,]*)\s*건","accidents",Decimal(0)),
        (r"(?:고령인구|65세\s*이상\s*(?:거주)?인구)\s*1만\s*명당\s*(?:고령\s*보행자\s*)?사고(?:율|\s*건수)?\s*(?:는|가|은|:)?\s*(\d+(?:\.\d+)?)\s*건","accidents_per_10000_residents",Decimal("0.051"))]:
        if f.get(key) is None:continue
        for m in re.finditer(pattern,content):
            found=Decimal(m.group(1).replace(",",""))
            correct=Decimal(str(f[key]))
            if abs(found-correct)<=allow:continue
            # 자치구별 세부 수치 오탐 방지: 문장 안에 다른 자치구명이 있으면 건너뜀
            # (Fact Sheet region이 있고, 해당 문장에 다른 구 이름이 명시된 경우)
            if region and key=="accidents":
                # 매치가 속한 문장 추출
                start=content.rfind('\n',0,m.start())+1
                end=content.find('\n',m.end()); end=end if end!=-1 else len(content)
                sentence=content[start:end]
                # 문장에 Fact Sheet 대상 지역이 아닌 다른 자치구명이 있으면 세부 수치로 판단 → 스킵
                other_gu=re.search(r'[가-힣]{2,4}[구군]', sentence)
                if other_gu and other_gu.group()!=region:
                    continue
            label=LABELS.get(key,key)
            correct_str=f"{int(correct):,}" if key=="accidents" else str(correct)
            out.append({"category":"NUMBER","excerpt":m.group(0),
                "reason":f"{label}: 기사 '{found}' ≠ Fact Sheet '{f[key]}'",
                "suggestion":f"'{m.group(1)}' → '{correct_str}'로 수정 (Fact Sheet 근거값 {f[key]}건)"})
    return out

class Finding(BaseModel):
    category:str
    excerpt:str
    reason:str
    suggestion:str
class Review(BaseModel):
    findings:list[Finding]=Field(default_factory=list)

PROMPT="""한국 데이터 저널리즘 사실 검수자. 실제 수정할 오류만 보고하라.
[현재 날짜]
사용자 입력의 현재 시점이 아니라 요청에 전달된 today_kst가 실제 기준이다.
학습 당시 날짜(예: 2024년)를 현재로 가정하지 말라.
과거 사고연도 자료는 실제 Fact Sheet에 존재하면 '미래 데이터' 오류가 아니다.
[숫자·분모]
Fact Sheet의 연도·지역·사고건수·고령인구·산식과 기사 문장이 일치하는지 검사.
'고령인구 1만 명당 사고건수'는 발생지 사고건수 ÷ 거주지 고령인구 × 10000으로 계산하는
기술통계 지표이다. 발생지/거주지 기준이 다르다는 이유만으로 산식 오류나 허위 수치로 판정하지 말라.
단, 실제 고령층 보행 노출량을 보정한 위험률·개인 사고 확률·인과 효과로 해석하면 오류다.
본문에 수치가 Fact Sheet와 맞고 '고령인구 1만 명당'이라고 정확히 표시했다면 오검출 금지.
[다른 검수]
사고다발지역 폴리곤 수와 개별 사고 건수의 혼동, 보호구역 API 누락 무시 확인.
근거 없는 인과·효과·정책 시행·현장 취재·인터뷰·출처 주장을 확인.
METADATA_ONLY는 근거가 아님. VERIFIED의 대조된 원문 발췌만 외부 사실 근거.
칭찬·문체 취향·추정 오류 제외. 동일 오류 중복 지적하지 말 것.
[보고 기준]
Fact Sheet·근거와 일치하거나 수정이 필요 없는 문장은 findings에 절대 넣지 말라.
'일치한다', '수정 불필요', '문제 없음'이라고 쓸 항목이면 보고 대상이 아니다.
실제로 고쳐야 할 오류가 없으면 findings를 빈 배열로 반환하라.
오류 구절을 기사에서 정확히 발췌하고, 해당 Fact Sheet와 충돌하는 이유를 특정하라.
suggestion: 오류 구절을 어떻게 고쳐야 하는지 구체적인 수정 문장(또는 삭제 권고)을 한국어로 작성하라. 예: "'51건'을 '2060건'으로 수정", "해당 문장 삭제 권고 — 출처 미확인"."""

def ai_findings(a):
    if not os.getenv("OPENAI_API_KEY"):raise RuntimeError("OPENAI_API_KEY 없음")
    evidence=[e["payload"] for e in a["evidence"] if e["payload"]]
    request={"today_kst":datetime.now(timezone(timedelta(hours=9))).date().isoformat(),
             "title":a["title"],"content":strip_markers(a["content"]),"evidence":evidence}
    response=OpenAI(api_key=os.environ["OPENAI_API_KEY"],timeout=40,max_retries=0).responses.parse(
        model=os.getenv("OPENAI_MODEL","gpt-4.1-mini"),instructions=PROMPT,
        input=json.dumps(request,ensure_ascii=False,default=str),text_format=Review)
    if response.output_parsed is None:raise RuntimeError("AI 검수 응답 오류")
    body=a["title"]+"\n"+strip_markers(a["content"])
    # AI가 "일치하므로 수정 불필요"라고 적은 항목은 오류가 아니므로 제외(오검출 방지)
    no_fix=re.compile(r"수정\s*(?:은|이)?\s*불필요|수정(?:이|은)?\s*필요\s*(?:하지\s*)?(?:없|않)|수정할\s*필요\s*(?:가\s*)?없|수정하지\s*않아도|문제\s*없")
    return [f.model_dump() for f in response.output_parsed.findings
            if f.excerpt.strip() and f.excerpt.strip() in body
            and not no_fix.search(f.suggestion or "")]

# 근거 연결 자체가 틀린 문제는 사람이 사유를 적어도 넘길 수 없다(통계·출처를 다시 연결해야 함).
UNDISMISSABLE={"SOURCE","FACT_SHEET"}

def _issue_key(issue):
    return (issue.get("category"),issue.get("excerpt"),issue.get("reason"))

def _all_cleared(issues):
    """지적이 없거나, 모든 지적이 사유와 함께 패스 처리됐으면 통과."""
    return all(i.get("dismissed") for i in issues)

def validate(engine,id):
    with engine.connect() as conn:a=context(conn,id)
    if a["status"]!="검토대기":raise ValueError("검토대기 기사만 검수")
    problems=grounding(a)
    if not problems:problems=numeric(a)+ai_findings(a) # AI 오류는 PASS로 저장하지 않음
    # 재검수에서 같은 구절·같은 이유로 다시 나온 지적은 앞서 기록한 패스 사유를 이어받는다.
    previous={_issue_key(i):i["dismissed"] for i in ((a["validation_result"] or {}).get("issues") or [])
              if isinstance(i,dict) and i.get("dismissed")}
    for issue in problems:
        kept=previous.get(_issue_key(issue))
        if kept and issue.get("category") not in UNDISMISSABLE:
            issue["dismissed"]={**kept,"carried":True}
    h=digest(a)
    result={"passed":_all_cleared(problems),"issues":problems,"content_hash":h,"checked_at":datetime.now(timezone.utc).isoformat()}
    with engine.begin() as conn:
        now=context(conn,id,True)
        if now["status"]!="검토대기" or digest(now)!=h:raise ValueError("검수 도중 근거 또는 본문 변경")
        conn.execute(text("""UPDATE articles SET validation_passed=:passed,
            validation_result=:report,validated_hash=:hash,reviewed_by=NULL,
            reviewed_at=NULL,review_note=NULL,published_at=NULL WHERE id=:id"""),
            {"passed":result["passed"],"report":json.dumps(result,ensure_ascii=False),"hash":h,"id":id})
    return result

def dismiss(engine,id,index,reviewer,reason="",restore=False):
    """검수 지적 하나를 사유와 함께 패스(restore=True면 패스 취소). 모든 지적이 패스되면 검수 통과로 바뀐다.
    본문·근거가 검수 때와 같을 때만 가능하고, 패스 기록(누가·왜·언제)은 검수 결과에 남는다."""
    reviewer=(reviewer or "").strip(); reason=(reason or "").strip()
    if not reviewer or len(reviewer)>100:raise ValueError("패스 처리자 이름을 입력하세요.")
    if not restore and len(reason)<5:raise ValueError("패스 사유를 5자 이상 적어 주세요.")
    with engine.begin() as conn:
        a=context(conn,id,True)
        if a["status"]!="검토대기":raise ValueError("검토대기 기사만 지적을 패스할 수 있습니다.")
        r=a["validation_result"]
        if not r or not isinstance(r.get("issues"),list):raise ValueError("검수 결과가 없습니다. 먼저 검수를 실행하세요.")
        h=digest(a)
        if h!=a["validated_hash"] or h!=r.get("content_hash"):raise ValueError("검수 이후 기사·근거 변경: 재검수 필요")
        if not 0<=index<len(r["issues"]):raise ValueError("해당 검수 지적을 찾을 수 없습니다.")
        issue=r["issues"][index]
        if issue.get("category") in UNDISMISSABLE:raise ValueError("근거 연결 문제는 패스할 수 없습니다. 통계·출처 연결을 고친 뒤 재검수하세요.")
        if restore:issue.pop("dismissed",None)
        else:issue["dismissed"]={"by":reviewer,"reason":reason[:500],"at":datetime.now(timezone.utc).isoformat()}
        r["passed"]=_all_cleared(r["issues"])
        conn.execute(text("""UPDATE articles SET validation_passed=:passed,validation_result=:report WHERE id=:id"""),
            {"passed":r["passed"],"report":json.dumps(r,ensure_ascii=False),"id":id})
    return r

def editor_password_valid(password):
    try:
        algorithm,it,salt,expected=os.getenv("EDITOR_PASSWORD_HASH","").split(":")
        count=int(it)
        if algorithm!="pbkdf2_sha256" or not 100000<=count<=2000000:return False
        found=hashlib.pbkdf2_hmac("sha256",password.encode(),bytes.fromhex(salt),count)
        return hmac.compare_digest(found,bytes.fromhex(expected))
    except (TypeError,ValueError,OverflowError):return False

def decide(engine,id,reviewer,password,checks,approve,note="",authorized=False,reject=False):
    """approve=True → 승인(게시판 게시), reject=True → 반려(목록 보관), 그 외 → 보류(초안으로 되돌려 수정 가능)."""
    reviewer=reviewer.strip()
    if not reviewer or len(reviewer)>100 or len(checks)!=4:raise ValueError("편집장 이름·체크리스트 확인")
    # authorized: 워크스페이스 로그인 세션으로 이미 확인된 요청(라우트에서 보장)
    if not authorized and not editor_password_valid(password):raise ValueError("편집장 비밀번호 불일치 또는 미설정")
    with engine.begin() as conn:
        a=context(conn,id,True)
        if a["status"]!="검토대기":raise ValueError("검토대기 기사만 결정 가능")
        if approve:
            from newsroom.media import unpublishable_body_photos
            blocked = unpublishable_body_photos(conn, a["content"])
            if blocked:
                raise ValueError("공개할 수 없는 본문 사진: " + ", ".join(map(str, blocked))
                                 + ". 사진 라이브러리에서 이용 조건을 확인하거나 본문에서 제거하세요.")
            r=a["validation_result"]; h=digest(a)
            if not all(checks) or grounding(a) or not a["validation_passed"] or not r or not r.get("passed"):
                raise ValueError("체크리스트 4개·자동 검수 PASS·근거 확인 필요")
            if h!=a["validated_hash"] or h!=r.get("content_hash"):
                raise ValueError("검수 이후 기사·근거 변경: 재검수 필요")
        status="승인" if approve else ("반려" if reject else "보류")
        conn.execute(text("""UPDATE articles SET status=:status,reviewed_by=:name,
            reviewed_at=UTC_TIMESTAMP(),review_note=:note,
            published_at=CASE WHEN :approve THEN UTC_TIMESTAMP() ELSE NULL END
            WHERE id=:id"""),
            {"status":status,"name":reviewer,"note":note[:3000],"approve":approve,"id":id})
    return status


def rejected_articles(engine, limit=100):
    """반려된 기사 목록(최근 반려 순)."""
    with engine.connect() as conn:
        rows=conn.execute(text("""SELECT id,story_idea_id,title,reviewed_by,reviewed_at,review_note
            FROM articles WHERE status='반려' ORDER BY reviewed_at DESC, id DESC LIMIT :limit"""),
            {"limit":max(1,min(int(limit),200))}).mappings().all()
    return [dict(r) for r in rows]

def list_articles(engine,only_approved=False):
    with engine.connect() as conn:
        rows=conn.execute(text("""SELECT id,title,status,validation_passed,reviewed_by,published_at
            FROM articles WHERE (:only=FALSE OR status='승인') ORDER BY id DESC LIMIT 100"""),
            {"only":only_approved}).mappings().all()
    return [dict(r) for r in rows]
