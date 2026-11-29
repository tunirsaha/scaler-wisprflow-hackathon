"""Sarvam saaras speech-to-text adapter."""

import io
import os
from concurrent.futures import ThreadPoolExecutor

from .base import STTResult

# SDK call per https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/rest-api.md
# (30 s limit, WAV/WebM/etc accepted, language auto-detected when language_code omitted).


def _call(audio: bytes, filename: str, mode: str):
    from sarvamai import SarvamAI

    client = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"])
    f = io.BytesIO(audio)
    f.name = filename or "audio.wav"  # lets the SDK guess the content type
    return client.speech_to_text.transcribe(file=f, model="saaras:v4", mode=mode)


def transcribe(audio: bytes, filename: str) -> STTResult:
    """Original transcript plus an English translation (mode="translate", same model), requested in parallel."""
    with ThreadPoolExecutor(2) as ex:
        orig, eng = ex.submit(_call, audio, filename, "transcribe"), ex.submit(_call, audio, filename, "translate")
        r = orig.result()
        try:
            en = (eng.result().transcript or "").strip() or None
        except Exception:  # noqa: BLE001  (translation is a bonus; never fail the request for it)
            en = None
    if (r.language_code or "").lower().startswith("en"):
        en = None  # already English
    return STTResult(r.transcript, r.language_code, "sarvam", en)
