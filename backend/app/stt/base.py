"""Speech-to-text entry points and the STT result type shared by adapters."""

import os
from dataclasses import dataclass


class KeyNotSet(Exception):
    pass


@dataclass
class STTResult:
    text: str
    language: str | None
    provider: str
    english: str | None = None  # English translation when the engine provides one (used for extraction)


selected: str | None = None  # runtime override set via POST /api/providers; wins over env


def _local_ready() -> bool:
    from . import whisper_local

    return whisper_local.available()


def select() -> tuple[str, str]:
    """(provider, mode); mode is live | key not set | none. Auto order: sarvam, wispr, then local Whisper if its model is on disk."""
    sarvam, wispr = bool(os.environ.get("SARVAM_API_KEY")), bool(os.environ.get("WISPR_API_KEY"))
    p = selected or (os.environ.get("STT_PROVIDER") or "").lower()
    if p == "whisper_local":
        return p, "live" if _local_ready() else "model not downloaded"
    if p in ("sarvam", "wispr"):
        return p, "live" if (sarvam if p == "sarvam" else wispr) else "key not set"
    if sarvam:
        return "sarvam", "live"
    if wispr:
        return "wispr", "live"
    if _local_ready():
        return "whisper_local", "live"
    return "none", "none"


def transcribe(audio: bytes, filename: str) -> STTResult:
    p, mode = select()
    if mode != "live":
        raise KeyNotSet(p)
    if p == "sarvam":
        from .sarvam import transcribe as t
    elif p == "whisper_local":
        from .whisper_local import transcribe as t
    else:
        from .wispr import transcribe as t
    return t(audio, filename)
