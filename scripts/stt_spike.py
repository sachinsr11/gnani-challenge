"""Tamil STT spike: which Prisma path works reliably for Tanglish calls?

Synthesises a short 4-turn Tanglish claims call with Timbre (agent and
customer in different voices), builds stereo (agent=L, customer=R) and mono
mixes, then tries each STT strategy and writes docs/stt-findings.md.

Usage: .venv/Scripts/python -m scripts.stt_spike
"""

from __future__ import annotations

import asyncio
import io
import json
import logging
import time
import traceback
from pathlib import Path

import numpy as np
import soundfile as sf

from app import gnani
from app.config import AUDIO_DIR, GNANI_API_KEY, ROOT

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

SR = 16000
TURNS = [
    ("agent", "Vanakkam, Star Health claims desk. Ungal claim number sollunga."),
    ("customer", "Claim number CL 4 5 2 1. Cashless approval innum varala, hospital la wait panrom."),
    ("agent", "Purinjuthu. Discharge summary upload pannitingala? Adhu illama approval varaadhu."),
    ("customer", "Nethu upload panniten. Romba late aagudhu, please seekiram pannunga."),
]
VOICES = {"agent": "Kalpana", "customer": "Prakash"}
TTS_MODEL = "timbre-v3.0"
GAP_S = 0.6

OUT = AUDIO_DIR / "spike"
OUT.mkdir(parents=True, exist_ok=True)


def wav_to_array(data: bytes) -> np.ndarray:
    arr, sr = sf.read(io.BytesIO(data), dtype="float32")
    if arr.ndim > 1:
        arr = arr.mean(axis=1)
    assert sr == SR, f"expected {SR} Hz, got {sr}"
    return arr


def build_audio() -> dict:
    turns, cursor = [], 0.0
    left, right = [], []
    for i, (spk, text) in enumerate(TURNS):
        arr = wav_to_array(gnani.tts(text, VOICES[spk], model=TTS_MODEL, language="ta-IN", sample_rate=SR))
        turn_path = OUT / f"turn{i}_{spk}.wav"
        sf.write(turn_path, arr, SR)
        silence = np.zeros_like(arr)
        left.append(arr if spk == "agent" else silence)
        right.append(arr if spk == "customer" else silence)
        gap = np.zeros(int(GAP_S * SR), dtype="float32")
        left.append(gap)
        right.append(gap)
        turns.append({"speaker": spk, "text": text, "start": round(cursor, 2), "path": str(turn_path)})
        cursor += len(arr) / SR + GAP_S
    L, R = np.concatenate(left), np.concatenate(right)
    stereo, mono = OUT / "call_stereo.wav", OUT / "call_mono.wav"
    sf.write(stereo, np.stack([L, R], axis=1), SR)
    sf.write(mono, (L + R), SR)
    return {"turns": turns, "stereo": stereo, "mono": mono, "duration": round(cursor, 2)}


def run(name: str, fn) -> dict:
    t0 = time.perf_counter()
    try:
        out = fn()
        return {"name": name, "ok": True, "secs": round(time.perf_counter() - t0, 1), "out": out}
    except Exception as exc:  # noqa: BLE001
        return {
            "name": name,
            "ok": False,
            "secs": round(time.perf_counter() - t0, 1),
            "error": f"{type(exc).__name__}: {exc}"[:500],
            "trace": traceback.format_exc()[-800:],
        }


def summarize_batch(res: dict) -> list[dict]:
    return [
        {k: s.get(k) for k in ("start", "end", "speaker", "language", "text")}
        for s in res["segments"]
    ]


async def _stream(path: Path) -> list[dict]:
    from gnani.stt import GnaniSTTStreamClient

    async with GnaniSTTStreamClient(
        api_key=GNANI_API_KEY, language_code="ta-IN", model="prisma-v3.0", sample_rate=SR
    ) as client:
        with open(path, "rb") as fh:
            fh.read(44)  # skip WAV header -> raw PCM
            events = await client.stream_audio(fh)
    return [{"text": e.text, "dur_ms": e.audio_duration_ms, "idx": e.segment_index} for e in events]


def main() -> None:
    audio = build_audio()
    t1 = audio["turns"][1]["path"]  # customer Tanglish turn
    mono16 = OUT / "call_mono_pcm16.wav"
    data, _ = sf.read(audio["mono"], dtype="int16")
    sf.write(mono16, data, SR, subtype="PCM_16")

    strategies = [
        ("batch v3 stereo multi_channel ta-IN", lambda: summarize_batch(gnani.stt_batch(
            audio["stereo"], "ta-IN", model="prisma-v3.0", multi_channel=True))),
        ("batch v3 mono diarization speakers=2 ta-IN", lambda: summarize_batch(gnani.stt_batch(
            audio["mono"], "ta-IN", model="prisma-v3.0", speakers=2))),
        ("batch v3 mono codemix ta-IN,en-IN", lambda: summarize_batch(gnani.stt_batch(
            audio["mono"], "ta-IN,en-IN", model="prisma-v3.0", format="codemix", speakers=2))),
        ("batch v2.5 stereo multi_channel ta-IN", lambda: summarize_batch(gnani.stt_batch(
            audio["stereo"], "ta-IN", multi_channel=True))),
        ("rest v3 ta-IN (1 turn)", lambda: gnani.stt_rest(t1, "ta-IN", model="prisma-v3.0")),
        ("rest v3 ta-IN codemix (1 turn)", lambda: gnani.stt_rest(t1, "ta-IN", model="prisma-v3.0", format="codemix")),
        ("rest v3 transliterate (1 turn)", lambda: gnani.stt_rest(t1, "ta-IN", model="prisma-v3.0", format="transliterate")),
        ("rest v3 indic-auto (1 turn)", lambda: gnani.stt_rest(t1, "indic-auto", model="prisma-v3.0")),
        ("rest v2.5 ta-IN (1 turn)", lambda: gnani.stt_rest(t1, "ta-IN")),
        ("stream v3 ta-IN (mono call)", lambda: asyncio.run(_stream(mono16))),
    ]
    results = []
    for name, fn in strategies:
        logging.info("== %s", name)
        r = run(name, fn)
        logging.info("   ok=%s secs=%s %s", r["ok"], r["secs"], r.get("error", ""))
        results.append(r)

    (OUT / "spike_results.json").write_text(json.dumps({"audio": {**audio, "stereo": str(audio["stereo"]), "mono": str(audio["mono"])}, "results": results}, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    lines = [
        "# Prisma STT findings for Tamil / Tanglish",
        "",
        f"Test audio: synthetic 4-turn claims call ({audio['duration']} s), Timbre {TTS_MODEL} voices "
        f"{VOICES['agent']} (agent) and {VOICES['customer']} (customer), 16 kHz.",
        "",
        "## Reference script",
        "",
        *[f"- **{t['speaker']}** @ {t['start']}s: {t['text']}" for t in audio["turns"]],
        "",
        "## Results",
        "",
        "| Strategy | OK | Seconds | Error |",
        "| --- | --- | --- | --- |",
        *[f"| {r['name']} | {'yes' if r['ok'] else 'no'} | {r['secs']} | {r.get('error', '').replace('|', '/')[:120]} |" for r in results],
        "",
        "## Outputs",
        "",
    ]
    for r in results:
        lines += [f"### {r['name']}", "", "```json", json.dumps(r.get("out", r.get("error")), ensure_ascii=False, indent=2, default=str)[:3000], "```", ""]
    (ROOT / "docs" / "stt-spike-raw.md").write_text("\n".join(lines), encoding="utf-8")
    print("\nWrote docs/stt-spike-raw.md")


if __name__ == "__main__":
    main()
