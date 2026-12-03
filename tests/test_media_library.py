import pytest

for module in ("flask", "sqlalchemy"):
    pytest.importorskip(module)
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
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("API_RATE_LIMIT_DB", str(tmp_path / "limits.sqlite3"))
    import hashlib
    salt = "ab" * 8
    digest = hashlib.pbkdf2_hmac("sha256", b"pw", bytes.fromhex(salt), 100000).hex()
    monkeypatch.setenv("EDITOR_PASSWORD_HASH", f"pbkdf2_sha256:100000:{salt}:{digest}")
    monkeypatch.setenv("MEDIA_STORAGE_BUCKET", "b")
    engine = create_engine(
        "sqlite://",
        poolclass=__import__("sqlalchemy").pool.StaticPool,
        connect_args={"check_same_thread": False},
    )
    from sqlalchemy import event

    @event.listens_for(engine, "connect")
    def register_utc_timestamp(dbapi, _record):
        dbapi.create_function("UTC_TIMESTAMP", 1, lambda _precision: "now")

    with engine.begin() as connection:
        connection.execute(text("""CREATE TABLE media_assets (
            asset_id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL, keywords TEXT, source_name TEXT, source_url TEXT,
            rights_status TEXT NOT NULL DEFAULT '이용 허가 여부 미확인',
            caption TEXT, related_article TEXT, photographer TEXT, image_path TEXT,
            content_type TEXT, size_bytes INT, sha256 TEXT, taken_at TEXT,
            uploaded_by TEXT, created_at TEXT DEFAULT 'now'
        )"""))
        for index in range(3):
            connection.execute(
                text("""INSERT INTO media_assets
                    (title, image_path, rights_status)
                    VALUES (:title, :path, :rights)"""),
                {
                    "title": f"기존 사진 {index}",
                    "path": f"legacy/{index}",
                    "rights": "이용 허가 여부 미확인",
                },
            )
        connection.execute(text("CREATE TABLE articles (id INTEGER PRIMARY KEY, title TEXT, status TEXT)"))
        connection.execute(text("INSERT INTO articles VALUES (1, '기사', '초안')"))
        connection.execute(text("""CREATE TABLE article_media (
            article_id INT, media_asset_id INT, note TEXT, created_at TEXT,
            PRIMARY KEY (article_id, media_asset_id)
        )"""))

    engine.dispose = lambda: None
    storage = FakeS3()
    monkeypatch.setattr(media_routes, "engine_from_env", lambda: engine)
    monkeypatch.setattr(media_routes, "_storage", lambda: storage)
    monkeypatch.setattr(media, "attach", sqlite_attach(engine))
    return engine, storage


def sqlite_attach(engine):
    def attach(_engine, article_id, asset_id, note=None):
        with engine.begin() as connection:
            article = connection.execute(
                text("SELECT 1 FROM articles WHERE id=:id"), {"id": article_id}
            ).first()
            asset = connection.execute(
                text("SELECT 1 FROM media_assets WHERE asset_id=:id"), {"id": asset_id}
            ).first()
            if not article:
                raise LookupError("기사를 찾을 수 없습니다.")
            if not asset:
                raise LookupError("사진을 찾을 수 없습니다.")
            connection.execute(
                text("""INSERT OR REPLACE INTO article_media
                    VALUES (:article_id, :asset_id, :note, 'now')"""),
                {"article_id": article_id, "asset_id": asset_id, "note": note},
            )
    return attach


@pytest.fixture
def client(env):
    return flask_app.app.test_client()


def login(client):
    assert client.post("/api/media/login", json={"password": "pw"}).status_code == 200


def test_requires_login(client):
    assert client.get("/api/media").status_code == 401
    assert client.get("/api/media/1/content").status_code == 401
    assert client.delete("/api/media", json={"asset_ids": [1]}).status_code == 401
    assert client.post("/api/media/login", json={"password": "bad"}).status_code == 401


def test_upload_search_preview_attach(client, env):
    engine, storage = env
    login(client)
    response = client.post(
        "/api/media",
        data={
            "file": (__import__("io").BytesIO(PNG), "a.png"),
            "title": "횡단보도 사진",
            "caption": "광화문 횡단보도",
            "keywords": "보행",
            "rights_status": "이용 허가 여부 미확인",
        },
    )
    assert response.status_code == 201, response.get_json()
    asset = response.get_json()
    assert "image_path" not in asset
    assert asset["content_type"] == "image/png"
    assert len(storage.objects) == 1

    found = client.get("/api/media?q=횡단").get_json()
    assert [item["id"] for item in found["items"]] == [asset["id"]]

    preview = client.get(f"/api/media/{asset['id']}/content")
    assert preview.data == PNG
    assert preview.headers["Cache-Control"] == "private, no-store"
    assert client.put(f"/api/media/articles/1/{asset['id']}", json={}).status_code == 201
    assert client.put("/api/media/articles/9/1", json={}).status_code == 404


def test_rejects_non_image_and_preserves_existing(client, env):
    engine, storage = env
    login(client)
    response = client.post(
        "/api/media",
        data={
            "file": (__import__("io").BytesIO(b"<html>"), "x.png"),
            "title": "허용되지 않는 파일",
        },
    )
    assert response.status_code == 400
    assert not storage.objects
    with engine.connect() as connection:
        assert connection.execute(text("SELECT COUNT(*) FROM media_assets")).scalar() == 3
        assert connection.execute(
            text("SELECT COUNT(*) FROM media_assets WHERE image_path LIKE 'legacy/%'")
        ).scalar() == 3
    assert len(client.get("/api/media").get_json()["items"]) == 3


def test_token_expiry(monkeypatch):
    monkeypatch.setenv("EDITOR_PASSWORD_HASH", "x")
    token = media.issue_token(now=1000)
    assert media.token_valid(token, now=1001)
    assert not media.token_valid(token, now=1000 + media.TOKEN_TTL + 1)
    assert not media.token_valid(token + "0", now=1001)


def test_search_input_remains_a_bound_value(client, env):
    login(client)
    response = client.get("/api/media", query_string={"q": "' OR 1=1 --"})
    assert response.status_code == 200
    assert response.get_json()["items"] == []
    engine, _ = env
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM media_assets")).scalar() == 3


def test_update_only_uses_allowed_column_names(client, env):
    login(client)
    response = client.patch("/api/media/1", json={"title=NULL; DROP TABLE media_assets; --": "x"})
    assert response.status_code == 200
    assert response.get_json()["title"] == "기존 사진 0"


def test_delete_selected_removes_attachment_database_and_object(client, env):
    engine, storage = env
    login(client)
    response = client.post(
        "/api/media",
        data={
            "file": (__import__("io").BytesIO(PNG), "delete-me.png"),
            "title": "삭제할 사진",
        },
    )
    asset = response.get_json()
    assert client.put(f"/api/media/articles/1/{asset['id']}", json={}).status_code == 201
    assert len(storage.objects) == 1

    deleted = client.delete("/api/media", json={"asset_ids": [asset["id"]]})
    assert deleted.status_code == 200
    assert deleted.get_json()["deleted_ids"] == [asset["id"]]
    assert deleted.get_json()["storage_cleanup_failed"] == 0
    assert not storage.objects
    with engine.connect() as connection:
        assert connection.execute(
            text("SELECT COUNT(*) FROM media_assets WHERE asset_id=:id"),
            {"id": asset["id"]},
        ).scalar() == 0
        assert connection.execute(
            text("SELECT COUNT(*) FROM article_media WHERE media_asset_id=:id"),
            {"id": asset["id"]},
        ).scalar() == 0


def test_delete_selected_validates_ids(client):
    login(client)
    assert client.delete("/api/media", json={"asset_ids": []}).status_code == 400
    assert client.delete("/api/media", json={"asset_ids": ["x"]}).status_code == 400
