"""Anthropic adapter: structured JSON extraction and replies.

Verified 2026-11-29 against the official docs:
- model id: claude-haiku-5-5 (the id is also its alias), https://platform.claude.com/docs/en/models/haiku-5-5/overview
- Haiku 5.5 rejects non-default temperature/top_p/top_k with 400, so none are sent;
  adaptive thinking is on by default and counts toward max_tokens, so we send thinking={"type":"disabled"}
  (accepted at effort high or below; default effort is medium). https://platform.claude.com/docs/en/build-with-claude/thinking
  and https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-haiku-5-5
- structured outputs: output_config={"format":{"type":"json_schema","schema":...}}, stable, no beta header; the JSON comes
  back as a normal text block. Schema limits (no type arrays shown, additionalProperties false only):
  https://platform.claude.com/docs/en/build-with-claude/structured-outputs
Not verified live (no key at write time). Override the model with LLM_MODEL.
"""

import json
import os

from .prompt import REPLY_SYSTEM, SCHEMA, reply_user, system

DEFAULT_MODEL = "claude-haiku-5-5"


def _model() -> str:
    return os.environ.get("LLM_MODEL") or DEFAULT_MODEL


def _nullable(s):
    """{'type': ['string','null']} -> {'anyOf': [{'type':'string'},{'type':'null'}]}: docs list anyOf and null, not type arrays."""
    if isinstance(s, list):
        return [_nullable(x) for x in s]
    if not isinstance(s, dict):
        return s
    s = {k: _nullable(v) for k, v in s.items()}
    t = s.get("type")
    if isinstance(t, list):
        rest = {k: v for k, v in s.items() if k != "type"}
        return {"anyOf": [{**rest, "type": x} if x != "null" else {"type": "null"} for x in t]}
    return s


API_SCHEMA = _nullable(SCHEMA)
# thinking off: no hidden tokens in max_tokens, lower latency and cost; no sampling params (rejected by the model)
_BASE = {"thinking": {"type": "disabled"}}


def _client(timeout: float):
    import anthropic  # optional dependency

    return anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], timeout=timeout, max_retries=0)


def _text(r) -> str:
    if getattr(r, "stop_reason", None) in ("refusal", "max_tokens"):
        raise ValueError(f"anthropic stop_reason {r.stop_reason}")
    t = "".join(b.text for b in r.content if getattr(b, "type", None) == "text").strip()
    if not t:
        raise ValueError("anthropic returned no text block")
    return t


def extract(transcript: str, ctx: dict) -> dict:
    r = _client(15).messages.create(
        model=_model(), max_tokens=350, system=system(ctx), messages=[{"role": "user", "content": transcript}],
        output_config={"format": {"type": "json_schema", "schema": API_SCHEMA}}, **_BASE)
    out = json.loads(_text(r))
    if not isinstance(out, dict) or "intent" not in out:
        raise ValueError("anthropic returned no command")
    return out


def reply(utterance: str, message: str, language) -> str:
    r = _client(10).messages.create(
        model=_model(), max_tokens=max(80, min(400, len(message) * 2)), system=REPLY_SYSTEM,
        messages=[{"role": "user", "content": reply_user(utterance, message, language)}], **_BASE)
    return _text(r)
