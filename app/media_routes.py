"""비공개 사진 라이브러리 API. 편집 인력 로그인 후 이용한다."""

from functools import wraps

from flask import Blueprint, Response, jsonify, make_response, request, send_from_directory

from newsroom import media
from newsroom.persistence import ROOT_DIR, engine_from_env
from app.request_limits import password_attempt_limit

bp = Blueprint("media", __name__)


def _storage():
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
        except ValueError as error:
            return jsonify(error=str(error)), 400
        except LookupError as error:
            return jsonify(error=str(error)), 404
        except RuntimeError as error:
            return jsonify(error=str(error)), 503
        finally:
            engine.dispose()
    return wrapper


@bp.get("/newsroom/media")
def page():
    response = send_from_directory(ROOT_DIR, "media-library.html")
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.post("/api/media/login")
@password_attempt_limit
def login():
    body = request.get_json(silent=True) or {}
    password = body.get("password") if isinstance(body, dict) else None
    if not isinstance(password, str) or len(password) > 1024 or not media.editor_password_valid_safe(password):
        return jsonify(error="비밀번호가 올바르지 않거나 설정되지 않았습니다."), 401
    response = make_response(jsonify(ok=True))
    response.set_cookie(
        media.COOKIE,
        media.issue_token(),
        max_age=media.TOKEN_TTL,
        httponly=True,
        samesite="Strict",
        secure=request.is_secure or request.headers.get("X-Forwarded-Proto") == "https",
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.post("/api/media/logout")
def logout():
    response = make_response(jsonify(ok=True))
    response.delete_cookie(media.COOKIE)
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/api/media/session")
def session():
    response = jsonify(authenticated=media.token_valid(request.cookies.get(media.COOKIE)))
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/api/media")
@login_required
@with_engine
def search(engine):
    items = media.search_assets(
        engine,
        request.args.get("q", ""),
        request.args.get("limit", 40, type=int),
        request.args.get("offset", 0, type=int),
    )
    response = jsonify(items=items, count=len(items))
    response.headers["Cache-Control"] = "private, no-store"
    return response


@bp.post("/api/media")
@login_required
@with_engine
def upload(engine):
    file = request.files.get("file")
    if file is None:
        raise ValueError("사진 파일을 선택해 주세요.")
    form = request.form
    asset = media.upload_photo(
        engine=engine,
        client=_storage(),
        data=file.read(media.MAX_BYTES + 1),
        filename=file.filename,
        title=form.get("title", ""),
        keywords=form.get("keywords"),
        source_name=form.get("source_name"),
        source_url=form.get("source_url"),
        rights_status=form.get("rights_status") or "이용 허가 여부 미확인",
        caption=form.get("caption"),
        related_article=form.get("related_article"),
        photographer=form.get("photographer"),
        taken_at=form.get("taken_at"),
        uploaded_by=form.get("uploaded_by"),
    )
    response = jsonify(asset)
    response.status_code = 201
    response.headers["Cache-Control"] = "private, no-store"
    return response


@bp.delete("/api/media")
@login_required
@with_engine
def delete_selected(engine):
    body = request.get_json(silent=True) or {}
    result = media.delete_assets(
        engine,
        _storage(),
        body.get("asset_ids", []),
    )
    response = jsonify(result)
    response.headers["Cache-Control"] = "private, no-store"
    return response


@bp.get("/api/media/<int:asset_id>")
@login_required
@with_engine
def detail(engine, asset_id):
    asset = media.get_asset(engine, asset_id)
    if not asset:
        raise LookupError("사진을 찾을 수 없습니다.")
    response = jsonify(asset)
    response.headers["Cache-Control"] = "private, no-store"
    return response


@bp.patch("/api/media/<int:asset_id>")
@login_required
@with_engine
def edit(engine, asset_id):
    if not media.get_asset(engine, asset_id):
        raise LookupError("사진을 찾을 수 없습니다.")
    response = jsonify(
        media.update_asset(engine, asset_id, request.get_json(silent=True) or {})
    )
    response.headers["Cache-Control"] = "private, no-store"
    return response


@bp.get("/api/media/<int:asset_id>/content")
@login_required
@with_engine
def content(engine, asset_id):
    row = media.get_asset(engine, asset_id, with_key=True)
    if not row or not row.get("image_path"):
        raise LookupError("사진 파일이 아직 연결되지 않았습니다.")
    obj = _storage().get_object(
        Bucket=media.bucket_name(),
        Key=row["image_path"],
    )
    response = Response(
        obj["Body"].read(),
        mimetype=row.get("content_type") or "application/octet-stream",
    )
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Disposition"] = "inline"
    return response


@bp.get("/api/media/articles")
@login_required
@with_engine
def articles(engine):
    from newsroom.review import list_articles

    items = [
        {"id": article["id"], "title": article["title"], "status": article["status"]}
        for article in list_articles(engine)
    ]
    return jsonify(items=items)


@bp.get("/api/media/articles/<int:article_id>")
@login_required
@with_engine
def article_list(engine, article_id):
    return jsonify(items=media.article_assets(engine, article_id))


@bp.put("/api/media/articles/<int:article_id>/<int:asset_id>")
@login_required
@with_engine
def article_attach(engine, article_id, asset_id):
    media.attach(
        engine,
        article_id,
        asset_id,
        (request.get_json(silent=True) or {}).get("note"),
    )
    response = jsonify(items=media.article_assets(engine, article_id))
    response.status_code = 201
    return response


@bp.delete("/api/media/articles/<int:article_id>/<int:asset_id>")
@login_required
@with_engine
def article_detach(engine, article_id, asset_id):
    if not media.detach(engine, article_id, asset_id):
        raise LookupError("첨부된 사진이 아닙니다.")
    return jsonify(items=media.article_assets(engine, article_id))
