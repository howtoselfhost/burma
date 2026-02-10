from __future__ import annotations
import json
from pathlib import Path
from typing import List, Dict, Any

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
SOURCES_FILE = DATA_DIR / "sources.json"
RECENT_FILE = DATA_DIR / "recent.json"

def load_sources() -> List[Dict[str, Any]]:
    if not SOURCES_FILE.exists():
        return []
    try:
        return json.loads(SOURCES_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []

def save_sources(items: List[Dict[str, Any]]):
    SOURCES_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")

def load_recent(limit: int = 50) -> List[Dict[str, Any]]:
    if not RECENT_FILE.exists():
        return []
    try:
        items = json.loads(RECENT_FILE.read_text(encoding="utf-8"))
        return items[:limit]
    except Exception:
        return []
