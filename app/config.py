import os
import json
from dataclasses import dataclass
from pathlib import Path

# Path to the JSON configuration file used by the app. This lives in the
# instance/ directory next to the project root so it can be excluded from
# version control and can safely contain secrets.
CONFIG_PATH = Path(__file__).resolve().parents[1] / "instance" / "config.json"

# Attempt to load a configuration file from the instance directory. All keys
# from the JSON file are exposed as environment variables unless they are
# already defined in the real environment. This keeps .env / process env as
# the highest priority.
if CONFIG_PATH.exists():
    try:
        cfg_data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        for key, value in cfg_data.items():
            # Only set the value if it has not been provided via the actual
            # environment; this preserves the ability to override via
            # process env vars.
            os.environ.setdefault(str(key), str(value))
    except Exception:
        # If the config file is malformed the app will continue using defaults
        # or real environment variables.
        pass


def getenv_bool(key: str, default: bool = False) -> bool:
    value = os.getenv(key)
    if value is None:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


def update_config_file(updates: dict) -> None:
    """
    Merge a dictionary of updates into instance/config.json.

    Keys with value None are removed from the file. All other keys are stored
    using their string representation. This helper is used by the admin UI to
    persist configuration changes made through the browser.
    """
    data: dict = {}
    if CONFIG_PATH.exists():
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    for key, value in updates.items():
        if value is None:
            data.pop(key, None)
        else:
            data[key] = value
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


@dataclass
class Settings:
    """
    Centralised configuration for the application.

    Values are resolved from environment variables, optionally overridden via
    the `instance/config.json` file loaded above. Defaults are selected to
    provide sensible behaviour for a local development setup.
    """

    # Flask secret key
    APP_SECRET_KEY: str = os.getenv("APP_SECRET_KEY", "dev-secret")

    # --- Admin / security -------------------------------------------------
    ADMIN_USERNAME: str = os.getenv("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD: str = os.getenv("ADMIN_PASSWORD", "change-me")

    # --- Translation settings ---------------------------------------------
    # Which translation provider to use. Use "openai" to enable automatic
    # translation via the OpenAI API. Use "noop" to disable translation.
    TRANSLATION_PROVIDER: str = os.getenv("TRANSLATION_PROVIDER", "openai")
    # The target language for translations. Default to Burmese as requested by
    # the original user. This can be overridden via the TARGET_LANG
    # environment variable.
    TARGET_LANG: str = os.getenv("TARGET_LANG", "burmese")
    SOURCE_LANG: str = os.getenv("SOURCE_LANG", "burmese")

    # OpenAI credentials
    OPENAI_API_KEY: str | None = os.getenv("OPENAI_API_KEY") or None
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    # --- Scheduler --------------------------------------------------------
    # Scheduler interval in minutes. Default to 5 minutes to run scraping
    # regularly.
    SCHEDULER_MINUTES: int = int(os.getenv("SCHEDULER_MINUTES", "5"))

    # --- HTTP / scraping headers -----------------------------------------
    USER_AGENT: str = os.getenv(
        "USER_AGENT",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36",
    )
    FACEBOOK_ACCEPT_LANGUAGE: str = os.getenv(
        "FACEBOOK_ACCEPT_LANGUAGE", "en-US,en;q=0.9"
    )
    FACEBOOK_COOKIE_STRING: str = os.getenv("FACEBOOK_COOKIE_STRING", "")

    # Optional login credentials for Facebook scraping if required
    FACEBOOK_EMAIL: str = os.getenv("FACEBOOK_EMAIL", "")
    FACEBOOK_PASSWORD: str = os.getenv("FACEBOOK_PASSWORD", "")

    # Telegram API credentials for Telethon
    TELEGRAM_API_ID: str | None = os.getenv("TELEGRAM_API_ID") or None
    TELEGRAM_API_HASH: str | None = os.getenv("TELEGRAM_API_HASH") or None
    TELEGRAM_SESSION: str | None = os.getenv("TELEGRAM_SESSION") or None

    # Optional path to the Telegram scraper state.json file used by the
    # standalone optimised Telegram scraper script. The admin UI uses this
    # to edit channels and media scraping settings.
    TELEGRAM_STATE_FILE: str = os.getenv(
        "TELEGRAM_STATE_FILE", str(Path(__file__).resolve().parents[1] / "state.json")
    )

    # Database connection string. Default to an SQLite DB stored in the
    # instance directory. You can override this via the DB_URL environment
    # variable.
    DB_URL: str = os.getenv("DB_URL", "sqlite:///instance/app.db")

    # Playwright / Selenium settings
    SELENIUM_HEADLESS: bool = getenv_bool("SELENIUM_HEADLESS", True)
    SELENIUM_TIMEOUT: int = int(os.getenv("SELENIUM_TIMEOUT", "30"))

    # --- Email / SMTP settings (optional, used for future email digests) ---
    SMTP_HOST: str = os.getenv("SMTP_HOST", "")
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USERNAME: str = os.getenv("SMTP_USERNAME", "")
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "")
    SMTP_USE_TLS: bool = getenv_bool("SMTP_USE_TLS", True)
    EMAIL_FROM: str = os.getenv("EMAIL_FROM", "")


settings = Settings()
