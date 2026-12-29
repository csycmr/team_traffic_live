"""Reader-facing features: approved newsroom articles or explicitly published editorial copy."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from flask import Blueprint, abort, current_app, redirect, render_template, url_for

ROOT = Path(__file__).resolve().parents[1]
SERIES_PATH = ROOT / "newsroom" / "elder_safety_series.json"
bp = Blueprint("public_news", __name__, template_folder=str(ROOT / "templates"))
MARKER = re.compile(r"\[\[(?:사진:(\d{1,18})|차트:([a-z0-9-]{3,80}))\]\]")
KST = ZoneInfo("Asia/Seoul")


def load_series():
    # Editorial content lives outside /data and /assets.
    return json.loads(SERIES_PATH.read_text(encoding="utf-8"))


def approved_detail(article_id):
    from newsroom.persistence import engine_from_env
    from newsroom.publication import approved_article
    engine = engine_from_env()
    try:
        return approved_article(engine, article_id)
    finally:
        engine.dispose()


def article_for(entry):
    article_id = entry.get("article_id")
    if type(article_id) is int and article_id > 0:
        return approved_detail(article_id)
    # Independently edited reporting is explicitly published by the feature editor.
    # Never bypass the newsroom's approval filter for a database article.
    item = entry.get("editorial") or {}
    if article_id is not None or item.get("status") != "published":
        return None
    if not item.get("title") or not item.get("body"):
        return None
    return {"title": item["title"], "body": item["body"],
            "subtitles": item.get("subtitles", []),
            "updated_at": item.get("updated_at"),
            "photos": [], "charts": [], "published_at": item.get("date")}


def public_episodes(series):
    result, failed = [], False
    for entry in series.get("episodes", []):
        try:
            article = article_for(entry)
        except Exception:
            current_app.logger.exception("Feature article lookup failed")
            article, failed = None, True
        result.append({"entry": entry, "article": article})
    return result, failed


def date_label(value, pattern=None):
    if not value:
        return ""
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return ""
    if not isinstance(value, datetime):
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    local = value.astimezone(KST)
    return local.strftime(pattern) if pattern else f"{local.year}년 {local.month}월 {local.day}일"


def safe_https(value):
    if not isinstance(value, str):
        return None
    parts = urlsplit(value)
    return value if parts.scheme == "https" and parts.netloc and not parts.username and not parts.password else None


def interactive_info(series):
    item = series.get("interactive") or {}
    url = safe_https(item.get("url"))
    if not url:
        return None
    embed = safe_https(item.get("embed_url"))
    if embed:
        target = urlsplit(embed)
        if target.netloc != "csycmr.github.io" or not target.path.startswith("/team_traffic_interactive/"):
            embed = None
    return {**item, "url": url, "embed_url": embed}


def video_info(series):
    item = series.get("video") or {}
    if item.get("url") == "/elder-road/media/hero.mp4":
        return {**item, "poster": "/elder-road/media/hero.webp" if item.get("poster") else None}
    url = safe_https(item.get("url"))
    if url:
        parts = urlsplit(url)
        video_id = parts.path.lstrip("/")
        if parts.netloc == "youtu.be" and re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
            return {**item, "url": url,
                    "embed_url": f"https://www.youtube-nocookie.com/embed/{video_id}"}
    return None


def body_blocks(article, entry, series):
    """Render the existing article markers without trusting HTML in an article body."""
    photos = {str(p["asset_id"]): p for p in article.get("photos", [])}
    charts = {c["id"]: c for c in article.get("charts", [])}
    blocks = []

    def add_text(raw):
        pending = []
        def flush():
            paragraph = "\n".join(pending).strip()
            if paragraph:
                blocks.append({"kind": "paragraph", "text": paragraph})
            pending.clear()
        for line in raw.splitlines():
            if not line.strip():
                flush()
            elif line.lstrip().startswith("## "):
                flush()
                blocks.append({"kind": "heading", "text": line.lstrip()[3:].strip()})
            else:
                pending.append(line)
        flush()

    raw = article.get("body") or article.get("content") or ""
    offset = 0
    for marker in MARKER.finditer(raw):
        add_text(raw[offset:marker.start()])
        if marker[1] and marker[1] in photos:
            photo = photos[marker[1]]
            # Reuse only the existing publication API; do not render bucket paths or arbitrary URLs.
            blocks.append({"kind": "photo", "photo": {
                **photo, "url": f"/api/newsroom/articles/{int(article['id'])}/photos/{int(photo['asset_id'])}"
            }})
        elif marker[2] and marker[2] in charts:
            blocks.append({"kind": "chart", "chart": charts[marker[2]]})
        offset = marker.end()
    add_text(raw[offset:])

    # Editors may place a video or interactive link after a specific paragraph,
    # without changing archived article text or the newsroom's marker syntax.
    insertions = entry.get("inline_media", [])
    enriched, count = [], 0
    # This feature's own field photographs are explicitly selected from static assets.
    if entry.get("cover_photo"):
        enriched.append({"kind": "photo", "photo": entry["cover_photo"]})
    for block in blocks:
        enriched.append(block)
        if block["kind"] != "paragraph":
            continue
        count += 1
        for photo in entry.get("inline_photos", []):
            if photo.get("after_paragraph") == count:
                enriched.append({"kind": "photo", "photo": photo})
        for insertion in insertions:
            if insertion.get("after_paragraph") != count:
                continue
            kind = insertion.get("kind")
            media = video_info(series) if kind == "video" else interactive_info(series) if kind == "interactive" else None
            if media:
                enriched.append({"kind": kind, "media": media})
    return enriched


def hero_photo(series, episodes):
    selected = series.get("hero_photo") or {}
    for item in episodes:
        if item["entry"]["number"] != selected.get("number") or not item["article"]:
            continue
        article = item["article"]
        for photo in article.get("photos", []):
            if photo["asset_id"] == selected.get("asset_id"):
                return {**photo, "url": f"/api/newsroom/articles/{int(article['id'])}/photos/{int(photo['asset_id'])}"}
    return None


def public_notes(series):
    return [note for note in series.get("methodology", [])
            if note.get("status") == "published"
            and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", note.get("slug", ""))
            and note.get("title") and note.get("paragraphs")]


def context(series):
    return {
        "series": series, "interactive": interactive_info(series), "video": video_info(series),
        "date_label": date_label, "safe_https": safe_https, "notes": public_notes(series),
    }


@bp.get("/news/elder-safety/")
@bp.get("/news/elder-safety")
def feature():
    series = load_series()
    episodes, lookup_failed = public_episodes(series)
    return render_template("news/feature.html", episodes=episodes, lookup_failed=lookup_failed, hero_photo=hero_photo(series, episodes), **context(series))


@bp.get("/news/elder-safety/<int:number>")
def feature_article(number):
    series = load_series()
    entries = series.get("episodes", [])
    entry = next((item for item in entries if item["number"] == number), None)
    if entry is None:
        abort(404)
    try:
        article = article_for(entry)
    except Exception:
        current_app.logger.exception("Feature detail lookup failed")
        abort(503)
    if article is None:
        abort(404)
    # Explicit feature membership and existing SQL approval filter are both required.
    others, _ = public_episodes({**series, "episodes": [e for e in entries if e["number"] != number]})
    published = [x for x in others if x["article"]]
    numbers = [e["number"] for e in entries]
    index = numbers.index(number)
    previous = next((x for x in reversed(published) if numbers.index(x["entry"]["number"]) < index), None)
    following = next((x for x in published if numbers.index(x["entry"]["number"]) > index), None)
    return render_template("news/article.html", entry=entry, article=article,
        blocks=body_blocks(article, entry, series), related=published,
        previous=previous, following=following, **context(series))


@bp.get("/news/elder-safety/methodology")
def methodology():
    return redirect(url_for("public_news.feature") + "#inside")


@bp.get("/news/elder-safety/inside/<slug>")
def inside_article(slug):
    series = load_series()
    note = next((item for item in public_notes(series) if item["slug"] == slug), None)
    if note is None:
        abort(404)
    return render_template("news/methodology.html", note=note, **context(series))


@bp.after_request
def no_stale_publication(response):
    # Revoking publication must also remove the article from feature views.
    response.headers["Cache-Control"] = "no-store"
    return response
