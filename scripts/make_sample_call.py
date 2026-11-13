"""Make the sample call offered by the "Upload call" form in the web app.

A short follow-up call for customer C01 (Murugan Selvaraj): the cashless
approval has come through and he asks about discharge. It is voiced by Gnani
Timbre in the same voices as his seed call, laid out as a stereo recording
(agent left, customer right) with light line noise, like the seed calls.

It uses words that do not appear in the seed data (discharge time, final
bill, room vacate), so a search after uploading shows the new call is live.

Output: static/samples/sample-call-C01.wav
Usage:  .venv/Scripts/python -m scripts.make_sample_call
"""

from __future__ import annotations

import logging

import numpy as np
import soundfile as sf

from app import gnani
from app.config import ROOT
from scripts.synth_calls import AGENT_VOICE, CUSTOMER_VOICES, GAP_S, SR, TTS_MODEL, add_noise, load

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

TURNS = [
    ("agent", "Vanakkam Murugan sir, Nilgiri Health Insurance la irundhu pesuren. Unga cashless final approval vandhuduchu."),
    ("customer", "Romba nandri madam. Appo discharge eppo pannuvaanga? Doctor naalaikku kaalaila nu sonnaru."),
    ("agent", "Hospital billing desk final bill ready pannanum. Approval amount mela irundha neenga balance kattanum."),
    ("customer", "Balance evlo varum nu theriyuma? Room vacate panradhukku munnadi sollunga please."),
    ("agent", "Final bill vandhavudane WhatsApp la anuppuren sir. Pathu nimishathula update pannuren."),
    ("customer", "Sari madam, thanks. Naan billing counter la wait panren."),
]
OUT = ROOT / "static" / "samples" / "sample-call-C01.wav"


def main() -> None:
    customer_voice = CUSTOMER_VOICES[0]  # C01's voice in the seed calls
    left, right = [], []
    for spk, text in TURNS:
        voice = AGENT_VOICE if spk == "agent" else customer_voice
        arr = load(gnani.tts(text, voice, model=TTS_MODEL, language="ta-IN", sample_rate=SR))
        silence = np.zeros_like(arr)
        gap = np.zeros(int(GAP_S * SR), dtype="float32")
        left += [arr if spk == "agent" else silence, gap]
        right += [arr if spk == "customer" else silence, gap]
    rng = np.random.default_rng(11)
    stereo = np.stack([add_noise(np.concatenate(left), 22, rng), add_noise(np.concatenate(right), 22, rng)], axis=1)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    sf.write(OUT, stereo, SR, subtype="PCM_16")
    logging.info("wrote %s (%.1fs)", OUT, len(stereo) / SR)


if __name__ == "__main__":
    main()
