"""Local speech-to-text with faster-whisper (OpenAI Whisper weights). No key, no network once the model is on disk."""

import os
import shutil
import subprocess
import threading
from pathlib import Path

from .base import STTResult

# Model folder (CTranslate2 format) downloaded into ./models, mounted at /models in Docker. See models/README.md.
DEFAULT_DIR = "/models/faster-whisper-small"
# Short clips are often mis-detected as an unrelated language (a 1 s English clip came back as Japanese),
# so detection is limited to English and the Indian languages Whisper supports.
LANGS = {"en", "hi", "bn", "ta", "te", "kn", "ml", "mr", "gu", "pa", "ur", "as", "ne", "sa", "sd"}
_lock = threading.Lock()  # one transcription at a time: the model is big and the Docker VM is small
_model = None
_model_dir = None


def model_dir() -> Path:
    return Path(os.environ.get("WHISPER_MODEL_DIR") or DEFAULT_DIR)


def available() -> bool:
    return (model_dir() / "model.bin").is_file()


def _load():
    global _model, _model_dir
    d = str(model_dir())
    if _model is None or _model_dir != d:
        from faster_whisper import WhisperModel

        # int8 on CPU keeps memory and time low; the fp16 weights are quantised at load.
        _model, _model_dir = WhisperModel(d, device="cpu", compute_type="int8", cpu_threads=int(os.environ.get("WHISPER_THREADS", "2"))), d
    return _model


def _pcm16k(audio: bytes):
    """Decode any browser/phone format (webm, wav, m4a...) to 16 kHz mono float32 with ffmpeg."""
    import numpy as np

    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg not installed; cannot decode audio")
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", "pipe:0", "-ar", "16000", "-ac", "1", "-f", "f32le", "pipe:1"],
                       input=audio, capture_output=True, timeout=30, check=True)
    return np.frombuffer(p.stdout, dtype=np.float32)


def transcribe(audio: bytes, filename: str) -> STTResult:
    pcm = _pcm16k(audio)
    with _lock:
        m = _load()
        probs = m.detect_language(pcm)[2]
        lang = max((x for x in probs if x[0] in LANGS), key=lambda x: x[1])[0]
        # beam_size=1: fast greedy decode. The token cap and no-context flag stop the repetition loops that made one
        # Bengali clip take 48 s; a spoken command is far below 160 tokens.
        segments, info = m.transcribe(pcm, language=lang, task="transcribe", beam_size=1, max_new_tokens=160,
                                      condition_on_previous_text=False)
        text = " ".join(s.text.strip() for s in segments).strip()
    return STTResult(text, info.language, "whisper_local")
