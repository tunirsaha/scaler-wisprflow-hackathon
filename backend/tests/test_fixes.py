from app.llm import rules


def _txt(c, t):
    return c.post("/api/text", json={"text": t}).json()["result"]


def _site(c, n, mats=()):
    c.post("/api/sites", json={"name": n})
    return [c.post("/api/materials", json={"site": n, "name": m, "unit": u, "opening_stock": o}).json() for m, u, o in mats]


def test_case_insensitive_join_and_demo_reuse(client):
    client.post("/api/sites", json={"name": "tower a"})
    client.post("/api/demo-data")
    s = client.get("/api/setup").json()["sites"]
    assert [x["name"] for x in s] == ["tower a"] and len(s[0]["materials"]) == 4
    r = _txt(client, "received 10 bags of cement at tower a")
    assert r["status"] == "completed" and "Stock now 18 bags" in r["message"]
    assert next(m for m in client.get("/api/stock").json() if m["material"] == "Cement")["stock"] == 18


def test_huge_numbers_and_long_text(client):
    _site(client, "A", [("Cement", "BAG", 5)])
    r = client.post("/api/text", json={"text": "need " + "9" * 400 + " bags of cement"})
    assert r.status_code == 200 and r.json()["result"]["status"] == "needs_clarification"
    assert "quantity" in r.json()["result"]["message"]
    assert client.post("/api/text", json={"text": "x" * 2001}).status_code == 422
    from app.pipeline import normalize
    assert normalize({"quantity": 1e10})["quantity"] is None and normalize({"quantity": 10**400})["quantity"] is None
    assert normalize({"headcount": float("inf"), "percent": float("nan")})["headcount"] is None


def test_negative_stock_via_patch(client):
    (m,) = _site(client, "A", [("Cement", "BAG", 5)])
    assert _txt(client, "need 5 bags of cement")["status"] == "completed"
    r = client.patch(f"/api/materials/{m['id']}", json={"opening_stock": 0})
    assert r.status_code == 409 and "negative" in r.json()["detail"]
    assert client.patch(f"/api/materials/{m['id']}", json={"opening_stock": 9}).json()["stock"] == 4


def test_rules_site_boundaries():
    ctx = {"sites": ["Gamma"], "materials": [], "checkpoints": []}
    x = lambda t, s: rules.extract(t, {**ctx, "sites": s})["site"]
    assert x("received 5 bags of cement at Gamma Plant", ["Alpha"]) == "Gamma Plant"
    assert x("received 5 bags of cement at D", ["A", "B", "C"]) == "D"
    assert x("received 5 bags of cement at Plot 77", ["Plot 7"]) == "Plot 77"
    assert x("received 5 bags of cement at Plot 7", ["Plot 7", "Plot 77"]) == "Plot 7"
    assert x("received 5 bags of cement", ["A", "B", "C"]) is None


def test_rules_unknown_site_rejected(client):
    _site(client, "Alpha", [("Cement", "BAG", 5)])
    assert _txt(client, "received 5 bags of cement at Gamma Plant")["status"] == "rejected"


def test_slash_names_deletable(client):
    client.post("/api/sites", json={"name": "A/B"})
    client.post("/api/checkpoints", json={"name": "Cast/Pour"})
    assert client.patch("/api/sites/A%2FB", json={"radius_m": 50}).status_code == 200
    assert client.delete("/api/sites/A%2FB").status_code == 200
    assert client.delete("/api/checkpoints/Cast%2FPour").status_code == 200


def test_approve_after_delete_and_site_with_pr(client):
    (m,) = _site(client, "A", [("Cement", "BAG", 2)])
    r = client.post("/api/text", json={"text": "need 5 bags of cement at A"}).json()
    assert r["result"]["status"] == "pending_approval"
    client.delete(f"/api/materials/{m['id']}")
    a = client.post(f"/api/actions/{r['action_id']}/approve").json()["result"]
    assert a["status"] == "rejected" and "no longer set up" in a["message"]
    assert client.get("/api/purchase-requests").json() == []
    (m,) = _site(client, "B", [("Cement", "BAG", 2)])
    r = client.post("/api/text", json={"text": "need 5 bags of cement at B"}).json()
    assert client.post(f"/api/actions/{r['action_id']}/approve").json()["result"]["status"] == "completed"
    assert client.delete("/api/sites/B").status_code == 409


def test_pronoun_person_is_not_a_name():
    from app.pipeline import normalize

    for p in ("me", "Me", "I", "myself", "you"):
        assert normalize({"intent": "ATTENDANCE_OUT", "person": p})["person"] is None
    assert normalize({"intent": "ATTENDANCE_OUT", "person": "Ramesh"})["person"] == "Ramesh"
