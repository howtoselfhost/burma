from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable
import html
from feedgen.feed import FeedGenerator


def build_rss(feed_title: str, items: Iterable[dict]) -> bytes:
    """
    Build an RSS feed from a sequence of post dicts, skipping duplicates.

    Each item should have:
        - title
        - text               (original body text as stored in DB)
        - translated_text    (optional translated body)
        - image_url          (optional)
        - permalink
        - published_at       (datetime)

    The generated RSS entry will always include the *full* original body
    and, when available, the full translated body.

    IMPORTANT:
      - <description> now contains the *full* text (not a 200-character
        preview). This ensures RSS readers that ignore the HTML content
        still see the complete post in both languages when provided.
    """
    fg = FeedGenerator()
    fg.title(feed_title)
    fg.link(href="http://localhost:7777/", rel="self")
    fg.description("Unified social media feed with translations")
    fg.language("en")

    seen = set()
    for it in items:
        title = it.get("title") or "Post"
        link = it.get("permalink")
        key = (title, link)
        if key in seen:
            continue
        seen.add(key)

        fe = fg.add_entry()

        original_title = it.get("title") or ""
        translated_title = it.get("translated_title") or ""

        # Prefer the original title; fall back to translated if needed
        fe.title(original_title or translated_title or "Post")
        if link:
            fe.link(href=link)

        original_text = it.get("text") or ""
        translated_text = it.get("translated_text") or ""

        image_url = it.get("image_url")

        # ---- Build rich HTML body with both languages (when available) ----
        content_html = '<div style="font-family: Arial, sans-serif; padding: 20px;">'

        if original_text:
            content_html += f"""
            <div style="margin-bottom: 20px; border-bottom: 1px solid #eee; padding-bottom: 15px;">
                <h3 style="color: #333; margin-bottom: 10px;">Original text</h3>
                <div style="font-size: 14px; line-height: 1.6; color: #333; white-space: pre-wrap;">
                    {html.escape(original_text)}
                </div>
            </div>
            """

        if translated_text:
            content_html += f"""
            <div style="margin-bottom: 20px;">
                <h3 style="color: #333; margin-bottom: 10px;">Translated text</h3>
                <div style="font-size: 14px; line-height: 1.6; color: #555; white-space: pre-wrap;">
                    {html.escape(translated_text)}
                </div>
            </div>
            """

        if image_url:
            content_html += f"""
            <div style="margin-top: 20px;">
                <img src="{html.escape(image_url)}" alt="Post image"
                     style="max-width: 100%; height: auto; border-radius: 5px;" />
            </div>
            """

        content_html += "</div>"

        # Description: full textual content for readers that show only <description>
        if original_text and translated_text:
            desc_text = f"{original_text}\n\n--- TRANSLATION ---\n\n{translated_text}"
        else:
            desc_text = original_text or translated_text or ""

        fe.description(f"<p>{html.escape(desc_text)}</p>")
        fe.content(content_html, type="html")

        if image_url:
            fe.enclosure(image_url, "0", "image/jpeg")

        fe.guid(link or title, permalink=bool(link))

        dt = it.get("published_at")
        if isinstance(dt, datetime):
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            fe.pubDate(dt)
        else:
            fe.pubDate(datetime.now(timezone.utc))

    # Build the raw RSS string
    rss_xml: bytes = fg.rss_str(pretty=True)

    # Remove unwanted tags from the generated RSS feed
    try:
        import xml.etree.ElementTree as ET

        root = ET.fromstring(rss_xml)
        channel = root.find("channel")
        if channel is not None:
            for tag in ("docs", "generator"):
                elem = channel.find(tag)
                if elem is not None:
                    channel.remove(elem)
        cleaned_xml = ET.tostring(root, encoding="utf-8")
        return b"<?xml version='1.0' encoding='UTF-8'?>\n" + cleaned_xml
    except Exception:
        return rss_xml
