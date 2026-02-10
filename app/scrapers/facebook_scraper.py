"""
Facebook Playwright scraper (library version)
============================================

This module defines a Playwright-based scraper for Facebook pages.  It
exposes only a programmatic API (`fetch_posts`) so it can be imported
and used by the web application.  There is **no** command-line
interface here – if you want to test manually, call `fetch_posts()`
from a Python shell.

The scraper navigates to a Facebook page using the supplied cookie
string, scrolls the feed incrementally, clicks "See more" buttons to
reveal full post bodies, and extracts information using BeautifulSoup.
Raw posts are normalised into a standard structure via `_normalise_post`.

IMPORTANT FIX: Added proper resource cleanup to prevent browser instances
from accumulating and causing blocking.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple
import logging

from bs4 import BeautifulSoup  # type: ignore
from playwright.async_api import async_playwright, Browser, Page, BrowserContext


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------


def parse_cookie_string(cookie_string: str, domain: str = ".facebook.com") -> List[Dict[str, str]]:
    """
    Parse a semicolon-separated cookie string into a list of cookie dictionaries.
    Playwright expects a list of cookie objects with keys: `name`, `value`,
    `domain`, and `path`.  Segments without an equals sign are skipped.
    """
    cookies: List[Dict[str, str]] = []
    for segment in cookie_string.split(";"):
        segment = segment.strip()
        if not segment or "=" not in segment:
            continue
        name, value = segment.split("=", 1)
        cookies.append(
            {
                "name": name.strip(),
                "value": value.strip(),
                "domain": domain,
                "path": "/",
            }
        )
    return cookies


async def create_page_with_cookies(cookie_string: str, headless: bool) -> Tuple[Page, BrowserContext, Browser, object]:
    """
    Create a Playwright page with stealth settings and cookies applied.
    Returns the Page, Context, Browser, and Playwright instance for proper cleanup.
    """
    cookies = parse_cookie_string(cookie_string)
    pw = await async_playwright().start()
    browser: Browser = await pw.chromium.launch(
        headless=headless,
        args=[
            "--disable-blink-features=AutomationControlled",
            "--disable-dev-shm-usage",
            "--disable-gpu",
            "--no-sandbox",
            "--disable-setuid-sandbox",
            "--single-process",  # Reduce resource usage
        ],
    )
    user_agent = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/119.0.0.0 Safari/537.36"
    )
    context = await browser.new_context(
        user_agent=user_agent,
        viewport={"width": 1200, "height": 800},
        locale="en-US",
        timezone_id="Europe/Bucharest",
    )
    # Remove webdriver flag to reduce detection
    await context.add_init_script(
        "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
    )
    await context.add_cookies(cookies)
    page = await context.new_page()
    return page, context, browser, pw


async def click_see_more_buttons(page: Page) -> None:
    """Click all visible “See more” buttons to expand truncated posts."""
    while True:
        buttons = page.locator("div[role='button']:has-text('See more')")
        count = await buttons.count()
        if count == 0:
            break
        for idx in range(count):
            try:
                await buttons.nth(idx).click()
                await page.wait_for_timeout(300)
            except Exception:
                pass
        await page.wait_for_timeout(500)


# --- Alt-text / permalink helpers ------------------------------------------


AUTO_ALT_PREFIXES = (
    "may be an image of",
    "image may contain",
    "no photo description available",
    "no description available",
)


def _clean_image_alt(alt: Optional[str]) -> Optional[str]:
    """
    Remove Facebook's AI-generated accessibility descriptions such as
    “May be an image of …”.
    """
    if not alt:
        return None
    text = alt.strip()
    lower = text.lower()
    if any(lower.startswith(prefix) for prefix in AUTO_ALT_PREFIXES):
        return None
    return text or None


def _normalise_facebook_url(url: Optional[str], page_url: str) -> str:
    """
    Ensure we always return a fully qualified URL for the post permalink.
    """
    if not url:
        return page_url
    url = url.strip()
    if url.startswith("http://") or url.startswith("https://"):
        return url
    if url.startswith("/"):
        return "https://www.facebook.com" + url
    if url.startswith("facebook.com"):
        return "https://" + url
    if url.startswith("?"):
        return "https://www.facebook.com" + url
    return url


# ---------------------------------------------------------------------------
# HTML extraction
# ---------------------------------------------------------------------------


def extract_posts_from_html(html: str) -> List[Dict[str, Optional[str]]]:
    """
    Parse the raw page HTML and extract information about each post.
    """
    soup = BeautifulSoup(html, "html.parser")
    posts_data: List[Dict[str, Optional[str]]] = []
    posts = soup.find_all("div", {"class": "x1n2onr6 x1ja2u2z"})
    for post in posts:
        try:
            message_elements = post.find_all("div", {"data-ad-preview": "message"})
            post_text = " ".join([msg.get_text(strip=True) for msg in message_elements])

            likes_element = post.select_one(
                "span.xt0b8zv.x1jx94hy.xrbpyxo.xl423tq > span > span"
            )
            likes = likes_element.get_text(strip=True) if likes_element else None
            comments_element = post.select(
                "div > div > span > div > div > div > span > span.html-span "
            )
            comments = comments_element[0].text if comments_element else None
            shares_element = post.select(
                "div > div > span > div > div > div > span > span.html-span "
            )
            shares = shares_element[1].text if shares_element else None

            post_time = None
            import re

            for span in post.find_all("span"):
                text = "".join(span.stripped_strings)
                if re.match(r"^\d+[hm]$", text):
                    post_time = text
                    break

            preview_title: Optional[str] = None
            preview_url: Optional[str] = None
            preview_image: Optional[str] = None

            image_container = post.find("div", attrs={"data-ad-rendering-role": "image"})
            if image_container:
                anchor = image_container.find("a", href=True)
                img = image_container.find("img")
                if img:
                    alt_clean = _clean_image_alt(img.get("alt"))
                    if alt_clean:
                        preview_title = alt_clean
                    preview_image = img.get("src") or preview_image
                if anchor:
                    preview_url = anchor.get("href") or preview_url

            if not preview_image:
                fallback_img = post.find("img")
                if fallback_img:
                    preview_image = fallback_img.get("src")
                    alt_clean = _clean_image_alt(fallback_img.get("alt"))
                    if alt_clean and not preview_title:
                        preview_title = alt_clean

            post_link = None
            for a_tag in post.find_all("a", href=True):
                href = a_tag.get("href") or ""
                if "/posts/" in href or "story_fbid" in href or "permalink.php" in href:
                    post_link = href
                    break

            posts_data.append(
                {
                    "text": post_text,
                    "likes": likes,
                    "comments": comments,
                    "shares": shares,
                    "time": post_time,
                    "preview_title": preview_title,
                    "preview_url": preview_url,
                    "preview_image": preview_image,
                    "post_link": post_link,
                }
            )
        except Exception:
            continue
    return posts_data


def remove_duplicate_posts(posts: List[Dict[str, Optional[str]]]) -> List[Dict[str, Optional[str]]]:
    """
    Remove duplicate posts by comparing their main content.
    """
    seen = set()
    unique_posts: List[Dict[str, Optional[str]]] = []
    for post in posts:
        text = (post.get("text") or "").strip()
        link = (post.get("post_link") or post.get("preview_url") or "").strip()
        key = (text, link)
        if key in seen:
            continue
        seen.add(key)
        unique_posts.append(post)
    return unique_posts


# ---------------------------------------------------------------------------
# Core Playwright scraping
# ---------------------------------------------------------------------------


async def scrape_facebook_posts(
    profile_url: str,
    cookie_string: str,
    max_posts: int,
    headless: bool,
    scroll_step: int = 600,
    scroll_delay: float = 2.0,
) -> List[Dict[str, Optional[str]]]:
    """
    The core scraping coroutine. Opens the given Facebook page, scrolls the
    feed, extracts posts, and returns up to `max_posts` raw post dicts.
    """
    page, context, browser, pw = None, None, None, None
    try:
        page, context, browser, pw = await create_page_with_cookies(cookie_string, headless)

        await page.goto(profile_url, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(5000)
        await click_see_more_buttons(page)
        collected: List[Dict[str, Optional[str]]] = []
        while len(collected) < max_posts:
            html = await page.content()
            new_posts = extract_posts_from_html(html)
            collected.extend(new_posts)
            collected = remove_duplicate_posts(collected)
            if len(collected) >= max_posts:
                break
            await page.evaluate(f"window.scrollBy(0, {scroll_step});")
            await page.wait_for_timeout(int(scroll_delay * 1000))
            await click_see_more_buttons(page)
        return collected[:max_posts]
    except Exception as e:
        logging.error(f"Facebook scraping error for {profile_url}: {e}")
        return []
    finally:
        if page:
            try:
                await page.close()
            except Exception:
                pass
        if context:
            try:
                await context.close()
            except Exception:
                pass
        if browser:
            try:
                await browser.close()
            except Exception:
                pass
        if pw:
            try:
                await pw.stop()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Normalisation into unified schema
# ---------------------------------------------------------------------------


def _convert_relative_time(rel: Optional[str]) -> datetime:
    """
    Convert a relative time string (e.g. "5h", "30m") into a timezone-aware
    datetime.
    """
    now = datetime.now(timezone.utc)
    if not rel:
        return now
    try:
        if rel.endswith("h"):
            hours = int(rel[:-1])
            return now - timedelta(hours=hours)
        if rel.endswith("m"):
            minutes = int(rel[:-1])
            return now - timedelta(minutes=minutes)
    except Exception:
        pass
    return now


def _is_empty_normalised_post(post: Dict[str, object]) -> bool:
    """
    Consider a post empty if it has no text, no meaningful title, and no image.
    """
    text = str(post.get("text") or "").strip()
    title = str(post.get("title") or "").strip()
    image_url = post.get("image_url")
    if not text and (not title or title.lower() == "post") and not image_url:
        return True
    return False


def _normalise_post(raw: Dict[str, Optional[str]], page_url: str) -> Dict[str, object]:
    """
    Convert a raw post dictionary into the unified schema.
    """
    text = (raw.get("text") or "").strip()

    preview_title_raw = raw.get("preview_title")
    preview_title = _clean_image_alt(preview_title_raw) if preview_title_raw else None

    first_line_from_text = ""
    if text:
        first_line_from_text = text.split("\n")[0].strip()

    title_candidate = first_line_from_text or (preview_title or "")
    title = (title_candidate or "Post").strip()[:120]

    image_url = raw.get("preview_image")
    permalink_raw = raw.get("post_link") or raw.get("preview_url") or page_url
    permalink = _normalise_facebook_url(permalink_raw, page_url)
    published_at = _convert_relative_time(raw.get("time"))

    return {
        "title": title,
        "text": text,
        "image_url": image_url,
        "permalink": permalink,
        "published_at": published_at,
    }


# ---------------------------------------------------------------------------
# Public API (synchronous wrapper)
# ---------------------------------------------------------------------------


def fetch_posts(page_url: str, limit: int = 5, headless: bool | None = None) -> List[Dict[str, object]]:
    """
    Synchronous wrapper around the asynchronous scraper.

    IMPORTANT CHANGE:
        The previous implementation used a *global* rate limiter shared
        across all Facebook sources. When many sources were configured
        this caused scrape cycles to take longer than the scheduler
        interval, producing APScheduler warnings such as:

            "maximum number of running instances reached (1)"

        This version removes the global sleep-based throttling so that
        multiple sources can be scraped in parallel by the scheduler.
        Any external rate limiting should be implemented at a higher
        level if required.
    """
    from ..config import settings  # lazy import to avoid circular deps

    cookie_string = settings.FACEBOOK_COOKIE_STRING or ""
    if not cookie_string:
        raise ValueError(
            "FACEBOOK_COOKIE_STRING is empty set a valid cookie in instance/config.json"
        )
    if headless is None:
        headless = settings.SELENIUM_HEADLESS

    async def _run() -> List[Dict[str, Optional[str]]]:
        return await scrape_facebook_posts(
            profile_url=page_url,
            cookie_string=cookie_string,
            max_posts=limit,
            headless=headless,
        )

    try:
        raw_posts = asyncio.run(_run())
    except RuntimeError:
        # If already inside an event loop, create a dedicated loop.
        loop = asyncio.new_event_loop()
        raw_posts = loop.run_until_complete(_run())
        loop.close()
    except Exception as e:
        logging.error(f"Failed to scrape Facebook page {page_url}: {e}")
        return []

    normalised: List[Dict[str, object]] = []
    seen_keys: set[tuple[str, str, str]] = set()

    for rp in raw_posts:
        if len(normalised) >= limit:
            break
        post = _normalise_post(rp, page_url)
        if _is_empty_normalised_post(post):
            continue

        key = (
            str(post.get("title") or "").strip(),
            str(post.get("text") or "").strip(),
            str(post.get("permalink") or "").strip(),
        )
        if key in seen_keys:
            continue
        seen_keys.add(key)

        normalised.append(post)

    return normalised
