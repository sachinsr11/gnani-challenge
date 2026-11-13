"""Thedu web app: one search box across calls, SMS and WhatsApp.

Run: .venv/Scripts/uvicorn app.main:app --reload
"""

from __future__ import annotations

import io
import logging
import threading
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Literal

import soundfile as sf
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import db, gnani, llm
from app.config import AUDIO_DIR, ROOT
from app.ingest_lib import call_items, enrich, insert, message_item, speaker_map, transcribe_call
from app.normalize import to_roman
from app.search import KeywordSearch, TheduSearch

log = logging.getLogger("thedu")

SUMMARY_VOICE = "Kalpana"
SUMMARY_MODEL = "timbre-v3.0"

# Uploads: live calls (Prisma) and messages added through the app.
UPLOAD_DIR = AUDIO_DIR / "uploads"
UPLOAD_EXTS = {".wav", ".mp3", ".ogg", ".flac"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024   # Gnani SDK limit for local batch files
MAX_CALL_SECONDS = 15 * 60

state: dict = {}
JOBS: dict[str, dict] = {}
_index_lock = threading.Lock()
_ids_lock = threading.Lock()
_job_slot = threading.Lock()          # one transcription at a time (free tier: 1 request in flight)
_reserved_ids: set[str] = set()


def build_index() -> None:
    with _index_lock:
        items = db.all_items()
        state["thedu"] = TheduSearch(items)
        state["keyword"] = KeywordSearch(items)
        state["customers"] = {c["customer_id"]: c for c in db.customers()}
        state["items"] = items
    log.info("indexed %d items", len(items))


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.ensure_schema()
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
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


def _require_customer(customer_id: str) -> dict:
    cust = db.customer(customer_id)
    if not cust:
        raise HTTPException(404, "unknown customer")
    return cust


@app.get("/api/timeline/{customer_id}")
def timeline(customer_id: str) -> dict:
    cust = _require_customer(customer_id)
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


# ------------------------------------------------------------------ adding data live

def _reserve_id(prefix: str, table: str, column: str) -> str:
    """Allocate an id not in the DB and not held by an in-flight request."""
    with _ids_lock:
        new = db.next_id(prefix, table, column, exclude=_reserved_ids)
        _reserved_ids.add(new)
        return new


def _release_id(item_id: str) -> None:
    with _ids_lock:
        _reserved_ids.discard(item_id)


def _parse_when(value: str | None) -> datetime:
    if not value:
        return datetime.now().replace(second=0, microsecond=0)
    try:
        return datetime.fromisoformat(value.strip().replace(" ", "T")).replace(tzinfo=None)
    except ValueError:
        raise HTTPException(400, "Couldn't read the date and time. Use YYYY-MM-DDTHH:MM.") from None


@app.post("/api/customers/{customer_id}/calls", status_code=202)
async def upload_call(
    customer_id: str,
    file: UploadFile = File(...),
    started_at: str | None = Form(None),
) -> dict:
    """Upload a call recording. Gnani Prisma transcribes it in the background."""
    _require_customer(customer_id)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in UPLOAD_EXTS:
        raise HTTPException(415, "Upload a WAV, MP3, OGG or FLAC recording.")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "That file is over 10 MB. Trim or compress the recording.")
    try:
        info = sf.info(io.BytesIO(data))
    except Exception:  # noqa: BLE001 - libsndfile raises several types
        raise HTTPException(415, "Couldn't read that file as audio.") from None
    if info.duration < 1:
        raise HTTPException(400, "That recording is shorter than a second.")
    if info.duration > MAX_CALL_SECONDS:
        raise HTTPException(413, "Calls can be up to 15 minutes long.")
    if info.channels not in (1, 2):
        raise HTTPException(400, "Use a mono or stereo recording.")
    started = _parse_when(started_at)

    call_id = _reserve_id(f"{customer_id}-up", "calls", "call_id")
    path = UPLOAD_DIR / f"{call_id}{ext}"
    path.write_bytes(data)
    playback = path
    if info.channels == 2:
        # Stereo has agent and customer in separate ears; play a mono mix, like the seed calls.
        try:
            audio, sr = sf.read(io.BytesIO(data), dtype="float32")
            playback = UPLOAD_DIR / f"{call_id}.mix.wav"
            sf.write(playback, audio.mean(axis=1), sr, subtype="PCM_16")
        except Exception:  # noqa: BLE001 - fall back to the original file
            playback = path
    job = {
        "job_id": uuid.uuid4().hex[:12], "status": "queued", "customer_id": customer_id,
        "call_id": call_id, "stereo": info.channels == 2, "duration": round(info.duration, 1),
        "lines": 0, "error": None,
    }
    JOBS[job["job_id"]] = job
    threading.Thread(target=_run_call_job, args=(job, path, playback, started), daemon=True).start()
    return job


def _remove_upload_files(call_id: str) -> None:
    for f in UPLOAD_DIR.glob(f"{call_id}.*"):
        f.unlink(missing_ok=True)


def _run_call_job(job: dict, path: Path, playback: Path, started: datetime) -> None:
    inserted = False
    try:
        with _job_slot:
            job["status"] = "transcribing"
            segs = transcribe_call(path, stereo=job["stereo"])["segments"]
            rows = call_items(segs, job["call_id"], job["customer_id"], started,
                              speaker_map(segs, stereo=job["stereo"]))
            if not rows:
                raise ValueError("Gnani Prisma found no speech in this recording.")
            job["status"] = "translating"
            enrich(rows)
            insert(rows, [{
                "call_id": job["call_id"], "customer_id": job["customer_id"],
                "started_at": started.isoformat(sep=" "),
                "duration": max((s["end"] for s in segs), default=job["duration"]),
                "audio_file": f"uploads/{playback.name}",
                "speakers": "channel" if job["stereo"] else "diarised",
            }], source="upload")
            inserted = True
            build_index()
            job.update(status="done", lines=len(rows))
    except Exception as exc:  # noqa: BLE001 - surface any failure to the UI
        log.exception("call job %s failed", job["job_id"])
        job.update(status="error", error=str(exc)[:300] or type(exc).__name__)
        if not inserted:
            _remove_upload_files(job["call_id"])
    finally:
        _release_id(job["call_id"])


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str) -> dict:
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "unknown job")
    return job


class MessageIn(BaseModel):
    channel: Literal["sms", "whatsapp"]
    direction: Literal["in", "out"] = "in"
    text: str = Field(min_length=1, max_length=1000)
    ts: str | None = None


@app.post("/api/customers/{customer_id}/messages", status_code=201)
def add_message(customer_id: str, msg: MessageIn) -> dict:
    """Add an SMS or WhatsApp message. It is searchable as soon as this returns."""
    _require_customer(customer_id)
    if not msg.text.strip():
        raise HTTPException(400, "The message is empty.")
    when = _parse_when(msg.ts)
    item_id = _reserve_id(f"{customer_id}-new", "items", "item_id")
    try:
        row = message_item(item_id, customer_id, msg.channel, msg.direction, when, msg.text)
        enrich([row])
        insert([row], source="upload")
    finally:
        _release_id(item_id)
    build_index()
    return {**row, "source": "upload"}


@app.get("/api/demo")
def demo_status() -> dict:
    return {"uploads": db.upload_count()}


@app.post("/api/demo/reset")
def demo_reset() -> dict:
    """Remove everything added through the app; the seed data is untouched."""
    if any(j["status"] in ("queued", "transcribing", "translating") for j in JOBS.values()):
        raise HTTPException(409, "A call is still being transcribed. Try again when it finishes.")
    files = db.delete_uploads()
    for rel in files:
        _remove_upload_files(Path(rel).name.split(".")[0])  # original upload and its mono mix
    build_index()
    return {"removed_calls": len(files)}


app.mount("/audio", StaticFiles(directory=AUDIO_DIR), name="audio")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(ROOT / "static" / "index.html")
