"""Ingest synthetic data into SQLite: transcribe calls with Prisma, add messages.

Calls are transcribed with Prisma v3.0 Batch STT on the stereo recording
(multi_channel: agent = channel 1 / left, customer = channel 2 / right) in
codemix format, which keeps English insurance terms in Latin script. Every
line and message gets a Roman (Tanglish) view and an English view.

The same steps (app/ingest_lib.py) power live uploads in the web app.

Usage: .venv/Scripts/python -m scripts.ingest
"""

from __future__ import annotations

import json
import logging
from datetime import datetime

from app import db
from app.config import AUDIO_DIR, DATA_DIR
from app.ingest_lib import call_items, enrich, insert, message_item, speaker_map, transcribe_call

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")


def parse_date(s: str) -> datetime:
    return datetime.strptime(s.strip()[:16], "%Y-%m-%d %H:%M")


def main() -> None:
    data = json.loads((DATA_DIR / "synthetic.json").read_text(encoding="utf-8"))
    db.reset()
    stats = {"calls": 0, "call_lines": 0, "messages": 0}

    for cust in data["customers"]:
        cid = cust["customer_id"]
        rows: list[dict] = []
        call_rows: list[dict] = []

        for call in cust.get("calls", []):
            stereo = AUDIO_DIR / "calls" / f"{call['call_id']}.wav"
            segs = transcribe_call(stereo, stereo=True)["segments"]
            started = parse_date(call["date"])
            call_rows.append({
                "call_id": call["call_id"], "customer_id": cid, "started_at": started.isoformat(sep=" "),
                "duration": max((s["end"] for s in segs), default=0.0),
                "audio_file": f"calls/{call['call_id']}.mix.wav",
            })
            rows += call_items(segs, call["call_id"], cid, started, speaker_map(segs, stereo=True))
            stats["calls"] += 1
            logging.info("%s: %d segments", call["call_id"], len(segs))

        for m in cust.get("messages", []):
            rows.append(message_item(m["msg_id"], cid, m["channel"], m.get("direction", "in"), parse_date(m["date"]), m["text"]))

        enrich(rows, strict=True)
        with db.connect() as con:
            con.execute(
                "INSERT INTO customers VALUES (?,?,?,?,?,?,?)",
                (cid, cust["name"], cust["phone"], cust["policy"], cust["claim_id"], cust["hospital"], cust["issue"]),
            )
        insert(rows, call_rows, source="seed")
        stats["call_lines"] += sum(r["kind"] == "call_line" for r in rows)
        stats["messages"] += sum(r["kind"] != "call_line" for r in rows)

    logging.info("ingest done: %s", stats)


if __name__ == "__main__":
    main()
