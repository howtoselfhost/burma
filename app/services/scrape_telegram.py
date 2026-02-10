"""
Wrapper module for Telegram scraping.

Historically this module exposed a `fetch_telegram_channel` function for
scraping Telegram via Telethon.  To unify the scraper interfaces
across platforms, the underlying implementation has moved to
`app.scrapers.telegram_scraper.fetch_posts`.  This module re‑exports
that function under both the old and new names for backwards
compatibility.
"""
from __future__ import annotations

# Re‑export the unified fetch_posts implementation.  Consumers may
# import either `fetch_posts` or the legacy `fetch_telegram_channel`.
from ..scrapers.telegram_scraper import fetch_posts as fetch_posts
from ..scrapers.telegram_scraper import fetch_posts as fetch_telegram_channel

__all__ = ["fetch_posts", "fetch_telegram_channel"]