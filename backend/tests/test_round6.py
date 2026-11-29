import sqlite3

from app import db
from test_app import bc, demo, say  # noqa: F401


def test_unknown_work_item_lists_known(demo):
    r = say(bc(demo), "Tower B roofing is 20 percent done")["result"]
    assert r["status"] == "rejected" and r["message"].startswith("Unknown work item 'roofing'. Known: Excavation, Foundation,")
    assert demo.get("/api/status-items").json() == []


def test_no_checkpoints_rejected(client):
    client.post("/api/sites", json={"name": "Tower A"})
    r = say(client, "slab work at Tower A is 50 percent done")["result"]
    assert r["status"] == "rejected" and r["message"] == "No work checkpoints set up yet. Add them in setup or load demo data."


def test_missing_task_clarifies(demo):
    r = say(demo, "Tower A is 50 percent done")["result"]
    assert r["status"] == "needs_clarification" and r["message"].startswith("Which work item? Excavation / Foundation")


def test_update_stores_catalogue_name_and_legacy_flag(demo):
    say(demo, "SLAB WORK at Tower A is 30 percent done")
    assert demo.get("/api/status-items").json()[0]["task"] == "Slab work"
    c = sqlite3.connect(db.path())
    c.execute("INSERT INTO work_items(site, task, percent) VALUES('Tower A', 'टावर बी का स्लैब वर्क हो गया।', 10)")
    c.commit()
    c.close()
    items = demo.get("/api/status-items").json()
    assert [i["known"] for i in items] == [True, False]


def test_copied_spoken_text_rejected(demo):
    from app import validation
    cmd = {"intent": "STATUS_UPDATE", "site": "Tower A", "task": "स्लैब वर्क", "percent": 60}
    v = validation.validate(cmd, ["Tower A"], db.find_material, db.checkpoints())
    assert v["status"] == "rejected" and "Unknown work item 'स्लैब वर्क'" in v["messages"][0]


def test_checkpoint_crud(demo):
    assert demo.post("/api/checkpoints", json={"name": "slab WORK"}).status_code == 409
    assert demo.post("/api/checkpoints", json={"name": "x" * 41}).status_code == 422
    assert demo.post("/api/checkpoints", json={"name": " Roofing "}).json() == {"name": "Roofing"}
    say(demo, "slab work at Tower A is 30 percent done")
    assert demo.delete("/api/checkpoints/Slab work").status_code == 409
    assert demo.delete("/api/checkpoints/Roofing").status_code == 200
    assert demo.delete("/api/checkpoints/Roofing").status_code == 404


def test_demo_idempotent_reset_keeps_wipe_clears(demo):
    n = len(demo.get("/api/setup").json()["checkpoints"])
    assert n == 10
    assert len(demo.post("/api/demo-data").json()["checkpoints"]) == 10
    demo.post("/api/reset")
    assert len(demo.get("/api/setup").json()["checkpoints"]) == 10
    demo.delete("/api/setup")
    assert demo.get("/api/setup").json()["checkpoints"] == []
