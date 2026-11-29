"""Provider-independent LLM entry points: select, extract and reply, with rules fallback."""

import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

from .. import db
from ..units import UNITS


class KeyNotSet(Exception):
    pass


selected: str | None = None  # runtime override set via POST /api/providers; wins over env


def select() -> tuple[str, str]:
    """(provider, mode); mode is live | simulated | key not set."""
    e = os.environ.get
    p = selected or (e("LLM_PROVIDER") or "").lower()
    if p not in ("openai", "anthropic", "local", "rules"):
        # Local is never auto-picked: compose always sets LLM_BASE_URL, but the server may not be running.
        p = "openai" if e("OPENAI_API_KEY") else "anthropic" if e("ANTHROPIC_API_KEY") else "rules"
    ok = {"openai": e("OPENAI_API_KEY"), "anthropic": e("ANTHROPIC_API_KEY"), "local": e("LLM_BASE_URL"), "rules": True}[p]
    return p, ("simulated" if p == "rules" else "live") if ok else "key not set"


def context() -> dict:
    return {"sites": db.sites(), "units": list(UNITS), "materials": [{k: r[k] for k in ("site", "material", "unit")} for r in db.stock()],
            "checkpoints": db.checkpoints()}


def extract(transcript: str, ctx: dict | None = None) -> dict:
    p, mode = select()
    if mode == "key not set":
        raise KeyNotSet(p)
    ctx = ctx or context()
    if p == "rules":
        from .rules import extract as f
    elif p == "anthropic":
        from .anthropic_llm import extract as f
    elif p == "local":
        from .local_llm import extract as f
    else:
        from .openai_llm import extract as f
    return f(transcript, ctx)


NUM = re.compile(r"\d+(?:\.\d+)?")


INDIC_DIGITS = str.maketrans("०१२३४५६७८९০১২৩৪৫৬৭৮৯", "01234567890123456789")


def _nums(s: str) -> set[str]:
    return set(NUM.findall(re.sub(r"(?<=\d),(?=\d{3})", "", s)))  # 4,000 == 4000


def reply(utterance: str, message: str, language: str | None) -> tuple[str, str, int]:
    """(reply, provider, ms). Falls back to the English message, provider 'none', on any problem."""
    t0 = time.perf_counter()
    out, prov = message, "none"
    try:
        p, mode = select()
        if p != "rules" and mode == "live" and utterance:
            import importlib
            f = importlib.import_module(f"{__package__}.{p}_llm").reply
            ex = ThreadPoolExecutor(1)
            try:
                text = ex.submit(f, utterance, message, language).result(timeout=10)
            finally:
                ex.shutdown(wait=False)
            text = text.translate(INDIC_DIGITS) if text else text  # ৮ -> 8: digits are normalised before the number check
            if text and _nums(message) == _nums(text):
                out, prov = text, p
    except Exception:  # noqa: BLE001
        pass
    return out, prov, round((time.perf_counter() - t0) * 1000)
