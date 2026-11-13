"""Thin wrappers over Gnani's Prisma (STT) and Timbre (TTS) APIs.

Every call goes through one process-wide lock (the free tier allows one
in-flight request per key) with retry/backoff on 429 / 5xx, and results are
cached on disk keyed by a hash of the inputs so re-running a pipeline costs
no credits.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from pathlib import Path
from typing import Any, Callable, TypeVar

from gnani.stt import GnaniSTTBatchClient, GnaniSTTClient
from gnani.tts import GnaniTTSClient
from gnani.tts.client import AudioConfig

from app.config import CACHE_DIR, GNANI_API_KEY

log = logging.getLogger("thedu.gnani")
T = TypeVar("T")

_LOCK = threading.Lock()
_MIN_INTERVAL_S = 1.1  # ~1 request/second free-tier limit
_last_call = 0.0


def _key(*parts: Any) -> str:
    raw = json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _file_hash(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:24]


def _is_retryable(exc: Exception) -> bool:
    text = f"{type(exc).__name__} {exc}".lower()
    return any(s in text for s in ("429", "rate", "502", "503", "504", "timeout", "temporar"))


def _call(fn: Callable[[], T], *, attempts: int = 5, what: str = "gnani") -> T:
    """Run fn serially with rate spacing and exponential backoff."""
    global _last_call
    delay = 2.0
    for i in range(1, attempts + 1):
        with _LOCK:
            wait = _MIN_INTERVAL_S - (time.monotonic() - _last_call)
            if wait > 0:
                time.sleep(wait)
            try:
                return fn()
            except Exception as exc:  # noqa: BLE001 - SDK raises several types
                if i == attempts or not _is_retryable(exc):
                    raise
                log.warning("%s attempt %d failed (%s); retrying in %.0fs", what, i, exc, delay)
            finally:
                _last_call = time.monotonic()
        time.sleep(delay)
        delay = min(delay * 2, 30)
    raise RuntimeError("unreachable")


# --------------------------------------------------------------------------- TTS

_tts: GnaniTTSClient | None = None


def tts(
    text: str,
    voice: str,
    *,
    model: str = "timbre-v2.5",
    language: str = "ta-IN",
    sample_rate: int = 16000,
    speed: float | None = None,
) -> bytes:
    """Synthesise text to WAV bytes (cached)."""
    global _tts
    path = CACHE_DIR / "tts" / f"{_key(text, voice, model, language, sample_rate, speed)}.wav"
    if path.exists():
        return path.read_bytes()
    if _tts is None:
        _tts = GnaniTTSClient(api_key=GNANI_API_KEY)
    cfg = AudioConfig(sample_rate=sample_rate, container="wav")
    audio = _call(
        lambda: _tts.synthesize(
            text, voice, model=model, language=language, speed=speed, audio_config=cfg
        ),
        what="tts",
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(audio)
    return audio


# --------------------------------------------------------------------------- STT

_stt: GnaniSTTClient | None = None
_batch: GnaniSTTBatchClient | None = None


def _cached_json(name: str, compute: Callable[[], Any]) -> Any:
    path = CACHE_DIR / "stt" / f"{name}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    result = compute()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def stt_rest(audio_path: str | Path, language_code: str = "ta-IN", **opts: Any) -> dict:
    """Short-clip (<=30 s) REST transcription (cached)."""
    global _stt
    name = _key("rest", _file_hash(audio_path), language_code, opts)

    def compute() -> dict:
        global _stt
        if _stt is None:
            _stt = GnaniSTTClient(api_key=GNANI_API_KEY)
        return _call(
            lambda: _stt.transcribe(str(audio_path), language_code=language_code, **opts),
            what="stt-rest",
        )

    return _cached_json(name, compute)


def stt_batch(
    audio_path: str | Path,
    language_code: str = "ta-IN",
    *,
    timeout: float = 600,
    **opts: Any,
) -> dict:
    """Long-file batch transcription with timestamps (cached).

    Returns {"text": str, "segments": [{start, end, text, speaker, language}]}.
    Useful opts: model="prisma-v3.0", multi_channel=True, diarization=True,
    speakers=2, denoise=True, format="codemix", keywords=[...].
    """
    name = _key("batch", _file_hash(audio_path), language_code, opts)

    def compute() -> dict:
        global _batch
        if _batch is None:
            _batch = GnaniSTTBatchClient(api_key=GNANI_API_KEY)

        def run() -> dict:
            result = _batch.transcribe(
                str(audio_path), language_code, timeout=timeout, progress=False, **opts
            )
            f = result.files[0]
            return {
                "text": f.text,
                "segments": [s.__dict__ for s in f.segments],
                "raw": f.transcript,
            }

        return _call(run, attempts=3, what="stt-batch")

    return _cached_json(name, compute)
