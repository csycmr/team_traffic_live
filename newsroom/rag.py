
"""공식 문서의 확인된 발췌문을 검색하는 최소 RAG 검색기."""


"""공식 문서 검색 및 근거 기반 AI 답변."""

import json
import os
import re

import pandas as pd

from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from openai import OpenAI
from pydantic import BaseModel, Field

from newsroom.data import dataset_state, load_data
from newsroom.recommendation import fact_sheet

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from newsroom.semantic import semantic_scores, hybrid_scores



load_dotenv(
    dotenv_path=Path(__file__).resolve().parent.parent / ".env"
)


from pathlib import Path

DATA_FILE = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "rag_sources.json"
)




def policy_subqueries(question: str) -> list[str]:
    """Recognize distinct policy topics without an additional LLM call."""
    patterns = (
        (r"범위|반경|300\s*(?:미터|m)|500\s*(?:미터|m)",
         "노인보호구역 지정 범위 반경 300미터 500미터"),
        (r"(?:지정\s*(?:후|이후)|정기|연례|해마다|매년).{0,24}(?:조사|점검)|실태조사",
         "보호구역 지정 이후 교통환경 정기 실태조사 연 1회 이상 의무"),
        (r"지정\s*전.{0,30}(?:조사|사고)|사고\s*(?:현황|기록|조사)|사전\s*조사",
         "보호구역 지정 전 연간 교통사고 발생현황 조사 항목"),
        (r"경찰.{0,12}(?:협의|상의)|치안\s*당국.{0,12}(?:협의|상의)",
         "보호구역 지정 시 관할 경찰청장 경찰서장 협의"),
    )
    if not re.search(r"보호구역|안전구역|지정", question):
        return []
    return [query for pattern, query in patterns if re.search(pattern, question)]


def search_documents(question: str, limit: int = 3) -> list[dict]:
    """Reserve evidence slots for recognized independent policy topics."""
    if limit <= 0:
        return []
    queries = policy_subqueries(question)
    if len(queries) < 2:
        return _search_single_query(question, limit)

    batches = [_search_single_query(query, limit) for query in queries[:limit]]
    original = _search_single_query(question, limit)
    # Each recognized topic gets a first choice before general results.
    first_choices = [batch[0] for batch in batches if batch]
    return distinct_evidence(
        first_choices + original + [doc for batch in batches for doc in batch],
        limit,
    )


def _search_single_query(question: str, limit: int = 3) -> list[dict]:
    """공식 문서의 실제 내용과 검색 키워드를 TF-IDF로 비교한다."""

    if not question.strip():
        return []

    documents = json.loads(
        DATA_FILE.read_text(encoding="utf-8")
    )

    if not documents:
        return []

    # 실제 원문 + 검색용 단어를 함께 비교
    texts = [
        " ".join([
            doc["title"],
            doc["section"],
            doc["excerpt"],
            " ".join(doc.get("keywords", [])),
        ])
        for doc in documents
    ]

    vectorizer = TfidfVectorizer(
        analyzer="char",
        ngram_range=(2, 4),
        sublinear_tf=True,
    )

    matrix = vectorizer.fit_transform(texts)
    question_vector = vectorizer.transform([question])

    scores = cosine_similarity(
        question_vector, matrix
    )[0]

    semantic = semantic_scores(question, texts)
    fused = hybrid_scores(scores, semantic)
    results = []

    for index, (doc, score) in enumerate(zip(documents, scores)):
        score = float(score)

        # 관련성이 지나치게 낮은 결과 제외
        # 임시 기준이며 실제 질문으로 조정할 예정
        if score < 0.10 and (semantic is None or semantic[index] < 0.80):
            continue

        results.append({
            **doc,
            "score": round(score, 4),
            **({"semantic_score": round(semantic[index], 4), "hybrid_score": fused[index]} if fused is not None else {}),
        })

    results.sort(
        key=lambda item: item.get("hybrid_score", item["score"]),
        reverse=True,
    )

    return distinct_evidence(results, limit)

def distinct_evidence(results: list[dict], limit: int = 3) -> list[dict]:
    """Keep the highest-ranked copy of each identical excerpt."""
    if limit <= 0:
        return []
    selected = []
    seen = set()
    for item in results:
        key = " ".join(item["excerpt"].split())
        if key in seen:
            continue
        seen.add(key)
        selected.append(item)
        if len(selected) >= limit:
            break
    return selected


class RewrittenQuestion(BaseModel):
    question: str = Field(
        description="이전 대화를 반영한 독립적인 한국어 질문"
    )


def rewrite_followup(question: str, previous_question: str = "") -> str:
    """필요한 경우에만 이전 질문을 이용해 후속 질문을 완성한다."""
    previous_question = previous_question.strip()
    question = question.strip()

    if not previous_question:
        return question

    # 연도만 답하는 경우에는 이전 질문의 지역·대상을 보존한다.
    year_only = re.fullmatch(r"(20\d{2})\s*년?\s*[.!?]?", question)
    if year_only:
        year = year_only.group(1)
        subject = re.sub(r"20\d{2}\s*년?", "", previous_question).strip()
        if subject and re.search(r"사고|보행|인구|사망|부상|보호구역|다발지역", subject):
            return f"{year}년 {subject}"[:2000]

    # 독립적인 새 질문에는 이전 대화의 연도나 지역을 임의로 덧붙이지 않는다.
    has_followup = bool(re.search(
        r"그럼|그러면|그렇다면|그중|그때|아까|앞서|"
        r"방금|그건|그것|같은|전년|작년|올해",
        question
    ))
    if not has_followup:
        return question

    client = OpenAI(
        api_key=os.environ["OPENAI_API_KEY"],
        timeout=20,
        max_retries=0,
    )

    response = client.responses.parse(
        model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
        instructions=(
            "너는 교통안전 뉴스룸의 후속 질문 해석기다. "
            "답변하거나 통계 수치를 생성하지 마라. "
            "이전 질문을 참고해 현재 질문을 독립적인 한 문장으로 바꿔라. "
            "현재 질문에서 새로 지정한 연도, 지역, 사고 유형은 반드시 우선한다. "
            "현재 질문에서 생략한 조건만 이전 질문에서 가져와라. "
            "노인 교통사고와 노인운전자 교통사고, "
            "전체 교통사고와 고령 보행자 사고를 혼동하지 마라. "
            "맥락이 불충분하면 현재 질문을 그대로 반환하라."
        ),
        input=(
            f"이전 질문: {previous_question}\n"
            f"현재 질문: {question}"
        ),
        text_format=RewrittenQuestion,
    )

    parsed = response.output_parsed
    if parsed is None or not parsed.question.strip():
        return question

    return parsed.question.strip()[:2000]

class RagAnswer(BaseModel):
    support: Literal["FULL", "PARTIAL", "NONE"] = Field(
        description="질문 전체, 일부 또는 어느 부분도 직접 뒷받침하지 못하는지 판단"
    )
    supporting_quotes: list[str] = Field(
        description="사용한 각 근거 ID와 같은 순서의 원문 발췌 인용문"
    )
    answer: str = Field(description="검색 근거로 확인되는 답변")
    evidence_ids: list[str] = Field(
        description="답변에 실제 사용한 근거 ID"
    )


RAG_INSTRUCTIONS = """
너는 서울 교통안전 뉴스룸의 근거 검색 조수다.

규칙:
1. 제공된 공식 문서 발췌문만 사실 근거로 사용한다.
2. 일반 지식이나 학습한 법령 내용을 보충하지 않는다.
3. 검색된 문단이 질문의 답을 직접 뒷받침하지 못하면
   '제공된 근거만으로는 확인할 수 없습니다.'라고 답하고
   evidence_ids는 빈 목록 []으로 반환한다.
   검색 유사도가 높다는 이유만으로 답하지 않는다.
   문단이 질문의 일부만 뒷받침하면 확인된 범위만 답하고
   빠진 내용은 확인할 수 없다고 명시한다.
4. 일부만 확인되는 경우 확인된 내용과
   확인할 수 없는 내용을 명확히 구분한다.
5. 법령에 없는 지정 기준, 정책 효과, 사고 원인을 만들지 않는다.
6. 정책 발표·계획·검토를 실제 시행으로 표현하지 않는다.
7. evidence_ids에는 실제 답변을 뒷받침하는
   근거 ID만 포함한다.
8. 답변은 간결한 한국어로 작성한다.
9. 질문에 직접 필요한 내용만 답한다.
10. 같은 조항에 원칙과 예외가 함께 제공되면 둘을 구분한다.
11. 지정 전 조사와 지정 이후의 정기 실태조사를 혼동하지 않는다.
12. support는 FULL, PARTIAL, NONE 중 하나로 판단한다. NONE이면 근거 ID와 인용문을 비운다.
13. 각 evidence_ids 항목에 대응하는 supporting_quotes에는 해당 excerpt의 연속된 원문을 그대로 복사한다. 제목이나 검색 키워드는 근거가 아니다.
14. PARTIAL이면 확인되지 않은 질문 부분을 명시한다. 질문의 전제 자체가 확인되지 않으면 추정하지 않는다.
15. 인용문은 반드시 해당 excerpt 안에 연속해서 존재하는 문자열이어야 한다. 중간 조항을 생략하거나 떨어진 문장을 이어 붙이지 않는다.
16. 여러 부분이 필요하면 같은 근거 ID를 반복하고 각 부분을 별도 supporting_quotes 항목으로 반환한다. ID와 인용문은 일대일로 대응한다.
17. 동일한 사실을 충분히 뒷받침하는 근거가 여러 개라면 가장 직접적인 근거 하나를 우선 사용하고 불필요한 중복 인용은 피한다.
"""



def search_statistics(question: str) -> dict | None:
    """기존 CSV와 Fact Sheet에서 질문에 필요한 통계를 조회한다."""

    # 법령·정책의 설명을 묻는 질문은 문서 RAG로 보낸다.

    policy_words = (
        "지정 기준", "지정기준", "지정 대상",
        "지정대상", "지정 전", "지정 범위",
        "법령", "법적 근거", "절차",
        "조사하", "실태조사", "정책", "시행",
        "경찰", "몇 미터", "예산",
        "보조금", "지원금", "지원액", "지급 의무", "의무적으로",
        "법적 근거", "지정 조건", "지정 요건", "지정 절차",
        "과태료", "범칙금", "벌금", "벌칙", "형사처벌", "행정처분",
        "설치비", "설치 비용", "설치하는 데 드는 비용",
        "설치하는데 드는 비용", "구축비", "유지관리비", "유지보수 비용", "단가",
    )

    # 정책 효과나 인과관계는 단순 통계 조회로 확정하지 않는다.
    policy_effect = bool(re.search(
        r"(?:보호구역|정책|단속|시설).*(?:효과|영향|원인|때문|덕분|기여|효과적)"
        r"|(?:효과|영향|원인).*(?:보호구역|정책|단속|시설)",
        question,
    ))
    if policy_effect:
        return None

    if any(word in question for word in policy_words):
        return None

    # 보행 교통사고는 운전자 포함 전체 교통사고와 구분한다.
    question = re.sub(r"보행\s*(?=교통사고|사고)", "보행자 ", question)

    # 숫자 조회 질문만 통계 검색으로 처리한다.
    metric_words = (
        "사고", "사망", "인구",
        "보호구역", "다발지역", "부상",
    )
    number_words = (
        "몇", "건수", "수는", "얼마",
        "비율", "차이", "비교", "중첩",
        "겹치", "많", "적", "1만 명당",
        "1만명당", "인구", "규모", "개수", "갯수", "곳수", "수량", "비교해",
    )


    if not (
        any(w in question for w in metric_words)
        and (
            any(w in question for w in number_words)
            or re.search(r"(?:다발지역|보호구역|사망자|부상자)\s*수(?:\s|$|[?.!])", question)
        )
    ):
        return None

    def unavailable(message):
        return {
            "status": "INSUFFICIENT_EVIDENCE",
            "answer": message,
            "evidence": [],
        }

    # 전국 노인 교통사고 / 노인운전자 교통사고
    asks_elderly_traffic = (
        "교통사고" in question
        and "보행자" not in question
        and any(word in question for word in (
            "노인", "고령자", "고령층", "65세 이상", "어르신"
        ))
    )

    if asks_elderly_traffic:
        if "서울" in question:
            return unavailable(
                "이 자료는 전국 집계입니다. "
                "서울 지역의 노인 교통사고 수치는 "
                "이 자료만으로 확인할 수 없습니다."
            )

        years = list(dict.fromkeys(
            int(y) for y in re.findall(r"20\d{2}", question)
        ))

        if len(years) != 1:
            return {
                "status": "NEEDS_CLARIFICATION",
                "answer": "어느 연도의 노인 교통사고를 조회할까요?",
                "evidence": [],
            }

        source_path = (
            Path(__file__).resolve().parents[1]
            / "data"
            / "16_경찰청_2024-2025_교통사고_요약.csv"
        )

        if not source_path.exists():
            return unavailable("경찰청 교통사고 요약 파일이 없습니다.")

        police = pd.read_csv(source_path, encoding="utf-8-sig")

        category = (
            "노인운전자 교통사고"
            if any(word in question for word in (
                "운전자", "운전한", "운전자가"
            ))
            else "노인 교통사고"
        )

        rows = police.loc[
            (police["연도"] == years[0])
            & (police["부문"] == category)
        ]

        if len(rows) != 1 or pd.isna(rows.iloc[0]["사고건수"]):
            return unavailable(
                f"{years[0]}년 {category} 집계가 없습니다."
            )

        value = int(rows.iloc[0]["사고건수"])

        return {
            "status": "ANSWERED",
            "answer": (
                f"{years[0]}년 전국 {category}는 "
                f"{value:,}건입니다. "
                "경찰청 교통사고 통계 기준입니다."
            ),
            "evidence": [{
                "id": f"DATA-POLICE-{years[0]}-{category}",
                "title": "경찰청 2024~2025년 교통사고 요약",
                "source_type": "STATISTIC",
                "source_file": f"data/{source_path.name}",
                "year": years[0],
                "district": "전국",
                "metric": "accidents",
                "column": "사고건수",
            }],
        }

    if re.search(r"어린이|아동|유아|초등학생|(?:만\s*)?\d+\s*세\s*이하", question):
        return unavailable(
            "질문하신 연령대의 통계를 확인할 수 없습니다. "
            "현재 챗봇에서 조회할 수 있는 보행자 사고 통계는 고령 보행자 기준입니다."
        )

    elderly_words = ("고령", "노인", "어르신", "65세", "고령자")
    asks_elderly = any(w in question for w in elderly_words)

    # 전체 교통사고와 고령 보행자 사고는 다른 통계다.
    if "교통사고" in question and "보행자" not in question:
        if asks_elderly:
            return unavailable(
                "고령자 전체 교통사고와 고령 보행자 사고는 "
                "집계 범위가 다릅니다. 어느 통계를 원하시나요?"
            )

        years = list(dict.fromkeys(
            int(y) for y in re.findall(r"20\d{2}", question)
        ))
        if len(years) != 1:
            return unavailable("조회할 연도를 하나 명시해 주세요.")

        path = (
            Path(__file__).resolve().parents[1]
            / "data"
            / "15_TAAS_시도시군구_교통사고_2020-2025.csv"
        )
        if not path.exists():
            return unavailable("TAAS 교통사고 통계 파일이 없습니다.")

        taas = pd.read_csv(path, encoding="utf-8-sig")

        if "서울" not in question:
            return unavailable("조회할 지역을 명시해 주세요.")

        names = taas.loc[
            (taas["시도"] == "서울") & (taas["시군구"] != "합계"),
            "시군구"
        ].dropna().unique()

        matched = [name for name in names if name in question]
        if len(matched) > 1:
            return unavailable("조회할 자치구를 하나만 지정해 주세요.")

        district = matched[0] if matched else "합계"
        column = (
            "사망자수" if "사망" in question
            else "부상자수" if "부상" in question
            else "사고건수"
        )
        unit = "건" if column == "사고건수" else "명"

        rows = taas.loc[
            (taas["연도"] == years[0])
            & (taas["시도"] == "서울")
            & (taas["시군구"] == district)
        ]

        if len(rows) != 1 or pd.isna(rows.iloc[0][column]):
            return unavailable("해당 지역의 통계를 확인할 수 없습니다.")

        value = int(rows.iloc[0][column])
        region = "서울 전체" if district == "합계" else f"서울 {district}"
        label = {
            "사고건수": "교통사고 발생 건수",
            "사망자수": "교통사고 사망자 수",
            "부상자수": "교통사고 부상자 수",
        }[column]

        return {
            "status": "ANSWERED",
            "answer": f"{years[0]}년 {region}의 {label}는 {value:,}{unit}입니다.",
            "evidence": [{
                "id": f"DATA-TAAS-{years[0]}-서울-{district}",
                "title": "TAAS 시도·시군구 교통사고 통계",
                "source_type": "STATISTIC",
                "source_file": f"data/{path.name}",
                "year": years[0],
                "district": region,
                "metric": column,
                "column": column,
            }],
        }

    state = dataset_state()
    if state["missing"]:
        return unavailable("사고 통계 파일이 누락됐습니다.")

    data = load_data(state["directory"], state["versions"])
    panel = data["panel"]

    years = list(dict.fromkeys(
        int(y) for y in re.findall(r"20\d{2}", question)
    ))

    districts = [
        d for d in panel["자치구명"].dropna().unique()
        if isinstance(d, str) and d != "서울 전체" and d in question
    ]

    if re.search(r"서울\s*(?:시\s*)?전체|서울특별시\s*전체", question):
        districts.append("서울 전체")
    elif not districts and re.search(r"서울(?:특별시|시)?", question):
        districts.append("서울 전체")

    # 뉴스룸의 범위는 서울이다. 지역을 생략한 고령 보행사고는 서울 전체로 명시한다.
    if not districts and asks_elderly and "보행자" in question and not re.search(r"전국|부산|대구|인천|광주|대전|울산|세종|경기|강원|충청|전라|경상|제주", question):
        districts = ["서울 전체"]

    # 노인 인구는 사고 여부와 별개의 인구 통계다.
    asks_population = (
        any(w in question for w in (
            "노인", "고령", "어르신", "65세"
        ))
        and "인구" in question
        and not any(w in question for w in (
            "사고", "보행자", "보호구역", "사망", "부상"
        ))
    )

    # 노인 인구 질문에 연도가 없으면 보유한 최신 연도를 사용
    if asks_population and not years:
        years = [int(panel["사고연도"].max())]

    # 서울 시내 고령 보행사고 다발지역은 패널의 25개 자치구를 합산한다.
    # 반복 선정 지역, 사고 건수, 순위, 중첩은 서로 다른 지표이므로 여기서 합산하지 않는다.
    if (
        "다발지역" in question
        and districts == ["서울 전체"]
        and not re.search(r"반복|연속|겹치|중첩|비율|순위|가장|제일|최다|비교|차이|사고\s*건수|사망|부상", question)
    ):
        if len(years) != 1:
            return {"status": "NEEDS_CLARIFICATION", "answer": "어느 연도의 사고다발지역 개수를 조회할까요?", "evidence": []}
        year = years[0]
        rows = panel[(panel["사고연도"] == year) & (panel["자치구명"] != "서울 전체")]
        column = "다발지역_수"
        values = pd.to_numeric(rows[column], errors="coerce")
        if len(rows) != 25 or rows["자치구명"].nunique() != 25 or values.isna().any():
            return unavailable("서울 25개 자치구의 사고다발지역 자료가 완전하지 않습니다.")
        return {
            "status": "ANSWERED",
            "answer": f"{year}년 서울 전체의 고령 보행자 사고다발지역은 {int(values.sum()):,}곳입니다. 선정 지역 수이며, 해당 연도의 사고 발생 건수와는 다릅니다.",
            "evidence": [{
                "id": f"DATA-PANEL-{year}-SEOUL-HOTSPOTS",
                "title": "자치구·연도별 보행자 안전 통계",
                "source_type": "STATISTIC",
                "source_file": "data/01_자치구연도_패널.csv",
                "year": year,
                "district": "서울 전체",
                "metric": "hotspots",
                "column": column,
            }],
        }

    # 전체 보행자 사고와 고령 보행자 사고 구분
    asks_all_pedestrians = (
        "보행자" in question
        and not asks_elderly
        and "사고" in question
    )

    if asks_population or asks_all_pedestrians:
        if len(years) != 1:
            return unavailable("조회할 연도를 하나 명시해 주세요.")

        # 지역이 없을 때는 서울 전체 기준으로 답한다.
        region = districts[0] if len(districts) == 1 else "서울 전체"
        if len(districts) > 1:
            return unavailable("조회할 지역을 하나만 명시해 주세요.")

        column = (
            "고령인구" if asks_population
            else "전체보행자_사고건수"
        )
        rows = panel[panel["사고연도"] == years[0]].copy()

        if region != "서울 전체":
            rows = rows[rows["자치구명"] == region]
        else:
            rows = rows[rows["자치구명"] != "서울 전체"]
            if len(rows) != 25 or rows["자치구명"].nunique() != 25:
                return unavailable("서울 25개 자치구 자료가 완전하지 않습니다.")

        values = pd.to_numeric(rows[column], errors="coerce")
        if rows.empty or values.isna().any():
            return unavailable("해당 통계를 확인할 수 없습니다.")

        value = int(values.sum())
        label = (
            "65세 이상 인구" if asks_population
            else "전체 보행자 사고 건수"
        )
        unit = "명" if asks_population else "건"

        return {
            "status": "ANSWERED",
            "answer": (
                f"{years[0]}년 {region}의 {label}는 "
                f"{value:,}{unit}입니다."
            ),
            "evidence": [{
                "id": f"DATA-PANEL-{years[0]}-{region}",
                "title": "자치구·연도별 보행자 안전 통계",
                "source_type": "STATISTIC",
                "source_file": "data/01_자치구연도_패널.csv",
                "year": years[0],
                "district": region,
                "metric": "population" if asks_population else "pedestrian_accidents",
                "column": column,
            }],
        }

    # 서울 25개 자치구의 고령 보행자 사망자 순위
    is_ranking = any(
        word in question for word in ("가장", "제일", "최다")
    )
    asks_deaths = any(
        word in question for word in ("사망", "죽")
    )

    if (
        is_ranking
        and asks_deaths
        and districts in ([], ["서울 전체"])
        and len(years) == 1
    ):
        year = years[0]
        rows = panel[
            (panel["사고연도"] == year)
            & (panel["자치구명"] != "서울 전체")
        ].copy()

        column = "고령보행자_사망자수"
        rows[column] = pd.to_numeric(rows[column], errors="coerce")

        if (
            len(rows) != 25
            or rows["자치구명"].nunique() != 25
            or rows[column].isna().any()
        ):
            return unavailable(
                f"{year}년 서울 25개 자치구의 사망자 통계를 "
                "완전하게 확인할 수 없습니다."
            )

        highest = rows[column].max()
        winners = rows[rows[column] == highest]
        names = winners["자치구명"].tolist()

        evidence = []
        for district in names:
            facts = fact_sheet(panel, data["links"], year, district)
            evidence.append({
                "id": f"DATA-PANEL-{year}-{district}",
                "title": "자치구·연도별 보행자 안전 통계",
                "source_type": "STATISTIC",
                "source_file": "data/01_자치구연도_패널.csv",
                "year": year,
                "district": district,
                "metric": "deaths",
                "column": column,
                "calculation_status": facts["calculation_status"],
                "limitations": facts["limitations"],
            })

        return {
            "status": "ANSWERED",
            "answer": (
                f"{year}년 서울에서 고령 보행자 사망자가 "
                f"가장 많은 자치구는 {', '.join(names)}이며, "
                f"각 {highest:,.0f}명입니다."
            ),
            "evidence": evidence,
        }


    if not years and districts:
        return {
            "status": "NEEDS_CLARIFICATION",
            "answer": "조회할 연도를 명시해 주세요.",
            "evidence": [],
        }

    if len(years) != 1 or len(districts) not in (1, 2):
        return {
            "status": "NEEDS_CLARIFICATION",
            "answer": "조회할 연도와 자치구를 명시해 주세요.",
            "evidence": [],
        }

    year = years[0]

    # 질문이 요구하는 수치를 구분한다.
    if "겹치" in question or "중첩" in question:
        metric = "overlap"
    elif "다발지역" in question:
        metric = "hotspots"
    elif "보호구역" in question:
        metric = "zones"
    elif "1만 명당" in question or "1만명당" in question:
        metric = "rate"
    elif "사망" in question:
        metric = "deaths"
    elif "고령인구" in question and "사고" not in question:
        metric = "population"
    else:
        metric = "accidents"

    metric_info = {
        "accidents": ("고령 보행자 사고 건수", "건"),
        "deaths": ("고령 보행자 사망자", "명"),
        "population": ("65세 이상 고령인구", "명"),
        "rate": ("고령인구 1만 명당 고령 보행자 사고", "건"),
        "zones": ("노인보호구역 명단 시설", "곳"),
        "hotspots": ("선정된 사고다발지역", "곳"),
        "overlap": ("보호구역과 중첩된 사고다발지역", "곳"),
    }

    label, unit = metric_info[metric]

    # 각 지역의 기존 Fact Sheet와 패널 값을 조회한다.
    values = {}
    evidence = []

    for district in districts:
        facts = fact_sheet(
            panel, data["links"], year, district
        )

        if facts["calculation_status"] != "CHECKED":
            return unavailable(
                f"{year}년 {district}의 확인 가능한 통계가 없습니다."
            )

        if metric == "accidents":
            value = facts["accidents"]
        elif metric == "deaths":
            value = facts["elderly_pedestrian_deaths"]
        elif metric == "population":
            value = facts["elderly_residents"]
        elif metric == "rate":
            value = facts["accidents_per_10000_residents"]
        else:
            rows = panel[
                (panel["사고연도"] == year)
                & (panel["자치구명"] == district)
            ]

            if len(rows) != 1:
                return unavailable(
                    "해당 지역의 상세 집계를 확인할 수 없습니다."
                )

            column = {
                "zones": "보호구역_명단시설수",
                "hotspots": "다발지역_수",
                "overlap": "다발지역_보호구역중첩수",
            }[metric]

            value = rows.iloc[0][column]

        if value is None or not pd.notna(value):
            return unavailable(
                f"{year}년 {district}의 해당 수치가 없습니다."
            )

        values[district] = float(value)

        evidence.append({
            "id": f"DATA-PANEL-{year}-{district}",
            "title": "자치구·연도별 보행자 안전 통계",
            "source_type": "STATISTIC",
            "source_file": "data/01_자치구연도_패널.csv",
            "related_file": "data/06_다발지역_보호구역_연결.csv",
            "year": year,
            "district": district,
            "metric": metric,
            "column": (
                {
                    "accidents": "고령보행자_사고건수",
                    "deaths": "고령보행자_사망자수",
                    "population": "고령인구",
                    "rate": "고령인구1만명당_고령보행자사고",
                    "zones": "보호구역_명단시설수",
                    "hotspots": "다발지역_수",
                    "overlap": "다발지역_보호구역중첩수",
                }[metric]
            ),
            "calculation_status": facts["calculation_status"],
            "limitations": facts["limitations"],
        })

    def display(n):
        if metric == "rate":
            return f"{n:,.2f}"
        return f"{n:,.0f}"

    if len(districts) == 1:
        district = districts[0]
        answer = (
            f"{year}년 {district}의 {label}: "
            f"{display(values[district])}{unit}입니다."
        )
    else:
        first, second = districts
        difference = abs(values[first] - values[second])

        answer = (
            f"{year}년 {label}: "
            f"{first} {display(values[first])}{unit}, "
            f"{second} {display(values[second])}{unit}입니다. "
            f"차이는 {display(difference)}{unit}입니다."
        )

    if metric == "zones":
        answer += " 보호구역 명단 기준이며 경계 확보 건수와 다를 수 있습니다."

    if metric == "overlap":
        answer += (
            " 사고다발지역과 확보된 보호구역 경계의 "
            "공간적 중첩 수치로, 전체 사고의 중첩 비율은 아닙니다."
        )

    return {
        "status": "ANSWERED",
        "answer": answer,
        "evidence": evidence,
    }

def answer_question(question: str) -> dict:
    """통계 또는 공식 문서 근거로 질문에 답한다."""

    # 1. 기존 검증된 CSV 통계를 우선 조회
    statistics = search_statistics(question)

    if statistics is not None:
        return statistics

    # 2. 통계 질문이 아니면 기존 법령 RAG 실행
    sources = search_documents(question)

    if not sources:
        return {
            "status": "INSUFFICIENT_EVIDENCE",
            "answer": "검색된 공식 문서에서 관련 근거를 찾지 못했습니다.",
            "evidence": [],
        }

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY가 설정되지 않았습니다.")

    evidence_text = json.dumps(
        [
            {
                "id": source["id"],
                "title": source["title"],
                "section": source["section"],
                "excerpt": source["excerpt"],
            }
            for source in sources
        ],
        ensure_ascii=False,
    )

    client = OpenAI(
        api_key=api_key,
        timeout=40,
        max_retries=0,
    )

    response = client.responses.parse(
        model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
        instructions=RAG_INSTRUCTIONS,
        input=(
            f"기자 질문:\n{question}\n\n"
            f"검색된 공식 문서 발췌:\n{evidence_text}"
        ),
        text_format=RagAnswer,
    )

    result = response.output_parsed
    if result is None:
        raise ValueError("AI 답변 형식을 확인할 수 없습니다.")

    # AI가 제시한 ID가 실제 검색 결과에 있는지 확인
    source_by_id = {source["id"]: source for source in sources}

    if any(
        evidence_id not in source_by_id
        for evidence_id in result.evidence_ids
    ):
        return {
            "status": "INSUFFICIENT_EVIDENCE",
            "answer": "AI가 반환한 근거 ID를 확인할 수 없습니다.",
            "evidence": [],
        }

    if result.support == "NONE" or not result.answer.strip():
        return {
            "status": "INSUFFICIENT_EVIDENCE",
            "answer": "제공된 근거만으로는 질문에 답할 수 없습니다.",
            "evidence": [],
        }

    # 로컬 진단용: 기본 비활성화, API 키나 환경변수는 출력하지 않는다.
    if os.getenv("RAG_DEBUG_QUOTES", "0") == "1":
        import sys

        print(json.dumps({
            "support": result.support,
            "evidence_ids": result.evidence_ids,
            "supporting_quotes": result.supporting_quotes,
            "excerpts": {
                evidence_id: source_by_id[evidence_id]["excerpt"]
                for evidence_id in result.evidence_ids
            },
        }, ensure_ascii=False, indent=2), file=sys.stderr)

    # 인용문이 실제 발췌문에 존재하는지 기계적으로 확인한다.
    if len(result.supporting_quotes) != len(result.evidence_ids) or any(
        not quote.strip()
        or quote.strip() not in source_by_id[evidence_id]["excerpt"]
        for evidence_id, quote in zip(result.evidence_ids, result.supporting_quotes)
    ):
        return {
            "status": "INSUFFICIENT_EVIDENCE",
            "answer": "답변을 뒷받침하는 원문 인용을 확인할 수 없습니다.",
            "evidence": [],
        }

    selected_ids = list(dict.fromkeys(result.evidence_ids))

    if not selected_ids:
        return {
            "status": "INSUFFICIENT_EVIDENCE",
            "answer": (
                "제공된 근거만으로는 질문에 답할 수 없습니다."
            ),
            "evidence": [],
        }

    return {
        "status": "ANSWERED",
        "answer": result.answer if result.support == "FULL" else "일부 근거만 확인됐습니다. " + result.answer,
        "support": result.support,
        "evidence": [
            source_by_id[evidence_id]
            for evidence_id in selected_ids
        ],
    }




if __name__ == "__main__":



    questions = [
        "2025년 동대문구 고령 보행자 사고는 몇 건?",
        "2025년 동대문구 사고다발지역 중 보호구역과 겹치는 곳은?",
        "2030년 동대문구 고령 보행자 사고 건수는?",
    ]



    for question in questions:
        print(f"\n질문: {question}")

        try:
            result = answer_question(question)

            print("상태:", result["status"])
            print("답변:", result["answer"])

            evidence = result.get("evidence", [])

            if not evidence:
                print("연결된 근거 없음")

            for item in evidence:
                print(f"근거 ID: {item['id']}")

                if item.get("source_type") == "STATISTIC":
                    print(f"원본 파일: {item['source_file']}")
                    print(f"관련 파일: {item['related_file']}")
                    print(f"집계 기준: {item['year']}년 {item['district']}")
                    print(f"계산 상태: {item['calculation_status']}")
                    print("해석상 한계:", " / ".join(item["limitations"]))
                else:
                    print(f"원문: {item['excerpt']}")
                    print(f"출처: {item['url']}")

        except Exception as error:
            print("오류:", error)

        print("-" * 50)
