"""Shared ingest steps, used by scripts/ingest.py (seed data) and the upload API.

transcribe_call -> call_items -> enrich -> insert
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from pathlib import Path

from app import db, gnani, llm
from app.normalize import to_roman

log = logging.getLogger("thedu.ingest")

STT_LANG = "ta-IN,en-IN"
STT_MODEL = "prisma-v3.0"
STT_FORMAT = "codemix"
# Stereo recordings: agent on channel 1 (left), customer on channel 2 (right).
CHANNEL_SPEAKER = {1: "agent", 2: "customer", "1": "agent", "2": "customer"}

ITEM_COLUMNS = (
    "item_id", "customer_id", "kind", "ts", "speaker", "text_raw", "text_roman",
    "text_en", "call_id", "start_s", "end_s", "source",
)


def transcribe_call(path: str | Path, *, stereo: bool) -> dict:
    """Prisma v3.0 batch STT. Stereo: channels give speakers; mono: diarise 2 speakers."""
    opts = {"model": STT_MODEL, "format": STT_FORMAT}
    opts.update({"multi_channel": True} if stereo else {"speakers": 2})
    return gnani.stt_batch(path, STT_LANG, **opts)


def speaker_map(segments: list[dict], *, stereo: bool) -> dict:
    """Map Prisma speaker ids to agent/customer.

    Stereo: by channel. Mono (diarised): the first speaker heard is the agent,
    because calls open with the agent's greeting. That is an assumption, and the
    UI labels mono calls as "speaker labels estimated".
    """
    if stereo:
        return CHANNEL_SPEAKER
    order = [s.get("speaker") for s in sorted(segments, key=lambda s: s["start"]) if s.get("speaker") is not None]
    first = order[0] if order else None
    return {sp: ("agent" if sp == first else "customer") for sp in dict.fromkeys(order)}


def call_items(segments: list[dict], call_id: str, customer_id: str, started: datetime, speakers: dict) -> list[dict]:
    """Turn transcript segments into timeline rows (one per non-empty segment)."""
    rows = []
    for i, s in enumerate(segments):
        text = (s.get("text") or "").strip()
        if not text:
            continue
        rows.append({
            "item_id": f"{call_id}-L{i:02d}",
            "customer_id": customer_id,
            "kind": "call_line",
            "ts": (started + timedelta(seconds=s["start"])).isoformat(sep=" "),
            "speaker": speakers.get(s.get("speaker"), str(s.get("speaker"))),
            "text_raw": text,
            "call_id": call_id,
            "start_s": s["start"],
            "end_s": s["end"],
        })
    return rows


def message_item(item_id: str, customer_id: str, channel: str, direction: str, ts: datetime, text: str) -> dict:
    return {
        "item_id": item_id,
        "customer_id": customer_id,
        "kind": channel if channel in ("sms", "whatsapp") else "sms",
        "ts": ts.isoformat(sep=" "),
        "speaker": direction if direction in ("in", "out") else "in",
        "text_raw": text.strip(),
        "call_id": None, "start_s": None, "end_s": None,
    }


def enrich(rows: list[dict], *, strict: bool = False) -> list[dict]:
    """Add Roman and English views. Falls back to the Roman view if translation fails
    (unless strict, used by the seed ingest so the committed data stays complete)."""
    for r in rows:
        r["text_roman"] = to_roman(r["text_raw"])
    try:
        english = llm.translate_to_english([r["text_raw"] for r in rows])
    except Exception as exc:  # noqa: BLE001 - LLM provider errors vary
        if strict:
            raise
        log.warning("translation unavailable, using Roman view as English: %s", exc)
        english = [r["text_roman"] for r in rows]
    for r, en in zip(rows, english):
        r["text_en"] = en
    return rows


def insert(rows: list[dict], call_rows: list[dict] | None = None, *, source: str = "seed") -> None:
    with db.connect() as con:
        for c in call_rows or []:
            con.execute(
                "INSERT INTO calls (call_id, customer_id, started_at, duration, audio_file, source, speakers) "
                "VALUES (?,?,?,?,?,?,?)",
                (c["call_id"], c["customer_id"], c["started_at"], c["duration"], c["audio_file"], source,
                 c.get("speakers", "channel")),
            )
        con.executemany(
            f"INSERT INTO items ({', '.join(ITEM_COLUMNS)}) VALUES ({', '.join(':' + c for c in ITEM_COLUMNS)})",
            [{**r, "source": source} for r in rows],
        )
