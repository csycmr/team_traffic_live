"""검수 지적 패스: 사유 기록, 근거 문제 차단, 재검수 시 같은 지적은 사유 승계."""
import json

import pytest
from sqlalchemy import create_engine, text

from newsroom import review

ISSUE = {"category": "NUMBER", "excerpt": "고령 보행자 사고가 2,060건",
         "reason": "고령 보행자 사고 건수: 기사 '2060' ≠ Fact Sheet '132'", "suggestion": "'2,060' → '132'"}


@pytest.fixture
def engine():
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("""CREATE TABLE articles (id INTEGER PRIMARY KEY, status TEXT, validation_passed BOOLEAN,
            validation_result TEXT, validated_hash TEXT, reviewed_by TEXT, reviewed_at TEXT, review_note TEXT,
            published_at TEXT)"""))
        conn.execute(text("INSERT INTO articles (id, status, validation_passed, validated_hash) VALUES (1, '검토대기', 0, 'h')"))
    yield engine
    engine.dispose()


def stored(engine):
    with engine.connect() as conn:
        row = conn.execute(text("SELECT validation_passed, validation_result FROM articles WHERE id=1")).one()
    return bool(row[0]), json.loads(row[1]) if row[1] else None


def article(engine, issues, status="검토대기", hash_="h"):
    result = {"passed": not issues, "issues": issues, "content_hash": "h"}
    return lambda conn, id, locked=False: {"id": 1, "status": status, "validated_hash": hash_,
                                           "validation_result": json.loads(json.dumps(result)), "evidence": []}


@pytest.fixture
def same_digest(monkeypatch):
    monkeypatch.setattr(review, "digest", lambda a: "h")


def test_dismiss_with_reason_passes_and_records(engine, monkeypatch, same_digest):
    monkeypatch.setattr(review, "context", article(engine, [dict(ISSUE)]))
    result = review.dismiss(engine, 1, 0, "당최", "서울 전체 합계라 42번 자료와 일치")
    assert result["passed"] is True
    passed, saved = stored(engine)
    assert passed is True
    assert saved["issues"][0]["dismissed"]["by"] == "당최"
    assert "42번" in saved["issues"][0]["dismissed"]["reason"]


def test_one_of_two_dismissed_still_fails(engine, monkeypatch, same_digest):
    monkeypatch.setattr(review, "context", article(engine, [dict(ISSUE), {**ISSUE, "excerpt": "다른 구절"}]))
    assert review.dismiss(engine, 1, 0, "당최", "오탐 확인 완료")["passed"] is False


def test_restore_clears_pass(engine, monkeypatch, same_digest):
    monkeypatch.setattr(review, "context", article(engine, [{**ISSUE, "dismissed": {"by": "a", "reason": "오탐 확인 완료"}}]))
    result = review.dismiss(engine, 1, 0, "당최", restore=True)
    assert result["passed"] is False and "dismissed" not in result["issues"][0]


@pytest.mark.parametrize("category", ["SOURCE", "FACT_SHEET"])
def test_grounding_issues_cannot_be_dismissed(engine, monkeypatch, same_digest, category):
    monkeypatch.setattr(review, "context", article(engine, [{**ISSUE, "category": category}]))
    with pytest.raises(ValueError, match="근거 연결"):
        review.dismiss(engine, 1, 0, "당최", "그냥 넘기고 싶음")


@pytest.mark.parametrize("name,reason,match", [("", "충분히 긴 사유", "이름"), ("당최", "짧음", "5자")])
def test_name_and_reason_required(engine, monkeypatch, same_digest, name, reason, match):
    monkeypatch.setattr(review, "context", article(engine, [dict(ISSUE)]))
    with pytest.raises(ValueError, match=match):
        review.dismiss(engine, 1, 0, name, reason)


def test_changed_article_needs_revalidation(engine, monkeypatch):
    monkeypatch.setattr(review, "context", article(engine, [dict(ISSUE)]))
    monkeypatch.setattr(review, "digest", lambda a: "changed")
    with pytest.raises(ValueError, match="재검수"):
        review.dismiss(engine, 1, 0, "당최", "오탐 확인 완료")


def test_revalidation_carries_same_dismissal(engine, monkeypatch, same_digest):
    previous = [{**ISSUE, "dismissed": {"by": "당최", "reason": "서울 합계, 오탐"}}]
    monkeypatch.setattr(review, "context", article(engine, previous))
    monkeypatch.setattr(review, "grounding", lambda a: [])
    monkeypatch.setattr(review, "numeric", lambda a: [dict(ISSUE)])
    monkeypatch.setattr(review, "ai_findings", lambda a: [])
    result = review.validate(engine, 1)
    assert result["passed"] is True
    assert result["issues"][0]["dismissed"]["carried"] is True


def test_revalidation_new_issue_is_not_carried(engine, monkeypatch, same_digest):
    previous = [{**ISSUE, "dismissed": {"by": "당최", "reason": "서울 합계, 오탐"}}]
    monkeypatch.setattr(review, "context", article(engine, previous))
    monkeypatch.setattr(review, "grounding", lambda a: [])
    monkeypatch.setattr(review, "numeric", lambda a: [{**ISSUE, "excerpt": "새로 바뀐 구절"}])
    monkeypatch.setattr(review, "ai_findings", lambda a: [])
    assert review.validate(engine, 1)["passed"] is False
