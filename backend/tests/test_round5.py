import sqlite3

import pytest

from app import db
from app.pipeline import haversine_m
from test_app import bc, demo, say  # noqa: F401

NEAR = {"lat": 12.9717, "lng": 77.5946, "accuracy": 8}  # ~11 m from the demo coordinate
FAR = {"lat": 12.9816, "lng": 77.5946, "accuracy": 8}  # ~1.1 km away


def att(r):
    return r["result"]["attendance"]


def test_check_in_inside_radius(demo):
    r = say(demo, "check me in at Tower A", NEAR)
    a = att(r)
    assert r["result"]["status"] == "completed" and r["result"]["reference"].startswith("ATT-")
    assert (a["kind"], a["site"], a["person"], a["within_radius"], a["location_status"]) == ("in", "Tower A", "You", True, "inside site")
    assert 0 < a["distance_m"] < 30 and a["radius_m"] == 150 and a["duration_min"] is None
    assert (a["site_lat"], a["site_lng"], a["lat"], a["lng"]) == (12.9716, 77.5946, 12.9717, 77.5946)
    assert "Location captured on the phone, not verified." in r["result"]["validation"]["messages"]
    on = demo.get("/api/attendance").json()
    assert [(o["site"], o["person"], o["headcount"]) for o in on["on_site"]] == [("Tower A", "You", 1)] and len(on["recent"]) == 1


def test_check_in_outside_radius(demo):
    a = att(say(demo, "check me in at Tower A", FAR))
    assert a["within_radius"] is False and a["location_status"] == "outside site" and 1000 < a["distance_m"] < 1200


def test_check_in_without_location(demo):
    r = say(demo, "check me in at Tower A")
    a = att(r)
    assert r["result"]["status"] == "completed"
    assert (a["location_status"], a["distance_m"], a["within_radius"], a["lat"]) == ("not captured", None, None, None)
    assert "Location captured on the phone, not verified." not in r["result"]["validation"]["messages"]


def test_site_without_coordinates(demo):
    demo.post("/api/sites", json={"name": "Yard"})
    a = att(say(demo, "check me in at Yard", NEAR))
    assert a["location_status"] == "site has no location" and a["distance_m"] is None and a["site_lat"] is None


def test_duplicate_check_in(demo):
    say(demo, "check me in at Tower A", NEAR)
    r = say(demo, "check me in at Tower A", NEAR)
    assert r["result"]["status"] == "warning"
    assert r["result"]["message"].startswith("Already checked in at Tower A since ") and r["result"]["reference"] is None
    assert len(demo.get("/api/attendance").json()["recent"]) == 1


def test_check_out_duration(demo):
    say(demo, "check me in at Tower A", NEAR)
    with db.conn() as c:  # pretend the check-in was 3 h 12 min ago
        ts = c.execute("SELECT ts FROM attendance").fetchone()[0]
        from datetime import datetime, timedelta
        c.execute("UPDATE attendance SET ts=?", ((datetime.fromisoformat(ts) - timedelta(minutes=192)).isoformat(timespec="seconds"),))
    r = say(demo, "checking out from Tower A", NEAR)
    assert r["result"]["status"] == "completed" and att(r)["kind"] == "out" and att(r)["duration_min"] == 192
    assert "On site for 3 h 12 min" in r["result"]["message"]
    assert demo.get("/api/attendance").json()["on_site"] == []
    assert say(demo, "check me in at Tower A")["result"]["status"] == "completed"  # can check in again


def test_check_out_without_check_in(demo):
    r = say(demo, "check me out of Tower A", NEAR)
    assert r["result"]["status"] == "rejected" and r["result"]["message"] == "No open check-in for You at Tower A."
    assert demo.get("/api/attendance").json()["recent"] == []


def test_status_upsert_and_query(demo):
    r = say(demo, "slab work at Tower A is 40 percent done")
    assert r["result"]["status"] == "completed" and r["result"]["reference"].startswith("STS-")
    assert r["result"]["message"] == "Slab work at Tower A is now 40% done."
    r = say(demo, "slab work at Tower A is 60 percent done")
    assert r["result"]["message"] == "Slab work at Tower A is now 60% done (was 40%)."
    items = demo.get("/api/status-items").json()
    assert len(items) == 1 and (items[0]["site"], items[0]["task"], items[0]["percent"]) == ("Tower A", "Slab work", 60)
    say(demo, "plastering at Tower A is 10 percent done")
    q = say(demo, "what is the status at Tower A")["result"]
    assert q["status"] == "answered" and "Slab work 60%" in q["message"] and "Plastering 10%" in q["message"]
    q = say(demo, "what is the status of slab work at Tower A")["result"]
    assert q["status"] == "answered" and q["message"] == "Slab work at Tower A is 60% done."
    assert say(demo, "slab work at Tower A is 140 percent done")["result"]["status"] == "rejected"


def stock_of(c, site, mat):
    s = next(s for s in c.get("/api/setup").json()["sites"] if s["name"] == site)
    return next(m["stock"] for m in s["materials"] if m["name"] == mat)


def test_transfer_success_both_ledgers(demo):
    bc(demo)
    r = say(demo, "move 5 bags of cement from Tower A to Tower B")["result"]
    assert r["status"] == "completed" and r["reference"].startswith("TRF-") and not r["needs_approval"]
    assert r["message"] == "5 bags of Cement moved from Tower A to Tower B. Stock now 3 bags at Tower A, 30 bags at Tower B."
    assert (stock_of(demo, "Tower A", "Cement"), stock_of(demo, "Tower B", "Cement")) == (3, 30)
    with db.conn() as c:
        rows = c.execute("SELECT site, delta, ref FROM ledger ORDER BY id").fetchall()
    assert [(r_["site"], r_["delta"]) for r_ in rows] == [("Tower A", -5), ("Tower B", 5)] and rows[0]["ref"] == rows[1]["ref"]


def test_transfer_insufficient_same_site_and_missing_material(demo):
    bc(demo)
    r = say(demo, "move 15 bags of cement from Tower A to Tower B")["result"]
    assert r["status"] == "rejected" and r["message"] == "Not enough Cement at Tower A: 8 bags available, 15 requested."
    assert stock_of(demo, "Tower A", "Cement") == 8
    r = say(demo, "move 2 bags of cement from Tower A to Tower A")["result"]
    assert r["status"] == "rejected" and "same site" in r["message"]
    r = say(demo, "move 1 ton of steel from Tower A to Tower C")["result"]
    assert r["message"] == "'Steel' is not set up at Tower C. Add it in setup."
    r = say(demo, "move 1 ton of steel from Tower A to Tower B")["result"]  # B steel is KG: converts
    assert r["status"] == "completed" and stock_of(demo, "Tower B", "Steel") == 1500 and stock_of(demo, "Tower A", "Steel") == 1


def test_haversine_known_distance():
    assert haversine_m(0, 0, 1, 0) == pytest.approx(111195, abs=50)  # 1 degree of latitude
    assert haversine_m(12.9716, 77.5946, 12.9716, 77.5946) == 0


def test_patch_site_validation(demo):
    ok = demo.patch("/api/sites/Tower A", json={"lat": 10.5, "lng": -20.25, "radius_m": 80})
    assert ok.json() == {"name": "Tower A", "lat": 10.5, "lng": -20.25, "radius_m": 80}
    assert demo.get("/api/setup").json()["sites"][0]["radius_m"] == 80
    for body in ({"lat": 91, "lng": 0}, {"lat": 0, "lng": 181}, {"radius_m": 0}, {"radius_m": -5}, {"lat": "x"}, {"lat": None}):
        assert demo.patch("/api/sites/Tower A", json=body).status_code == 422, body
    assert demo.patch("/api/sites/Nope", json={"lat": 1, "lng": 1}).status_code == 404
    assert demo.get("/api/setup").json()["sites"][0]["lat"] == 10.5  # failed patches changed nothing
    cleared = demo.patch("/api/sites/tower a", json={"lat": None, "lng": None, "radius_m": None}).json()
    assert cleared == {"name": "Tower A", "lat": None, "lng": None, "radius_m": 100}


def test_migrates_existing_sites_table(tmp_path, monkeypatch):
    p = tmp_path / "old.db"
    c = sqlite3.connect(p)
    c.executescript("CREATE TABLE sites(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE COLLATE NOCASE);"
                    "INSERT INTO sites(name) VALUES('Yard');")
    c.commit()
    c.close()
    monkeypatch.setenv("DB_PATH", str(p))
    db.init()
    db.init()
    assert db.site_info("Yard") == {"name": "Yard", "lat": None, "lng": None, "radius_m": 100}
    assert db.attendance() == {"on_site": [], "recent": []} and db.work_items() == []


def test_checkin_at_another_site_while_checked_in_is_refused(demo):
    from test_app import say

    assert demo.post("/api/sites", json={"name": "Block F"}).status_code == 200
    assert say(demo, "check me in at Tower A")["result"]["status"] == "completed"
    r = say(demo, "check me in at Block F")["result"]
    assert r["status"] == "warning" and r["message"].startswith("Already checked in at Tower A since") and r["message"].endswith("Check out first.")
    assert [o["site"] for o in demo.get("/api/attendance").json()["on_site"]] == ["Tower A"]
    say(demo, "check me out of Tower A")
    assert say(demo, "check me in at Block F")["result"]["status"] == "completed"
