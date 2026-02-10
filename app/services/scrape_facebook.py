"""
Wrapper for Facebook scraping.

This module provides a backwards‑compatible API for the webapp.  It simply
re‑exports the unified `fetch_posts` function from
`app.scrapers.facebook_scraper`.  You can import either
`fetch_posts` or the old `fetch_facebook_feed` name.
"""
from __future__ import annotations

from ..scrapers.facebook_scraper import fetch_posts

def fetch_facebook_feed(page_url: str, limit: int = 10):
    """Alias maintained for compatibility with older code."""
    return fetch_posts(page_url, limit=limit)

__all__ = ["fetch_posts", "fetch_facebook_feed"]
