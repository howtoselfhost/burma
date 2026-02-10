from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from functools import wraps
from sqlalchemy import func

from flask import (
    Blueprint,
    jsonify,
    render_template,
    request,
    session,
    redirect,
    url_for,
    current_app,
    send_from_directory,
)

from ..db import SessionLocal
from ..models import Post, Source
from ..services.feed_service import build_rss
from ..scrapers.facebook_scraper import fetch_posts as fetch_facebook_posts
from ..config import settings, update_config_file

bp = Blueprint("main", __name__)


def admin_login_required(view):
    """Simple decorator to protect admin views with a session-based login."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("main.admin_login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


# ---------------------------------------------------------------------------
# Public pages
# ---------------------------------------------------------------------------


@bp.get("/")
def index():
    """Dashboard page showing the unified news feed."""
    return render_template("index.html")


@bp.get("/sources")
def sources_page():
    """Page used to manage sources (Facebook pages, Telegram channels, etc.)."""
    return render_template("sources.html")


# ---------------------------------------------------------------------------
# Public JSON APIs used by the front-end
# ---------------------------------------------------------------------------


@bp.get("/api/posts")
def api_posts():
    """
    Return a paginated list of posts.

    Each post includes both the original and translated versions of its title
    and text, the image URL if available, platform, source name, permalink and
    publication timestamp.
    """
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 20, type=int)
    if per_page > 100:
        per_page = 100
    offset = (page - 1) * per_page

    with SessionLocal() as db:
        query = db.query(Post).order_by(Post.published_at.desc())
        total = query.count()
        posts = query.offset(offset).limit(per_page).all()

        posts_data: list[dict] = []
        for post in posts:
            # Use local image if available, otherwise use original URL
            image_url = None
            if post.image_path:
                image_url = f"/image/{post.id}"
            elif post.image_url:
                image_url = post.image_url

            posts_data.append(
                {
                    "id": post.id,
                    "platform": post.platform,
                    "source_name": post.source_name,
                    "title": post.title,
                    "translated_title": post.translated_title,
                    "text": post.text,
                    "translated_text": post.translated_text,
                    "image_url": image_url,
                    "permalink": post.permalink,
                    "published_at": post.published_at.isoformat()
                    if post.published_at
                    else None,
                    "created_at": post.created_at.isoformat()
                    if post.created_at
                    else None,
                }
            )

        return jsonify(
            {
                "posts": posts_data,
                "total": total,
                "page": page,
                "per_page": per_page,
                "pages": (total + per_page - 1) // per_page,
            }
        )


@bp.get("/api/sources")
def api_sources():
    """
    Return a list of all configured sources grouped by platform.

    The response mirrors the previous JSON file structure but is backed
    by the Source database table.
    """
    result: dict[str, list[dict]] = {"facebook": [], "telegram": [], "twitter": []}
    with SessionLocal() as db:
        sources = db.query(Source).all()
        for s in sources:
            result.setdefault(s.platform, []).append(
                {
                    "id": s.id,
                    "platform": s.platform,
                    "url": s.url,
                    "name": s.name,
                }
            )
    return jsonify(result)


@bp.post("/api/sources")
def api_add_source():
    """
    Add a new source to the database AND trigger an immediate scrape.

    Expects JSON with keys `platform`, `url` and optionally `name`.
    """
    data = request.get_json(force=True)
    platform = (data.get("platform") or "").strip().lower()
    url = (data.get("url") or "").strip()
    name = (data.get("name") or "").strip() or url

    if platform not in {"facebook", "telegram", "twitter"}:
        return jsonify({"error": "Invalid platform"}), 400
    if not url:
        return jsonify({"error": "URL is required"}), 400

    # First, create the Source record
    with SessionLocal() as db:
        existing = (
            db.query(Source)
            .filter(Source.platform == platform, Source.url == url)
            .first()
        )
        if existing:
            return jsonify({"error": "Source already exists"}), 400

        src = Source(platform=platform, url=url, name=name)
        db.add(src)
        db.commit()
        db.refresh(src)

        response_payload = {
            "id": src.id,
            "platform": platform,
            "url": url,
            "name": name,
        }

    # Then, kick off an immediate scrape in a background thread
    try:
        from ..services.scheduler import _scrape_once
        import threading

        app = current_app._get_current_object()

        def _run_scrape():
            try:
                _scrape_once(app)
            except Exception as e:
                app.logger.error(f"Immediate scrape after adding source failed: {e}")

        threading.Thread(target=_run_scrape, daemon=True).start()
    except Exception as e:
        current_app.logger.error(
            f"Failed to schedule immediate scrape after adding source: {e}"
        )

    return jsonify(response_payload)


@bp.delete("/api/sources/<int:source_id>")
def api_delete_source(source_id: int):
    """
    Delete a source by its integer ID.

    Returns success if the deletion succeeded. Unknown IDs are silently
    ignored.
    """
    with SessionLocal() as db:
        src = db.query(Source).filter(Source.id == source_id).first()
        if src:
            db.delete(src)
            db.commit()
    return jsonify({"success": True})


@bp.post("/api/scrape/facebook")
def api_scrape_facebook():
    """
    Test-scrape a single Facebook page.
    """
    data = request.get_json(force=True)
    url = (data.get("url") or "").strip()
    limit = int(data.get("limit") or 10)

    if not url:
        return jsonify({"error": "URL is required"}), 400

    try:
        posts = fetch_facebook_posts(url, limit=limit)
        posts_data: list[dict] = []
        for p in posts:
            published_at = p.get("published_at")
            if isinstance(published_at, datetime):
                published_iso = published_at.isoformat()
            else:
                published_iso = None
            posts_data.append(
                {
                    "title": p.get("title"),
                    "text": p.get("text"),
                    "permalink": p.get("permalink"),
                    "published_at": published_iso,
                    "image_url": p.get("image_url"),
                }
            )
        return jsonify({"success": True, "posts": posts_data, "count": len(posts)})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@bp.post("/api/scrape/now")
def api_scrape_now():
    """
    Manually trigger an immediate scraping cycle.
    """
    try:
        from ..services.scheduler import _scrape_once

        app = current_app._get_current_object()
        _scrape_once(app)
        return jsonify(
            {"success": True, "message": "Scraping cycle completed successfully"}
        )
    except Exception as e:
        current_app.logger.error(f"Manual scrape failed: {str(e)}")
        return jsonify({"error": str(e)}), 500


# ---------------------------------------------------------------------------
# Image serving endpoint
# ---------------------------------------------------------------------------


@bp.get("/image/<int:post_id>")
def get_image(post_id: int):
    """Serve locally stored images.

    post.image_path is stored as a *relative* path like "images/filename.jpg"
    under the instance directory. We must resolve it against instance/, not
    the project root, otherwise Flask looks in the wrong folder and all
    images 404 (which is what was happening).
    """
    with SessionLocal() as db:
        post = db.query(Post).filter(Post.id == post_id).first()
        if not post or not post.image_path:
            return "Image not found", 404

        # Resolve against instance directory
        instance_dir = Path(__file__).resolve().parents[2] / "instance"
        relative_path = Path(post.image_path)
        image_path = instance_dir / relative_path

        if not image_path.exists():
            current_app.logger.warning(
                f"Image file not found on disk: {image_path}"
            )
            return "Image file not found", 404

        return send_from_directory(image_path.parent, image_path.name)


# ---------------------------------------------------------------------------
# RSS feeds
# ---------------------------------------------------------------------------


@bp.get("/rss/<platform>")
def rss_feed(platform: str):
    """RSS feed for all posts from a single platform with enhanced translation support."""
    with SessionLocal() as db:
        posts = (
            db.query(Post)
            .filter(Post.platform == platform)
            .order_by(Post.published_at.desc())
            .limit(100)
            .all()
        )

        items = []
        for post in posts:
            image_url = None
            if post.image_path:
                image_url = f"http://localhost:7777/image/{post.id}"
            elif post.image_url:
                image_url = post.image_url

            items.append(
                {
                    "title": post.title,
                    "text": post.text,
                    "translated_title": post.translated_title,
                    "translated_text": post.translated_text,
                    "permalink": post.permalink,
                    "published_at": post.published_at,
                    "image_url": image_url,
                }
            )

        rss_content = build_rss(f"{platform.capitalize()} Social Media Feed", items)
        return rss_content, 200, {"Content-Type": "application/rss+xml"}


@bp.get("/rss/source/<int:source_id>")
def rss_source(source_id: int):
    """RSS feed for a single configured source with enhanced translation support."""
    with SessionLocal() as db:
        src = db.query(Source).filter(Source.id == source_id).first()
        if not src:
            return "Source not found", 404

        posts = (
            db.query(Post)
            .filter(Post.platform == src.platform, Post.source_name == src.name)
            .order_by(Post.published_at.desc())
            .limit(100)
            .all()
        )

        items = []
        for post in posts:
            image_url = None
            if post.image_path:
                image_url = f"http://localhost:7777/image/{post.id}"
            elif post.image_url:
                image_url = post.image_url

            items.append(
                {
                    "title": post.title,
                    "text": post.text,
                    "translated_title": post.translated_title,
                    "translated_text": post.translated_text,
                    "permalink": post.permalink,
                    "published_at": post.published_at,
                    "image_url": image_url,
                }
            )

        rss_title = f"{src.platform.capitalize()} - {src.name}"
        rss_content = build_rss(rss_title, items)
        return rss_content, 200, {"Content-Type": "application/rss+xml"}


@bp.get("/rss/all")
def rss_all():
    """RSS feed combining the latest posts from all platforms with enhanced translation support."""
    with SessionLocal() as db:
        posts = db.query(Post).order_by(Post.published_at.desc()).limit(100).all()

        items = []
        for post in posts:
            image_url = None
            if post.image_path:
                image_url = f"http://localhost:7777/image/{post.id}"
            elif post.image_url:
                image_url = post.image_url

            items.append(
                {
                    "title": post.title,
                    "text": post.text,
                    "translated_title": post.translated_title,
                    "translated_text": post.translated_text,
                    "permalink": post.permalink,
                    "published_at": post.published_at,
                    "image_url": image_url,
                }
            )

        rss_content = build_rss("All Social Media Feed", items)
        return rss_content, 200, {"Content-Type": "application/rss+xml"}


@bp.get("/rss/translated")
def rss_translated():
    """RSS feed containing only translated content."""
    with SessionLocal() as db:
        posts = (
            db.query(Post)
            .filter(Post.translated_text.isnot(None))
            .order_by(Post.published_at.desc())
            .limit(100)
            .all()
        )

        items = []
        for post in posts:
            image_url = None
            if post.image_path:
                image_url = f"http://localhost:7777/image/{post.id}"
            elif post.image_url:
                image_url = post.image_url

            translated_body = post.translated_text or post.text

            items.append(
                {
                    "title": post.translated_title or post.title,
                    "text": translated_body,
                    "translated_title": None,
                    "translated_text": "",
                    "permalink": post.permalink,
                    "published_at": post.published_at,
                    "image_url": image_url,
                }
            )

        rss_content = build_rss("Translated Social Media Feed", items)
        return rss_content, 200, {"Content-Type": "application/rss+xml"}


@bp.get("/rss/original")
def rss_original():
    """RSS feed containing only original content."""
    with SessionLocal() as db:
        posts = db.query(Post).order_by(Post.published_at.desc()).limit(100).all()

        items = []
        for post in posts:
            image_url = None
            if post.image_path:
                image_url = f"http://localhost:7777/image/{post.id}"
            elif post.image_url:
                image_url = post.image_url

            items.append(
                {
                    "title": post.title,
                    "text": post.text,
                    "translated_title": None,
                    "translated_text": "",
                    "permalink": post.permalink,
                    "published_at": post.published_at,
                    "image_url": image_url,
                }
            )

        rss_content = build_rss("Original Social Media Feed", items)
        return rss_content, 200, {"Content-Type": "application/rss+xml"}


# ---------------------------------------------------------------------------
# Admin pages
# ---------------------------------------------------------------------------


@bp.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    """Small password-based login system for the admin area."""
    error: str | None = None
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = (request.form.get("password") or "").strip()
        if username == settings.ADMIN_USERNAME and password == settings.ADMIN_PASSWORD:
            session["admin_logged_in"] = True
            next_url = request.args.get("next") or url_for("main.admin_dashboard")
            return redirect(next_url)
        else:
            error = "Invalid username or password"

    return render_template("admin_login.html", error=error)


@bp.get("/admin/logout")
def admin_logout():
    """Clear the admin session and redirect back to the login page."""
    session.pop("admin_logged_in", None)
    return redirect(url_for("main.admin_login"))


@bp.route("/admin", methods=["GET", "POST"])
@admin_login_required
def admin_dashboard():
    """Admin dashboard used to edit configuration and Telegram scraper state."""
    telegram_state_path = Path(settings.TELEGRAM_STATE_FILE)

    # Process form submissions
    if request.method == "POST":
        form_name = request.form.get("form_name") or ""

        if form_name == "general":
            updates: dict[str, object] = {}

            translation_provider = (
                request.form.get("translation_provider") or ""
            ).strip()
            target_lang = (request.form.get("target_lang") or "").strip()
            scheduler_minutes = request.form.get("scheduler_minutes") or ""
            openai_model = (request.form.get("openai_model") or "").strip()
            openai_api_key = (request.form.get("openai_api_key") or "").strip()
            facebook_cookie = request.form.get("facebook_cookie") or ""
            facebook_email = request.form.get("facebook_email") or ""
            facebook_password = request.form.get("facebook_password") or ""
            telegram_api_id = request.form.get("telegram_api_id") or ""
            telegram_api_hash = request.form.get("telegram_api_hash") or ""

            if translation_provider:
                updates["TRANSLATION_PROVIDER"] = translation_provider
                settings.TRANSLATION_PROVIDER = translation_provider
            if target_lang:
                updates["TARGET_LANG"] = target_lang
                settings.TARGET_LANG = target_lang
            if scheduler_minutes.isdigit():
                updates["SCHEDULER_MINUTES"] = scheduler_minutes
                settings.SCHEDULER_MINUTES = int(scheduler_minutes)
            if openai_model:
                updates["OPENAI_MODEL"] = openai_model
                settings.OPENAI_MODEL = openai_model
            if openai_api_key:
                updates["OPENAI_API_KEY"] = openai_api_key
                settings.OPENAI_API_KEY = openai_api_key
            if facebook_cookie:
                updates["FACEBOOK_COOKIE_STRING"] = facebook_cookie
                settings.FACEBOOK_COOKIE_STRING = facebook_cookie
            updates["FACEBOOK_EMAIL"] = facebook_email
            settings.FACEBOOK_EMAIL = facebook_email
            updates["FACEBOOK_PASSWORD"] = facebook_password
            settings.FACEBOOK_PASSWORD = facebook_password

            if telegram_api_id:
                updates["TELEGRAM_API_ID"] = telegram_api_id
                settings.TELEGRAM_API_ID = telegram_api_id
            if telegram_api_hash:
                updates["TELEGRAM_API_HASH"] = telegram_api_hash
                settings.TELEGRAM_API_HASH = telegram_api_hash

            update_config_file(updates)

        elif form_name == "telegram":
            state = {}
            if telegram_state_path.exists():
                try:
                    state = json.loads(
                        telegram_state_path.read_text(encoding="utf-8")
                    )
                except Exception:
                    state = {}

            api_id_raw = request.form.get("tg_api_id") or ""
            api_hash = request.form.get("tg_api_hash") or ""
            scrape_media = request.form.get("tg_scrape_media") == "on"
            channels_text = request.form.get("tg_channels") or ""

            old_channels: dict = (
                state.get("channels", {})
                if isinstance(state.get("channels"), dict)
                else {}
            )

            new_channels: dict[str, int] = {}
            for line in channels_text.splitlines():
                channel_id = line.strip()
                if not channel_id:
                    continue
                new_channels[channel_id] = int(old_channels.get(channel_id, 0))

            new_state = {
                "api_id": int(api_id_raw) if api_id_raw.strip().isdigit() else state.get("api_id"),
                "api_hash": api_hash or state.get("api_hash"),
                "channels": new_channels,
                "scrape_media": scrape_media,
            }

            telegram_state_path.write_text(
                json.dumps(new_state, indent=2), encoding="utf-8"
            )

    app_settings = {
        "translation_provider": settings.TRANSLATION_PROVIDER,
        "target_lang": settings.TARGET_LANG,
        "scheduler_minutes": settings.SCHEDULER_MINUTES,
        "openai_model": settings.OPENAI_MODEL,
        "openai_api_key": settings.OPENAI_API_KEY or "",
        "facebook_cookie": settings.FACEBOOK_COOKIE_STRING,
        "facebook_email": settings.FACEBOOK_EMAIL,
        "facebook_password": settings.FACEBOOK_PASSWORD,
        "telegram_api_id": settings.TELEGRAM_API_ID or "",
        "telegram_api_hash": settings.TELEGRAM_API_HASH or "",
    }

    tg_state = {
        "api_id": "",
        "api_hash": "",
        "scrape_media": True,
        "channels_text": "",
    }
    if telegram_state_path.exists():
        try:
            state = json.loads(telegram_state_path.read_text(encoding="utf-8"))
            tg_state["api_id"] = state.get("api_id") or ""
            tg_state["api_hash"] = state.get("api_hash") or ""
            tg_state["scrape_media"] = bool(state.get("scrape_media", True))
            channels = state.get("channels") or {}
            if isinstance(channels, dict):
                tg_state["channels_text"] = "\n".join(channels.keys())
        except Exception:
            pass

    return render_template(
        "admin_dashboard.html",
        app_settings=app_settings,
        telegram_state=tg_state,
    )


# ---------------------------------------------------------------------------
# Additional API endpoints
# ---------------------------------------------------------------------------


@bp.get("/api/stats")
def api_stats():
    """Return statistics about the collected posts."""
    with SessionLocal() as db:
        total_posts = db.query(Post).count()

        platform_stats = (
            db.query(Post.platform, func.count(Post.id))
            .group_by(Post.platform)
            .all()
        )

        recent_posts = (
            db.query(Post).order_by(Post.published_at.desc()).limit(5).all()
        )

        stats = {
            "total_posts": total_posts,
            "platforms": {platform: count for platform, count in platform_stats},
            "recent_posts": [
                {
                    "id": post.id,
                    "platform": post.platform,
                    "source_name": post.source_name,
                    "title": post.title,
                    "published_at": post.published_at.isoformat()
                    if post.published_at
                    else None,
                }
                for post in recent_posts
            ],
        }

        return jsonify(stats)


@bp.post("/api/posts/<int:post_id>/translate")
def api_translate_post(post_id: int):
    """Manually trigger translation for a specific post."""
    from ..services.translation_service import translate_text

    with SessionLocal() as db:
        post = db.query(Post).filter(Post.id == post_id).first()
        if not post:
            return jsonify({"error": "Post not found"}), 404

        translated_title = translate_text(post.title)
        translated_text = translate_text(post.text)

        post.translated_title = translated_title
        post.translated_text = translated_text
        db.commit()

        return jsonify(
            {
                "success": True,
                "translated_title": translated_title,
                "translated_text": translated_text,
            }
        )


@bp.get("/api/health")
def api_health():
    """Health check endpoint for monitoring."""
    with SessionLocal() as db:
        try:
            db.execute("SELECT 1")
            db_status = "healthy"
        except Exception:
            db_status = "unhealthy"

    return jsonify(
        {
            "status": "ok",
            "database": db_status,
            "timestamp": datetime.now().isoformat(),
        }
    )
