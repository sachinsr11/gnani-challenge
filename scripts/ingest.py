"""Ingest synthetic data into SQLite: transcribe calls with Prisma, add messages.

Calls are transcribed with Prisma v3.0 Batch STT on the stereo recording
(multi_channel: agent = channel 1 / left, customer = channel 2 / right) in
codemix format, which keeps English insurance terms in Latin script. Every
line and message gets a Roman (Tanglish) view and an English view.

Usage: .venv/Scripts/python -m scripts.ingest
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta

from app import db, gnani, llm
from app.config import AUDIO_DIR, DATA_DIR
from app.normalize import to_roman

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

STT_OPTS = dict(model="prisma-v3.0", multi_channel=True, format="codemix")
STT_LANG = "ta-IN,en-IN"
CHANNEL_SPEAKER = {1: "agent", 2: "customer", "1": "agent", "2": "customer"}


def parse_date(s: str) -> datetime:
    return datetime.strptime(s.strip()[:16], "%Y-%m-%d %H:%M")


def main() -> None:
    data = json.loads((DATA_DIR / "synthetic.json").read_text(encoding="utf-8"))
    db.reset()
    stats = {"calls": 0, "call_lines": 0, "messages": 0}

    for cust in data["customers"]:
        cid = cust["customer_id"]
        rows: list[dict] = []
        call_rows: list[tuple] = []

        for call in cust.get("calls", []):
            stereo = AUDIO_DIR / "calls" / f"{call['call_id']}.wav"
            res = gnani.stt_batch(stereo, STT_LANG, **STT_OPTS)
            started = parse_date(call["date"])
            segs = res["segments"]
            duration = max((s["end"] for s in segs), default=0.0)
            call_rows.append((call["call_id"], cid, started.isoformat(sep=" "), duration, f"calls/{call['call_id']}.mix.wav"))
            for i, s in enumerate(segs):
                text = (s.get("text") or "").strip()
                if not text:
                    continue
                rows.append({
                    "item_id": f"{call['call_id']}-L{i:02d}",
                    "kind": "call_line",
                    "ts": (started + timedelta(seconds=s["start"])).isoformat(sep=" "),
                    "speaker": CHANNEL_SPEAKER.get(s.get("speaker"), str(s.get("speaker"))),
                    "text_raw": text,
                    "call_id": call["call_id"],
                    "start_s": s["start"],
                    "end_s": s["end"],
                })
            stats["calls"] += 1
            logging.info("%s: %d segments", call["call_id"], len(segs))

        for m in cust.get("messages", []):
            rows.append({
                "item_id": m["msg_id"],
                "kind": m["channel"] if m["channel"] in ("sms", "whatsapp") else "sms",
                "ts": parse_date(m["date"]).isoformat(sep=" "),
                "speaker": m.get("direction", "in"),
                "text_raw": m["text"].strip(),
                "call_id": None, "start_s": None, "end_s": None,
            })

        english = llm.translate_to_english([r["text_raw"] for r in rows])
        for r, en in zip(rows, english):
            r["text_roman"] = to_roman(r["text_raw"])
            r["text_en"] = en
            r["customer_id"] = cid

        with db.connect() as con:
            con.execute(
                "INSERT INTO customers VALUES (?,?,?,?,?,?,?)",
                (cid, cust["name"], cust["phone"], cust["policy"], cust["claim_id"], cust["hospital"], cust["issue"]),
            )
            con.executemany("INSERT INTO calls VALUES (?,?,?,?,?)", call_rows)
            con.executemany(
                "INSERT INTO items (item_id, customer_id, kind, ts, speaker, text_raw, text_roman, text_en, call_id, start_s, end_s) "
                "VALUES (:item_id, :customer_id, :kind, :ts, :speaker, :text_raw, :text_roman, :text_en, :call_id, :start_s, :end_s)",
                rows,
            )
        stats["call_lines"] += sum(r["kind"] == "call_line" for r in rows)
        stats["messages"] += sum(r["kind"] != "call_line" for r in rows)

    logging.info("ingest done: %s", stats)


if __name__ == "__main__":
    main()
