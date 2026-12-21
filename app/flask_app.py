"""Flask 대시보드와 기존 API. 통계·CCTV·도시데이터 계산은 app.services를 함께 쓴다."""

import json
import os
import re
from pathlib import Path
from urllib.parse import quote

from flask import Flask, Response, jsonify, request, send_from_directory

from app.config import load_settings
from app.errors import ServiceError
from app.request_limits import enforce_rate_limit, password_attempt_limit
from app.services import accident_service, cctv_service, citydata_service

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 사진 업로드 상한(15MB + 폼 여유)

# 전송 경로가 확인된 배포에서만 설정한다. 기본값은 위조 가능한 전달 헤더를 신뢰하지 않는다.
proxy_hops = int(os.getenv("TRUSTED_PROXY_HOPS") or 0)
if proxy_hops < 0:
    raise ValueError("TRUSTED_PROXY_HOPS는 0 이상이어야 합니다.")
if proxy_hops:
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=proxy_hops, x_proto=proxy_hops)

from app.media_routes import bp as media_bp  # noqa: E402

app.register_blueprint(media_bp)

# 워크스페이스 입장 로그인: 한 번 로그인하면(쿠키) 기사 제작·사진·승인 API를 모두 쓸 수 있다.
# 승인 기사 공개 API(GET /api/newsroom/articles)는 게시판용이라 로그인 없이 연다.
_PUBLIC_NEWSROOM = re.compile(r"^/api/newsroom/articles(?:/\d+(?:/photos/\d+)?)?$")
# 게시판 기사 삭제는 로그인 세션 대신 요청마다 비밀번호를 직접 확인한다.
_BOARD_DELETE = re.compile(r"^/api/newsroom/articles/\d+/delete$")


@app.before_request
def require_workspace_login():
    from newsroom import media as _media

    path = request.path
    if not (path.startswith("/api/newsroom/") or path == "/api/rag/ask"):
        return None
    if request.method == "GET" and _PUBLIC_NEWSROOM.match(path):
        return None
    if request.method == "POST" and _BOARD_DELETE.match(path):
        return None
    if _media.token_valid(request.cookies.get(_media.COOKIE)):
        if request.method == "POST" and request.endpoint in {
            "api_rag_ask", "newsroom_recommend", "newsroom_create_draft", "newsroom_validate_draft",
        }:
            return enforce_rate_limit("paid")
        return None
    return jsonify(error="워크스페이스 로그인이 필요합니다."), 401


@app.errorhandler(ServiceError)
def handle_service_error(error):
    return jsonify(error.payload()), error.status_code


from newsroom.data import dataset_state, load_data
from newsroom.recommendation import fact_sheet
from newsroom.rag import answer_question, rewrite_followup


@app.get("/api/newsroom/facts")
def newsroom_facts():
    from flask import request

    year = request.args.get("year", default=2025, type=int)
    district = request.args.get("district", default="동대문구")

    try:
        state = dataset_state()

        if state["missing"]:
            return jsonify(error="분석 데이터가 누락됐습니다."), 503

        data = load_data(state["directory"], state["versions"])
        facts = fact_sheet(data["panel"], data["links"], year, district)

        if facts["calculation_status"] != "CHECKED":
            return jsonify(error="확인 가능한 Fact Sheet가 없습니다."), 422

        return jsonify(facts)

    except (OSError, ValueError, KeyError) as error:
        return jsonify(error=str(error)), 400


@app.get("/api/newsroom/charts")
def newsroom_charts():
    """기사 본문에 넣을 수 있는 자체 데이터 시각자료 라이브러리."""
    from newsroom.chart_catalog import chart_assets

    try:
        charts = chart_assets()
        return jsonify(charts=charts, count=len(charts))
    except (OSError, ValueError, KeyError) as error:
        return jsonify(error=str(error)), 500

from newsroom.article_draft import (
    generate_draft,
    save_draft,
    draft_for_idea,
    load_idea_context,
    load_draft,
)

@app.get("/api/newsroom/ideas")
def newsroom_saved_ideas():
    engine = None
    try:
        engine = engine_from_env()
        ideas = recent_saved_ideas(engine, limit=50)
        return jsonify(ideas=ideas, count=len(ideas))
    except Exception:
        app.logger.exception("저장된 기사거리 조회 실패")
        return jsonify(error="저장된 기사거리를 불러오지 못했습니다."), 500
    finally:
        if engine is not None:
            engine.dispose()


@app.get("/api/newsroom/ideas/<int:idea_id>/draft")
def newsroom_existing_idea_draft(idea_id):
    engine = None
    try:
        engine = engine_from_env()
        result = draft_for_idea(engine, idea_id)
        return jsonify(draft=result)
    except Exception:
        app.logger.exception("기사거리의 기존 초안 조회 실패")
        return jsonify(error="기존 초안을 불러오지 못했습니다."), 500
    finally:
        if engine is not None:
            engine.dispose()


@app.delete("/api/newsroom/ideas/<int:idea_id>")
def newsroom_delete_idea(idea_id):
    from newsroom.persistence import delete_idea

    force = request.args.get("force") == "1"
    engine = None
    try:
        engine = engine_from_env()
        delete_idea(engine, idea_id, force=force)
        return jsonify(ok=True)
    except ValueError as error:
        return jsonify(error=str(error)), 409
    except Exception:
        app.logger.exception("기사거리·초안 삭제 실패")
        return jsonify(error="삭제 중 오류가 발생했습니다."), 500
    finally:
        if engine is not None:
            engine.dispose()


@app.post("/api/newsroom/drafts")
def newsroom_create_draft():
    from flask import request

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="JSON 입력이 필요합니다."), 400

    engine = None

    try:
        idea_id = int(payload["idea_id"])
        engine = engine_from_env()

        guidance = payload.get("reporter_guidance", "")
        if not isinstance(guidance, str) or len(guidance) > 3000:
            return jsonify(error="기자 작성 지침은 3000자 이내 텍스트로 입력하세요."), 400
        context = load_idea_context(engine, idea_id)
        if draft_for_idea(engine, idea_id) is not None:
            return jsonify(error="이미 초안이 있습니다. 기존 초안을 불러와 수정하세요."), 409
        draft = generate_draft(context, reporter_guidance=guidance.strip())

        result = save_draft(
            engine,
            context,
            draft.title,
            draft.content,
            reporter_guidance=guidance,
        )

        # AI가 배치한 허가 확인 사진을 기사 첨부 관계에도 즉시 동기화한다.
        from newsroom.media import sync_body_photos
        sync_body_photos(engine, result, draft.content)

        return jsonify(result), 201

    except (ValueError, KeyError, TypeError) as error:
        return jsonify(error=str(error)), 400
    except Exception:
        app.logger.exception("기사 초안 생성 실패")
        return jsonify(error="기사 초안 생성 중 오류가 발생했습니다."), 500
    finally:
        if engine is not None:
            engine.dispose()

from newsroom.recommendation import (
    search_sources,
    recommend,
    validate_hint_url,
)

from newsroom.persistence import engine_from_env, save_idea, recent_saved_ideas


@app.post("/api/newsroom/ideas")
def newsroom_save_idea():
    from flask import request

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="JSON 입력이 필요합니다."), 400

    try:
        recommendation = payload["recommendation"]
        index = payload["selected_index"]

        if not isinstance(recommendation, dict):
            raise ValueError("추천 결과 형식이 잘못됐습니다.")
        if type(index) is not int:
            raise ValueError("선택 번호가 올바르지 않습니다.")

        ideas = recommendation["ideas"]
        sources = recommendation["search"]["sources"]
        submitted_facts = recommendation["facts"]

        if not isinstance(ideas, list) or not isinstance(sources, list):
            raise ValueError("추천 후보 또는 출처 형식이 잘못됐습니다.")
        if not isinstance(submitted_facts, dict):
            raise ValueError("Fact Sheet 형식이 잘못됐습니다.")
        if index < 0 or index >= len(ideas):
            raise ValueError("선택한 후보가 없습니다.")

        # 저장 전 서버에서 원본 CSV로 Fact Sheet를 다시 계산한다.
        state = dataset_state()
        if state["missing"]:
            return jsonify(error="분석 데이터가 누락됐습니다."), 503

        data = load_data(state["directory"], state["versions"])
        selection = submitted_facts.get("first_party_analysis", {}).get("selection_context", {})
        facts = fact_sheet(
            data["panel"],
            data["links"],
            int(submitted_facts["accident_year"]),
            str(submitted_facts["region"]),
            str(selection.get("keyword", "")),
            str(selection.get("memo", "")),
        )

        if facts["calculation_status"] != "CHECKED":
            raise ValueError("Fact Sheet를 확인할 수 없습니다.")

        if facts != submitted_facts:
            raise ValueError("추천 당시 Fact Sheet와 현재 데이터가 다릅니다.")

        idea = ideas[index]
        if not isinstance(idea, dict):
            raise ValueError("기사거리 형식이 잘못됐습니다.")

        # 기자가 원문을 직접 대조하지 않았으므로 VERIFIED로 저장하지 않는다.
        engine = engine_from_env()
        try:
            idea_id = save_idea(
                engine,
                facts,
                idea,
                sources,
                verified_excerpts={},
            )
        finally:
            engine.dispose()

        return jsonify(
            id=idea_id,
            title=idea["title"],
            readiness="NEEDS_REPORTING",
            saved=True,
        ), 201

    except (KeyError, ValueError, TypeError, IndexError) as error:
        return jsonify(error=str(error)), 400
    except Exception:
        app.logger.exception("기사거리 저장 실패")
        return jsonify(error="기사거리 저장 중 오류가 발생했습니다."), 500

@app.post("/api/newsroom/recommend")
def newsroom_recommend():
    from flask import request

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="JSON 입력이 필요합니다."), 400

    try:
        year = int(payload.get("year", 2025))
        district = str(payload.get("district", "동대문구"))
        days = int(payload.get("days", 30))
        categories = payload.get(
            "categories", ["정책", "보도자료", "언론"]
        )
        keyword = str(payload.get("keyword", "")).strip()
        url = validate_hint_url(str(payload.get("url", "")))
        memo = str(payload.get("memo", "")).strip()

        if not isinstance(categories, list) or not all(
            isinstance(c, str) for c in categories
        ):
            return jsonify(error="검색 유형 형식이 잘못됐습니다."), 400

        state = dataset_state()
        if state["missing"]:
            return jsonify(error="분석 CSV가 누락됐습니다."), 503

        data = load_data(state["directory"], state["versions"])
        panel = data["panel"]

        valid_districts = set(panel["자치구명"].dropna())
        if district != "서울 전체" and district not in valid_districts:
            return jsonify(error="지원하지 않는 자치구입니다."), 400

        facts = fact_sheet(
            data["panel"], data["links"], year, district, keyword, memo
        )
        if facts["calculation_status"] != "CHECKED":
            return jsonify(error="Fact Sheet를 확인할 수 없습니다."), 422

        search = search_sources(days, categories, keyword)
        ideas = recommend(facts, search, keyword, url, memo)

        return jsonify(
            facts=facts,
            search=search,
            ideas=ideas,
            count=len(ideas),
        )

    except (ValueError, TypeError) as error:
        return jsonify(error=str(error)), 400
    except Exception:
        app.logger.exception("기사거리 추천 실패")
        return jsonify(error="기사거리 추천 중 오류가 발생했습니다."), 502

@app.get("/")
def dashboard():
    kakao_key = os.getenv("KAKAO_MAP_JS_KEY", "").strip()
    statistics_origin = os.getenv("STATISTICS_API_ORIGIN", "").strip().rstrip("/")
    if not kakao_key and not statistics_origin:
        return send_from_directory(ROOT, "seoul-traffic-demo.html")

    html = (ROOT / "seoul-traffic-demo.html").read_text(encoding="utf-8")
    if statistics_origin:
        html = html.replace("http://127.0.0.1:8000", statistics_origin)
    if kakao_key:
        html = re.sub(
            r"(https://dapi\.kakao\.com/v2/maps/sdk\.js\?appkey=)[^&\"]+",
            lambda match: match[1] + quote(kakao_key, safe=""),
            html,
            count=1,
        )
    return Response(html, mimetype="text/html")


@app.get("/elder-road/")
def elder_road_page():
    """인터랙티브 특집 《또 그 자리였다》을 독립 페이지로 제공한다.

    대시보드와 같은 방식으로 통계 API 주소(STATISTICS_API_ORIGIN)와
    카카오맵 JavaScript 키(KAKAO_MAP_JS_KEY)를 배포 환경 값으로 바꿔 넣는다.
    """
    kakao_key = os.getenv("KAKAO_MAP_JS_KEY", "").strip()
    statistics_origin = os.getenv("STATISTICS_API_ORIGIN", "").strip().rstrip("/")
    if not kakao_key and not statistics_origin:
        return send_from_directory(ROOT / "elder-road", "index.html")
    html = (ROOT / "elder-road" / "index.html").read_text(encoding="utf-8")
    if statistics_origin:
        html = html.replace('<script src="/elder-road/script.js"></script>',
                            f'<script>window.ELDER_ROAD_API = {json.dumps(statistics_origin)};</script>\n<script src="/elder-road/script.js"></script>')
    if kakao_key:
        html = re.sub(
            r"(https://dapi\.kakao\.com/v2/maps/sdk\.js\?appkey=)[^&\"]+",
            lambda match: match[1] + quote(kakao_key, safe=""),
            html,
            count=1,
        )
    return Response(html, mimetype="text/html")



@app.route("/elder-road/media/<media_name>", methods=["GET", "HEAD"])
def elder_road_media(media_name):
    """Bucket에 보관된 프롤로그 영상과 포스터를 공개 페이지에 스트리밍한다."""
    from newsroom.media import bucket_name, storage_client

    media_objects = {
        "hero.mp4": ("elder-road/videos/hero.mp4", "video/mp4"),
        "hero.webp": ("elder-road/posters/hero.webp", "image/webp"),
    }
    selected = media_objects.get(media_name)
    if not selected or not bucket_name():
        return jsonify(error="미디어를 찾을 수 없습니다."), 404

    object_key, content_type = selected
    client = storage_client()
    bucket = bucket_name()
    metadata = client.head_object(Bucket=bucket, Key=object_key)
    size = int(metadata["ContentLength"])
    start, end = 0, size - 1
    status = 200

    range_header = request.headers.get("Range")
    if range_header:
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
        if not match or "," in range_header or size == 0:
            response = Response(status=416)
            response.headers["Content-Range"] = f"bytes */{size}"
            return response

        first, last = match.groups()
        if not first:
            suffix_length = int(last or 0)
            if suffix_length <= 0:
                response = Response(status=416)
                response.headers["Content-Range"] = f"bytes */{size}"
                return response
            start = max(0, size - suffix_length)
        else:
            start = int(first)
            end = min(int(last), size - 1) if last else size - 1

        if start >= size or start > end:
            response = Response(status=416)
            response.headers["Content-Range"] = f"bytes */{size}"
            return response
        status = 206

    headers = {
        "Accept-Ranges": "bytes",
        "Cache-Control": "public, max-age=86400",
        "Content-Length": str(end - start + 1),
        "X-Content-Type-Options": "nosniff",
    }
    if status == 206:
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"

    if request.method == "HEAD":
        return Response(status=status, mimetype=content_type, headers=headers)

    request_args = {"Bucket": bucket, "Key": object_key}
    if status == 206:
        request_args["Range"] = f"bytes={start}-{end}"
    obj = client.get_object(**request_args)
    body = obj["Body"]
    response = Response(
        body.iter_chunks(chunk_size=64 * 1024),
        status=status,
        mimetype=content_type,
        headers=headers,
        direct_passthrough=True,
    )
    response.call_on_close(body.close)
    return response


@app.get("/elder-road/<path:filename>")
def elder_road_asset(filename):
    """특집 페이지 전용 CSS·JavaScript·미디어 파일을 제공한다."""
    return send_from_directory(ROOT / "elder-road", filename)


@app.get("/data/<path:filename>")
def dashboard_data(filename):
    return send_from_directory(DATA, filename)


@app.get("/assets/<path:filename>")
def dashboard_asset(filename):
    # 출처·공개 이용 권한을 입증할 수 없는 기존 원본은 보존하되 제공하지 않는다.
    if filename.replace("\\", "/").rsplit("/", 1)[-1].casefold() in {
        "traffic-header.mp4", "traffic-header.jpg", "jeju-silver-zone-pilot.jpg",
    }:
        return jsonify(error="이용 조건 확인 전 공개하지 않는 자료입니다."), 404
    return send_from_directory(ROOT / "assets", filename)

@app.get("/newsroom")
def newsroom_page():
    return send_from_directory(ROOT, "newsroom.html")


@app.get("/newsroom/board")
def newsroom_board_page():
    """승인·공개된 기사만 모아 보는 게시판(연재기획·심층취재)."""
    response = send_from_directory(ROOT, "newsroom-board.html")
    response.headers["Cache-Control"] = "no-cache"
    return response

@app.get("/api/cctv")
def cctv():
    return jsonify(cctv_service.seoul_cctv(load_settings().its_cctv_api_key))


@app.get("/api/statistics/elderly")
def elderly_statistics():
    """2025년 서울 고령 보행자 교통사고 통계 제공."""
    return jsonify(accident_service.elderly_pedestrian().model_dump())


@app.get("/api/statistics/elderly/districts")
def elderly_district_rates():
    """자치구별 고령 보행자 사고율과 전년 대비 변화."""
    return jsonify(accident_service.elderly_district_rates().model_dump())


@app.get("/api/citydata")
def citydata():
    """서울시 실시간 도시데이터를 기존 뉴스룸 JSON 형식으로 제공."""
    current = load_settings()
    place = request.args.get("place", "gwanghwamun")
    return jsonify(
        citydata_service.citydata(
            place, current.seoul_citydata_api_key, current.citydata_cache_seconds
        )
    )


from newsroom.article_draft import load_draft


@app.get("/api/newsroom/drafts/<int:article_id>")
def newsroom_get_draft(article_id):
    engine = engine_from_env()
    try:
        draft = load_draft(engine, article_id)
        return jsonify(draft)
    except ValueError as error:
        return jsonify(error=str(error)), 404
    finally:
        engine.dispose()


@app.put("/api/newsroom/drafts/<int:article_id>")
def newsroom_update_draft(article_id):
    from flask import request

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="JSON 입력이 필요합니다."), 400

    engine = None
    try:
        engine = engine_from_env()
        existing = load_draft(engine, article_id)

        # 보류된 기사는 초안으로 남아 다시 고칠 수 있다(저장하면 검토대기로 돌아가 재검수).
        if existing["status"] not in ("검토대기", "보류"):
            return jsonify(error="검토대기·보류 기사만 수정할 수 있습니다."), 409

        context = load_idea_context(engine, existing["story_idea_id"])

        # 기존 원고와 비교해 다른 화면의 수정 내용을 보호한다.
        old_title = payload["old_title"]
        old_content = payload["old_content"]

        if (existing["title"] != old_title or
                existing["content"] != old_content):
            return jsonify(error="기사 내용이 변경됐습니다. 다시 불러오세요."), 409

        saved_id = save_draft(
            engine,
            context,
            payload["title"],
            payload["content"],
            existing=existing,
        )

        # 본문의 [[사진:번호]] 표시를 기사-사진 연결과 맞춘다.
        # 원고는 이미 저장됐으므로, 연결에 실패해도 저장 자체는 성공으로 알린다.
        photo_warning = None
        try:
            from newsroom.media import sync_body_photos
            sync_body_photos(engine, saved_id, payload["content"])
        except Exception:
            app.logger.exception("본문 사진 연결 실패")
            photo_warning = "원고는 저장했지만 본문 사진 연결을 갱신하지 못했습니다."

        return jsonify(
            id=saved_id,
            saved=True,
            draft=load_draft(engine, saved_id),
            photo_warning=photo_warning,
        )

    except (KeyError, ValueError, TypeError) as error:
        return jsonify(error=str(error)), 400
    except RuntimeError as error:
        return jsonify(error=str(error)), 409
    finally:
        if engine is not None:
            engine.dispose()

from newsroom.review import validate


@app.post("/api/newsroom/drafts/<int:article_id>/validate")
def newsroom_validate_draft(article_id):
    engine = None

    try:
        engine = engine_from_env()
        result = validate(engine, article_id)

        return jsonify(
            article_id=article_id,
            **result,
        )

    except ValueError as error:
        return jsonify(error=str(error)), 409

    except Exception:
        app.logger.exception("기사 자동 검수 실패")
        return jsonify(
            error="자동 검수 중 오류가 발생했습니다."
        ), 500

    finally:
        if engine is not None:
            engine.dispose()

from newsroom.review import dismiss


@app.post("/api/newsroom/drafts/<int:article_id>/issues/<int:index>/<any(dismiss, restore):action>")
def newsroom_dismiss_issue(article_id, index, action):
    """검수 지적 하나를 사유와 함께 패스하거나(dismiss) 패스를 취소한다(restore)."""
    from flask import request

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="JSON 입력이 필요합니다."), 400
    engine = None
    try:
        engine = engine_from_env()
        result = dismiss(engine, article_id, index, payload.get("reviewer", ""),
                         payload.get("reason", ""), restore=(action == "restore"))
        return jsonify(article_id=article_id, **result)
    except ValueError as error:
        return jsonify(error=str(error)), 409
    except Exception:
        app.logger.exception("검수 지적 패스 처리 실패")
        return jsonify(error="검수 지적 패스 처리 중 오류가 발생했습니다."), 500
    finally:
        if engine is not None:
            engine.dispose()

from newsroom.review import decide, CHECKS


@app.get("/api/newsroom/editor/checklist")
def newsroom_editor_checklist():
    return jsonify(checks=CHECKS)


@app.get("/api/newsroom/articles/<int:article_id>/photos/<int:asset_id>")
def newsroom_published_photo(article_id, asset_id):
    """게시판용 사진: 게시 중인 기사 본문에 배치된 사진만 내보낸다."""
    from flask import Response

    from newsroom import media
    from newsroom.publication import published_photo

    try:
        engine = engine_from_env()
        photo = published_photo(engine, article_id, asset_id)
        engine.dispose()
        if not photo:
            return jsonify(error="사진을 찾을 수 없습니다."), 404
        obj = media.storage_client().get_object(Bucket=media.bucket_name(), Key=photo["image_path"])
        data = obj["Body"].read()
    except Exception:
        app.logger.exception("게시 사진 조회 실패")
        return jsonify(error="사진을 불러오지 못했습니다."), 500
    response = Response(data, mimetype=photo.get("content_type") or "application/octet-stream")
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.post("/api/newsroom/articles/<int:article_id>/delete")
@password_attempt_limit
def newsroom_delete_published(article_id):
    """기사 게시판에서 기사 삭제(비밀번호 필수). DB 행은 남기고 게시만 내린다."""
    from newsroom.publication import unpublish_article
    from newsroom.review import editor_password_valid

    payload = request.get_json(silent=True) or {}
    password = payload.get("password") if isinstance(payload, dict) else None
    if not isinstance(password, str) or len(password) > 1024 or not editor_password_valid(password):
        return jsonify(error="비밀번호가 맞지 않습니다."), 403
    try:
        engine = engine_from_env()
        removed = unpublish_article(engine, article_id)
        engine.dispose()
    except Exception:
        app.logger.exception("게시 기사 삭제 실패")
        return jsonify(error="기사를 삭제하지 못했습니다."), 500
    if not removed:
        return jsonify(error="게시 중인 기사를 찾을 수 없습니다."), 404
    app.logger.info("게시판 기사 삭제: article_id=%s", article_id)
    return jsonify(id=article_id, deleted=True)


@app.get("/api/newsroom/rejected")
def newsroom_rejected_articles():
    """편집장이 반려한 기사 목록(워크스페이스 로그인 필요)."""
    from newsroom.review import rejected_articles

    try:
        engine = engine_from_env()
        items = rejected_articles(engine)
        engine.dispose()
    except Exception:
        app.logger.exception("반려 기사 목록 조회 실패")
        return jsonify(error="반려 기사 목록을 불러오지 못했습니다."), 500
    for item in items:
        if item.get("reviewed_at") is not None:
            item["reviewed_at"] = item["reviewed_at"].isoformat()
    return jsonify(articles=items, count=len(items))


@app.post("/api/newsroom/drafts/<int:article_id>/decision")
def newsroom_editor_decision(article_id):
    from flask import request

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="JSON 입력이 필요합니다."), 400

    engine = None
    try:
        action = payload["action"]
        if action not in ("approve", "hold", "reject"):
            return jsonify(error="approve, hold 또는 reject를 선택하세요."), 400

        checks = payload["checks"]
        if not isinstance(checks, list) or len(checks) != 4 or not all(
            type(value) is bool for value in checks
        ):
            return jsonify(error="체크리스트 4개를 확인하세요."), 400

        engine = engine_from_env()
        status = decide(
            engine=engine,
            id=article_id,
            reviewer=payload["reviewer"],
            # 워크스페이스 로그인을 통과한 요청만 여기 도달하므로 별도 비밀번호는 받지 않는다.
            password=payload.get("password", ""),
            authorized=True,
            checks=checks,
            approve=(action == "approve"),
            reject=(action == "reject"),
            note=payload.get("note", ""),
        )

        return jsonify(
            article_id=article_id,
            status=status,
            saved=True,
        )

    except (KeyError, ValueError, TypeError) as error:
        return jsonify(error=str(error)), 400
    except Exception:
        app.logger.exception("편집장 승인·보류 실패")
        return jsonify(error="편집장 결정 처리 중 오류가 발생했습니다."), 500
    finally:
        if engine is not None:
            engine.dispose()

from newsroom.publication import approved_articles, approved_article


@app.get("/api/newsroom/articles")
def newsroom_public_articles():
    engine = None
    try:
        engine = engine_from_env()
        articles = approved_articles(engine)

        return jsonify(
            articles=articles,
            count=len(articles),
        )

    except Exception:
        app.logger.exception("승인 기사 목록 조회 실패")
        return jsonify(error="승인 기사 목록을 불러오지 못했습니다."), 500
    finally:
        if engine is not None:
            engine.dispose()


@app.get("/api/newsroom/articles/<int:article_id>")
def newsroom_public_article(article_id):
    engine = None
    try:
        engine = engine_from_env()
        article = approved_article(engine, article_id)

        if article is None:
            return jsonify(error="공개된 기사를 찾을 수 없습니다."), 404

        return jsonify(article)

    except Exception:
        app.logger.exception("승인 기사 상세 조회 실패")
        return jsonify(error="기사를 불러오지 못했습니다."), 500
    finally:
        if engine is not None:
            engine.dispose()

@app.post("/api/newsroom/drafts/<int:article_id>/rag-evidence")
def newsroom_attach_rag_evidence(article_id):
    from newsroom.article_draft import attach_rag_law_evidence
    from newsroom.persistence import engine_from_env

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return jsonify(error="JSON 입력이 필요합니다."), 400

    evidence_id = payload.get("evidence_id")
    original_checked = payload.get("original_checked", False)

    if not isinstance(evidence_id, str) or not evidence_id.strip():
        return jsonify(error="근거 ID가 필요합니다."), 400

    if not isinstance(original_checked, bool):
        return jsonify(error="원문 확인 상태가 올바르지 않습니다."), 400
    engine = None
    
    try:
        engine = engine_from_env()

        result = attach_rag_law_evidence(
            engine,
            article_id,
            evidence_id.strip(),
            original_checked=original_checked,
        )
        return jsonify(result), 201

    except ValueError as error:
        return jsonify(error=str(error)), 400
    except Exception:
        app.logger.exception("RAG 근거 연결 실패")
        return jsonify(error="근거 저장 중 오류가 발생했습니다."), 500
    finally:
        if engine is not None:
            engine.dispose()


@app.post("/api/rag/ask")
def api_rag_ask():
    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return jsonify({
            "error": "JSON 요청 본문이 필요합니다."
        }), 400

    question = payload.get("question")

    if not isinstance(question, str) or not question.strip():
        return jsonify({
            "error": "질문을 입력해 주세요."
        }), 400

    if len(question) > 2000:
        return jsonify({
            "error": "질문은 2000자 이하로 입력해 주세요."
        }), 400

    resolved_question = question.strip()

    history = payload.get("history", [])
    if isinstance(history, list):
        for item in reversed(history[-3:]):
            if not isinstance(item, dict):
                continue

            previous = item.get("resolvedQuestion") or item.get("question")
            if not isinstance(previous, str) or not previous.strip():
                continue

            try:
                resolved_question = rewrite_followup(
                    resolved_question,
                    previous[:2000],
                )
            except Exception:
                app.logger.exception("후속 질문 해석 실패")
                # 질문 재구성이 실패해도 기존 검색은 계속 사용
            break

    result = answer_question(resolved_question)
    result["resolved_question"] = resolved_question
    return jsonify(result)

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=load_settings().flask_port)
