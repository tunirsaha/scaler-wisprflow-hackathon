import sqlite3

from app import db
from test_app import demo, say  # noqa: F401


def test_shortage_approve_raises_request(demo):
    r = say(demo, "need 15 bags cement at Tower A")
    assert r["result"]["message"].endswith("Approve to raise a purchase request to the manager for 7 bags.")
    a = demo.post(f"/api/actions/{r['action_id']}/approve").json()["result"]
    ref = a["reference"]
    assert a["message"] == f"Purchase request {ref} raised to the manager: 7 bags of Cement for Tower A."
    assert a["request"]["status"] == "raised" and a["request"]["ref"] == ref
    say(demo, "need 15 bags cement at Tower A")
    r2 = say(demo, "need 20 bags cement at Tower A")
    demo.post(f"/api/actions/{r2['action_id']}/approve")
    lst = demo.get("/api/purchase-requests").json()
    assert [x["quantity"] for x in lst] == [12, 7] and lst[0]["status"] == "raised"
    assert set(lst[0]) == {"id", "ref", "site", "material", "quantity", "unit", "status", "created_at"}


def test_progress_never_lowers(demo):
    say(demo, "slab work at Tower A is 60 percent done")
    r = say(demo, "slab work at Tower A is 40 percent done")["result"]
    assert r["status"] == "rejected"
    assert r["message"] == "Slab work at Tower A is already 60%. Progress cannot go down; delete the entry if it was wrong."
    r = say(demo, "slab work at Tower A is 60 percent done")["result"]
    assert (r["status"], r["message"]) == ("warning", "Slab work at Tower A is already at 60%.")
    r = say(demo, "slab work at Tower A is 70 percent done")["result"]
    assert r["status"] == "completed" and r["message"] == "Slab work at Tower A is now 70% done (was 60%)."


def test_delete_work_item_and_attendance(demo):
    say(demo, "slab work at Tower A is 60 percent done")
    wid = demo.get("/api/status-items").json()[0]["id"]
    assert demo.delete(f"/api/status-items/{wid}").status_code == 200
    assert demo.get("/api/status-items").json() == []
    assert demo.delete(f"/api/status-items/{wid}").status_code == 404
    say(demo, "check me in at Tower A")
    out = say(demo, "check me out of Tower A")
    assert out["result"]["status"] == "completed" and demo.get("/api/attendance").json()["on_site"] == []
    rec = demo.get("/api/attendance").json()["recent"]
    assert demo.delete(f"/api/attendance/{rec[0]['id']}").status_code == 200  # the check-out
    assert len(demo.get("/api/attendance").json()["on_site"]) == 1
    assert demo.delete(f"/api/attendance/{rec[1]['id']}").status_code == 200
    assert demo.delete(f"/api/attendance/{rec[1]['id']}").status_code == 404
    assert demo.get("/api/attendance").json() == {"on_site": [], "recent": []}
    with db.conn() as c:
        ev = [r["event"] for r in c.execute("SELECT event FROM audit WHERE event LIKE '%_deleted'")]
    assert sorted(ev) == ["attendance_deleted", "attendance_deleted", "work_item_deleted"]


def test_migration_adds_status(tmp_path, monkeypatch):
    p = tmp_path / "old.db"
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE purchase_requests(id INTEGER PRIMARY KEY AUTOINCREMENT, action_id INTEGER, site TEXT,"
              " material TEXT, quantity REAL, unit TEXT, ref TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
    c.execute("INSERT INTO purchase_requests(site, ref) VALUES('Tower A','PR-1')")
    c.commit(); c.close()
    monkeypatch.setenv("DB_PATH", str(p))
    db.init()
    assert db.purchase_requests()[0]["status"] == "raised"


def test_stock_query_without_material_lists_everything(demo):
    from test_app import say

    r = say(demo, "how much stock do we have")["result"]
    assert r["status"] == "answered" and r["message"].startswith("Stock at Tower A: Cement 8 bags, Steel 2 tons")
    assert say(demo, "how much stock at Tower A")["result"]["status"] == "answered"
    assert say(demo, "how much stock at Tower Z")["result"]["status"] == "rejected"


def test_reply_digits_are_normalised_before_the_number_check(client, monkeypatch):
    from app.llm import base

    monkeypatch.setattr(base, "select", lambda: ("openai", "live"))
    import app.llm.openai_llm as o

    monkeypatch.setattr(o, "reply", lambda u, m, l: "Tower A-তে সিমেন্ট ৮ ব্যাগ আর স্টিল ২ টন আছে।")
    out, prov, _ = base.reply("কটা সিমেন্ট?", "Cement 8 bags, Steel 2 tons.", "bn")
    assert prov == "openai" and "8" in out and "৮" not in out


def test_stock_query_single_several_and_all_items(demo):
    from test_app import say

    one = say(demo, "how much cement is in stock at Tower A")["result"]["message"]
    two = say(demo, "how much cement and steel is in stock at Tower A")["result"]["message"]
    allm = say(demo, "how much stock at Tower A")["result"]["message"]
    assert one == "Cement at Tower A: 8 bags in stock."
    assert two == "Stock at Tower A: Cement 8 bags, Steel 2 tons." and "Sand" not in two
    assert "Cement 8 bags" in allm and "Bricks 4000 pieces" in allm
