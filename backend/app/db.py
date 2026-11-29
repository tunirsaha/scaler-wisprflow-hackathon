"""SQLite storage for sites, materials, actions, stock ledger, audit log and purchase requests."""

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .units import UNITS

DEMO = {  # site -> [(material, unit, opening_stock)]
    "Tower A": [("Cement", "BAG", 8), ("Steel", "TON", 2), ("Sand", "TON", 5), ("Bricks", "NOS", 4000)],
}
CHECKPOINTS = ["Excavation", "Foundation", "Column work", "Slab work", "Brickwork", "Plastering", "Electrical", "Plumbing",
               "Painting", "Handover"]
DEMO_LOC = (12.9716, 77.5946, 150)  # fixed demo coordinate for Tower A (demo only)


class Conflict(Exception):
    pass


class NotFound(Exception):
    pass


class Invalid(Exception):
    pass


SCHEMA = """
CREATE TABLE IF NOT EXISTS sites(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
  lat REAL, lng REAL, radius_m REAL DEFAULT 100);
CREATE TABLE IF NOT EXISTS materials(id INTEGER PRIMARY KEY AUTOINCREMENT, site TEXT NOT NULL COLLATE NOCASE,
  name TEXT NOT NULL COLLATE NOCASE, unit TEXT NOT NULL, opening_stock REAL NOT NULL DEFAULT 0, UNIQUE(site, name));
CREATE TABLE IF NOT EXISTS actions(id INTEGER PRIMARY KEY AUTOINCREMENT, utterance TEXT, language TEXT,
  command_json TEXT, intent TEXT, status TEXT, result_json TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS ledger(id INTEGER PRIMARY KEY AUTOINCREMENT, action_id INTEGER, material TEXT,
  delta REAL, unit TEXT, site TEXT, ref TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, action_id INTEGER, event TEXT,
  detail_json TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS purchase_requests(id INTEGER PRIMARY KEY AUTOINCREMENT, action_id INTEGER, site TEXT,
  material TEXT, quantity REAL, unit TEXT, ref TEXT, status TEXT NOT NULL DEFAULT 'raised',
  created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS attendance(id INTEGER PRIMARY KEY AUTOINCREMENT, action_id INTEGER, site TEXT COLLATE NOCASE,
  person TEXT COLLATE NOCASE, headcount INTEGER, kind TEXT, ts TEXT, lat REAL, lng REAL, accuracy REAL, distance_m REAL,
  within_radius INTEGER, location_status TEXT, duration_min INTEGER);
CREATE TABLE IF NOT EXISTS work_items(id INTEGER PRIMARY KEY AUTOINCREMENT, site TEXT NOT NULL COLLATE NOCASE,
  task TEXT NOT NULL COLLATE NOCASE, percent REAL, note TEXT, updated_at TEXT, UNIQUE(site, task));
CREATE TABLE IF NOT EXISTS checkpoints(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS demo_usage(site TEXT NOT NULL COLLATE NOCASE, material TEXT NOT NULL COLLATE NOCASE, day TEXT NOT NULL,
  qty REAL NOT NULL, PRIMARY KEY(site, material, day));
"""
TX = ("actions", "ledger", "audit", "purchase_requests", "attendance", "work_items")  # demo_usage is seed data: wipe clears it, reset keeps it
DEMO_USAGE = {"Cement": [6, 7, 5, 8, 6, 7, 6], "Steel": [0.3, 0.2, 0.4, 0.3, 0.2, 0.3, 0.3],  # fabricated, Tower A, oldest first
              "Sand": [1.2, 1.0, 1.4, 1.1, 1.3, 1.2, 1.0], "Bricks": [500, 450, 600, 520, 480, 550, 500]}


def path() -> str:
    return os.environ.get("DB_PATH") or str(Path(__file__).resolve().parent.parent / "data" / "app.db")


@contextmanager
def conn():
    p = path()
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(p, timeout=10)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init():
    """Create tables. Old materials(site,name,unit,stock) shape held demo data only: drop it and its ledger."""
    with conn() as c:
        cols = [r["name"] for r in c.execute("PRAGMA table_info(materials)")]
        if cols and "id" not in cols:
            c.execute("DROP TABLE materials")
            for t in TX:
                if c.execute("SELECT 1 FROM sqlite_master WHERE name=?", (t,)).fetchone():
                    c.execute(f"DELETE FROM {t}")
        c.executescript(SCHEMA)
        have = [r["name"] for r in c.execute("PRAGMA table_info(sites)")]  # pre-round-5 databases: add location columns
        for col, typ in (("lat", "REAL"), ("lng", "REAL"), ("radius_m", "REAL DEFAULT 100")):
            if col not in have:
                c.execute(f"ALTER TABLE sites ADD COLUMN {col} {typ}")
        if "status" not in [r["name"] for r in c.execute("PRAGMA table_info(purchase_requests)")]:  # pre-round-9 databases
            c.execute("ALTER TABLE purchase_requests ADD COLUMN status TEXT NOT NULL DEFAULT 'raised'")


def _clear(c, tables):
    for t in tables:
        c.execute(f"DELETE FROM {t}")
    c.execute(f"DELETE FROM sqlite_sequence WHERE name IN ({','.join('?' * len(tables))})", tables)


def reset():
    """Clear transactions, keep setup."""
    with conn() as c:
        _clear(c, TX)


def wipe():
    with conn() as c:
        _clear(c, (*TX, "demo_usage", "sites", "materials", "checkpoints"))


def demo():
    with conn() as c:
        for site, mats in DEMO.items():
            c.execute("INSERT OR IGNORE INTO sites(name) VALUES(?)", (site,))
            site = c.execute("SELECT name FROM sites WHERE name=?", (site,)).fetchone()[0]  # reuse a spelling that differs only by case
            if site == "Tower A":
                c.execute("UPDATE sites SET lat=?, lng=?, radius_m=? WHERE name=? AND lat IS NULL AND lng IS NULL", (*DEMO_LOC, site))
            c.executemany("INSERT OR IGNORE INTO materials(site, name, unit, opening_stock) VALUES(?,?,?,?)",
                          [(site, *m) for m in mats])
        c.executemany("INSERT OR IGNORE INTO checkpoints(name) VALUES(?)", [(n,) for n in CHECKPOINTS])
        t = today()  # last 7 days ending today
        c.executemany("INSERT OR IGNORE INTO demo_usage(site, material, day, qty) VALUES('Tower A',?,?,?)",
                      [(m, (t - timedelta(days=6 - i)).isoformat(), q) for m, qs in DEMO_USAGE.items() for i, q in enumerate(qs)])

def today():
    return datetime.now(timezone.utc).date()  # ledger created_at is UTC


def daily_usage(site, material) -> dict:
    """{date: qty issued}: demo history merged with real issues (real wins on the same day)."""
    q = "WHERE site=? COLLATE NOCASE AND material=? COLLATE NOCASE"
    with conn() as c:
        out = {date.fromisoformat(r[0]): r[1] for r in c.execute(f"SELECT day, qty FROM demo_usage {q}", (site, material))}
        out.update({date.fromisoformat(r[0]): r[1] for r in c.execute(
            f"SELECT substr(created_at,1,10), -SUM(delta) FROM ledger {q} AND delta<0 AND ref LIKE 'ISS-%' GROUP BY 1", (site, material))})
    return out


def issue_rows():
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT action_id, site, material, unit, delta, created_at FROM ledger "
                                           "WHERE delta<0 AND ref LIKE 'ISS-%' ORDER BY id DESC")]


def has_demo_usage() -> bool:
    with conn() as c:
        return c.execute("SELECT 1 FROM demo_usage LIMIT 1").fetchone() is not None


def checkpoints():
    with conn() as c:
        return [r[0] for r in c.execute("SELECT name FROM checkpoints ORDER BY id")]


def add_checkpoint(name):
    name = _name(name)
    if len(name) > 40:
        raise Invalid("name must be 1-40 characters")
    with conn() as c:
        try:
            c.execute("INSERT INTO checkpoints(name) VALUES(?)", (name,))
        except sqlite3.IntegrityError:
            raise Conflict(f"Checkpoint '{name}' already exists") from None
    return {"name": name}


def delete_checkpoint(name):
    with conn() as c:
        r = c.execute("SELECT name FROM checkpoints WHERE name=?", (name,)).fetchone()
        if not r:
            raise NotFound(name)
        if c.execute("SELECT 1 FROM work_items WHERE task=? LIMIT 1", (r["name"],)).fetchone():
            raise Conflict(f"Checkpoint '{r['name']}' is used by work items; reset transactions first")
        c.execute("DELETE FROM checkpoints WHERE name=?", (r["name"],))
    return {"ok": True}


def health() -> str:
    try:
        with conn() as c:
            c.execute("SELECT 1 FROM materials LIMIT 1")
        return "ok"
    except Exception as e:  # noqa: BLE001
        return f"error: {e}"


_STOCK = """SELECT m.id, m.site, m.name AS material, m.unit, m.opening_stock,
  m.opening_stock + COALESCE((SELECT SUM(delta) FROM ledger l WHERE l.site=m.site COLLATE NOCASE AND l.material=m.name COLLATE NOCASE), 0) AS stock
  FROM materials m"""


def stock(site=None):
    with conn() as c:
        rows = c.execute(_STOCK + (" WHERE m.site=?" if site else "") + " ORDER BY m.id", (site,) if site else ()).fetchall()
    return [dict(r) for r in rows]


def find_material(site, name):
    """Case-insensitive lookup; returns row dict with derived stock, or None."""
    with conn() as c:
        r = c.execute(_STOCK + " WHERE m.site=? AND m.name=?", (site, name)).fetchone()
    return dict(r) if r else None


def sites():
    with conn() as c:
        return [r[0] for r in c.execute("SELECT name FROM sites ORDER BY id")]


def _n(v):
    return int(v) if isinstance(v, float) and v.is_integer() else v


def site_info(name):
    with conn() as c:
        r = c.execute("SELECT name, lat, lng, radius_m FROM sites WHERE name=?", (name,)).fetchone()
    return {**dict(r), "radius_m": _n(r["radius_m"])} if r else None


def setup():
    rows = stock()
    return {"units": [{"code": k, "dimension": v[0]} for k, v in UNITS.items()], "checkpoints": checkpoints(),
            "sites": [{**site_info(s), "materials": [
                {"id": r["id"], "name": r["material"], "unit": r["unit"], "opening_stock": r["opening_stock"],
                 "stock": r["stock"]} for r in rows if r["site"].lower() == s.lower()]} for s in sites()]}


def _name(v, what="name"):
    v = str(v or "").strip()
    if not v:
        raise Invalid(f"{what} required")
    return v


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0:
        raise Invalid("opening_stock must be a number >= 0")
    return v


def _unit(v):
    v = str(v or "").strip().upper()
    if v not in UNITS:
        raise Invalid(f"unit must be one of {', '.join(UNITS)}")
    return v


def _used(c, site, material=None):
    q, a = "SELECT 1 FROM ledger WHERE site=? COLLATE NOCASE", [site]
    if material:
        q, a = q + " AND material=? COLLATE NOCASE", a + [material]
    if c.execute(q + " LIMIT 1", a).fetchone():
        return True
    return not material and any(c.execute(f"SELECT 1 FROM {t} WHERE site=? COLLATE NOCASE LIMIT 1", (site,)).fetchone()
                                for t in ("attendance", "work_items", "purchase_requests"))


def add_site(name):
    name = _name(name)
    with conn() as c:
        try:
            c.execute("INSERT INTO sites(name) VALUES(?)", (name,))
        except sqlite3.IntegrityError:
            raise Conflict(f"Site '{name}' already exists") from None
    return {"name": name}


def _coord(v, lo, hi, what):
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
        raise Invalid(f"{what} must be a number between {lo:g} and {hi:g}")
    return float(v)


def update_site(name, fields):
    """Partial update of lat / lng / radius_m; null clears (radius back to the default 100)."""
    cur = site_info(name)
    if not cur:
        raise NotFound(name)
    new = {k: fields[k] if k in fields else cur[k] for k in ("lat", "lng", "radius_m")}
    lat, lng = _coord(new["lat"], -90, 90, "lat"), _coord(new["lng"], -180, 180, "lng")
    rad = 100 if new["radius_m"] is None else _coord(new["radius_m"], 0, 100000, "radius_m")
    if rad <= 0:
        raise Invalid("radius_m must be greater than 0")
    if (lat is None) != (lng is None):
        raise Invalid("lat and lng must be set together")
    with conn() as c:
        c.execute("UPDATE sites SET lat=?, lng=?, radius_m=? WHERE name=?", (lat, lng, rad, name))
    return site_info(name)


def delete_site(name):
    with conn() as c:
        r = c.execute("SELECT name FROM sites WHERE name=?", (name,)).fetchone()
        if not r:
            raise NotFound(name)
        if _used(c, r["name"]):
            raise Conflict(f"Site '{r['name']}' has transactions; reset transactions first")
        c.execute("DELETE FROM materials WHERE site=?", (name,))
        c.execute("DELETE FROM sites WHERE name=?", (name,))
    return {"ok": True}


def add_material(site, name, unit, opening_stock=0):
    name, unit, op = _name(name), _unit(unit), _num(0 if opening_stock is None else opening_stock)
    with conn() as c:
        s = c.execute("SELECT name FROM sites WHERE name=?", (_name(site, "site"),)).fetchone()
        if not s:
            raise NotFound(site)
        try:
            i = c.execute("INSERT INTO materials(site, name, unit, opening_stock) VALUES(?,?,?,?)",
                          (s["name"], name, unit, op)).lastrowid
        except sqlite3.IntegrityError:
            raise Conflict(f"'{name}' already exists at {s['name']}") from None
    return next(r for r in stock() if r["id"] == i)


def update_material(mid, fields):
    with conn() as c:
        m = c.execute("SELECT * FROM materials WHERE id=?", (mid,)).fetchone()
        if not m:
            raise NotFound(mid)
        name = _name(fields["name"]) if "name" in fields else m["name"]
        unit = _unit(fields["unit"]) if "unit" in fields else m["unit"]
        op = _num(fields["opening_stock"]) if "opening_stock" in fields else m["opening_stock"]
        if op != m["opening_stock"] and op + c.execute(
                "SELECT COALESCE(SUM(delta),0) FROM ledger WHERE site=? COLLATE NOCASE AND material=? COLLATE NOCASE",
                (m["site"], m["name"])).fetchone()[0] < 0:
            raise Conflict("Cannot lower opening stock: derived stock would go negative")
        if unit != m["unit"] and _used(c, m["site"], m["name"]):
            raise Conflict("Cannot change unit: material has ledger entries")
        try:
            c.execute("UPDATE materials SET name=?, unit=?, opening_stock=? WHERE id=?", (name, unit, op, mid))
        except sqlite3.IntegrityError:
            raise Conflict(f"'{name}' already exists at {m['site']}") from None
        if name != m["name"]:
            c.execute("UPDATE ledger SET material=? WHERE site=? COLLATE NOCASE AND material=? COLLATE NOCASE",
                      (name, m["site"], m["name"]))
    return next(r for r in stock() if r["id"] == mid)


def delete_material(mid):
    with conn() as c:
        m = c.execute("SELECT * FROM materials WHERE id=?", (mid,)).fetchone()
        if not m:
            raise NotFound(mid)
        if _used(c, m["site"], m["name"]):
            raise Conflict(f"'{m['name']}' at {m['site']} has ledger entries")
        c.execute("DELETE FROM materials WHERE id=?", (mid,))
    return {"ok": True}


def create_action(utterance, language) -> int:
    with conn() as c:
        return c.execute("INSERT INTO actions(utterance, language, status) VALUES(?,?,?)",
                         (utterance, language, "processing")).lastrowid


def save_action(aid, command, status, payload):
    with conn() as c:
        c.execute("UPDATE actions SET command_json=?, intent=?, status=?, result_json=? WHERE id=?",
                  (json.dumps(command), (command or {}).get("intent"), status, json.dumps(payload), aid))


def claim_pending(aid) -> bool:
    """Atomic pending_approval -> executing; guarantees at-most-once execution."""
    with conn() as c:
        return c.execute("UPDATE actions SET status='executing' WHERE id=? AND status='pending_approval'",
                         (aid,)).rowcount == 1


def get_action(aid):
    with conn() as c:
        r = c.execute("SELECT * FROM actions WHERE id=?", (aid,)).fetchone()
    return dict(r) if r else None


def list_actions(limit=30):
    with conn() as c:
        rows = c.execute("SELECT id, utterance, language, intent, status, created_at FROM actions ORDER BY id DESC LIMIT ?",
                         (limit,)).fetchall()
    return [{**dict(r), "id": f"a_{r['id']}"} for r in rows]


def add_ledger(aid, material, delta, unit, site, ref):
    with conn() as c:
        c.execute("INSERT INTO ledger(action_id, material, delta, unit, site, ref) VALUES(?,?,?,?,?,?)",
                  (aid, material, delta, unit, site, ref))


_PR = "SELECT id, ref, site, material, quantity, unit, status, created_at FROM purchase_requests"


def add_purchase_request(aid, site, material, qty, unit, ref):
    with conn() as c:
        i = c.execute("INSERT INTO purchase_requests(action_id, site, material, quantity, unit, ref, status) VALUES(?,?,?,?,?,?,'raised')",
                      (aid, site, material, qty, unit, ref)).lastrowid
        return dict(c.execute(_PR + " WHERE id=?", (i,)).fetchone())


def purchase_requests():
    with conn() as c:
        return [dict(r) for r in c.execute(_PR + " ORDER BY id DESC")]


def delete_work_item(wid):
    with conn() as c:
        r = c.execute("SELECT * FROM work_items WHERE id=?", (wid,)).fetchone()
        if not r:
            raise NotFound(wid)
        c.execute("DELETE FROM work_items WHERE id=?", (wid,))
        c.execute("INSERT INTO audit(action_id, event, detail_json) VALUES(NULL,?,?)",
                  ("work_item_deleted", json.dumps({k: r[k] for k in ("id", "site", "task", "percent")})))
    return {"ok": True}


def delete_attendance(rid):
    with conn() as c:
        r = c.execute("SELECT * FROM attendance WHERE id=?", (rid,)).fetchone()
        if not r:
            raise NotFound(rid)
        c.execute("DELETE FROM attendance WHERE id=?", (rid,))
        c.execute("INSERT INTO audit(action_id, event, detail_json) VALUES(NULL,?,?)",
                  ("attendance_deleted", json.dumps({k: r[k] for k in ("id", "site", "person", "kind", "ts")})))
    return {"ok": True}


def audit(aid, event, detail=None):
    with conn() as c:
        c.execute("INSERT INTO audit(action_id, event, detail_json) VALUES(?,?,?)", (aid, event, json.dumps(detail or {})))


def open_checkin(site, person):
    """Latest attendance row for person at site, if it is a check-in (still on site)."""
    with conn() as c:
        r = c.execute("SELECT * FROM attendance WHERE site=? AND person=? ORDER BY id DESC LIMIT 1", (site, person)).fetchone()
    return dict(r) if r and r["kind"] == "in" else None


def open_checkin_elsewhere(site, person):
    """An open check-in of person at any other site (a person is on one site at a time)."""
    with conn() as c:
        r = c.execute("SELECT site, ts FROM attendance a WHERE person=? AND kind='in' AND site<>? AND id=("
                      "SELECT MAX(id) FROM attendance WHERE site=a.site AND person=a.person) ORDER BY id DESC LIMIT 1",
                      (person, site)).fetchone()
    return dict(r) if r else None


def add_attendance(aid, a, headcount, accuracy):
    with conn() as c:
        c.execute("INSERT INTO attendance(action_id, site, person, headcount, kind, ts, lat, lng, accuracy, distance_m,"
                  " within_radius, location_status, duration_min) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (aid, a["site"], a["person"], headcount, a["kind"], a["ts"], a["lat"], a["lng"], accuracy, a["distance_m"],
                   None if a["within_radius"] is None else int(a["within_radius"]), a["location_status"], a["duration_min"]))


def attendance():
    with conn() as c:
        on = c.execute("SELECT site, person, headcount, ts AS since FROM attendance a WHERE kind='in' AND id="
                       "(SELECT MAX(id) FROM attendance b WHERE b.site=a.site AND b.person=a.person) ORDER BY id").fetchall()
        rec = c.execute("SELECT * FROM attendance ORDER BY id DESC LIMIT 20").fetchall()
    return {"on_site": [dict(r) for r in on],
            "recent": [{**dict(r), "within_radius": None if r["within_radius"] is None else bool(r["within_radius"])} for r in rec]}


def work_items(site=None):
    with conn() as c:
        rows = c.execute("SELECT id, site, task, percent, note, updated_at FROM work_items"
                         + (" WHERE site=?" if site else "") + " ORDER BY id", (site,) if site else ()).fetchall()
    known = {c.lower() for c in checkpoints()}
    return [{**dict(r), "percent": _n(r["percent"]), "known": r["task"].lower() in known} for r in rows]


def upsert_work_item(site, task, percent):
    """Returns (stored task name, previous percent or None)."""
    now = _now()
    with conn() as c:
        r = c.execute("SELECT id, task, percent FROM work_items WHERE site=? AND task=?", (site, task)).fetchone()
        if r:
            c.execute("UPDATE work_items SET task=?, percent=?, updated_at=? WHERE id=?", (task, percent, now, r["id"]))
            return task, _n(r["percent"])
        c.execute("INSERT INTO work_items(site, task, percent, updated_at) VALUES(?,?,?,?)", (site, task, percent, now))
    return task, None


def _now():
    from datetime import datetime
    return datetime.now().astimezone().isoformat(timespec="seconds")
