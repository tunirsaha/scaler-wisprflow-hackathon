"""Wispr Flow speech-to-text adapter (REST with API key): re-encodes audio to 16 kHz mono PCM WAV, then posts it.

Built to the official docs (https://api-docs.wisprflow.ai/quickstart, /rest_api_transcribe, /request_schema).
NOT yet verified against the live API: Flow API access is by exclusive approval and no key was available.
Open questions to settle with a real key: whether `properties` is still required (the OpenAPI block says so, the
prose says it is deprecated; this adapter retries with it on a 400/422 that mentions it), and which language codes
Flow accepts for Indian languages (retries without the language list if it is rejected).
"""

import base64
import os
import subprocess
import tempfile
from pathlib import Path

import httpx

from .base import STTResult

URL = "https://platform-api.wisprflow.ai/api/v1/dash/api"
MAX_SECONDS = 6 * 60  # docs: 25 MB or 6 minutes of audio per request
DEFAULT_LANGUAGES = "en,hi,bn,ta,te,mr,gu,kn,ml,pa,ur"  # ISO 639-1 hint list; WISPR_LANGUAGES overrides, empty = auto-detect


def _to_wav16k(audio: bytes) -> bytes:
    """Always re-encode: the docs want 16 kHz PCM WAV, and a RIFF header does not guarantee that format.
    Written to a file (not a pipe) so the WAV header carries the real data length."""
    with tempfile.TemporaryDirectory() as d:
        src, dst = Path(d, "in"), Path(d, "out.wav")
        src.write_bytes(audio)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(dst)],
                       capture_output=True, timeout=30, check=True)
        return dst.read_bytes()


def _languages() -> list[str]:
    raw = os.environ.get("WISPR_LANGUAGES")
    raw = DEFAULT_LANGUAGES if raw is None else raw
    return [c.strip().lower() for c in raw.split(",") if c.strip()]


def _post(b64: str, langs: list[str], with_properties: bool):
    body: dict = {"audio": b64}
    if langs:
        body["language"] = langs
    if with_properties:  # legacy schema, only used if the API insists on it
        body["properties"] = {"language": (langs or ["en"])[0]}
    return httpx.post(URL, headers={"Authorization": f"Bearer {os.environ['WISPR_API_KEY']}"}, json=body, timeout=30)


def _detail(r) -> str:
    try:
        return str(r.json().get("detail", ""))[:160]
    except Exception:  # noqa: BLE001
        return (r.text or "")[:160]


def transcribe(audio: bytes, filename: str) -> STTResult:
    wav = _to_wav16k(audio)
    if (len(wav) - 44) / 32000 > MAX_SECONDS:  # 16 kHz * 2 bytes
        raise ValueError("Audio is longer than 6 minutes (Wispr Flow limit)")
    b64, langs = base64.b64encode(wav).decode(), _languages()
    r = _post(b64, langs, False)
    if r.status_code in (400, 422):
        d = _detail(r).lower()
        if "properties" in d:
            r = _post(b64, langs, True)
        elif "language" in d and langs:
            r = _post(b64, [], False)
    if r.status_code >= 400:
        raise RuntimeError(f"Wispr Flow HTTP {r.status_code}: {_detail(r)}")
    d = r.json()
    return STTResult(d.get("text", ""), d.get("detected_language"), "wispr")
