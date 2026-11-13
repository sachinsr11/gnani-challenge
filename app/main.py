"""Thedu web app: one search box across calls, SMS and WhatsApp.

Run: .venv/Scripts/uvicorn app.main:app --reload
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from app import db, gnani, llm
from app.config import AUDIO_DIR, ROOT
from app.normalize import to_roman
from app.search import KeywordSearch, TheduSearch

log = logging.getLogger("thedu")

SUMMARY_VOICE = "Kalpana"
SUMMARY_MODEL = "timbre-v3.0"

state: dict = {}


def build_index() -> None:
    items = db.all_items()
    state["items"] = items
    state["thedu"] = TheduSearch(items)
    state["keyword"] = KeywordSearch(items)
    state["customers"] = {c["customer_id"]: c for c in db.customers()}
    log.info("indexed %d items", len(items))


@asynccontextmanager
async def lifespan(_: FastAPI):
    build_index()
    yield


app = FastAPI(title="Thedu", lifespan=lifespan)


def _with_customer(hit: dict) -> dict:
    c = state["customers"].get(hit["customer_id"], {})
    return {**hit, "customer_name": c.get("name"), "claim_id": c.get("claim_id")}


@app.get("/api/customers")
def customers() -> list[dict]:
    counts: dict[str, dict] = {}
    for it in state["items"]:
        c = counts.setdefault(it["customer_id"], {"call_line": 0, "sms": 0, "whatsapp": 0, "last": ""})
        c[it["kind"]] += 1
        c["last"] = max(c["last"], it["ts"])
    return [
        {**c, **counts.get(cid, {}), "calls": len(db.calls(cid))}
        for cid, c in state["customers"].items()
    ]


@app.get("/api/timeline/{customer_id}")
def timeline(customer_id: str) -> dict:
    cust = db.customer(customer_id)
    if not cust:
        raise HTTPException(404, "unknown customer")
    return {"customer": cust, "calls": db.calls(customer_id), "items": db.timeline(customer_id)}


@app.get("/api/search")
def search(
    q: str = Query(..., min_length=1, max_length=200),
    customer_id: str | None = None,
    expand: bool = True,
    k: int = Query(10, ge=1, le=50),
) -> dict:
    expansions = llm.expand_query(q) if expand else []
    hits = state["thedu"].search(q, k, customer_id=customer_id, expansions=expansions)
    base = state["keyword"].search(q, k, customer_id=customer_id)
    return {
        "query": q,
        "expansions": expansions,
        "results": [_with_customer(h.as_dict()) for h in hits],
        "keyword_results": [_with_customer(h.as_dict()) for h in base],
    }


def _summary_text(customer_id: str) -> str:
    data = timeline(customer_id)
    c = data["customer"]
    lines = [f"Customer {c['name']}, claim {c['claim_id']}, hospital {c['hospital']}."]
    for it in data["items"]:
        who = it["speaker"]
        lines.append(f"[{it['ts']}] {it['kind']} {who}: {it['text_en']}")
    return llm.case_summary_tamil("\n".join(lines))


@app.get("/api/summary/{customer_id}")
def summary(customer_id: str) -> dict:
    text = _summary_text(customer_id)
    return {"customer_id": customer_id, "summary": text, "summary_roman": to_roman(text)}


@app.get("/api/summary/{customer_id}/audio")
def summary_audio(customer_id: str) -> Response:
    text = _summary_text(customer_id)
    audio = gnani.tts(text, SUMMARY_VOICE, model=SUMMARY_MODEL, language="ta-IN", sample_rate=24000)
    return Response(audio, media_type="audio/wav")


app.mount("/audio", StaticFiles(directory=AUDIO_DIR), name="audio")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(ROOT / "static" / "index.html")
