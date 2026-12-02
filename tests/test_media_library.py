import pytest

for m in ("flask", "sqlalchemy"):
    pytest.importorskip(m)
from sqlalchemy import create_engine, text  # noqa: E402

from app import flask_app, media_routes  # noqa: E402
from newsroom import media  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


class FakeS3:
    def __init__(self):
        self.objects = {}

    def put_object(self, Bucket, Key, Body, ContentType):
        self.objects[Key] = Body

    def delete_object(self, Bucket, Key):
        self.objects.pop(Key, None)

    def get_object(self, Bucket, Key):
        import io
        return {"Body": io.BytesIO(self.objects[Key])}


@pytest.fixture
def env(monkeypatch):
    import hashlib
    salt = "ab" * 8
    h = hashlib.pbkdf2_hmac("sha256", b"pw", bytes.fromhex(salt), 100000).hex()
    monkeypatch.setenv("EDITOR_PASSWORD_HASH", f"pbkdf2_sha256:100000:{salt}:{h}")
    monkeypatch.setenv("MEDIA_STORAGE_BUCKET", "b")
    eng = create_engine("sqlite://", poolclass=__import__("sqlalchemy").pool.StaticPool,
                        connect_args={"check_same_thread": False})
    from sqlalchemy import event

    @event.listens_for(eng, "connect")
    def _(dbapi, _r):  # SQLite용 UTC_TIMESTAMP 대체
        dbapi.create_function("UTC_TIMESTAMP", 1, lambda p: "now")

    with eng.begin() as c:
        # 기존 3건 (보존 확인용)과 기사 테이블
        c.execute(text("""CREATE TABLE media_assets (id INTEGER PRIMARY KEY AUTOINCREMENT, object_key TEXT,
            original_filename TEXT, content_type TEXT, size_bytes INT, sha256 TEXT, caption TEXT, credit TEXT,
            tags TEXT, taken_at TEXT, uploaded_by TEXT, created_at TEXT)"""))
        for i in range(3):
            c.execute(text("INSERT INTO media_assets (object_key, caption) VALUES (:k, :c)"),
                      {"k": f"old/{i}", "c": f"기존{i}"})
        c.execute(text("CREATE TABLE articles (id INTEGER PRIMARY KEY, title TEXT, status TEXT)"))
        c.execute(text("INSERT INTO articles VALUES (1,'t','초안')"))
        c.execute(text("""CREATE TABLE article_media (article_id INT, media_asset_id INT, note TEXT,
            created_at TEXT, PRIMARY KEY (article_id, media_asset_id))"""))
    eng.dispose = lambda: None
    s3 = FakeS3()
    monkeypatch.setattr(media_routes, "engine_from_env", lambda: eng)
    monkeypatch.setattr(media_routes, "_storage", lambda: s3)
    monkeypatch.setattr(media, "attach", _sqlite_attach(eng))
    return eng, s3


def _sqlite_attach(eng):
    def attach(engine, article_id, asset_id, note=None):
        with engine.begin() as c:
            if not c.execute(text("SELECT 1 FROM articles WHERE id=:i"), {"i": article_id}).first():
                raise LookupError("기사를 찾을 수 없습니다.")
            if not c.execute(text("SELECT 1 FROM media_assets WHERE id=:i"), {"i": asset_id}).first():
                raise LookupError("사진을 찾을 수 없습니다.")
            c.execute(text("INSERT OR REPLACE INTO article_media VALUES (:a,:m,:n,'now')"),
                      {"a": article_id, "m": asset_id, "n": note})
    return attach


@pytest.fixture
def client(env):
    c = flask_app.app.test_client()
    return c


def login(c):
    assert c.post("/api/media/login", json={"password": "pw"}).status_code == 200


def test_requires_login(client):
    assert client.get("/api/media").status_code == 401
    assert client.get("/api/media/1/content").status_code == 401
    assert client.post("/api/media/login", json={"password": "bad"}).status_code == 401


def test_upload_search_preview_attach(client, env):
    eng, s3 = env
    login(client)
    r = client.post("/api/media", data={"file": (__import__("io").BytesIO(PNG), "a.png"),
                                        "caption": "광화문 횡단보도", "tags": "보행"})
    assert r.status_code == 201, r.get_json()
    body = r.get_json()
    assert "object_key" not in body and body["content_type"] == "image/png"
    assert len(s3.objects) == 1
    found = client.get("/api/media?q=횡단").get_json()
    assert [i["id"] for i in found["items"]] == [body["id"]]
    pv = client.get(f"/api/media/{body['id']}/content")
    assert pv.data == PNG and pv.headers["Cache-Control"] == "private, no-store"
    assert client.put(f"/api/media/articles/1/{body['id']}", json={}).status_code == 201
    assert client.put("/api/media/articles/9/1", json={}).status_code == 404


def test_rejects_non_image_and_preserves_existing(client, env):
    eng, s3 = env
    login(client)
    r = client.post("/api/media", data={"file": (__import__("io").BytesIO(b"<html>"), "x.png")})
    assert r.status_code == 400 and not s3.objects
    with eng.connect() as c:
        assert c.execute(text("SELECT COUNT(*) FROM media_assets")).scalar() == 3
    assert len(client.get("/api/media").get_json()["items"]) == 3


def test_token_expiry(monkeypatch):
    monkeypatch.setenv("EDITOR_PASSWORD_HASH", "x")
    t = media.issue_token(now=1000)
    assert media.token_valid(t, now=1001) and not media.token_valid(t, now=1000 + media.TOKEN_TTL + 1)
    assert not media.token_valid(t + "0", now=1001)
