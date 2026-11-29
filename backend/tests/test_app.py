import pytest


@pytest.fixture
def demo(client):
    assert client.post("/api/demo-data").status_code == 200
    return client


def bc(c):
    """Demo data is Tower A only; add the old Tower B / C sets."""
    for site, mats in {"Tower B": [("Cement", "BAG", 25), ("Steel", "KG", 500), ("Sand", "TON", 12)],
                       "Tower C": [("Cement", "BAG", 0), ("Bricks", "NOS", 1500), ("Paint", "LITRE", 40)]}.items():
        assert c.post("/api/sites", json={"name": site}).status_code == 200
        for n, u, o in mats:
            assert c.post("/api/materials", json={"site": site, "name": n, "unit": u, "opening_stock": o}).status_code == 200
    return c


def say(c, text, location=None):
    r = c.post("/api/text", json={"text": text, **({"location": location} if location else {})})
    assert r.status_code == 200
    return r.json()


def cement(c):
    return next(m["stock"] for m in c.get("/api/stock").json() if m["material"] == "Cement")


def stage(r, sid):
    return next(s for s in r["stages"] if s["id"] == sid)


def test_no_keys_startup_and_health(client):
    h = client.get("/api/health").json()
    assert h == {"stt": {"provider": "none", "mode": "none"}, "llm": {"provider": "rules", "mode": "simulated"},
                 "connector": {"mode": "simulated"}, "db": "ok"}
    r = client.post("/api/voice", files={"audio": ("a.wav", b"RIFFxxxx", "audio/wav")})
    assert r.status_code == 200
    assert stage(r.json(), "speech")["status"] == "failed" and stage(r.json(), "speech")["note"] == "key not set"
    assert r.json()["result"]["status"] == "failed"


def test_missing_llm_key_is_failed_stage_not_500(client, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    assert client.get("/api/health").json()["llm"]["mode"] == "key not set"
    r = say(client, "10 bags of cement received")
    assert stage(r, "extract")["status"] == "failed" and stage(r, "extract")["note"] == "key not set"
    assert stage(r, "validate")["status"] == "skipped"


def test_receipt_increases_stock(client, demo):
    r = say(client, "10 bags of cement received at Tower A")
    assert r["result"]["status"] == "completed" and r["result"]["reference"].startswith("GRN-")
    assert r["result"]["simulated"] is True and stage(r, "extract")["status"] == "simulated"
    assert [s["id"] for s in r["stages"]] == ["audio", "speech", "extract", "validate", "workflow", "connector"]
    assert cement(client) == 18


def test_issue_with_enough_stock(client, demo):
    r = say(client, "need 5 bags cement at Tower A")
    assert r["result"]["status"] == "completed" and r["result"]["reference"].startswith("ISS-")
    assert cement(client) == 3


def test_issue_shortage_then_approve_creates_pr(client, demo):
    r = say(client, "need 15 bags cement at Tower A")
    res = r["result"]
    assert res["status"] == "pending_approval" and res["needs_approval"]
    assert (res["validation"]["available"], res["validation"]["requested"], res["validation"]["short"]) == (8, 15, 7)
    assert res["proposed"]["intent"] == "PURCHASE_REQUEST" and res["proposed"]["quantity"] == 7
    assert cement(client) == 8
    a = client.post(f"/api/actions/{r['action_id']}/approve").json()
    assert a["result"]["status"] == "completed" and a["result"]["reference"].startswith("PR-")
    assert stage(a, "connector")["status"] == "simulated"
    assert cement(client) == 8  # PR does not move stock


def test_reject_pending(client, demo):
    r = say(client, "need 15 bags cement at Tower A")
    a = client.post(f"/api/actions/{r['action_id']}/reject").json()
    assert a["result"]["status"] == "rejected"
    assert client.post(f"/api/actions/{r['action_id']}/approve").json()["result"]["status"] == "rejected"


def test_idempotent_double_approve(client, demo):
    r = say(client, "need 15 bags cement at Tower A")
    a1 = client.post(f"/api/actions/{r['action_id']}/approve").json()
    a2 = client.post(f"/api/actions/{r['action_id']}/approve").json()
    assert a1 == a2
    from app import db
    with db.conn() as c:
        assert c.execute("SELECT COUNT(*) FROM purchase_requests").fetchone()[0] == 1


def test_stock_query(client, demo):
    r = say(client, "how much cement is in stock at Tower A")
    assert r["result"]["status"] == "answered" and "8" in r["result"]["message"]
    assert stage(r, "connector")["status"] == "skipped"


def test_unit_mismatch_and_bad_input(demo):
    r = say(demo, "10 tons of cement received at Tower A")
    assert r["result"]["status"] == "rejected"
    assert r["result"]["message"] == "Unit mismatch: cement is tracked in bags, you said tons"
    assert stage(r, "validate")["status"] == "failed" and stage(r, "connector")["status"] == "skipped"
    assert say(demo, "x")["result"]["status"] == "needs_clarification"


def test_validation_unit():
    from app import validation
    row = {"material": "Cement", "stock": 1, "unit": "BAG"}
    v = validation.validate({"intent": "MATERIAL_RECEIPT", "site": "A", "material": "Cement", "quantity": -3, "unit": "BAG"},
                            ["A"], lambda s, m: row)
    assert not v["ok"] and v["messages"] == ["Quantity must be a positive number"]


def test_patch_quantity_reruns_validation(client, demo):
    r = say(client, "need 15 bags cement at Tower A")
    p = client.patch(f"/api/actions/{r['action_id']}", json={"quantity": 6}).json()
    assert p["result"]["status"] == "completed" and cement(client) == 2


@pytest.mark.parametrize("text,intent,material,qty", [
    ("10 bags of cement received", "MATERIAL_RECEIPT", "Cement", 10),
    ("15 bags cement chahiye", "MATERIAL_ISSUE", "Cement", 15),
    ("10 बोरी सीमेंट आ गया", "MATERIAL_RECEIPT", "Cement", 10),
    ("मुझे १५ बोरी सीमेंट चाहिए", "MATERIAL_ISSUE", "Cement", 15),
    ("10 bori cement aaya", "MATERIAL_RECEIPT", "Cement", 10),
    ("स्टॉक में कितना सीमेंट है", "STOCK_QUERY", "Cement", None),
    ("stock mein kitna cement hai", "STOCK_QUERY", "Cement", None),
    ("১০ বস্তা সিমেন্ট এসেছে", "MATERIAL_RECEIPT", "Cement", 10),
    ("১৫ বস্তা সিমেন্ট লাগবে", "MATERIAL_ISSUE", "Cement", 15),
    ("স্টকে কত সিমেন্ট আছে", "STOCK_QUERY", "Cement", None),
])
def test_rules_multilingual(text, intent, material, qty):
    from app.llm import rules
    c = rules.extract(text, {"materials": [{"site": "Tower A", "material": "Cement", "unit": "BAG"}]})
    assert (c["intent"], c["material"], c["quantity"]) == (intent, material, qty), c
    assert c["needs_clarification"] is None


def sites_of(c):
    return {s["name"]: s["materials"] for s in c.get("/api/setup").json()["sites"]}


def test_empty_start_and_no_sites_rejected(client):
    assert client.get("/api/setup").json()["sites"] == [] and client.get("/api/stock").json() == []
    assert {u["code"] for u in client.get("/api/setup").json()["units"]} == {"BAG", "NOS", "KG", "TON", "LITRE"}
    r = say(client, "10 bags of cement received")
    assert r["result"]["status"] == "rejected"
    assert r["result"]["message"] == "No sites set up yet. Add a site or load demo data."


def test_setup_crud_and_409(client):
    assert client.post("/api/sites", json={"name": "Yard"}).json() == {"name": "Yard"}
    assert client.post("/api/sites", json={"name": "yard"}).status_code == 409
    assert client.post("/api/sites", json={"name": " "}).status_code == 422
    assert client.post("/api/materials", json={"site": "Nope", "name": "X", "unit": "BAG"}).status_code == 404
    assert client.post("/api/materials", json={"site": "Yard", "name": "X", "unit": "FOO"}).status_code == 422
    m = client.post("/api/materials", json={"site": "Yard", "name": "Cement", "unit": "BAG", "opening_stock": 10}).json()
    assert m["stock"] == 10
    assert client.post("/api/materials", json={"site": "Yard", "name": "cement", "unit": "BAG"}).status_code == 409
    p = client.patch(f"/api/materials/{m['id']}", json={"opening_stock": 12, "unit": "KG"}).json()
    assert (p["opening_stock"], p["unit"]) == (12, "KG")
    client.patch(f"/api/materials/{m['id']}", json={"unit": "BAG"})
    assert say(client, "5 bags of cement received")["result"]["status"] == "completed"  # single site: used implicitly
    assert client.patch(f"/api/materials/{m['id']}", json={"unit": "KG"}).status_code == 409
    assert client.delete(f"/api/materials/{m['id']}").status_code == 409
    assert client.delete("/api/sites/Yard").status_code == 409
    client.post("/api/reset")
    assert client.delete(f"/api/materials/{m['id']}").status_code == 200
    assert client.delete("/api/sites/Yard").status_code == 200
    assert client.delete("/api/sites/Yard").status_code == 404
    assert client.get("/api/setup").json()["sites"] == []


def test_unit_conversion_kg_to_ton(demo):
    r = say(demo, "500 kg steel received at Tower A")  # Tower A steel is TON, stock 2
    assert r["result"]["status"] == "completed", r["result"]["message"]
    assert r["result"]["validation"]["quantity"] == 0.5 and r["result"]["validation"]["converted"] is True
    assert next(m for m in sites_of(demo)["Tower A"] if m["name"] == "Steel")["stock"] == 2.5


def test_unit_mismatch_dimension(demo):
    r = say(demo, "10 kg cement received at Tower A")
    assert r["result"]["status"] == "rejected"
    assert r["result"]["message"] == "Unit mismatch: cement is tracked in bags, you said kg"


def test_unknown_site_and_unset_material(demo):
    bc(demo)
    r = say(demo, "10 bags of cement received at Tower D")
    assert r["result"]["status"] == "rejected"
    assert r["result"]["message"] == "Unknown site 'Tower D'. Known sites: Tower A, Tower B, Tower C."
    r = say(demo, "10 bags of cement received at Tower C")  # Tower C has cement (0)
    assert r["result"]["status"] == "completed"
    r = say(demo, "10 kg steel received at Tower C")
    assert r["result"]["message"] == "'Steel' is not set up at Tower C. Add it in setup."


def test_site_clarification_and_single_site(demo):
    bc(demo)
    r = say(demo, "How much cement is in stock")
    assert r["result"]["status"] == "needs_clarification"
    assert r["result"]["message"] == "Which site? Tower A / Tower B / Tower C"
    demo.delete("/api/setup")
    demo.post("/api/sites", json={"name": "Only"})
    demo.post("/api/materials", json={"site": "Only", "name": "Cement", "unit": "BAG", "opening_stock": 3})
    r = say(demo, "How much cement is in stock")
    assert r["result"]["status"] == "answered" and r["result"]["command"]["site"] == "Only"


def test_bengali_hindi_site(demo):
    bc(demo)
    r = say(demo, "20 বস্তা সিমেন্ট এসেছে টাওয়ার সি-তে")
    assert r["result"]["status"] == "completed" and r["result"]["command"]["site"] == "Tower C"
    r = say(demo, "टावर बी में 5 बोरी सीमेंट आ गया")
    assert r["result"]["command"]["site"] == "Tower B" and r["result"]["status"] == "completed"


def test_demo_idempotent(client):
    client.post("/api/demo-data")
    first = client.get("/api/setup").json()
    client.post("/api/demo-data")
    assert client.get("/api/setup").json() == first
    assert [s["name"] for s in first["sites"]] == ["Tower A"] and len(first["sites"][0]["materials"]) == 4
    a = first["sites"][0]
    assert (a["lat"], a["lng"], a["radius_m"]) == (12.9716, 77.5946, 150)


def test_reset_keeps_setup_wipe_clears_all(demo):
    bc(demo)
    say(demo, "10 bags of cement received at Tower A")
    assert demo.post("/api/reset").json() == {"ok": True}
    assert cement(demo) == 8 and demo.get("/api/actions").json() == []
    assert len(demo.get("/api/setup").json()["sites"]) == 3
    say(demo, "10 bags of cement received at Tower A")
    assert demo.delete("/api/setup").json() == {"ok": True}
    assert demo.get("/api/setup").json()["sites"] == [] and demo.get("/api/stock").json() == []
    assert demo.get("/api/actions").json() == []


def test_migrates_old_materials_schema(tmp_path, monkeypatch):
    import sqlite3
    from app import db
    p = tmp_path / "old.db"
    c = sqlite3.connect(p)
    c.executescript("CREATE TABLE materials(site TEXT, name TEXT, unit TEXT, stock REAL, PRIMARY KEY(site, name));"
                    "INSERT INTO materials VALUES('Tower A','Cement','BAG',8);"
                    "CREATE TABLE ledger(id INTEGER PRIMARY KEY AUTOINCREMENT, action_id INTEGER, material TEXT,"
                    "delta REAL, unit TEXT, site TEXT, ref TEXT, created_at TEXT);"
                    "INSERT INTO ledger(material, delta, site) VALUES('Cement', 5, 'Tower A');")
    c.commit()
    c.close()
    monkeypatch.setenv("DB_PATH", str(p))
    db.init()
    db.init()  # idempotent
    assert db.setup()["sites"] == [] and db.health() == "ok"
    db.demo()
    assert db.stock("Tower A")[0]["stock"] == 8
