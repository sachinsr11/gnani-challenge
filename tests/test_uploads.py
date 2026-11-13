"""Adding calls and messages through the API (Gnani and the LLM are mocked)."""

import io
import shutil
import time
from datetime import datetime

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from app import db
from app.config import DB_PATH
from app.ingest_lib import call_items, speaker_map

SEGMENTS = [
    {"start": 0.0, "end": 3.0, "speaker": 1, "text": "Vanakkam sir, unga final approval vandhuduchu."},
    {"start": 3.5, "end": 6.0, "speaker": 2, "text": "Discharge eppo pannuvaanga?"},
    {"start": 6.5, "end": 7.0, "speaker": 1, "text": "   "},
]


def wav_bytes(channels: int, seconds: float = 2.0, sr: int = 8000) -> bytes:
    rng = np.random.default_rng(0)
    data = rng.normal(0, 0.05, (int(sr * seconds), channels)).astype("float32")
    buf = io.BytesIO()
    sf.write(buf, data if channels > 1 else data[:, 0], sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()


@pytest.fixture
def client(tmp_path, monkeypatch):
    test_db = tmp_path / "thedu.db"
    shutil.copy(DB_PATH, test_db)
    monkeypatch.setattr(db, "DB_PATH", test_db)

    import app.main as main
    monkeypatch.setattr(main, "UPLOAD_DIR", tmp_path / "uploads")
    calls = []

    def fake_stt(path, lang, **opts):
        calls.append(opts)
        return {"text": "", "segments": [dict(s) for s in SEGMENTS]}

    monkeypatch.setattr("app.gnani.stt_batch", fake_stt)
    monkeypatch.setattr("app.llm.translate_to_english", lambda lines: [f"EN: {x}" for x in lines])
    monkeypatch.setattr("app.llm.expand_query", lambda q: [])
    with TestClient(main.app) as c:
        c.stt_calls = calls
        yield c


def wait_for(c, job_id, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        job = c.get(f"/api/jobs/{job_id}").json()
        if job["status"] in ("done", "error"):
            return job
        time.sleep(0.05)
    raise AssertionError("job did not finish")


# ---------------------------------------------------------------- unit


def test_speaker_map_stereo_uses_channels():
    assert speaker_map(SEGMENTS, stereo=True)[1] == "agent"
    assert speaker_map(SEGMENTS, stereo=True)[2] == "customer"


def test_speaker_map_mono_first_speaker_is_agent():
    segs = [{"start": 1.0, "speaker": 7}, {"start": 0.0, "speaker": 4}]
    assert speaker_map(segs, stereo=False) == {4: "agent", 7: "customer"}


def test_call_items_skips_empty_and_timestamps_lines():
    rows = call_items(SEGMENTS, "C01-up1", "C01", datetime(2026, 11, 5, 9, 30), {1: "agent", 2: "customer"})
    assert [r["item_id"] for r in rows] == ["C01-up1-L00", "C01-up1-L01"]
    assert rows[1]["ts"] == "2026-11-05 09:30:03.500000"
    assert rows[1]["speaker"] == "customer"


# ---------------------------------------------------------------- API


def test_upload_stereo_call_is_transcribed_and_searchable(client):
    seed_before = len(db.all_items(source="seed"))
    r = client.post("/api/customers/C01/calls", files={"file": ("call.wav", wav_bytes(2), "audio/wav")},
                    data={"started_at": "2026-11-05T09:30"})
    assert r.status_code == 202
    job = wait_for(client, r.json()["job_id"])
    assert job["status"] == "done" and job["lines"] == 2
    assert client.stt_calls[-1] == {"model": "prisma-v3.0", "format": "codemix", "multi_channel": True}

    tl = client.get("/api/timeline/C01").json()
    new = [i for i in tl["items"] if i["source"] == "upload"]
    assert [i["speaker"] for i in new] == ["agent", "customer"]
    assert new[1]["text_en"].startswith("EN: ")
    call = next(c for c in tl["calls"] if c["source"] == "upload")
    assert call["speakers"] == "channel" and call["audio_file"].endswith(".mix.wav")

    hits = client.get("/api/search", params={"q": "discharge epo", "expand": "false"}).json()["results"]
    assert hits[0]["item_id"] == new[1]["item_id"]
    assert len(db.all_items(source="seed")) == seed_before  # the eval set is untouched


def test_upload_mono_call_is_diarised(client):
    r = client.post("/api/customers/C02/calls", files={"file": ("call.wav", wav_bytes(1), "audio/wav")})
    job = wait_for(client, r.json()["job_id"])
    assert job["status"] == "done"
    assert client.stt_calls[-1]["speakers"] == 2 and "multi_channel" not in client.stt_calls[-1]
    call = next(c for c in client.get("/api/timeline/C02").json()["calls"] if c["source"] == "upload")
    assert call["speakers"] == "diarised"


def test_add_message_is_searchable(client):
    r = client.post("/api/customers/C01/messages",
                    json={"channel": "whatsapp", "direction": "in", "text": "Final bill innum anuppala"})
    assert r.status_code == 201 and r.json()["source"] == "upload"
    hits = client.get("/api/search", params={"q": "final bil inum anupala", "expand": "false"}).json()["results"]
    assert hits[0]["item_id"] == r.json()["item_id"]


def test_reset_removes_uploads_and_keeps_seed(client):
    seed = len(db.all_items(source="seed"))
    client.post("/api/customers/C01/messages", json={"channel": "sms", "text": "test message"})
    r = client.post("/api/customers/C01/calls", files={"file": ("call.wav", wav_bytes(2), "audio/wav")})
    wait_for(client, r.json()["job_id"])
    assert client.get("/api/demo").json()["uploads"] == 3

    assert client.post("/api/demo/reset").json() == {"removed_calls": 1}
    assert client.get("/api/demo").json()["uploads"] == 0
    assert len(db.all_items()) == seed
    import app.main as main
    assert not list(main.UPLOAD_DIR.iterdir())


@pytest.mark.parametrize("name,body,code", [
    ("notes.txt", b"hello", 415),
    ("fake.wav", b"not really audio", 415),
])
def test_rejects_non_audio(client, name, body, code):
    assert client.post("/api/customers/C01/calls", files={"file": (name, body, "application/octet-stream")}).status_code == code


def test_rejects_oversize(client, monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "MAX_UPLOAD_BYTES", 1000)
    r = client.post("/api/customers/C01/calls", files={"file": ("call.wav", wav_bytes(2), "audio/wav")})
    assert r.status_code == 413


def test_unknown_customer_and_bad_message(client):
    assert client.post("/api/customers/NOPE/messages", json={"channel": "sms", "text": "x"}).status_code == 404
    assert client.post("/api/customers/C01/messages", json={"channel": "email", "text": "x"}).status_code == 422
