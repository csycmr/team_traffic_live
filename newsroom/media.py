"""비공개 사진 라이브러리: 원본은 비공개 Railway Bucket, 메타데이터는 MySQL media_assets.

사진은 공개 URL을 만들지 않는다. 서버가 로그인한 편집 인력에게만 바이트를 중계한다.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import time
import uuid
from datetime import datetime, timezone

from sqlalchemy import text

MAX_BYTES = 15 * 1024 * 1024
TOKEN_TTL = 8 * 3600
COOKIE = "media_session"

# 확장자는 요청값이 아니라 실제 파일 시그니처로 정한다.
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


# ---------- 접근 토큰 (편집장 비밀번호로 로그인, 서명된 쿠키) ----------
def _key() -> bytes:
    secret = os.getenv("EDITOR_PASSWORD_HASH", "")
    return hashlib.sha256(b"media-session:" + secret.encode()).digest()


def issue_token(now: float | None = None) -> str:
    exp = str(int((now or time.time()) + TOKEN_TTL))
    sig = hmac.new(_key(), exp.encode(), hashlib.sha256).hexdigest()
    return f"{exp}.{sig}"


def token_valid(token: str | None, now: float | None = None) -> bool:
    if not token or not os.getenv("EDITOR_PASSWORD_HASH"):
        return False
    try:
        exp, sig = token.split(".", 1)
        good = hmac.new(_key(), exp.encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(sig, good) and int(exp) > (now or time.time())
    except ValueError:
        return False


def editor_password_valid_safe(password: str) -> bool:
    from newsroom.review import editor_password_valid
    return editor_password_valid(password)


# ---------- Bucket ----------
def bucket_name() -> str:
    return os.getenv("MEDIA_STORAGE_BUCKET", "").strip()


def storage_client():
    import boto3
    from botocore.config import Config

    names = ("MEDIA_STORAGE_ENDPOINT", "MEDIA_STORAGE_BUCKET", "MEDIA_STORAGE_ACCESS_KEY_ID",
             "MEDIA_STORAGE_SECRET_ACCESS_KEY")
    missing = [n for n in names if not os.getenv(n, "").strip()]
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


# ---------- 메타데이터 ----------
COLUMNS = ("id", "object_key", "original_filename", "content_type", "size_bytes", "sha256",
           "caption", "credit", "tags", "taken_at", "uploaded_by", "created_at")


def _row(r) -> dict:
    item = {k: r.get(k) for k in COLUMNS}
    for k in ("taken_at", "created_at"):
        if hasattr(item[k], "isoformat"):
            item[k] = item[k].isoformat()
    item.pop("object_key")  # 저장 경로는 클라이언트에 노출하지 않는다.
    return item


def _clean(value, limit):
    value = (value or "").strip()
    if len(value) > limit:
        raise ValueError(f"입력이 너무 깁니다(최대 {limit}자).")
    return value or None


def upload_photo(engine, client, data: bytes, filename: str, caption=None, credit=None,
                 tags=None, taken_at=None, uploaded_by=None) -> dict:
    if not data:
        raise ValueError("파일이 비어 있습니다.")
    if len(data) > MAX_BYTES:
        raise ValueError("파일은 15MB 이하여야 합니다.")
    kind = sniff_image(data)
    if not kind:
        raise ValueError("JPEG, PNG, GIF, WebP 사진만 올릴 수 있습니다.")
    mime, ext = kind
    caption, credit = _clean(caption, 1000), _clean(credit, 200)
    tags = _clean(tags, 500)
    uploaded_by = _clean(uploaded_by, 100)
    name = (os.path.basename(filename or "") or f"photo.{ext}")[:255]
    taken = None
    if taken_at:
        try:
            taken = datetime.fromisoformat(taken_at)
        except ValueError:
            raise ValueError("촬영 일시 형식이 올바르지 않습니다.") from None
    key = f"photos/{datetime.now(timezone.utc):%Y/%m}/{uuid.uuid4().hex}.{ext}"
    digest = hashlib.sha256(data).hexdigest()
    client.put_object(Bucket=bucket_name(), Key=key, Body=data, ContentType=mime)
    try:
        with engine.begin() as conn:
            new_id = conn.execute(text("""
                INSERT INTO media_assets (object_key, original_filename, content_type, size_bytes,
                    sha256, caption, credit, tags, taken_at, uploaded_by, created_at)
                VALUES (:k,:n,:m,:s,:h,:c,:cr,:t,:ta,:u,UTC_TIMESTAMP(6))"""),
                {"k": key, "n": name, "m": mime, "s": len(data), "h": digest, "c": caption,
                 "cr": credit, "t": tags, "ta": taken, "u": uploaded_by}).lastrowid
    except Exception:
        client.delete_object(Bucket=bucket_name(), Key=key)  # 고아 객체를 남기지 않는다.
        raise
    return get_asset(engine, int(new_id))


def get_asset(engine, asset_id: int, with_key=False):
    with engine.connect() as conn:
        r = conn.execute(text("SELECT * FROM media_assets WHERE id=:i"), {"i": asset_id}).mappings().first()
    if not r:
        return None
    return dict(r) if with_key else _row(r)


def _like(s: str) -> str:
    return "%" + s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def search_assets(engine, q="", limit=40, offset=0) -> list[dict]:
    q = (q or "").strip()[:100]
    where, params = "1=1", {"lim": min(100, max(1, limit)), "off": max(0, offset)}
    if q:
        where = """(original_filename LIKE :q OR caption LIKE :q OR credit LIKE :q
                    OR tags LIKE :q OR uploaded_by LIKE :q)"""
        params["q"] = _like(q)
    with engine.connect() as conn:
        rows = conn.execute(text(f"SELECT * FROM media_assets WHERE {where} "
                                 "ORDER BY id DESC LIMIT :lim OFFSET :off"), params).mappings().all()
    return [_row(r) for r in rows]


def update_asset(engine, asset_id: int, fields: dict) -> dict | None:
    sets, params = [], {"i": asset_id}
    for col, limit in (("caption", 1000), ("credit", 200), ("tags", 500)):
        if col in fields:
            sets.append(f"{col}=:{col}")
            params[col] = _clean(fields[col], limit)
    if sets:
        with engine.begin() as conn:
            conn.execute(text(f"UPDATE media_assets SET {', '.join(sets)} WHERE id=:i"), params)
    return get_asset(engine, asset_id)


# ---------- 기사 첨부 ----------
def attach(engine, article_id: int, asset_id: int, note=None) -> None:
    note = _clean(note, 500)
    with engine.begin() as conn:
        if not conn.execute(text("SELECT 1 FROM articles WHERE id=:i"), {"i": article_id}).first():
            raise LookupError("기사를 찾을 수 없습니다.")
        if not conn.execute(text("SELECT 1 FROM media_assets WHERE id=:i"), {"i": asset_id}).first():
            raise LookupError("사진을 찾을 수 없습니다.")
        conn.execute(text("""INSERT INTO article_media (article_id, media_asset_id, note, created_at)
            VALUES (:a,:m,:n,UTC_TIMESTAMP(6)) ON DUPLICATE KEY UPDATE note=VALUES(note)"""),
            {"a": article_id, "m": asset_id, "n": note})


def detach(engine, article_id: int, asset_id: int) -> bool:
    with engine.begin() as conn:
        return conn.execute(text("DELETE FROM article_media WHERE article_id=:a AND media_asset_id=:m"),
                            {"a": article_id, "m": asset_id}).rowcount > 0


def article_assets(engine, article_id: int) -> list[dict]:
    with engine.connect() as conn:
        rows = conn.execute(text("""SELECT m.*, am.note AS attach_note FROM article_media am
            JOIN media_assets m ON m.id=am.media_asset_id WHERE am.article_id=:a
            ORDER BY am.created_at, m.id"""), {"a": article_id}).mappings().all()
    out = []
    for r in rows:
        item = _row(r)
        item["attach_note"] = r["attach_note"]
        out.append(item)
    return out
