import pytest

from app.llm import base, local_llm, rules
from test_app import demo, say  # noqa: F401


@pytest.fixture
def fake(demo, monkeypatch):
    demo.mp = monkeypatch
    monkeypatch.setenv("LLM_PROVIDER", "local")
    monkeypatch.setenv("LLM_BASE_URL", "http://x")
    monkeypatch.setattr(local_llm, "extract", rules.extract)
    return demo


def test_reply_replaced_numbers_kept(fake):
    fake.mp.setattr(local_llm, "reply", lambda u, m, lang: "ঠিক আছে: " + m)
    r = say(fake, "10 bags of cement received at Tower A")["result"]
    assert r["reply"].startswith("ঠিক আছে") and r["reply_provider"] == "local" and r["reply_ms"] >= 0


def test_guard_rejects_changed_number(fake):
    fake.mp.setattr(local_llm, "reply", lambda u, m, lang: m.replace("10", "11"))
    r = say(fake, "10 bags of cement received at Tower A")["result"]
    assert r["reply"] == r["message"] and r["reply_provider"] == "none"


def test_guard_decimals_thousands():
    assert base._nums("7.5 and 4000") == base._nums("4,000 7.5")
    assert base._nums("7.5") != base._nums("7")


def test_no_key_fallback(demo):
    r = say(demo, "10 bags of cement received at Tower A")["result"]
    assert r["reply"] == r["message"] and r["reply_provider"] == "none"


def test_exception_fallback(fake):
    def boom(*a):
        raise RuntimeError
    fake.mp.setattr(local_llm, "reply", boom)
    assert say(fake, "10 bags of cement received at Tower A")["result"]["reply_provider"] == "none"


def test_approve_and_reject_reply(fake):
    fake.mp.setattr(local_llm, "reply", lambda u, m, lang: "R " + m)
    r = say(fake, "We need 15 bags of cement at Tower A")
    assert r["result"]["status"] == "pending_approval"
    a = fake.post(f"/api/actions/{r['action_id']}/approve").json()["result"]
    assert a["status"] == "completed" and a["reply"].startswith("R ") and a["reply_provider"] == "local"
    r = say(fake, "We need 15 bags of cement at Tower A")
    j = fake.post(f"/api/actions/{r['action_id']}/reject").json()["result"]
    assert j["reply"].startswith("R ")


def test_guard_rejects_extra_number(fake):
    fake.mp.setattr(local_llm, "reply", lambda u, m, lang: m + " 5")
    r = say(fake, "10 bags of cement received at Tower A")["result"]
    assert r["reply"] == r["message"] and r["reply_provider"] == "none"
