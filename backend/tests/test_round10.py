from datetime import date, timedelta

from app import db, insights

T = date(2026, 1, 10)
S = {T - timedelta(days=i): q for i, q in enumerate([6, 7, 5, 8, 6, 7, 6])}


def test_forecast_levels_and_zero_rate():
    f = insights.forecast(S, T, 8)
    assert f["daily_rate"] == 6.43 and f["days_left"] == 1.2 and f["suggested_reorder"] == 37 and f["level"] == "critical"
    assert insights.forecast(S, T, 30)["level"] == "soon" and insights.forecast(S, T, 100)["level"] == "ok"
    assert insights.forecast(S, T, 100)["suggested_reorder"] == 0
    z = insights.forecast({}, T, 5)
    assert z["days_left"] is None and z["level"] == "ok" and z["suggested_reorder"] == 0


def test_outlier():
    p = [7, 6, 8, 7, 7, 6, 8]
    o = insights.outlier(30, p)
    assert o == {"typical": 7, "ratio": 4.3}
    assert insights.outlier(8, p) is None
    assert insights.outlier(30, p[:4]) is None  # needs 5 days


def _issue(client, text="We need 30 bags of cement at Tower A"):
    return client.post("/api/text", json={"text": text}).json()


def test_demo_history_idempotent_and_ledger_untouched(client):
    client.post("/api/demo-data")
    client.post("/api/demo-data")
    with db.conn() as c:
        assert c.execute("SELECT COUNT(*) FROM demo_usage").fetchone()[0] == 28
        assert c.execute("SELECT COUNT(*) FROM ledger").fetchone()[0] == 0
    assert client.get("/api/stock").json()[0]["stock"] == 8
    i = client.get("/api/insights").json()
    assert i["uses_demo_history"] is True and i["unusual"] == []
    cem = next(f for f in i["forecast"] if f["material"] == "Cement")
    assert cem["level"] == "critical" and cem["days_left"] == 1.2 and cem["suggested_reorder"] == 37
    assert i["forecast"][0]["material"] == "Cement"  # fewest days left first


def test_reset_keeps_demo_history_and_wipe_clears_it(client):
    client.post("/api/demo-data")
    client.post("/api/reset")
    assert client.get("/api/insights").json()["uses_demo_history"] is True
    client.delete("/api/setup")
    assert client.get("/api/insights").json() == {"method": insights.METHOD, "uses_demo_history": False, "forecast": [], "unusual": []}


def test_unusual_issue_completes_with_warning(client):
    client.post("/api/demo-data")
    client.post("/api/text", json={"text": "Received 40 bags of cement at Tower A"})
    r = _issue(client)
    assert r["result"]["status"] == "completed"
    assert "Unusual: 30 bags is about" in r["result"]["message"] and r["result"]["insight"]["kind"] == "unusual"
    assert next(s for s in r["stages"] if s["id"] == "validate")["status"] == "warning"
    assert client.get("/api/stock").json()[0]["stock"] == 18
    u = client.get("/api/insights").json()["unusual"]
    assert len(u) == 1 and u[0]["quantity"] == 30 and u[0]["action_id"] == r["action_id"]


def test_normal_issue_not_flagged(client):
    client.post("/api/demo-data")
    r = _issue(client, "We need 5 bags of cement at Tower A")
    assert "insight" not in r["result"] and "Unusual" not in r["result"]["message"]
