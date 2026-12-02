"""비공개 사진 라이브러리 API. 모든 경로(로그인 제외)는 편집 인력 로그인이 필요하다."""
from functools import wraps

from flask import Blueprint, Response, jsonify, make_response, request, send_from_directory

from newsroom import media
from newsroom.persistence import ROOT_DIR, engine_from_env

bp = Blueprint("media", __name__)


def _storage():  # 테스트에서 교체할 수 있게 분리
    return media.storage_client()


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not media.token_valid(request.cookies.get(media.COOKIE)):
            return jsonify(error="로그인이 필요합니다."), 401
        return fn(*args, **kwargs)
    return wrapper


def with_engine(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        engine = engine_from_env()
        try:
            return fn(engine, *args, **kwargs)
        except ValueError as e:
            return jsonify(error=str(e)), 400
        except LookupError as e:
            return jsonify(error=str(e)), 404
        except RuntimeError as e:
            return jsonify(error=str(e)), 503
        finally:
            engine.dispose()
    return wrapper


@bp.get("/newsroom/media")
def page():
    return send_from_directory(ROOT_DIR, "media-library.html")


@bp.post("/api/media/login")
def login():
    body = request.get_json(silent=True) or {}
    if not media.editor_password_valid_safe(str(body.get("password", ""))):
        return jsonify(error="비밀번호가 올바르지 않거나 설정되지 않았습니다."), 401
    resp = make_response(jsonify(ok=True))
    resp.set_cookie(media.COOKIE, media.issue_token(), max_age=media.TOKEN_TTL, httponly=True,
                    samesite="Strict", secure=request.is_secure or request.headers.get("X-Forwarded-Proto") == "https")
    return resp


@bp.post("/api/media/logout")
def logout():
    resp = make_response(jsonify(ok=True))
    resp.delete_cookie(media.COOKIE)
    return resp


@bp.get("/api/media/session")
def session():
    return jsonify(authenticated=media.token_valid(request.cookies.get(media.COOKIE)))


@bp.get("/api/media")
@login_required
@with_engine
def search(engine):
    items = media.search_assets(engine, request.args.get("q", ""),
                                request.args.get("limit", 40, type=int),
                                request.args.get("offset", 0, type=int))
    return jsonify(items=items, count=len(items))


@bp.post("/api/media")
@login_required
@with_engine
def upload(engine):
    f = request.files.get("file")
    if f is None:
        raise ValueError("file 필드가 필요합니다.")
    form = request.form
    asset = media.upload_photo(engine, _storage(), f.read(media.MAX_BYTES + 1), f.filename,
                               form.get("caption"), form.get("credit"), form.get("tags"),
                               form.get("taken_at"), form.get("uploaded_by"))
    return jsonify(asset), 201


@bp.get("/api/media/<int:asset_id>")
@login_required
@with_engine
def detail(engine, asset_id):
    asset = media.get_asset(engine, asset_id)
    if not asset:
        raise LookupError("사진을 찾을 수 없습니다.")
    return jsonify(asset)


@bp.patch("/api/media/<int:asset_id>")
@login_required
@with_engine
def edit(engine, asset_id):
    if not media.get_asset(engine, asset_id):
        raise LookupError("사진을 찾을 수 없습니다.")
    return jsonify(media.update_asset(engine, asset_id, request.get_json(silent=True) or {}))


@bp.get("/api/media/<int:asset_id>/content")
@login_required
@with_engine
def content(engine, asset_id):
    row = media.get_asset(engine, asset_id, with_key=True)
    if not row or not row.get("object_key"):
        raise LookupError("사진 파일을 찾을 수 없습니다.")
    obj = _storage().get_object(Bucket=media.bucket_name(), Key=row["object_key"])
    resp = Response(obj["Body"].read(), mimetype=row.get("content_type") or "application/octet-stream")
    resp.headers["Cache-Control"] = "private, no-store"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Content-Disposition"] = "inline"
    return resp


@bp.get("/api/media/articles")
@login_required
@with_engine
def articles(engine):
    from newsroom.review import list_articles
    return jsonify(items=[{"id": a["id"], "title": a["title"], "status": a["status"]}
                          for a in list_articles(engine)])


@bp.get("/api/media/articles/<int:article_id>")
@login_required
@with_engine
def article_list(engine, article_id):
    return jsonify(items=media.article_assets(engine, article_id))


@bp.put("/api/media/articles/<int:article_id>/<int:asset_id>")
@login_required
@with_engine
def article_attach(engine, article_id, asset_id):
    media.attach(engine, article_id, asset_id, (request.get_json(silent=True) or {}).get("note"))
    return jsonify(items=media.article_assets(engine, article_id)), 201


@bp.delete("/api/media/articles/<int:article_id>/<int:asset_id>")
@login_required
@with_engine
def article_detach(engine, article_id, asset_id):
    if not media.detach(engine, article_id, asset_id):
        raise LookupError("첨부된 사진이 아닙니다.")
    return jsonify(items=media.article_assets(engine, article_id))
