"""OpenAI adapter: structured JSON extraction and replies."""

import json
import os
import re

from .prompt import REPLY_SYSTEM, SCHEMA, reply_user, system

# Default model: gpt-4.1-mini. On our 14-case extraction check (Hindi, Bengali, English; sites Block A/B,
# 2026-11-29) it scored 14/14, gpt-4o-mini 13/14, gpt-5.4-nano 13/14, gpt-6-luna 14/14. Override with LLM_MODEL.
DEFAULT_MODEL = "gpt-4.1-mini"


# Parameters differ by model family (verified live 2026-11-28 on this account):
# gpt-6 / gpt-5.x reject max_tokens and temperature=0 and burn the cap on hidden reasoning unless
# reasoning_effort="none"; gpt-5 / gpt-5-mini / gpt-5-nano take "minimal"; gpt-4o / gpt-4.1 families are
# classic chat models and reject reasoning_effort. Local servers (llama.cpp) take max_tokens + temperature.
def _caps(extract: int, reply: int, **extra) -> dict:
    return {"extract": {"max_completion_tokens": extract, **extra}, "reply": {"max_completion_tokens": reply, **extra}}


def openai_limits(model: str) -> dict:
    if re.match(r"gpt-5(-|$)", model):
        return _caps(150, 80, reasoning_effort="minimal")
    if re.match(r"(gpt-5\.|gpt-6)", model):
        return _caps(150, 80, reasoning_effort="none")
    return _caps(150, 80, temperature=0)


CLASSIC_LIMITS = {"extract": {"max_tokens": 300, "temperature": 0}, "reply": {"max_tokens": 80, "temperature": 0}}


def chat_json(client, model: str, transcript: str, ctx: dict, limits: dict | None = None) -> dict:
    # llama.cpp's OpenAI-compatible server accepts this same json_schema form (grammar-constrained)
    fmt = {"type": "json_schema", "json_schema": {"name": "command", "strict": True, "schema": SCHEMA}}
    sys = system(ctx)
    r = client.chat.completions.create(
        model=model, response_format=fmt, **(limits or openai_limits(model))["extract"],
        messages=[{"role": "system", "content": sys}, {"role": "user", "content": transcript}])
    return json.loads(r.choices[0].message.content)


def _reply_cap(kw: dict, message: str) -> dict:
    """Long messages (a stock overview) need more room than the default 80 tokens; Indic scripts use many tokens per word."""
    k = "max_completion_tokens" if "max_completion_tokens" in kw else "max_tokens"
    return {**kw, k: max(kw[k], min(400, len(message) * 2))}


def chat_text(client, model: str, utterance: str, message: str, language, limits: dict | None = None) -> str:
    r = client.chat.completions.create(model=model, timeout=10, **_reply_cap((limits or openai_limits(model))["reply"], message), messages=[
        {"role": "system", "content": REPLY_SYSTEM}, {"role": "user", "content": reply_user(utterance, message, language)}])
    return r.choices[0].message.content.strip()


def reply(utterance: str, message: str, language) -> str:
    from openai import OpenAI

    return chat_text(OpenAI(api_key=os.environ["OPENAI_API_KEY"]), os.environ.get("LLM_MODEL") or DEFAULT_MODEL,
                     utterance, message, language)


def extract(transcript: str, ctx: dict) -> dict:
    from openai import OpenAI

    return chat_json(OpenAI(api_key=os.environ["OPENAI_API_KEY"]), os.environ.get("LLM_MODEL") or DEFAULT_MODEL,
                     transcript, ctx)
