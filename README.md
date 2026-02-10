# Social Scraper UI (Flask + APScheduler)

A small Flask app that periodically fetches social posts (Facebook via cookie header,
Telegram via Telethon if configured), stores them in SQLite, and serves a clean UI with
light-gray theme, purple accents, and subtle animations. It also exposes an RSS feed.

## Quickstart

1) Create and activate a virtualenv:
```bash
python -m venv .venv
source .venv/bin/activate  # (Windows) .venv\Scripts\activate
```

2) Install dependencies:
```bash
pip install -r requirements.txt
```

3) Configure environment (copy `.env.example` to `.env` and edit as needed):
```bash
cp .env.example .env
```

4) (Optional) Edit `sources.json` to set which sources you want to poll.

5) Run the app:
```bash
python run.py
```
The scheduler runs every `SCHEDULER_MINUTES`. UI at http://127.0.0.1:7777

### Notes
- Facebook scraping relies on providing a valid **FACEBOOK_COOKIE_STRING** (one line cookie string)
  and **USER_AGENT**/**FACEBOOK_ACCEPT_LANGUAGE** headers. This approach may break if Facebook
  changes its markup, or if cookies expire.
- Telegram scraping uses Telethon if your `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, and
  `TELEGRAM_SESSION` are present. Otherwise it's skipped.
- A demo seeding step creates a few example posts on first run so the UI looks alive immediately.

## Commands
- `python run.py`  – start Flask + background scheduler
- `python run.py --once` – run one scraping cycle then start the server
- `python run.py --seed` – force re-seeding demo posts

## RSS
- Unified feed: `/feed/all`
- Platform-only feeds: `/feed/<platform>` e.g. `/feed/facebook`

## Environment variables (see .env.example)
- `APP_SECRET_KEY` – Flask secret key
- `TRANSLATION_PROVIDER` – set to `noop` (placeholder for future translation)
- `TARGET_LANG` – default `en`
- `OPENAI_API_KEY`, `OPENAI_MODEL` – not used here; reserved for future NLP/summary
- `SCHEDULER_MINUTES` – scraping cadence
- `USER_AGENT`, `FACEBOOK_ACCEPT_LANGUAGE`, `FACEBOOK_COOKIE_STRING` – headers/cookies for Facebook
- `FACEBOOK_EMAIL`, `FACEBOOK_PASSWORD` – not used in code; present only as placeholders
- `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, `TELEGRAM_SESSION` – for Telethon

## Legal & Ethics
- Respect each platform’s Terms of Service and robots directives. Use this responsibly for content
  you are authorized to access.
