"""Local OpenAI-compatible server adapter for the local-llm profile."""

import os

from .openai_llm import CLASSIC_LIMITS, chat_json, chat_text


def _client():
    from openai import OpenAI

    # Never send the OpenAI key to a local server: it has its own optional LLM_API_KEY.
    return OpenAI(base_url=os.environ["LLM_BASE_URL"], api_key=os.environ.get("LLM_API_KEY") or "local",
                  timeout=15, max_retries=0)


def extract(transcript: str, ctx: dict) -> dict:
    """OpenAI-compatible server (llama.cpp, Ollama); json_schema response_format, schema-constrained."""
    return chat_json(_client(), os.environ.get("LLM_MODEL") or "local", transcript, ctx, CLASSIC_LIMITS)


def reply(utterance: str, message: str, language) -> str:
    return chat_text(_client(), os.environ.get("LLM_MODEL") or "local", utterance, message, language, CLASSIC_LIMITS)
