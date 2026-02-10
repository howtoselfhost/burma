from __future__ import annotations
"""
Telegram scraping module.

This module defines a unified interface for scraping Telegram channels
using the Telethon client.  The primary entry point `fetch_posts`
returns a list of dictionaries containing the post title, body,
permalink, published datetime, and an optional image URL (None for
Telegram, since images are not extracted by this scraper).

If Telethon is not installed or credentials are not provided in the
configuration, the scraper returns an empty list and logs an
informational message.
"""


from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

from ..config import settings

try:
    from telethon.sync import TelegramClient  # type: ignore
except ImportError:
    TelegramClient = None  # type: ignore


@dataclass
class TgPost:
    title: str
    text: str
    permalink: str
    published_at: datetime


def _fetch(channel: str, limit: int) -> List[TgPost]:
    """
    Internal helper to retrieve messages from a Telegram channel via
    Telethon.  Returns a list of TgPost dataclasses.  If Telethon is
    unavailable or credentials are missing, an empty list is returned.
    """
    if not (settings.TELEGRAM_API_ID and settings.TELEGRAM_API_HASH):
        print("Telegram credentials not configured")
        return []
    if TelegramClient is None:
        print("Telethon not installed")
        return []
    try:
        with TelegramClient('session_name', int(settings.TELEGRAM_API_ID), settings.TELEGRAM_API_HASH) as client:
            entity = client.get_entity(channel)
            messages = client.get_messages(entity, limit=limit)
            posts: List[TgPost] = []
            for message in messages:
                # Skip empty messages (e.g. media only)
                if not message.message:
                    continue
                text = message.message.strip()
                title = text.split('\n')[0][:120]
                # Build a permalink.  For public channels the permalink is
                # of the form https://t.me/<channel>/<id>; for groups
                # (where peer_id has channel_id) use /c/<channel_id>/id
                try:
                    if hasattr(message.peer_id, 'channel_id'):
                        permalink = f"https://t.me/c/{message.peer_id.channel_id}/{message.id}"
                    else:
                        permalink = f"https://t.me/{channel}/{message.id}"
                except Exception:
                    permalink = f"https://t.me/{channel}/{message.id}"
                dt = message.date
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                posts.append(TgPost(title=title, text=text, permalink=permalink, published_at=dt))
            return posts
    except Exception as e:
        print(f"Telegram error: {e}")
        return []


def fetch_posts(channel: str, limit: int = 5) -> List[dict]:
    """
    Public entry point for scraping a Telegram channel.  Returns a
    list of dictionaries in the unified schema used by the scheduler
    and API.  Telegram posts do not currently include images, so
    `image_url` is always None.

    Args:
        channel: The channel username or invite link to scrape.
        limit: Maximum number of messages to return.

    Returns:
        A list of dictionaries with keys: `title`, `text`,
        `image_url` (always None), `permalink`, and `published_at`.
    """
    tg_posts = _fetch(channel, limit)
    results: List[dict] = []
    for p in tg_posts:
        if len(results) >= limit:
            break
        results.append({
            "title": p.title,
            "text": p.text,
            "image_url": None,
            "permalink": p.permalink,
            "published_at": p.published_at,
        })
    return results