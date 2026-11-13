"""Voice every synthetic call with Timbre and build contact-centre style audio.

For each call in data/synthetic.json:
  * each turn is synthesised by Timbre v3.0 (agent and customer use different voices),
  * turns are laid out on a stereo track (agent = left, customer = right) at 8 kHz,
    like a call-centre recorder, with light line noise so STT faces telephony audio,
  * a mono mix is written for playback in the UI.

Output: data/audio/calls/<call_id>.wav (stereo, for STT)
        data/audio/calls/<call_id>.mix.wav (mono, for playback)
        data/calls_meta.json (reference turn timings, used only for evaluation)

Usage: .venv/Scripts/python -m scripts.synth_calls [--snr 22]
"""

from __future__ import annotations

import argparse
import io
import json
import logging

import numpy as np
import soundfile as sf

from app import gnani
from app.config import AUDIO_DIR, DATA_DIR

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

SR = 8000
TTS_MODEL = "timbre-v3.0"
AGENT_VOICE = "Kalpana"
CUSTOMER_VOICES = ["Prakash", "Lakshmi", "Devansh", "Shivani", "Avinash", "Vasudha", "Yashraj", "Tarika"]
GAP_S = 0.5
OUT = AUDIO_DIR / "calls"


def load(data: bytes) -> np.ndarray:
    arr, sr = sf.read(io.BytesIO(data), dtype="float32")
    if arr.ndim > 1:
        arr = arr.mean(axis=1)
    if sr != SR:
        raise ValueError(f"expected {SR} Hz from TTS, got {sr}")
    return arr


def add_noise(x: np.ndarray, snr_db: float, rng: np.random.Generator) -> np.ndarray:
    speech = x[np.abs(x) > 1e-4]
    p = float(np.mean(speech**2)) if speech.size else 1e-4
    noise = rng.normal(0, np.sqrt(p / 10 ** (snr_db / 10)), x.shape).astype("float32")
    return np.clip(x + noise, -1, 1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snr", type=float, default=22.0, help="line noise SNR in dB")
    args = ap.parse_args()

    data = json.loads((DATA_DIR / "synthetic.json").read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(7)
    meta = {}

    for ci, cust in enumerate(data["customers"]):
        voice = CUSTOMER_VOICES[ci % len(CUSTOMER_VOICES)]
        for call in cust.get("calls", []):
            left, right, turns, cursor = [], [], [], 0.0
            for t in call["turns"]:
                spk = "agent" if t["speaker"] == "agent" else "customer"
                v = AGENT_VOICE if spk == "agent" else voice
                arr = load(gnani.tts(t["text"], v, model=TTS_MODEL, language="ta-IN", sample_rate=SR))
                gap = np.zeros(int(GAP_S * SR), dtype="float32")
                silence = np.zeros_like(arr)
                left += [arr if spk == "agent" else silence, gap]
                right += [arr if spk == "customer" else silence, gap]
                dur = len(arr) / SR
                turns.append({"speaker": spk, "text": t["text"], "start": round(cursor, 2), "end": round(cursor + dur, 2)})
                cursor += dur + GAP_S
            L = add_noise(np.concatenate(left), args.snr, rng)
            R = add_noise(np.concatenate(right), args.snr, rng)
            cid = call["call_id"]
            sf.write(OUT / f"{cid}.wav", np.stack([L, R], axis=1), SR, subtype="PCM_16")
            sf.write(OUT / f"{cid}.mix.wav", np.clip(L + R, -1, 1), SR, subtype="PCM_16")
            meta[cid] = {"customer_id": cust["customer_id"], "voice": voice, "duration": round(cursor, 2), "turns": turns}
            logging.info("%s: %d turns, %.1fs", cid, len(turns), cursor)

    (DATA_DIR / "calls_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    logging.info("wrote %d calls", len(meta))


if __name__ == "__main__":
    main()
