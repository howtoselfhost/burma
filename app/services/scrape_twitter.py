"""
Wrapper for Twitter scraping.

The unified scraper implementation resides in
`app.scrapers.twitter_scraper.fetch_posts`.  This module provides
backwards compatibility by exposing both `fetch_posts` and the
legacy name `fetch_twitter_feed`.  It simply delegates to the
underlying implementation.
"""
from __future__ import annotations

# Import the unified scraper
from ..scrapers.twitter_scraper import fetch_posts


def fetch_twitter_feed(handle: str, limit: int = 10):
    """
    Backwards‑compatible alias for fetch_posts.  Accepts the same
    arguments and returns the same result.  Prefer importing
    `fetch_posts` directly from `app.scrapers.twitter_scraper` for
    new code.
    """
    return fetch_posts(handle, limit=limit)


__all__ = ["fetch_posts", "fetch_twitter_feed"]