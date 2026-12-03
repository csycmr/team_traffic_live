"""공개 열람을 유지하면서 인증·비밀번호·유료 호출 한도를 검증한다."""
import hashlib
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from flask import Flask

from app import flask_app, media_routes, request_limits
from newsroom import media, publication, review


@pytest.fixture
def secured(monkeypatch, tmp_path):
    salt = "ab" * 16
    digest = hashlib.pbkdf2_hmac("sha256", b"pw", bytes.fromhex(salt), 100000).hex()
    monkeypatch.setenv("EDITOR_PASSWORD_HASH", f"pbkdf2_sha256:100000:{salt}:{digest}")
    monkeypatch.setenv("API_RATE_LIMIT_DB", str(tmp_path / "limits.sqlite3"))
    for prefix in ("PASSWORD", "PAID_API"):
        for suffix, value in (("PER_IP", 100), ("GLOBAL", 100)):
            monkeypatch.setitem(flask_app.app.config, prefix + "_RATE_LIMIT_" + suffix, value)
        monkeypatch.setitem(flask_app.app.config, prefix + "_RATE_WINDOW_SECONDS", 60)
    return flask_app.app


def authenticated(app):
    client = app.test_client()
    client.set_cookie(media.COOKIE, media.issue_token())
    return client


@pytest.mark.parametrize("method,path", [
    ("POST", "/api/rag/ask"),
    ("POST", "/api/newsroom/recommend"),
    ("POST", "/api/newsroom/drafts"),
    ("POST", "/api/newsroom/ideas"),
    ("POST", "/api/newsroom/drafts/1/validate"),
    ("POST", "/api/newsroom/drafts/1/decision"),
    ("POST", "/api/newsroom/drafts/1/issues/0/dismiss"),
    ("POST", "/api/newsroom/drafts/1/issues/0/restore"),
    ("POST", "/api/newsroom/drafts/1/rag-evidence"),
    ("PUT", "/api/newsroom/drafts/1"),
    ("DELETE", "/api/newsroom/ideas/1"),
    ("POST", "/api/media"),
    ("PATCH", "/api/media/1"),
    ("PUT", "/api/media/articles/1/1"),
    ("DELETE", "/api/media/articles/1/1"),
])
def test_mutations_and_paid_calls_require_authentication(secured, monkeypatch, method, path):
    forbidden = Mock(side_effect=AssertionError("미인증 요청에서 실행됨"))
    monkeypatch.setattr(flask_app, "answer_question", forbidden)
    monkeypatch.setattr(flask_app, "rewrite_followup", forbidden)
    monkeypatch.setattr(flask_app, "engine_from_env", forbidden)
    monkeypatch.setattr(media_routes, "engine_from_env", forbidden)
    assert secured.test_client().open(path, method=method, json={"question": "질문"}).status_code == 401
    forbidden.assert_not_called()


@pytest.mark.parametrize("token", ["forged", "expired", "unset"])
def test_bad_sessions_do_not_call_openai(secured, monkeypatch, token):
    client = secured.test_client()
    client.set_cookie(media.COOKIE, media.issue_token(now=0) if token == "expired" else "forged")
    if token == "unset":
        monkeypatch.delenv("EDITOR_PASSWORD_HASH")
    answer = Mock()
    monkeypatch.setattr(flask_app, "answer_question", answer)
    assert client.post("/api/rag/ask", json={"question": "질문"}).status_code == 401
    answer.assert_not_called()


def test_authenticated_rag_still_works_and_counts_rewrites_once(secured, monkeypatch):
    answer = Mock(return_value={"answer": "답변"})
    rewrite = Mock(return_value="완성된 질문")
    monkeypatch.setattr(flask_app, "answer_question", answer)
    monkeypatch.setattr(flask_app, "rewrite_followup", rewrite)
    client = authenticated(secured)
    response = client.post("/api/rag/ask", json={"question": "그럼?", "history": [{"question": "이전"}]})
    assert response.status_code == 200
    answer.assert_called_once_with("완성된 질문")
    rewrite.assert_called_once()


def test_login_and_delete_share_attempts_across_article_ids_and_ignore_spoofed_headers(secured, monkeypatch):
    monkeypatch.setitem(secured.config, "PASSWORD_RATE_LIMIT_PER_IP", 2)
    verify = Mock(return_value=False)
    monkeypatch.setattr(media, "editor_password_valid_safe", verify)
    monkeypatch.setattr(review, "editor_password_valid", verify)
    client = secured.test_client()
    assert client.post("/api/media/login", json={"password": "wrong"}).status_code == 401
    assert client.post("/api/newsroom/articles/1/delete", json={"password": "wrong"}).status_code == 403
    blocked = client.post("/api/newsroom/articles/999/delete", json={"password": "pw"},
                          headers={"X-Forwarded-For": "198.51.100.99"})
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0
    assert blocked.headers["Cache-Control"] == "no-store"
    assert verify.call_count == 2


def test_global_password_limit_cannot_be_bypassed_with_new_ips(secured, monkeypatch):
    monkeypatch.setitem(secured.config, "PASSWORD_RATE_LIMIT_GLOBAL", 2)
    for ip in ("192.0.2.1", "192.0.2.2"):
        assert secured.test_client().post("/api/media/login", json={"password": "bad"},
            environ_overrides={"REMOTE_ADDR": ip}).status_code == 401
    assert secured.test_client().post("/api/media/login", json={"password": "pw"},
        environ_overrides={"REMOTE_ADDR": "192.0.2.3"}).status_code == 429


def test_successful_login_counts_and_window_expires(secured, monkeypatch):
    monkeypatch.setitem(secured.config, "PASSWORD_RATE_LIMIT_PER_IP", 1)
    clock = [1000]
    monkeypatch.setattr(request_limits.time, "time", lambda: clock[0])
    client = secured.test_client()
    assert client.post("/api/media/login", json={"password": "pw"}).status_code == 200
    assert client.post("/api/media/login", json={"password": "pw"}).status_code == 429
    clock[0] += 61
    assert client.post("/api/media/login", json={"password": "pw"}).status_code == 200


def test_valid_delete_password_required_and_preserved(secured, monkeypatch):
    unpublish = Mock(return_value=True)
    monkeypatch.setattr(publication, "unpublish_article", unpublish)
    monkeypatch.setattr(flask_app, "engine_from_env", lambda: SimpleNamespace(dispose=lambda: None))
    client = secured.test_client()
    assert client.post("/api/newsroom/articles/1/delete", json={"password": "bad"}).status_code == 403
    unpublish.assert_not_called()
    assert client.post("/api/newsroom/articles/1/delete", json={"password": "pw"}).status_code == 200
    unpublish.assert_called_once()


def test_paid_endpoints_share_limit_before_expensive_work(secured, monkeypatch):
    monkeypatch.setitem(secured.config, "PAID_API_RATE_LIMIT_PER_IP", 2)
    monkeypatch.setattr(flask_app, "answer_question", lambda q: {"answer": "답변"})
    client = authenticated(secured)
    assert client.post("/api/rag/ask", json={"question": "질문"}).status_code == 200
    assert client.post("/api/newsroom/drafts", json={}).status_code == 400
    engine = Mock(side_effect=AssertionError("차단 뒤 DB 호출"))
    monkeypatch.setattr(flask_app, "engine_from_env", engine)
    assert client.post("/api/newsroom/drafts/1/validate", json={}).status_code == 429
    assert client.post("/api/newsroom/recommend", json={}).status_code == 429
    engine.assert_not_called()


def test_global_paid_limit_applies_across_ips(secured, monkeypatch):
    monkeypatch.setitem(secured.config, "PAID_API_RATE_LIMIT_GLOBAL", 1)
    answer = Mock(return_value={"answer": "답변"})
    monkeypatch.setattr(flask_app, "answer_question", answer)
    client = authenticated(secured)
    assert client.post("/api/rag/ask", json={"question": "질문"},
        environ_overrides={"REMOTE_ADDR": "192.0.2.1"}).status_code == 200
    assert client.post("/api/rag/ask", json={"question": "질문"},
        environ_overrides={"REMOTE_ADDR": "192.0.2.2"}).status_code == 429
    assert answer.call_count == 1


def test_storage_failure_blocks_validation_and_paid_calls_but_not_public_pages(secured, monkeypatch, tmp_path):
    monkeypatch.setenv("API_RATE_LIMIT_DB", str(tmp_path))  # 디렉터리는 DB 파일로 열 수 없다
    verify = Mock()
    monkeypatch.setattr(media, "editor_password_valid_safe", verify)
    answer = Mock()
    monkeypatch.setattr(flask_app, "answer_question", answer)
    assert secured.test_client().post("/api/media/login", json={"password": "pw"}).status_code == 503
    assert authenticated(secured).post("/api/rag/ask", json={"question": "질문"}).status_code == 503
    assert secured.test_client().get("/").status_code == 200
    verify.assert_not_called()
    answer.assert_not_called()


def test_limit_is_atomic_and_shared_across_app_instances(secured, monkeypatch):
    # 새 앱 인스턴스·연결에서도 같은 파일의 전체 한도가 유지돼야 한다.
    other_app = Flask("another-worker")
    other_app.config.update(secured.config)
    monkeypatch.setitem(other_app.config, "PAID_API_RATE_LIMIT_GLOBAL", 3)
    def attempt(i):
        with other_app.test_request_context(environ_overrides={"REMOTE_ADDR": f"192.0.2.{i}"}):
            result = request_limits.enforce_rate_limit("paid")
            return result.status_code if result is not None else 200
    with ThreadPoolExecutor(max_workers=10) as pool:
        codes = list(pool.map(attempt, range(20)))
    assert codes.count(200) == 3
    assert codes.count(429) == 17
    with secured.test_request_context():
        monkeypatch.setitem(secured.config, "PAID_API_RATE_LIMIT_GLOBAL", 3)
        assert request_limits.enforce_rate_limit("paid").status_code == 429


@pytest.mark.parametrize("path", [
    "/", "/newsroom/board", "/assets/dashboard/js/02-maps.js", "/assets/dashboard/css/main.css",
    "/api/statistics/elderly", "/data/08_서울_자치구_경계.geojson",
])
def test_public_dashboard_maps_statistics_remain_public(secured, path):
    assert secured.test_client().get(path).status_code == 200


def test_approved_articles_remain_public(secured, monkeypatch):
    monkeypatch.setattr(flask_app, "engine_from_env", lambda: SimpleNamespace(dispose=lambda: None))
    monkeypatch.setattr(flask_app, "approved_articles", lambda engine: [{"id": 1, "title": "승인 기사"}])
    monkeypatch.setattr(flask_app, "approved_article", lambda engine, id: {"id": id, "body": "본문"})
    client = secured.test_client()
    assert client.get("/api/newsroom/articles").status_code == 200
    assert client.get("/api/newsroom/articles/1").status_code == 200
