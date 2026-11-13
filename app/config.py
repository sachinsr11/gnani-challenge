"""Central configuration: paths and API keys loaded from .env."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data"
CACHE_DIR = DATA_DIR / "cache"
AUDIO_DIR = DATA_DIR / "audio"
DB_PATH = DATA_DIR / "thedu.db"

for _d in (DATA_DIR, CACHE_DIR, AUDIO_DIR):
    _d.mkdir(parents=True, exist_ok=True)

GNANI_API_KEY = os.getenv("GNANI_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
GEMINI_FALLBACK_MODEL = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
LLM_ORDER = [x.strip() for x in os.getenv("LLM_ORDER", "groq,gemini").split(",") if x.strip()]
