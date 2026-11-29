"""ERP connector: posts booked actions to a webhook, or simulates them when no webhook is set."""

import os

import httpx


def _url() -> str | None:
    """Only a real http(s) URL counts: a stray value such as a pasted '# comment' must not break approvals."""
    u = (os.environ.get("CONNECTOR_WEBHOOK_URL") or "").strip()
    return u if u.lower().startswith(("http://", "https://")) else None


def mode() -> str:
    return "webhook" if _url() else "simulator"


def send(payload: dict, ref: str) -> dict:
    """Returns {ok, reference, simulated, error}. Webhook counts as done only on 2xx."""
    url = _url()
    if not url:
        return {"ok": True, "reference": ref, "simulated": True, "error": None}
    try:
        r = httpx.post(url, json={**payload, "reference": ref}, timeout=10)
        ok = 200 <= r.status_code < 300
        return {"ok": ok, "reference": ref if ok else None, "simulated": False,
                "error": None if ok else f"webhook HTTP {r.status_code}"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "reference": None, "simulated": False, "error": f"webhook error: {type(e).__name__}"}
