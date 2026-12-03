"""승인과 공개 조회에서 현재 라이브러리 권한을 강제하는 회귀 테스트."""
import pytest
from sqlalchemy import create_engine, text

from newsroom import media, publication, review


@pytest.fixture
def engine():
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("""CREATE TABLE media_assets (
            asset_id INTEGER PRIMARY KEY, rights_status TEXT, image_path TEXT,
            title TEXT, caption TEXT, source_name TEXT, source_url TEXT,
            photographer TEXT, content_type TEXT)"""))
        conn.execute(text("""CREATE TABLE articles (
            id INTEGER PRIMARY KEY, content TEXT, status TEXT,
            validation_passed BOOLEAN, published_at TEXT, validated_hash TEXT,
            reviewed_by TEXT, reviewed_at TEXT, review_note TEXT)"""))
        conn.execute(text("""INSERT INTO articles (id, content, status, validation_passed, published_at, validated_hash) VALUES
            (1, '본문 [[사진:1]]', '승인', 1, '2026-12-03', 'hash')"""))
        conn.execute(text("""INSERT INTO media_assets
            (asset_id, rights_status, image_path, title, source_url, content_type)
            VALUES (1, '이용 허가 확인', 'photos/1.jpg', '사진',
                    'https://example.com/original', 'image/jpeg')"""))
    yield engine
    engine.dispose()


@pytest.mark.parametrize("status,allowed", [
    ("이용 허가 확인", True), ("직접 촬영", True),
    ("이용 허가 여부 미확인", False), ("이용 불가", False),
    (None, False), ("", False), ("허가 같음", False),
])
def test_current_rights_control_both_metadata_and_original(engine, status, allowed):
    with engine.begin() as conn:
        conn.execute(text("UPDATE media_assets SET rights_status=:status"), {"status": status})
        blocked = media.unpublishable_body_photos(conn, "본문 [[사진:1]]")
        photos = publication._placed_photos(conn, 1, "본문 [[사진:1]]")
    assert blocked == ([] if allowed else [1])
    assert bool(photos) is allowed
    if photos:
        assert photos[0]["source_url"] == "https://example.com/original"
        assert "image_path" not in photos[0]
    assert bool(publication.published_photo(engine, 1, 1)) is allowed


def test_revoke_rights_after_publication_blocks_original(engine):
    assert publication.published_photo(engine, 1, 1)
    with engine.begin() as conn:
        conn.execute(text("UPDATE media_assets SET rights_status='이용 불가'"))
    assert publication.published_photo(engine, 1, 1) is None


@pytest.mark.parametrize("path", [None, ""])
def test_missing_files_and_ids_are_blocked(engine, path):
    with engine.begin() as conn:
        conn.execute(text("UPDATE media_assets SET image_path=:path"), {"path": path})
        assert media.unpublishable_body_photos(conn, "[[사진:1]][[사진:99]]") == [1, 99]
        assert publication._placed_photos(conn, 1, "[[사진:1]]") == []
        assert media.unpublishable_body_photos(conn, "사진 없는 기사") == []
    assert publication.published_photo(engine, 1, 1) is None


def test_unplaced_or_unapproved_original_is_private(engine):
    assert publication.published_photo(engine, 1, 99) is None
    with engine.begin() as conn:
        conn.execute(text("UPDATE articles SET status='검토대기'"))
    assert publication.published_photo(engine, 1, 1) is None


@pytest.mark.parametrize("status", ["이용 허가 여부 미확인", "이용 불가", None, "알 수 없음"])
def test_approval_cannot_bypass_rights_with_valid_authentication(engine, monkeypatch, status):
    with engine.begin() as conn:
        conn.execute(text("UPDATE media_assets SET rights_status=:status"), {"status": status})
    monkeypatch.setattr(review, "context", lambda *args: {
        "status": "검토대기", "content": "[[사진:1]]",
        "validation_passed": True, "validated_hash": "hash",
        "validation_result": {"passed": True, "content_hash": "hash"},
    })
    with pytest.raises(ValueError, match="공개할 수 없는 본문 사진: 1"):
        review.decide(engine, 1, "편집장", "", [True] * 4, True, authorized=True)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT rights_status FROM media_assets")).scalar() == status


@pytest.mark.parametrize("filename", [
    "traffic-header.mp4", "traffic-header.jpg", "jeju-silver-zone-pilot.jpg",
    "./traffic-header.jpg", "nested/../traffic-header.mp4",
])
def test_unverified_static_assets_are_not_served(filename):
    from app.flask_app import app
    assert app.test_client().get("/assets/" + filename).status_code == 404


def test_other_assets_remain_available():
    from app.flask_app import app
    assert app.test_client().get("/assets/newsroom-nav.css").status_code == 200


def test_public_photo_route_rechecks_rights_and_disables_caching(engine, monkeypatch):
    import io
    from app import flask_app

    class Storage:
        calls = 0

        def get_object(self, **kwargs):
            self.calls += 1
            return {"Body": io.BytesIO(b"photo")}

    storage = Storage()
    monkeypatch.setattr(flask_app, "engine_from_env", lambda: engine)
    monkeypatch.setattr(engine, "dispose", lambda: None)
    monkeypatch.setattr(media, "storage_client", lambda: storage)
    client = flask_app.app.test_client()
    response = client.get("/api/newsroom/articles/1/photos/1")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    with engine.begin() as conn:
        conn.execute(text("UPDATE media_assets SET rights_status='이용 허가 여부 미확인'"))
    assert client.get("/api/newsroom/articles/1/photos/1").status_code == 404
    assert storage.calls == 1


@pytest.mark.parametrize("status,body", [
    ("이용 허가 확인", "본문 [[사진:1]]"),
    ("직접 촬영", "본문 [[사진:1]]"),
    ("이용 허가 여부 미확인", "사진 없는 기사"),
])
def test_valid_articles_can_still_be_approved(engine, monkeypatch, status, body):
    with engine.begin() as conn:
        conn.connection.driver_connection.create_function("UTC_TIMESTAMP", 0, lambda: "now")
        conn.execute(text("UPDATE media_assets SET rights_status=:status"), {"status": status})
    monkeypatch.setattr(review, "context", lambda *args: {
        "status": "검토대기", "content": body,
        "validation_passed": True, "validated_hash": "hash",
        "validation_result": {"passed": True, "content_hash": "hash"},
    })
    monkeypatch.setattr(review, "digest", lambda article: "hash")
    monkeypatch.setattr(review, "grounding", lambda article: [])
    assert review.decide(engine, 1, "편집장", "", [True] * 4, True, authorized=True) == "승인"
