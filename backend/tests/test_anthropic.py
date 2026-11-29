import json
from types import SimpleNamespace as NS

import anthropic
import pytest

from app import providers
from app.llm import anthropic_llm as A, base
from test_app import demo, say  # noqa: F401

CMD = {"version": 1, "intent": "MATERIAL_RECEIPT", "site": "Tower A", "material": "Cement", "quantity": 10, "unit": "bag",
       "confidence": 0.9, "evidence": "10 bags", "needs_clarification": None, "person": None, "headcount": None,
       "task": None, "percent": None, "to_site": None, "materials": None}


def fake_client(monkeypatch, blocks, stop="end_turn"):
    calls = []

    class C:
        def __init__(self, **kw):
            calls.append(("init", kw))
            self.messages = NS(create=lambda **kw: calls.append(("create", kw)) or NS(content=blocks, stop_reason=stop))

    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.setattr(anthropic, "Anthropic", C)
    return calls


def txt(s):
    return NS(type="text", text=s)


def test_extract_parses_json_and_sends_safe_params(monkeypatch):
    calls = fake_client(monkeypatch, [NS(type="thinking"), txt(json.dumps(CMD))])
    assert A.extract("received 10 bags", {"sites": [], "units": ["bag"]}) == CMD
    kw = calls[-1][1]
    assert kw["model"] == "claude-haiku-5-5" and kw["max_tokens"] <= 400 and kw["thinking"] == {"type": "disabled"}
    assert not {"temperature", "top_p", "top_k"} & kw.keys()
    fmt = kw["output_config"]["format"]
    assert fmt["type"] == "json_schema" and set(fmt["schema"]["required"]) == set(CMD)
    assert fmt["schema"]["properties"]["site"] == {"anyOf": [{"type": "string"}, {"type": "null"}]}
    assert calls[0][1]["timeout"] <= 15


def test_model_override(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "claude-x")
    calls = fake_client(monkeypatch, [txt(json.dumps(CMD))])
    A.extract("t", {})
    assert calls[-1][1]["model"] == "claude-x" and "claude-x" in providers.model("anthropic")


@pytest.mark.parametrize("blocks,stop", [([NS(type="tool_use")], "end_turn"), ([txt("sorry")], "end_turn"),
                                         ([txt('{"intent": "UNK')], "max_tokens"), ([], "refusal"), ([txt("[1]")], "end_turn")])
def test_extract_bad_response_raises(monkeypatch, blocks, stop):
    fake_client(monkeypatch, blocks, stop)
    with pytest.raises(Exception):
        A.extract("t", {})


def test_reply_text_and_cap(monkeypatch):
    calls = fake_client(monkeypatch, [txt("  ठीक है: 10  ")])
    assert A.reply("u", "10 bags", "hi") == "ठीक है: 10"
    kw = calls[-1][1]
    assert kw["max_tokens"] == 80 and not {"temperature", "top_p", "top_k"} & kw.keys()
    A.reply("u", "x" * 150, None)
    assert calls[-1][1]["max_tokens"] == 300


def test_key_not_set(demo, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    o = next(x for x in providers.get()["llm"]["options"] if x["id"] == "anthropic")
    assert o["reason"] == "key not set" and "claude-haiku-5-5" in o["label"]
    with pytest.raises(base.KeyNotSet):
        base.extract("hi")
    r = demo.post("/api/text", json={"text": "10 bags of cement received at Tower A"})
    assert r.status_code == 200 and "key not set" in json.dumps(r.json()).lower()
