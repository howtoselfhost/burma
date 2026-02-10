import sys
from typing import List

import requests
import feedparser


# Edit this list as needed
FEEDS: List[str] = [
    "https://www.digi24.ro/rss",              # external test feed
    "http://localhost:7777/rss/all",          # combined feed
    "http://localhost:7777/rss/original",     # original-only
    "http://localhost:7777/rss/translated",   # translated-only
]


def fetch_raw(url: str) -> bytes:
    print(f"\n=== Fetching {url} ===")
    resp = requests.get(url, timeout=20)
    print(f"HTTP status: {resp.status_code}")
    resp.raise_for_status()
    # Use raw bytes so we completely control the decoding
    content = resp.content
    try:
        # Just to show what encoding the server claims
        print(f"Server encoding: {resp.encoding}")
    except Exception:
        pass
    return content


def inspect_entry(entry, index: int):
    title = entry.get("title", "").strip()
    published = entry.get("published", entry.get("updated", ""))
    summary = entry.get("summary", "")
    content_blocks = entry.get("content", [])

    text_preview = summary
    if not text_preview and content_blocks:
        text_preview = content_blocks[0].get("value", "") or ""

    text_preview = text_preview.strip()

    # Shorten for console
    max_len = 300
    if len(text_preview) > max_len:
        text_preview = text_preview[:max_len] + "..."

    non_ascii_count = sum(1 for ch in text_preview if ord(ch) > 127)

    print(f"\n--- Entry #{index + 1} ---")
    print(f"Title      : {title}")
    if published:
        print(f"Published  : {published}")
    print(f"Preview    : {text_preview}")
    print(f"Non-ASCII  : {non_ascii_count} characters detected")

    # Check for our markers
    markers = ["Original text", "Translated text", "--- TRANSLATION ---"]
    for m in markers:
        if m in text_preview:
            print(f"Marker     : found '{m}' in preview")


def inspect_feed(url: str):
    try:
        raw = fetch_raw(url)
    except Exception as e:
        print(f"!! Failed to fetch feed: {e}")
        return

    try:
        # Decode as UTF-8 explicitly – if this fails, you'll see it here.
        xml_text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        print(f"!! UTF-8 decode error: {e}")
        return

    print(f"First 200 raw chars:\n{xml_text[:200]!r}\n")

    feed = feedparser.parse(xml_text)

    if feed.bozo:
        print(f"!! feedparser reported a problem: {feed.bozo_exception}")
    print(f"Feed title : {feed.feed.get('title', '').strip()}")
    print(f"Total items: {len(feed.entries)}")

    # Inspect the first few entries
    for i, entry in enumerate(feed.entries[:5]):
        inspect_entry(entry, i)


def main():
    if len(sys.argv) > 1:
        # Allow passing custom URLs on the command line
        urls = sys.argv[1:]
    else:
        urls = FEEDS

    for url in urls:
        inspect_feed(url)


if __name__ == "__main__":
    main()
