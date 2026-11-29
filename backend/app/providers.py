"""Lists the STT and LLM providers and switches the active one at runtime."""

import os
import urllib.request

from .llm import anthropic_llm, base as llm, openai_llm
from .stt import base as stt

STT = {"sarvam": ("Sarvam saaras:v4", "SARVAM_API_KEY"), "wispr": ("Wispr Flow", "WISPR_API_KEY"),
       "whisper_local": ("Whisper (local, no key)", "WHISPER_MODEL_DIR")}
LLM = {"openai": ("OpenAI", "OPENAI_API_KEY"), "anthropic": ("Anthropic", "ANTHROPIC_API_KEY"),
       "local": ("Local model", "LLM_BASE_URL"), "rules": ("Rules (simulated, no AI)", None)}


def model(p: str) -> str | None:
    m = os.environ.get("LLM_MODEL")
    return {"openai": m or openai_llm.DEFAULT_MODEL, "anthropic": m or anthropic_llm.DEFAULT_MODEL,
            "local": os.environ.get("LOCAL_MODEL_FILE") or "local"}.get(p)


def _reach(url: str) -> bool:
    try:
        urllib.request.urlopen(url.rstrip("/") + "/models", timeout=1).close()
        return True
    except Exception:  # noqa: BLE001  (any HTTP/network error counts as unreachable)
        return False


def _why(pid: str, env: str | None) -> str | None:
    if pid == "whisper_local":
        return None if stt._local_ready() else "model not in models/"
    if env is None or (env != "LLM_BASE_URL" and os.environ.get(env)):
        return None
    if env != "LLM_BASE_URL":
        return "key not set"
    return "LLM_BASE_URL not set" if not os.environ.get(env) else (None if _reach(os.environ[env]) else "unreachable")


def _opts(table: dict) -> list[dict]:
    out = []
    for pid, (label, env) in table.items():
        r = _why(pid, env)
        out.append({"id": pid, "label": label + (f" ({model(pid)})" if table is LLM and model(pid) else "") if pid != "rules" else label,
                    "available": r is None, "reason": r})
    return out


def get() -> dict:
    return {"stt": {"selected": stt.select()[0], "options": _opts(STT)},
            "llm": {"selected": llm.select()[0], "model": model(llm.select()[0]), "options": _opts(LLM)}}


def set_(body: dict) -> None:
    """Validate all first, then apply; raises ValueError (-> 400)."""
    picks = []
    for key, table, mod in (("stt", STT, stt), ("llm", LLM, llm)):
        v = body.get(key)
        if v is None:
            continue
        if v not in table:
            raise ValueError(f"unknown {key} provider '{v}'")
        r = _why(v, table[v][1])
        if r:
            raise ValueError(f"{key} provider '{v}' unavailable: {r}")
        picks.append((mod, v))
    for mod, v in picks:
        mod.selected = v
