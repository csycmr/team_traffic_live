"""비공개 사진 라이브러리: Railway Bucket 원본과 MySQL 메타데이터."""

from __future__ import annotations

import hashlib
import hmac
import os
import time
import uuid
import re
from datetime import datetime, timezone

from sqlalchemy import text

MAX_BYTES = 15 * 1024 * 1024
TOKEN_TTL = 8 * 3600
COOKIE = "media_session"

# 기존 라이브러리의 상태값을 그대로 사용한다. 알 수 없는 값도 공개하지 않는다.
PUBLISHABLE_RIGHTS = ("이용 허가 확인", "직접 촬영")


def suggest_publishable_assets(conn, context: dict, limit: int = 2) -> list[dict]:
    """기사거리와 가까운, 실제 게재 가능한 사진만 초안 생성기에 제공한다."""
    try:
        rows = conn.execute(text("""
            SELECT asset_id, title, keywords, caption, related_article,
                   source_name, photographer, rights_status
            FROM media_assets
            WHERE rights_status IN ('이용 허가 확인', '직접 촬영')
              AND image_path IS NOT NULL AND image_path <> ''
            ORDER BY created_at DESC, asset_id DESC
            LIMIT 200
        """)).mappings().all()
    except Exception:
        # 아직 사진 스키마를 적용하지 않은 개발 DB에서도 기사 초안은 동작해야 한다.
        return []

    query = " ".join(str(context.get(key) or "") for key in ("title", "angle"))
    query += " " + str(context.get("facts_json") or "")
    terms = {token.lower() for token in re.findall(r"[가-힣A-Za-z0-9]+", query) if len(token) >= 2}

    ranked = []
    for row in rows:
        searchable = " ".join(str(row.get(key) or "") for key in (
            "title", "keywords", "caption", "related_article", "source_name"
        )).lower()
        score = sum(1 for term in terms if term in searchable)
        ranked.append((score, int(row["asset_id"]), row))
    ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)

    result = []
    for score, _, row in ranked:
        if terms and score == 0:
            continue
        result.append({
            "asset_id": int(row["asset_id"]),
            "title": row.get("title"),
            "caption": row.get("caption"),
            "keywords": row.get("keywords"),
            "credit": row.get("photographer") or row.get("source_name"),
            "rights_status": row.get("rights_status"),
        })
        if len(result) >= max(0, min(int(limit), 4)):
            break
    return result


def unpublishable_body_photos(conn, content: str) -> list[int]:
    """미확인·이용 불가·누락된 본문 사진 번호. 승인 직전에 DB 상태를 읽는다."""
    from newsroom.photo_markers import marker_ids

    ids = marker_ids(content)
    if not ids:
        return []
    params = {f"p{i}": asset_id for i, asset_id in enumerate(ids)}
    rows = conn.execute(text(
        "SELECT asset_id, rights_status, image_path FROM media_assets WHERE asset_id IN ("
        + ", ".join(f":{key}" for key in params) + ")"
    ), params).mappings().all()
    allowed = {row["asset_id"] for row in rows
               if row["rights_status"] in PUBLISHABLE_RIGHTS and row["image_path"]}
    return [asset_id for asset_id in ids if asset_id not in allowed]

SIGNATURES = (
    (b"\xff\xd8\xff", "image/jpeg", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "image/png", "png"),
    (b"GIF87a", "image/gif", "gif"),
    (b"GIF89a", "image/gif", "gif"),
)


def sniff_image(data: bytes):
    for magic, mime, ext in SIGNATURES:
        if data.startswith(magic):
            return mime, ext
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    return None


def _key() -> bytes:
    secret = os.getenv("EDITOR_PASSWORD_HASH", "")
    return hashlib.sha256(b"media-session:" + secret.encode()).digest()


def issue_token(now: float | None = None) -> str:
    exp = str(int((time.time() if now is None else now) + TOKEN_TTL))
    sig = hmac.new(_key(), exp.encode(), hashlib.sha256).hexdigest()
    return f"{exp}.{sig}"


def token_valid(token: str | None, now: float | None = None) -> bool:
    if not token or not os.getenv("EDITOR_PASSWORD_HASH"):
        return False
    try:
        exp, sig = token.split(".", 1)
        expected = hmac.new(_key(), exp.encode(), hashlib.sha256).hexdigest()
        current = time.time() if now is None else now
        return hmac.compare_digest(sig, expected) and int(exp) > current
    except (TypeError, ValueError):
        return False


def editor_password_valid_safe(password: str) -> bool:
    from newsroom.review import editor_password_valid
    return editor_password_valid(password)


def bucket_name() -> str:
    return os.getenv("MEDIA_STORAGE_BUCKET", "").strip()


def storage_client():
    import boto3
    from botocore.config import Config

    names = (
        "MEDIA_STORAGE_ENDPOINT",
        "MEDIA_STORAGE_BUCKET",
        "MEDIA_STORAGE_ACCESS_KEY_ID",
        "MEDIA_STORAGE_SECRET_ACCESS_KEY",
    )
    missing = [name for name in names if not os.getenv(name, "").strip()]
    if missing:
        raise RuntimeError("사진 저장소 설정 누락: " + ", ".join(missing))
    return boto3.client(
        "s3",
        endpoint_url=os.environ["MEDIA_STORAGE_ENDPOINT"].strip(),
        region_name=os.getenv("MEDIA_STORAGE_REGION", "auto").strip() or "auto",
        aws_access_key_id=os.environ["MEDIA_STORAGE_ACCESS_KEY_ID"].strip(),
        aws_secret_access_key=os.environ["MEDIA_STORAGE_SECRET_ACCESS_KEY"].strip(),
        config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
    )


def _clean(value, limit: int, field: str, required: bool = False):
    value = (value or "").strip()
    if len(value) > limit:
        raise ValueError(f"{field}은(는) {limit}자 이하여야 합니다.")
    if required and not value:
        raise ValueError(f"{field}을(를) 입력해 주세요.")
    return value or None


def _public_row(row) -> dict:
    data = dict(row)
    item = {
        "asset_id": data.get("asset_id"),
        "id": data.get("asset_id"),  # 화면에서 쓰는 식별자 별칭
        "title": data.get("title"),
        "keywords": data.get("keywords"),
        "source_name": data.get("source_name"),
        "source_url": data.get("source_url"),
        "rights_status": data.get("rights_status"),
        "caption": data.get("caption"),
        "related_article": data.get("related_article"),
        "photographer": data.get("photographer"),
        "content_type": data.get("content_type"),
        "size_bytes": data.get("size_bytes"),
        "sha256": data.get("sha256"),
        "taken_at": data.get("taken_at"),
        "uploaded_by": data.get("uploaded_by"),
        "created_at": data.get("created_at"),
    }
    for name in ("taken_at", "created_at"):
        value = item[name]
        if hasattr(value, "isoformat"):
            item[name] = value.isoformat()
    return item


def upload_photo(
    engine,
    client,
    data: bytes,
    filename: str,
    title: str,
    keywords=None,
    source_name=None,
    source_url=None,
    rights_status="이용 허가 여부 미확인",
    caption=None,
    related_article=None,
    photographer=None,
    taken_at=None,
    uploaded_by=None,
) -> dict:
    if not data:
        raise ValueError("파일이 비어 있습니다.")
    if len(data) > MAX_BYTES:
        raise ValueError("파일은 15MB 이하여야 합니다.")
    kind = sniff_image(data)
    if not kind:
        raise ValueError("JPEG, PNG, GIF, WebP 사진만 올릴 수 있습니다.")

    mime, extension = kind
    title = _clean(title, 255, "제목", required=True)
    keywords = _clean(keywords, 2000, "키워드")
    source_name = _clean(source_name, 255, "출처")
    source_url = _clean(source_url, 2000, "출처 URL")
    rights_status = _clean(
        rights_status or "이용 허가 여부 미확인", 100, "저작권 상태", required=True
    )
    caption = _clean(caption, 2000, "캡션")
    related_article = _clean(related_article, 500, "관련 기사")
    photographer = _clean(photographer, 255, "촬영자")
    uploaded_by = _clean(uploaded_by, 100, "등록자")
    safe_filename = (filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    safe_filename = (safe_filename or f"photo.{extension}")[:255]

    taken = None
    if taken_at:
        try:
            taken = datetime.fromisoformat(taken_at)
        except ValueError:
            raise ValueError("촬영 일시 형식이 올바르지 않습니다.") from None

    object_key = (
        f"photos/{datetime.now(timezone.utc):%Y/%m}/{uuid.uuid4().hex}.{extension}"
    )
    digest = hashlib.sha256(data).hexdigest()
    client.put_object(
        Bucket=bucket_name(),
        Key=object_key,
        Body=data,
        ContentType=mime,
    )
    try:
        with engine.begin() as connection:
            result = connection.execute(
                text("""
                    INSERT INTO media_assets (
                        title, keywords, source_name, source_url, rights_status,
                        caption, related_article, photographer, image_path,
                        content_type, size_bytes, sha256, taken_at, uploaded_by
                    )
                    VALUES (
                        :title, :keywords, :source_name, :source_url, :rights_status,
                        :caption, :related_article, :photographer, :image_path,
                        :content_type, :size_bytes, :sha256, :taken_at, :uploaded_by
                    )
                """),
                {
                    "title": title,
                    "keywords": keywords,
                    "source_name": source_name,
                    "source_url": source_url,
                    "rights_status": rights_status,
                    "caption": caption,
                    "related_article": related_article,
                    "photographer": photographer,
                    "image_path": object_key,
                    "content_type": mime,
                    "size_bytes": len(data),
                    "sha256": digest,
                    "taken_at": taken,
                    "uploaded_by": uploaded_by,
                },
            )
            asset_id = int(result.lastrowid)
    except Exception:
        client.delete_object(Bucket=bucket_name(), Key=object_key)
        raise

    return get_asset(engine, asset_id)


def get_asset(engine, asset_id: int, with_key: bool = False):
    with engine.connect() as connection:
        row = connection.execute(
            text("SELECT * FROM media_assets WHERE asset_id=:asset_id"),
            {"asset_id": asset_id},
        ).mappings().first()
    if not row:
        return None
    if with_key:
        return dict(row)
    return _public_row(row)


def _like(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def search_assets(engine, query="", limit=40, offset=0) -> list[dict]:
    query = (query or "").strip()[:100]
    limit = min(100, max(1, limit))
    offset = max(0, offset)
    where = "1=1"
    params = {"limit": limit, "offset": offset}
    if query:
        where = """(
            title LIKE :query OR keywords LIKE :query OR source_name LIKE :query
            OR source_url LIKE :query OR rights_status LIKE :query OR caption LIKE :query
            OR related_article LIKE :query OR photographer LIKE :query
        )"""
        params["query"] = _like(query)

    with engine.connect() as connection:
        rows = connection.execute(
            text(
                f"SELECT * FROM media_assets WHERE {where} "
                "ORDER BY asset_id DESC LIMIT :limit OFFSET :offset"
            ),
            params,
        ).mappings().all()
    return [_public_row(row) for row in rows]


def update_asset(engine, asset_id: int, fields: dict) -> dict | None:
    editable = {
        "title": (255, True),
        "keywords": (2000, False),
        "source_name": (255, False),
        "source_url": (2000, False),
        "rights_status": (100, True),
        "caption": (2000, False),
        "related_article": (500, False),
        "photographer": (255, False),
    }
    assignments = []
    params = {"asset_id": asset_id}
    for column, (limit, required) in editable.items():
        if column in fields:
            value = _clean(fields[column], limit, column, required)
            assignments.append(f"{column}=:{column}")
            params[column] = value or (
                "이용 허가 여부 미확인" if column == "rights_status" else None
            )
    if assignments:
        with engine.begin() as connection:
            connection.execute(
                text(
                    f"UPDATE media_assets SET {', '.join(assignments)} "
                    "WHERE asset_id=:asset_id"
                ),
                params,
            )
    return get_asset(engine, asset_id)


def delete_assets(engine, client, asset_ids) -> dict:
    """사진 메타데이터와 기사 첨부를 지우고 저장소 원본을 정리한다."""
    try:
        ids = list(dict.fromkeys(int(asset_id) for asset_id in asset_ids))
    except (TypeError, ValueError):
        raise ValueError("삭제할 사진 번호가 올바르지 않습니다.") from None
    if not ids or any(asset_id < 1 for asset_id in ids):
        raise ValueError("삭제할 사진을 선택해 주세요.")
    if len(ids) > 100:
        raise ValueError("사진은 한 번에 100장까지 삭제할 수 있습니다.")

    params = {f"id{index}": asset_id for index, asset_id in enumerate(ids)}
    placeholders = ", ".join(f":{name}" for name in params)
    with engine.begin() as connection:
        rows = connection.execute(
            text(
                "SELECT asset_id, image_path FROM media_assets "
                f"WHERE asset_id IN ({placeholders})"
            ),
            params,
        ).mappings().all()
        found_ids = [int(row["asset_id"]) for row in rows]
        if found_ids:
            found_params = {
                f"found{index}": asset_id
                for index, asset_id in enumerate(found_ids)
            }
            found_placeholders = ", ".join(
                f":{name}" for name in found_params
            )
            connection.execute(
                text(
                    "DELETE FROM article_media "
                    f"WHERE media_asset_id IN ({found_placeholders})"
                ),
                found_params,
            )
            connection.execute(
                text(
                    "DELETE FROM media_assets "
                    f"WHERE asset_id IN ({found_placeholders})"
                ),
                found_params,
            )

    storage_cleanup_failed = 0
    for row in rows:
        if not row["image_path"]:
            continue
        try:
            client.delete_object(Bucket=bucket_name(), Key=row["image_path"])
        except Exception:
            storage_cleanup_failed += 1

    return {
        "deleted_ids": found_ids,
        "deleted_count": len(found_ids),
        "storage_cleanup_failed": storage_cleanup_failed,
    }


def attach(engine, article_id: int, asset_id: int, note=None) -> None:
    note = _clean(note, 500, "첨부 메모")
    with engine.begin() as connection:
        article = connection.execute(
            text("SELECT 1 FROM articles WHERE id=:article_id"),
            {"article_id": article_id},
        ).first()
        if not article:
            raise LookupError("기사를 찾을 수 없습니다.")
        asset = connection.execute(
            text("SELECT 1 FROM media_assets WHERE asset_id=:asset_id"),
            {"asset_id": asset_id},
        ).first()
        if not asset:
            raise LookupError("사진을 찾을 수 없습니다.")
        connection.execute(
            text("""
                INSERT INTO article_media (
                    article_id, media_asset_id, note, created_at
                )
                VALUES (:article_id, :asset_id, :note, UTC_TIMESTAMP(6))
                ON DUPLICATE KEY UPDATE note=VALUES(note)
            """),
            {"article_id": article_id, "asset_id": asset_id, "note": note},
        )


def detach(engine, article_id: int, asset_id: int) -> bool:
    with engine.begin() as connection:
        result = connection.execute(
            text("""
                DELETE FROM article_media
                WHERE article_id=:article_id AND media_asset_id=:asset_id
            """),
            {"article_id": article_id, "asset_id": asset_id},
        )
    return result.rowcount > 0


def article_assets(engine, article_id: int) -> list[dict]:
    with engine.connect() as connection:
        rows = connection.execute(
            text("""
                SELECT m.*, am.note AS attach_note
                FROM article_media AS am
                JOIN media_assets AS m ON m.asset_id=am.media_asset_id
                WHERE am.article_id=:article_id
                ORDER BY am.created_at, m.asset_id
            """),
            {"article_id": article_id},
        ).mappings().all()

    items = []
    for row in rows:
        item = _public_row(row)
        item["attach_note"] = row["attach_note"]
        items.append(item)
    return items


BODY_NOTE = "본문 배치"


def sync_body_photos(engine, article_id: int, content: str) -> list[int]:
    """본문의 [[사진:번호]] 표시를 article_media 연결과 맞춘다.

    - 본문에 있고 실제로 존재하는 사진은 연결한다(이미 있으면 메모를 건드리지 않음).
    - 이 함수가 만든 연결(메모 '본문 배치') 중 본문에서 빠진 사진만 연결을 푼다.
      사진 라이브러리 화면에서 직접 첨부한 연결은 그대로 둔다.
    연결한 사진 번호 목록을 돌려준다.
    """
    from newsroom.photo_markers import marker_ids

    wanted = marker_ids(content)
    with engine.begin() as connection:
        existing = []
        if wanted:
            params = {f"id{i}": asset_id for i, asset_id in enumerate(wanted)}
            placeholders = ", ".join(f":{name}" for name in params)
            found = {
                row[0] for row in connection.execute(
                    text(f"SELECT asset_id FROM media_assets WHERE asset_id IN ({placeholders})"),
                    params,
                )
            }
            existing = [asset_id for asset_id in wanted if asset_id in found]
        for asset_id in existing:
            connection.execute(
                text("""
                    INSERT INTO article_media (article_id, media_asset_id, note, created_at)
                    VALUES (:article_id, :asset_id, :note, UTC_TIMESTAMP(6))
                    ON DUPLICATE KEY UPDATE note=note
                """),
                {"article_id": article_id, "asset_id": asset_id, "note": BODY_NOTE},
            )
        params = {"article_id": article_id, "note": BODY_NOTE}
        keep = ""
        if existing:
            keep_params = {f"k{i}": asset_id for i, asset_id in enumerate(existing)}
            params.update(keep_params)
            keep = " AND media_asset_id NOT IN (" + ", ".join(f":{k}" for k in keep_params) + ")"
        connection.execute(
            text(
                "DELETE FROM article_media WHERE article_id=:article_id AND note=:note" + keep
            ),
            params,
        )
    return existing
