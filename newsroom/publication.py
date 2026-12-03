"""S05 approved-only public article queries.

Always enforce publication eligibility in SQL, for both listing and direct detail reads.
"""
from __future__ import annotations

import json
from sqlalchemy import text
from sqlalchemy.engine import Engine

from newsroom.chart_catalog import chart_asset
from newsroom.photo_markers import chart_ids, marker_ids, strip_markers
from newsroom.media import PUBLISHABLE_RIGHTS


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
    # '## 소제목' 줄은 첫머리에서 뺀다.
    text = "\n".join(l for l in strip_markers(content or "").split("\n") if not l.lstrip().startswith("## "))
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
        # content: 사진 표시를 뺀 글(기존 사용처 호환). body: 사진 자리를 남긴 원고.
        # 배치 여부와 현재 이용 권한을 함께 확인한다.
        article["body"] = article["content"]
        article["content"] = strip_markers(article["content"])
        article["photos"] = _placed_photos(conn, article_id, article["body"])
        article["charts"] = [
            chart for chart_id in chart_ids(article["body"])
            if (chart := chart_asset(chart_id)) is not None
        ]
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


def _placed_photos(conn, article_id: int, body: str) -> list[dict]:
    """본문 [[사진:번호]] 순서대로, 파일이 있는 사진의 공개용 정보(저장 경로는 내보내지 않음)."""
    ids = marker_ids(body)
    if not ids:
        return []
    params = {f"p{i}": asset_id for i, asset_id in enumerate(ids)}
    rows = conn.execute(text(
        "SELECT asset_id, title, caption, source_name, source_url, photographer FROM media_assets "
        "WHERE rights_status IN (:rights_allowed, :rights_own) AND image_path IS NOT NULL AND image_path <> '' AND asset_id IN (" + ", ".join(f":{k}" for k in params) + ")"
    ), {**params, "rights_allowed": PUBLISHABLE_RIGHTS[0], "rights_own": PUBLISHABLE_RIGHTS[1]}).mappings().all()
    found = {row["asset_id"]: dict(row) for row in rows}
    photos = []
    for asset_id in ids:
        if asset_id in found:
            item = found[asset_id]
            item["url"] = f"/api/newsroom/articles/{int(article_id)}/photos/{asset_id}"
            photos.append(item)
    return photos


def published_photo(engine: Engine, article_id: int, asset_id: int) -> dict | None:
    """게시 중인 기사 본문에 배치된 사진일 때만 저장 경로를 돌려준다(그 외는 없음과 같게)."""
    with engine.connect() as conn:
        row = conn.execute(text(f"""
            SELECT a.content FROM articles a WHERE a.id = :id AND {PUBLIC_FILTER}
        """), {"id": int(article_id)}).mappings().first()
        if row is None or int(asset_id) not in marker_ids(row["content"]):
            return None
        photo = conn.execute(text("""
            SELECT image_path, content_type FROM media_assets
            WHERE asset_id = :asset_id AND image_path IS NOT NULL AND image_path <> ''
              AND rights_status IN (:rights_allowed, :rights_own)
        """), {"asset_id": int(asset_id), "rights_allowed": PUBLISHABLE_RIGHTS[0],
                 "rights_own": PUBLISHABLE_RIGHTS[1]}).mappings().first()
    return dict(photo) if photo else None
