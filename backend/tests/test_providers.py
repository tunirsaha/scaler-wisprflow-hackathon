import pytest

from app.llm import base as llm
from app.stt import base as stt


@pytest.fixture(autouse=True)
def reset_sel():
    yield
    llm.selected = stt.selected = None


def opts(j, k):
    return {o["id"]: o for o in j[k]["options"]}


def test_get_no_keys(client):
    j = client.get("/api/providers").json()
    assert j["llm"]["selected"] == "rules" and opts(j, "llm")["rules"]["available"]
    assert opts(j, "llm")["openai"]["reason"] == "key not set"
    assert opts(j, "llm")["local"]["reason"] == "LLM_BASE_URL not set"
    assert opts(j, "stt")["wispr"] == {"id": "wispr", "label": "Wispr Flow", "available": False, "reason": "key not set"}


def test_local_unreachable(client, monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:9/v1")
    assert opts(client.get("/api/providers").json(), "llm")["local"]["reason"] == "unreachable"
    assert client.post("/api/providers", json={"llm": "local"}).status_code == 400


def test_switch_overrides_env_and_health(client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setenv("WISPR_API_KEY", "x")
    assert client.get("/api/health").json()["llm"]["provider"] == "openai"
    r = client.post("/api/providers", json={"llm": "anthropic", "stt": "wispr"})
    assert r.status_code == 200 and r.json()["llm"]["selected"] == "anthropic"
    h = client.get("/api/health").json()
    assert h["llm"]["provider"] == "anthropic" and h["llm"]["model"] == "claude-haiku-5-5" and h["stt"]["provider"] == "wispr"


def test_bad_ids_400_and_no_partial_apply(client):
    assert client.post("/api/providers", json={"llm": "nope"}).status_code == 400
    assert client.post("/api/providers", json={"stt": "sarvam", "llm": "rules"}).status_code == 400
    assert llm.selected is None


def test_whisper_local_needs_model_then_autoselects(client, tmp_path, monkeypatch):
    monkeypatch.setenv("WHISPER_MODEL_DIR", str(tmp_path / "missing"))
    o = {x["id"]: x for x in client.get("/api/providers").json()["stt"]["options"]}["whisper_local"]
    assert o["available"] is False and o["reason"] == "model not in models/"
    assert client.post("/api/providers", json={"stt": "whisper_local"}).status_code == 400
    assert client.get("/api/health").json()["stt"]["mode"] == "none"
    (tmp_path / "m").mkdir()
    (tmp_path / "m" / "model.bin").write_bytes(b"x")
    monkeypatch.setenv("WHISPER_MODEL_DIR", str(tmp_path / "m"))
    assert client.get("/api/health").json()["stt"] == {"provider": "whisper_local", "mode": "live"}
    assert client.post("/api/providers", json={"stt": "whisper_local"}).status_code == 200


def test_whisper_local_result_is_labelled_whisper_local(client, tmp_path, monkeypatch):
    (tmp_path / "model.bin").write_bytes(b"x")
    monkeypatch.setenv("WHISPER_MODEL_DIR", str(tmp_path))
    from app.stt import whisper_local

    monkeypatch.setattr(whisper_local, "transcribe", lambda a, f: whisper_local.STTResult("10 bags of cement received", "en", "whisper_local"))
    r = client.post("/api/voice", files={"audio": ("a.webm", b"abc", "audio/webm")}).json()
    sp = next(s for s in r["stages"] if s["id"] == "speech")
    assert sp["status"] == "success" and sp["provider"] == "whisper_local"


def test_non_url_webhook_value_is_ignored(client, monkeypatch):
    monkeypatch.setenv("CONNECTOR_WEBHOOK_URL", "# optional; if set, approved actions POST here")
    assert client.get("/api/health").json()["connector"] == {"mode": "simulated"}


def test_comment_text_values_are_treated_as_unset(monkeypatch):
    import importlib

    import app

    for k in ("LLM_MODEL", "WISPR_API_KEY", "LLM_BASE_URL"):
        monkeypatch.setenv(k, "# optional; copied from the template")
    importlib.reload(app)
    import os

    assert all(k not in os.environ for k in ("LLM_MODEL", "WISPR_API_KEY", "LLM_BASE_URL"))
