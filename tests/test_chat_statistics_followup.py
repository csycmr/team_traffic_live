"""Regression tests for natural-language statistical requests and follow-ups."""
import pytest

from newsroom.rag import rewrite_followup, search_statistics


@pytest.mark.parametrize("query", [
    "2025년 서울시 사고다발지역 개수",
    "2025년 서울시 사고다발지역 몇 곳",
    "2025년 서울시 사고다발지역 수",
])
def test_seoul_hotspot_count(query):
    result = search_statistics(query)
    assert result["status"] == "ANSWERED"
    assert "71곳" in result["answer"]
    assert result["evidence"][0]["metric"] == "hotspots"


def test_year_only_followup():
    question = rewrite_followup("2025", "동대문구와 도봉구의 고령 보행사고를 비교해 줘")
    result = search_statistics(question)
    assert result["status"] == "ANSWERED"
    assert "132건" in result["answer"]
    assert "38건" in result["answer"]
    assert len(result["evidence"]) == 2


def test_elderly_walking_alias():
    question = rewrite_followup("2025", "어르신 보행 교통사고 건수")
    result = search_statistics(question)
    assert result["status"] == "ANSWERED"
    assert "2,060건" in result["answer"]
    assert "서울 전체" in result["answer"]


def test_year_replacement():
    assert rewrite_followup("2024", "2025년 동대문구 고령 보행자 사고 건수") == "2024년 동대문구 고령 보행자 사고 건수"


def test_policy_stays_document_search():
    assert search_statistics("노인보호구역 지정 기준은 무엇인가요?") is None


def test_new_question_does_not_inherit_old_year():
    question = "동대문구와 도봉구의 고령 보행사고를 비교해 줘"
    assert rewrite_followup(question, "2024년 서울 노인보호구역 개수") == question
    assert search_statistics(question)["status"] == "NEEDS_CLARIFICATION"
