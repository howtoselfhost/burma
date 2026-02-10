from __future__ import annotations

"""
Scheduling module
=================

This module coordinates periodic scraping across all configured sources.
It uses APScheduler to trigger scraping cycles and ensures that posts
are fetched, translated and stored in the database on a regular schedule.
To support scraping many sources concurrently, the scraper dispatches
work across a thread pool.

Functions:

* `_scrape_once` â€" runs a single scraping cycle, iterating over all sources
  and saving new posts to the database.
* `start_scheduler` â€" initialises and starts the APScheduler background
  scheduler.
* `seed_demo` â€" seeds some example posts for development/testing.
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Iterable
import hashlib
from pathlib import Path

from apscheduler.schedulers.background import BackgroundScheduler
from flask import current_app

from ..config import settings
from ..db import SessionLocal
from ..models import Post, Source
from ..scrapers.facebook_scraper import fetch_posts as fetch_facebook_posts
from ..scrapers.telegram_scraper import fetch_posts as fetch_telegram_posts
from ..scrapers.twitter_scraper import fetch_posts as fetch_twitter_posts
from .translation_service import translate_text
from .image_service import download_and_store_image


def _generate_post_hash(platform: str, title: str, text: str, permalink: str) -> str:
    """Generate a unique hash for a post to prevent duplicates."""
    content = f"{platform}:{title}:{text}:{permalink}"
    return hashlib.md5(content.encode('utf-8')).hexdigest()


def _save_posts(platform: str, source_name: str, posts: Iterable[dict], app) -> int:
    """
    Persist a batch of posts into the database. Duplicate entries are
    automatically ignored based on platform, title, text and permalink.
    Returns the number of posts actually saved.

    Args:
        platform: Identifier of the platform (facebook, telegram, twitter).
        source_name: Humanâ€'readable name of the source (page/channel).
        posts: An iterable of post dictionaries to persist.
        app: Flask app instance for accessing instance directory.

    Returns:
        Number of posts successfully saved.
    """
    saved_count = 0
    with SessionLocal() as db:
        for p in posts:
            title = p.get("title") or "Post"
            body = p.get("text") or ""
            permalink = p.get("permalink") or ""
            
            # Skip if post is essentially empty
            if not title.strip() and not body.strip():
                continue
                
            # Check for existing post with same platform and permalink
            exists = db.query(Post).filter(
                Post.platform == platform,
                Post.permalink == permalink,
            ).first()
            
            if exists:
                continue

            # Also check for posts with same title and text (different permalink but same content)
            similar_exists = db.query(Post).filter(
                Post.platform == platform,
                Post.title == title,
                Post.text == body,
            ).first()
            
            if similar_exists:
                continue

            # Translate title and body
            translated_title = translate_text(title, target_lang=settings.TARGET_LANG)
            translated_body = translate_text(body, target_lang=settings.TARGET_LANG)

            # Ensure published_at is timezone-aware
            published_at = p.get("published_at")
            if published_at and published_at.tzinfo is None:
                published_at = published_at.replace(tzinfo=timezone.utc)

            # Create post without image_path initially
            post = Post(
                platform=platform,
                source_name=source_name,
                title=title,
                text=body,
                translated_title=translated_title,
                translated_text=translated_body,
                image_url=p.get("image_url"),
                image_path=None,  # Will be set after download
                permalink=permalink,
                published_at=published_at or datetime.now(timezone.utc),
            )
            db.add(post)
            db.flush()  # This assigns an ID to the post
            
            # Download and store image if available
            image_url = p.get("image_url")
            if image_url and post.id:
                try:
                    image_path = download_and_store_image(image_url, post.id)
                    if image_path:
                        post.image_path = image_path
                except Exception as e:
                    app.logger.error(f"Failed to download image for post {post.id}: {e}")
            
            saved_count += 1
            
        db.commit()
    return saved_count


def _scrape_once(app) -> None:
    """
    Perform a single scraping cycle. This function loads all configured
    sources from the database and dispatches a concurrent fetch for each
    source. Once posts are fetched they are persisted to the database.
    """
    with app.app_context():
        try:
            with SessionLocal() as db:
                sources = db.query(Source).all()
                app.logger.info(f"Found {len(sources)} sources to scrape")
                for source in sources:
                    app.logger.info(f" - {source.platform}: {source.name} ({source.url})")
        except Exception as e:
            app.logger.error(f"Scheduler could not load sources: {e}")
            return

        # Early exit if no sources configured
        if not sources:
            app.logger.info("No sources configured for scraping")
            return

        # Helper to fetch posts for a single source
        def fetch_source(src: Source):
            platform = src.platform
            url = src.url
            name = src.name
            limit = 10
            
            app.logger.info(f"Starting scrape for {platform}: {name} ({url})")
            
            try:
                if platform == "facebook":
                    posts = fetch_facebook_posts(url, limit=limit)
                elif platform == "telegram":
                    posts = fetch_telegram_posts(url, limit=limit)
                elif platform == "twitter":
                    posts = fetch_twitter_posts(url, limit=limit)
                else:
                    app.logger.error(f"Unknown platform '{platform}' for source '{name}'")
                    return platform, name, url, []
                    
                app.logger.info(f"Retrieved {len(posts)} posts from {platform}: {name}")
                return platform, name, url, posts
                
            except Exception as e:
                app.logger.error(f"Error fetching from {platform}:{url}: {str(e)}")
                return platform, name, url, []

        from concurrent.futures import ThreadPoolExecutor, as_completed
        max_workers = min(10, len(sources))
        
        app.logger.info(f"Starting scrape cycle for {len(sources)} sources with {max_workers} workers")
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_map = {executor.submit(fetch_source, src): src for src in sources}
            total_saved = 0
            
            for future in as_completed(future_map):
                src = future_map[future]
                try:
                    platform, name, url, posts = future.result()
                    if posts:
                        saved_count = _save_posts(platform, name, posts, app)
                        total_saved += saved_count
                        app.logger.info(
                            f"{platform.capitalize()} scrape successful for {url}: {len(posts)} fetched, {saved_count} saved"
                        )
                    else:
                        app.logger.warning(
                            f"No posts retrieved for {src.platform}:{src.url}"
                        )
                except Exception as e:
                    app.logger.error(
                        f"Scrape failed for {src.platform}:{src.url}: {str(e)}"
                    )

        app.logger.info(f"Scrape cycle completed: {total_saved} total posts saved")


def seed_demo() -> None:
    """
    Seed a few example posts for development or testing. If there
    are already posts in the database, this function does nothing.
    """
    with SessionLocal() as db:
        if db.query(Post).first():
            return
        now = datetime.now(timezone.utc)
        demo = [
            {
                "platform": "facebook",
                "source_name": "NYTimes",
                "title": "Breaking: Demo story",
                "text": "Demo Facebook post body text.",
                "translated_title": "သတင်းထူး - ဒီမိုဇာတ်လမ်း",
                "translated_text": "ဒီမို Facebook ပိုစ့်စာသား။",
                "permalink": "https://www.facebook.com/nytimes/posts/demo1",
                "published_at": now - timedelta(hours=1),
            },
            {
                "platform": "facebook",
                "source_name": "BBC News",
                "title": "Live: Demo update",
                "text": "Another Facebook demo post.",
                "translated_title": "တိုက်ရိုက်ထုတ်လွှင့်မှု - ဒီမိုအပ်ဒိတ်",
                "translated_text": "နောက်ထပ် Facebook ဒီမိုပိုစ့်တစ်ခု။",
                "permalink": "https://www.facebook.com/bbcnews/posts/demo2",
                "published_at": now - timedelta(hours=2),
            },
            {
                "platform": "telegram",
                "source_name": "Telegram Tips",
                "title": "Telegram demo tip",
                "text": "Use Telethon to read channels.",
                "translated_title": "Telegram ဒီမိုအကြံပြုချက်",
                "translated_text": "ချန်နယ်များကို ဖတ်ရန် Telethon ကို အသုံးပြုပါ။",
                "permalink": "https://t.me/tme/1",
                "published_at": now - timedelta(hours=3),
            },
        ]
        for d in demo:
            db.add(Post(**d))
        db.commit()


_scheduler = None


def start_scheduler(app) -> BackgroundScheduler:
    """
    Start the APScheduler background scheduler if it isn't already running.
    The scheduler runs `_scrape_once` every `SCHEDULER_MINUTES` minutes.

    Args:
        app: The Flask application instance.

    Returns:
        The started BackgroundScheduler instance.
    """
    global _scheduler
    if _scheduler:
        return _scheduler
    _scheduler = BackgroundScheduler(daemon=True)

    def job():
        _scrape_once(app)

    minutes = app.config.get("SCHEDULER_MINUTES", 5)  # Default to 5 minutes
    # Ensure only one instance runs at a time; coalesce missed runs.
    _scheduler.add_job(
        job,
        "interval",
        minutes=minutes,
        id="scrape_job",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    _scheduler.start()
    app.logger.info(f"Scheduler started with {minutes} minute interval")
    return _scheduler