"""Build the published elder-safety feature as an independent static website.

The Flask routes and Jinja templates remain the single source of rendering.
No database, secrets, private drafts, or raw accident datasets are needed.
"""
from __future__ import annotations

import html
import importlib.util
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
BASE = "/team_traffic_live"
ORIGIN = "https://csycmr.github.io"
DASHBOARD = "https://traffic-flask-394729787385.asia-northeast3.run.app"
FEATURE = "/news/elder-safety"
OUTPUT = ROOT / "dist" / "elder-safety-pages"
ATTR = re.compile(r'(\b(?:href|src|poster)=")([^"]*)(")')
CSS_URL = re.compile(r'(url\(["\']?)(/assets/[^)"\'\s]+)(["\']?\))')


def main():
    # Import only the public-news blueprint, not the production app or its DB.
    spec = importlib.util.spec_from_file_location("static_public_news", ROOT / "app/public_news.py")
    public = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = public
    spec.loader.exec_module(public)
    source = public.load_series()
    published = [
        entry for entry in source.get("episodes", [])
        if entry.get("article_id") is None and public.article_for(entry) is not None
    ]
    notes = public.public_notes(source)
    series = {**source, "episodes": published, "methodology": notes}
    public.load_series = lambda: series

    routes = {FEATURE: "", FEATURE + "/": ""}
    for entry in published:
        number = int(entry["number"])
        routes[f"{FEATURE}/{number}"] = f"{number}/"
    for note in notes:
        slug = note["slug"]
        routes[f"{FEATURE}/inside/{slug}"] = f"inside/{slug}/"
    routes[f"{FEATURE}/methodology"] = "#inside"

    app = Flask(__name__, template_folder=str(ROOT / "templates"))
    app.register_blueprint(public.bp)
    assets = set()

    def rewrite(raw):
        value = html.unescape(raw)
        parts = urlsplit(value)
        if parts.netloc and (parts.netloc != urlsplit(ORIGIN).netloc or parts.path not in routes):
            return raw
        path = parts.path
        if path in routes:
            target = BASE + "/" + routes[path]
            if "#" in target:
                if parts.fragment:
                    raise ValueError(f"Unexpected fragment in {value}")
                target, fragment = target.split("#", 1)
            else:
                fragment = parts.fragment
            # Preserve absolute canonical URLs, relative site links and fragments.
            return html.escape(urlunsplit((
                parts.scheme, parts.netloc, target, parts.query, fragment
            )), quote=True)
        if path.startswith("/assets/"):
            if not (path.startswith("/assets/public-news/") or path == "/assets/newsroom-charts.js"):
                raise ValueError(f"Unapproved public asset: {path}")
            assets.add(path)
            return html.escape(urlunsplit(("", "", BASE + path, parts.query, parts.fragment)), quote=True)
        if path == "/" or path.startswith("/elder-road/media/"):
            return html.escape(DASHBOARD + path + (("?" + parts.query) if parts.query else "")
                               + (("#" + parts.fragment) if parts.fragment else ""), quote=True)
        if path.startswith("/") and not path.startswith("//"):
            raise ValueError(f"Unmapped local URL: {value}")
        return raw

    if OUTPUT.exists():
        raise SystemExit(f"Remove the previous generated output before rebuilding: {OUTPUT}")
    OUTPUT.mkdir(parents=True)
    with app.test_client() as client:
        for route, subpath in routes.items():
            if route.endswith("/") or subpath.startswith("#"):
                continue
            resp = client.get(route, base_url=ORIGIN)
            if resp.status_code != 200:
                raise RuntimeError(f"{route}: HTTP {resp.status_code}")
            page = resp.get_data(as_text=True)
            page = ATTR.sub(lambda m: m[1] + rewrite(m[2]) + m[3], page)
            page = CSS_URL.sub(lambda m: m[1] + rewrite(m[2]) + m[3], page)
            target = OUTPUT / subpath / "index.html"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(page, encoding="utf-8")
            print(f"Rendered {target.relative_to(OUTPUT)}")
    for path in sorted(assets):
        relative = Path(path.lstrip("/"))
        src = (ROOT / relative).resolve()
        if not src.is_file() or not src.is_relative_to(ROOT):
            raise FileNotFoundError(f"Referenced asset missing: {relative}")
        dest = OUTPUT / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
    (OUTPUT / ".nojekyll").touch()
    print(f"Built {1 + len(published) + len(notes)} pages, {len(assets)} public assets")


if __name__ == "__main__":
    main()
