"""S05 approved-only public article queries.

Always enforce publication eligibility in SQL, for both listing and direct detail reads.
"""
from __future__ import annotations

import json
from sqlalchemy import text
from sqlalchemy.engine import Engine

from newsroom.photo_markers import strip_markers


PUBLIC_FILTER = """a.status = '승인'
    AND a.validation_passed = TRUE
    AND a.published_at IS NOT NULL
    AND a.validated_hash IS NOT NULL"""


def approved_articles(engine: Engine, limit: int = 50) -> list[dict]:
    # 첫머리 별칭은 lead_text: LEAD는 MySQL 8 예약어라 별칭으로 쓰면 문법 오류가 난다.
    with engine.connect() as conn:
        rows = conn.execute(text(f"""
            SELECT a.id, a.title, a.published_at, a.reviewed_by,
                   LEFT(a.content, 600) AS lead_text
            FROM articles a
            WHERE {PUBLIC_FILTER}
            ORDER BY a.published_at DESC, a.id DESC
            LIMIT :limit
        """), {"limit": max(1, min(int(limit), 100))}).mappings().all()
    articles = []
    for row in rows:
        item = dict(row)
        item["excerpt"] = excerpt(item.pop("lead_text"))
        articles.append(item)
    return articles


def excerpt(content: str | None, limit: int = 110) -> str:
    """목록용 첫머리: 사진 표시를 빼고 첫 문단에서 limit자까지."""
    text = strip_markers(content or "")
    first = next((part.strip() for part in text.split("\n\n") if part.strip()), "")
    first = " ".join(first.split())
    return first if len(first) <= limit else first[:limit].rstrip() + "…"


def approved_article(engine: Engine, article_id: int) -> dict | None:
    """Non-approved IDs are indistinguishable from absent articles to this reader."""
    with engine.connect() as conn:
        row = conn.execute(text(f"""
            SELECT a.id, a.title, a.content, a.published_at, a.reviewed_by
            FROM articles a
            WHERE a.id = :id AND {PUBLIC_FILTER}
        """), {"id": article_id}).mappings().first()
        if row is None:
            return None
        article = dict(row)
        # 사진은 비공개 라이브러리에만 있으므로 공개 본문에서는 배치 표시를 뺀다.
        article["content"] = strip_markers(article["content"])
        evidence = conn.execute(text("""
            SELECT e.evidence_role, e.location_label, e.explanation,
                   s.id AS analysis_id, s.data_as_of, s.source_info_json, s.facts_json,
                   d.id AS source_id, d.title AS source_title,
                   d.source_org, d.source_url, d.published_at AS source_published_at,
                   d.content_excerpt, d.verification_status
            FROM article_evidence e
            LEFT JOIN analysis_snapshots s ON e.analysis_id = s.id
            LEFT JOIN source_documents d ON e.source_document_id = d.id
            WHERE e.article_id = :id
            ORDER BY e.id
        """), {"id": article_id}).mappings().all()
    sources = []
    for row in evidence:
        item = dict(row)
        for key in ("source_info_json", "facts_json"):
            if isinstance(item.get(key), str):
                item[key] = json.loads(item[key])
        sources.append(item)
    article["evidence"] = sources
    return article


def unpublish_article(engine: Engine, article_id: int) -> bool:
    """게시판에서 기사를 내린다. 행은 지우지 않고 상태만 '삭제'로 바꿔 되살릴 수 있게 둔다."""
    with engine.begin() as conn:
        result = conn.execute(text("""
            UPDATE articles SET status = '삭제', published_at = NULL, updated_at = UTC_TIMESTAMP()
            WHERE id = :id AND status = '승인'
        """), {"id": int(article_id)})
    return result.rowcount == 1
