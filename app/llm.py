"""LLM helper over Groq and Gemini (order set by LLM_ORDER). Results cached on disk."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from typing import Any

from app.config import (
    CACHE_DIR,
    GEMINI_API_KEY,
    GEMINI_FALLBACK_MODEL,
    GEMINI_MODEL,
    GROQ_API_KEY,
    GROQ_MODEL,
    LLM_ORDER,
)

log = logging.getLogger("thedu.llm")
_CACHE = CACHE_DIR / "llm"
_CACHE.mkdir(parents=True, exist_ok=True)


def _gemini(prompt: str, system: str | None, json_mode: bool, model: str = GEMINI_MODEL) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(
        api_key=GEMINI_API_KEY,
        http_options=types.HttpOptions(timeout=90_000, retry_options=types.HttpRetryOptions(attempts=1)),
    )
    cfg = types.GenerateContentConfig(
        system_instruction=system,
        temperature=0.7,
        response_mime_type="application/json" if json_mode else "text/plain",
    )
    resp = client.models.generate_content(model=model, contents=prompt, config=cfg)
    return resp.text or ""


def _groq(prompt: str, system: str | None, json_mode: bool) -> str:
    from groq import Groq

    client = Groq(api_key=GROQ_API_KEY, timeout=90, max_retries=1)
    msgs = ([{"role": "system", "content": system}] if system else []) + [
        {"role": "user", "content": prompt}
    ]
    kwargs: dict[str, Any] = {"model": GROQ_MODEL, "messages": msgs, "temperature": 0.7}
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    resp = client.chat.completions.create(**kwargs)
    return resp.choices[0].message.content or ""


def generate(prompt: str, *, system: str | None = None, json_mode: bool = False) -> str:
    """Return model text, trying Gemini then Groq, with retries and caching."""
    k = hashlib.sha256(json.dumps([prompt, system, json_mode]).encode()).hexdigest()[:24]
    path = _CACHE / f"{k}.txt"
    if path.exists():
        return path.read_text(encoding="utf-8")
    available = {}
    if GROQ_API_KEY:
        available["groq"] = [("groq", _groq)]
    if GEMINI_API_KEY:
        available["gemini"] = [
            (f"gemini:{m}", lambda p, s, j, m=m: _gemini(p, s, j, m))
            for m in dict.fromkeys([GEMINI_MODEL, GEMINI_FALLBACK_MODEL])
        ]
    providers = [pv for name in LLM_ORDER for pv in available.get(name, [])]
    if not providers:
        raise RuntimeError("Set GEMINI_API_KEY or GROQ_API_KEY in .env")
    last: Exception | None = None
    for name, fn in providers:
        for attempt in range(3):
            try:
                text = fn(prompt, system, json_mode)
                if json_mode:
                    parse_json(text)  # validate before caching
                path.write_text(text, encoding="utf-8")
                return text
            except Exception as exc:  # noqa: BLE001
                last = exc
                log.warning("%s attempt %d failed: %s", name, attempt + 1, str(exc)[:200])
                msg = str(exc)
                if "429" in msg or "rate limit" in msg.lower():
                    time.sleep(35)  # per-minute token quota: wait for the window to reset
                    continue
                if any(t in msg for t in ("503", "504", "UNAVAILABLE", "DEADLINE", "404")):
                    break  # overloaded / missing model: move to next provider now
                time.sleep(3)
    raise RuntimeError(f"All LLM providers failed: {last}")


def parse_json(text: str) -> Any:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    return json.loads(text)


def generate_json(prompt: str, *, system: str | None = None) -> Any:
    return parse_json(generate(prompt, system=system, json_mode=True))


def translate_to_english(lines: list[str]) -> list[str]:
    """Translate Tamil/Tanglish lines to plain English, one-to-one."""
    if not lines:
        return []
    prompt = (
        "Translate each line (Tamil script, Tanglish, or mixed with English) into short, "
        "natural English. Keep claim IDs, numbers and English insurance terms as is. "
        'Return JSON {"en": [...]} with exactly the same number of items, same order.\n\n'
        + json.dumps(lines, ensure_ascii=False)
    )
    out = generate_json(prompt).get("en", [])
    if len(out) != len(lines):
        raise ValueError(f"translation count mismatch {len(out)} != {len(lines)}")
    return [str(x) for x in out]


def case_summary_tamil(timeline_text: str) -> str:
    prompt = (
        "You are helping an insurance claims supervisor. From this customer timeline "
        "(calls and messages), write a 2-3 sentence case summary in simple spoken Tamil "
        "(Tamil script; keep English insurance terms like cashless, claim, discharge "
        "summary in English). State the issue, what is pending, and the next action. "
        "Plain text only.\n\n" + timeline_text
    )
    return generate(prompt).strip()


def expand_query(query: str) -> list[str]:
    """Rewrite a search query as English and as Roman Tanglish (cached).

    Lets an English query reach Tamil lines and a Tamil-script query reach
    English insurance terms ("திருமண சான்று" -> "marriage certificate").
    Returns [] if the LLM is unavailable, so search degrades to lexical only.
    """
    prompt = (
        "A claims-desk supervisor typed this search query (may be Tamil script, Tanglish, "
        "English or mixed):\n" + json.dumps(query, ensure_ascii=False) + "\n\n"
        "Rewrite it two ways, keeping it short (2-8 words), keeping insurance/hospital terms "
        "in English (cashless, approval, claim, discharge summary, bills, room rent...):\n"
        "1. english: plain English.\n"
        "2. tanglish: how a Tamil speaker would type it in Roman letters, mixing English terms.\n"
        'Return JSON {"english": str, "tanglish": str}.'
    )
    try:
        out = generate_json(prompt)
    except Exception as exc:  # noqa: BLE001
        log.warning("query expansion failed: %s", exc)
        return []
    return [str(v) for v in (out.get("english"), out.get("tanglish")) if v]
