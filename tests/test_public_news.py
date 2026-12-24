from copy import deepcopy

import pytest
from flask import Flask

from app import public_news


@pytest.fixture
def feature_app():
    app = Flask(__name__)
    app.config.update(TESTING=True)
    app.register_blueprint(public_news.bp)
    return app


def test_pending_feature_has_no_fake_links(feature_app, monkeypatch):
    def forbidden(_):
        pytest.fail("Unassigned episodes must not query the database")
    monkeypatch.setattr(public_news, "approved_detail", forbidden)
    series = deepcopy(public_news.load_series())
    for entry in series["episodes"]:
        entry.pop("editorial", None)
    monkeypatch.setattr(public_news, "load_series", lambda: series)
    with feature_app.test_client() as client:
        response = client.get("/news/elder-safety")
        assert response.status_code == 200
        assert "또 그 자리였다" in response.get_data(as_text=True)
        assert "준비 중" in response.get_data(as_text=True)
        assert 'href="/news/elder-safety/1"' not in response.get_data(as_text=True)
        assert response.headers["Cache-Control"] == "no-store"
        assert client.get("/news/elder-safety/1").status_code == 404
        assert client.get("/news/elder-safety/methodology").status_code == 302


@pytest.fixture
def assigned_series(monkeypatch):
    series = deepcopy(public_news.load_series())
    series["episodes"] = [
        {"number": 2, "working_title": "잠정 제목 2", "article_id": 12},
        {"number": 5, "working_title": "잠정 제목 5", "article_id": 15, "byline": "테스트 기자",
         "inline_media": [{"kind": "interactive", "after_paragraph": 1}]},
        {"number": 8, "working_title": "잠정 제목 8", "article_id": 18},
    ]
    monkeypatch.setattr(public_news, "load_series", lambda: series)

    def lookup(article_id):
        if article_id not in (12, 15):
            return None
        return {
            "id": article_id, "title": f"테스트 기사 {article_id}", "published_at": "2026-12-22T18:00:00",
            "body": "테스트 본문 <script>alert(1)</script>\n\n## 소제목\n본문 둘\n\n[[사진:4]]\n[[사진:99]]\n[[차트:test-chart]]",
            "evidence": [{"content_excerpt": "PRIVATE EVIDENCE"}],
            "photos": [{"asset_id": 4, "title": "테스트 사진", "url": "https://invalid.example/path", "caption": "테스트 설명"}],
            "charts": [{"id": "test-chart", "title": "테스트 차트", "chart_type": "table", "columns": ["구분"], "rows": [["테스트"]]}],
        }

    monkeypatch.setattr(public_news, "approved_detail", lookup)
    return series


def test_only_explicit_approved_members_exposed(feature_app, assigned_series):
    with feature_app.test_client() as client:
        html = client.get("/news/elder-safety").get_data(as_text=True)
        assert 'href="/news/elder-safety/5"' in html
        assert 'href="/news/elder-safety/8"' not in html
        assert "테스트 기사 15" in html
        assert client.get("/news/elder-safety/8").status_code == 404
        assert client.get("/news/elder-safety/12").status_code == 404
        response = client.get("/news/elder-safety/5")
        assert response.status_code == 200
        html = response.get_data(as_text=True)
        assert "테스트 기자" in html
        assert "2026-12-23 03:00:00" in html
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
        assert "<script>alert(1)</script>" not in html
        assert "PRIVATE EVIDENCE" not in html
        assert "/api/newsroom/articles/15/photos/4" in html
        assert "/api/newsroom/articles/15/photos/99" not in html
        assert "invalid.example" not in html
        assert "data-chart-slot" in html
        assert "인터랙티브 특집 열기" in html
        assert "← 이전 기사" in html
        assert "테스트 기사 12" in html
        assert 'href="/news/elder-safety/8"' not in html


def test_publication_revocation(feature_app, assigned_series, monkeypatch):
    monkeypatch.setattr(public_news, "approved_detail", lambda _: None)
    with feature_app.test_client() as client:
        assert client.get("/news/elder-safety/5").status_code == 404
        assert "테스트 기사 15" not in client.get("/news/elder-safety").get_data(as_text=True)


def test_video_and_inline_media_configuration(assigned_series):
    series = assigned_series
    series["video"] = {"title": "테스트 영상", "url": "https://invalid.example/file.mp4"}
    assert public_news.video_info(series) is None
    series["video"]["url"] = "/elder-road/media/hero.mp4"
    article = {"id": 12, "body": "첫 문단\n\n두 번째 문단"}
    blocks = public_news.body_blocks(article, {"inline_media": [{"kind": "video", "after_paragraph": 1}]}, series)
    assert [b["kind"] for b in blocks] == ["paragraph", "video", "paragraph"]


def test_dashboard_entry_is_feature_not_newsroom():
    for module in ("sqlalchemy", "pandas", "openai", "boto3"):
        pytest.importorskip(module)
    from app.flask_app import app
    with app.test_client() as client:
        html = client.get("/").get_data(as_text=True)
    assert 'href="/news/elder-safety"\n  class="newsroom-fab interactive-feature-fab"' in html
    assert 'href="/newsroom"\n  class="newsroom-fab"' in html
    assert 'id="rag-launcher"' in html
    assert 'aria-label="기획연재 특집 열기"' in html


def test_cover_only_from_assigned_approved_article(feature_app, assigned_series):
    assigned_series["hero_photo"] = {"number": 5, "asset_id": 4}
    with feature_app.test_client() as client:
        html = client.get("/news/elder-safety").get_data(as_text=True)
        assert 'class="hero-photo" src="/api/newsroom/articles/15/photos/4"' in html
        assigned_series["hero_photo"]["number"] = 8
        assert 'class="hero-photo"' not in client.get("/news/elder-safety").get_data(as_text=True)


def test_interactive_embed_requires_explicit_team_url(assigned_series):
    assigned_series["interactive"]["embed_url"] = "https://other.example/embed"
    assert public_news.interactive_info(assigned_series)["embed_url"] is None
    assigned_series["interactive"]["embed_url"] = "https://csycmr.github.io/team_traffic_interactive/embed.html"
    assert public_news.interactive_info(assigned_series)["embed_url"].endswith("/embed.html")


def test_existing_flask_pages_remain_registered():
    for module in ("sqlalchemy", "pandas", "openai", "boto3"):
        pytest.importorskip(module)
    from app.flask_app import app
    with app.test_client() as client:
        for path, expected in [
            ("/", 200), ("/newsroom", 200), ("/newsroom/board", 200),
            ("/newsroom/media", 200), ("/elder-road/", 302),
            ("/api/newsroom/facts", 401), ("/news/elder-safety", 200),
            ("/assets/public-news/feature.css", 200),
        ]:
            assert client.get(path).status_code == expected, path


def test_independent_editorial_publication_requires_explicit_status(feature_app, monkeypatch):
    series = deepcopy(public_news.load_series())
    series["episodes"] = [{
        "number": 1, "article_id": None, "working_title": "테스트",
        "editorial": {"status": "published", "title": "직접 작성 원고", "body": "본문",
                      "subtitles": ["부제"], "edition": "1차 원고", "date": "2026-12-24"},
    }]
    monkeypatch.setattr(public_news, "load_series", lambda: series)
    with feature_app.test_client() as client:
        assert client.get("/news/elder-safety/1").status_code == 200
        assert "직접 작성 원고" in client.get("/news/elder-safety").get_data(as_text=True)
        series["episodes"][0]["editorial"]["status"] = "draft"
        assert client.get("/news/elder-safety/1").status_code == 404
        assert "직접 작성 원고" not in client.get("/news/elder-safety").get_data(as_text=True)


def test_inside_only_published_notes(feature_app, monkeypatch):
    series = deepcopy(public_news.load_series())
    series["methodology"] = [
        {"slug": "planning", "status": "published", "title": "기획 테스트", "paragraphs": ["본문"]},
        {"slug": "draft", "status": "draft", "title": "비공개 노트", "paragraphs": ["본문"]},
    ]
    monkeypatch.setattr(public_news, "load_series", lambda: series)
    with feature_app.test_client() as client:
        html = client.get("/news/elder-safety").get_data(as_text=True)
        assert 'href="/news/elder-safety/inside/planning"' in html
        assert "비공개 노트" not in html
        assert client.get("/news/elder-safety/inside/planning").status_code == 200
        assert client.get("/news/elder-safety/inside/draft").status_code == 404
        assert client.get("/news/elder-safety/methodology").location.endswith("#inside")


def test_actual_editorial_links(feature_app):
    with feature_app.test_client() as client:
        html = client.get("/news/elder-safety").get_data(as_text=True)
        for entry in public_news.load_series()["episodes"]:
            if entry.get("editorial", {}).get("status") == "published":
                path = f"/news/elder-safety/{entry['number']}"
                assert f'href="{path}"' in html
                assert client.get(path).status_code == 200
