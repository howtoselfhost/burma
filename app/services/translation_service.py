import json
from typing import Optional

import requests

from ..config import settings


def translate_text(text: str, target_lang: Optional[str] = None) -> str:
    """
    Translate text using the OpenAI Chat Completions API.

    This function now works *both ways* between two languages:

    - settings.SOURCE_LANG  (defaults to Burmese)
    - settings.TARGET_LANG  (defaults to English, or whatever you configure)

    Behaviour:

    * If the input text is mostly in SOURCE_LANG, it is translated into TARGET_LANG.
    * If the input text is mostly in TARGET_LANG, it is translated into SOURCE_LANG.
    * If something goes wrong or translation is disabled, the original text is returned.

    This satisfies:
    - Burmese source  -> English translation
    - English source  -> Burmese translation
    when SOURCE_LANG and TARGET_LANG are set appropriately.
    """
    # Short-circuit on empty text
    if not text:
        return text

    # If translation is disabled or no API key is provided, skip translation
    if settings.TRANSLATION_PROVIDER != "openai" or not settings.OPENAI_API_KEY:
        return text

    # Determine language pair.
    # SOURCE_LANG and TARGET_LANG come from config / instance/config.json.
    # Default sensibly to Burmese <-> English.
    lang_a = (settings.SOURCE_LANG or "Burmese").strip()
    # `target_lang` arg is still accepted but optional; falls back to configured TARGET_LANG or English.
    lang_b = (target_lang or settings.TARGET_LANG or "English").strip()

    # If both are accidentally configured to the same value, fall back to Burmese/English.
    if lang_a.lower() == lang_b.lower():
        lang_a = "Burmese"
        lang_b = "English"

    # System prompt: explicit bi-directional behaviour.
    system_prompt = (
        "You are a professional translator working only between "
        f"{lang_a} and {lang_b}. "
        "First, silently detect which of these two languages the user text is written in. "
        f"If the text is primarily in {lang_a}, translate it into natural, fluent {lang_b}. "
        f"If the text is primarily in {lang_b}, translate it into natural, fluent {lang_a}. "
        "Always preserve the original meaning and tone. "
        "Do not add explanations, notes, language names, or any extra text. "
        "Return only the translated text."
    )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": text},
    ]

    payload = {
        "model": settings.OPENAI_MODEL,
        "messages": messages,
        "max_tokens": 2048,
        "temperature": 0.3,
    }

    headers = {
        "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }

    try:
        resp = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers=headers,
            data=json.dumps(payload),
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        choice = data.get("choices", [{}])[0]
        content = choice.get("message", {}).get("content")
        if content:
            return content.strip()
    except Exception as e:
        # Log the error but do not propagate it
        print(f"Translation failed: {e}")

    # Fallback: return the original text
    return text
