import pytest
from fastapi.testclient import TestClient

from app.main import app  # imported first: loads repo .env, which the fixture then strips

KEYS = ["SARVAM_API_KEY", "WISPR_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "LLM_BASE_URL", "STT_PROVIDER",
        "LLM_PROVIDER", "LLM_MODEL", "CONNECTOR_WEBHOOK_URL"]


@pytest.fixture
def client(tmp_path, monkeypatch):
    for k in KEYS:  # app import may have loaded the real .env; tests must be keyless and offline
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    with TestClient(app) as c:
        yield c
