"""Voice and text pipeline: transcribe, extract, validate, book and report each stage."""

import math
import re
import time
from datetime import datetime

from . import connector, db, insights, validation
from .units import fu
from .llm import base as llm
from .stt import base as stt

NAMES = [("audio", "Audio capture"), ("speech", "Speech understanding"), ("extract", "AI extraction"),
         ("validate", "Validation"), ("workflow", "Workflow engine"), ("connector", "ERP connector")]
PREFIX = {"MATERIAL_RECEIPT": "GRN", "MATERIAL_ISSUE": "ISS", "PURCHASE_REQUEST": "PR", "ATTENDANCE_IN": "ATT",
          "ATTENDANCE_OUT": "ATT", "STATUS_UPDATE": "STS", "MATERIAL_TRANSFER": "TRF"}
LOC_NOTE = "Location captured on the phone, not verified."


def haversine_m(lat1, lng1, lat2, lng2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(a))


def _loc(raw):
    """Valid {lat, lng, accuracy} or None."""
    try:
        lat, lng = float(raw["lat"]), float(raw["lng"])
        if not (-90 <= lat <= 90 and -180 <= lng <= 180):
            return None
        acc = raw.get("accuracy")
        return {"lat": lat, "lng": lng, "accuracy": float(acc) if acc is not None else None}
    except (TypeError, KeyError, ValueError, OverflowError):
        return None


def new_stages() -> dict:
    return {i: {"id": i, "name": n, "status": "waiting", "provider": None, "ms": None,
                "input": {}, "output": {}, "note": None} for i, n in NAMES}


def st(stages, sid, status, t0=None, provider=None, inp=None, out=None, note=None):
    s = stages[sid]
    s.update(status=status, provider=provider or s["provider"], note=note)
    if t0 is not None:
        s["ms"] = round((time.perf_counter() - t0) * 1000)
    if inp is not None:
        s["input"] = inp
    if out is not None:
        s["output"] = out


def language_of(text: str) -> str:  # script heuristic, text input only
    return "hi" if re.search("[ऀ-ॿ]", text) else "bn" if re.search("[ঀ-৿]", text) else "en"


def finish(aid, stages, status, message, command=None, validation=None, needs_approval=False,
           reference=None, simulated=None, proposed=None, extra=None) -> dict:
    for s in stages.values():  # stages never reached
        if s["status"] == "waiting":
            s["status"] = "skipped"
    result = {"status": status, "simulated": connector.mode() == "simulator" if simulated is None else simulated,
              "message": message, "reference": reference, "command": command or {},
              "validation": validation or {}, "needs_approval": needs_approval}
    if proposed:
        result["proposed"] = proposed
    result.update(extra or {})
    row = db.get_action(aid)
    result["reply"], result["reply_provider"], result["reply_ms"] = llm.reply(
        row["utterance"] or "", message, row["language"])
    resp = {"action_id": f"a_{aid}", "stages": list(stages.values()), "result": result}
    db.save_action(aid, command, status, resp)
    db.audit(aid, status, {"message": message, "reference": reference})
    return resp


def _absurd(v) -> bool:
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return not math.isfinite(float(v)) or abs(v) > 1e9
    except OverflowError:
        return True


def normalize(c: dict) -> dict:
    c = dict(c)
    c["version"] = 1
    c["intent"] = str(c.get("intent") or "UNKNOWN").upper()
    for k in ("site", "material", "unit", "person", "task", "to_site"):
        c[k] = (str(c[k]).strip() or None) if c.get(k) is not None else None
    if c["person"] and c["person"].lower().strip(". ") in {"me", "i", "myself", "self", "you", "user", "worker"}:
        c["person"] = None  # a pronoun is not a name: the default person "You" applies, so check-in and check-out match
    if c["unit"]:
        c["unit"] = c["unit"].upper()
    q = c.get("quantity")
    if _absurd(q):  # inf, nan or above 1e9: treated as missing so the flow asks for it
        c["quantity"] = q = None
    if isinstance(q, float) and q.is_integer():
        c["quantity"] = int(q)
    h = c.get("headcount")
    c["headcount"] = int(h) if isinstance(h, (int, float)) and not isinstance(h, bool) and 1 <= h <= 1e6 else None
    p = c.get("percent")
    if isinstance(p, str):
        try:
            p = float(p.strip().rstrip("%"))
        except ValueError:
            p = None
    if _absurd(p):
        p = None
    c["percent"] = int(p) if isinstance(p, float) and p.is_integer() else p
    ms = c.get("materials")
    c["materials"] = [str(m).strip() for m in ms if m and str(m).strip()] or None if isinstance(ms, list) else None
    c.setdefault("needs_clarification", None)
    return c


def process(stages, text, language, location=None, english=None) -> dict:
    aid = db.create_action(text, language)
    t0 = time.perf_counter()
    provider, _ = llm.select()
    used = english or text  # extraction reads the English translation when the speech engine gave one
    inp = {"transcript": used, **({"original": text} if english else {})}
    try:
        cmd = normalize(llm.extract(used, llm.context()))
    except llm.KeyNotSet:
        st(stages, "extract", "failed", t0, provider, inp, note="key not set")
        return finish(aid, stages, "failed", f"LLM provider '{provider}': key not set")
    except Exception as e:  # noqa: BLE001
        st(stages, "extract", "failed", t0, provider, inp, note=f"{type(e).__name__}: {str(e)[:200]}")
        return finish(aid, stages, "failed", "Extraction failed")
    st(stages, "extract", "simulated" if provider == "rules" else "success", t0, provider, inp, cmd,
       "simulated rules parser" if provider == "rules" else None)
    return evaluate(aid, stages, cmd, location)


def _overview(site, names=None) -> tuple[str, bool]:
    """(message, ok): stock of the named materials (all when none named), for one site if named, else all sites."""
    known = {n.lower(): n for n in db.sites()}
    if site and site.lower() not in known:
        return f"Unknown site '{site}'. Known sites: {', '.join(known.values())}.", False
    rows = db.stock(known[site.lower()] if site else None)
    if not rows:
        return "No materials set up yet. Add them in setup or load demo data.", False
    if names:
        have = {r["material"].lower() for r in rows}
        if bad := [n for n in names if n.lower() not in have]:
            return f"Unknown material '{bad[0]}'. Known: {', '.join(sorted({r['material'] for r in rows}))}.", False
        rows = [r for r in rows if r["material"].lower() in {n.lower() for n in names}]
    by: dict[str, list[str]] = {}
    for r in rows:
        by.setdefault(r["site"], []).append(f"{r['material']} {r['stock']:g} {fu(r['unit'], r['stock'])}")
    return " ".join(f"Stock at {n}: {', '.join(items)}." for n, items in by.items()), True


def evaluate(aid, stages, cmd, location=None) -> dict:
    """validate -> workflow -> connector. Shared by new actions and PATCH edits."""
    for sid in ("validate", "workflow", "connector"):
        st(stages, sid, "waiting", inp={}, out={})
        stages[sid]["ms"] = None
    intent = cmd["intent"]
    t0 = time.perf_counter()
    if intent == "STOCK_QUERY" and not cmd.get("material") and not cmd.get("needs_clarification") and db.sites():
        ov = _overview(cmd.get("site"), cmd.get("materials"))  # (message, ok)
        st(stages, "validate", "success" if ov[1] else "failed", t0, "rules", cmd, {"ok": ov[1], "messages": [] if ov[1] else [ov[0]]},
           None if ov[1] else ov[0])
        if ov[1]:
            st(stages, "workflow", "success", provider="code", out={"approval": False, "action": "stock overview"})
            st(stages, "connector", "skipped", note="stock query answered from DB")
        return finish(aid, stages, "answered" if ov[1] else "rejected", ov[0], cmd, {"ok": ov[1], "messages": []})
    v = validation.validate(cmd, db.sites(), db.find_material, db.checkpoints())
    if v["status"] == "needs_clarification":
        stages["extract"]["status"] = "warning"
        stages["extract"]["note"] = v["messages"][0]
        return finish(aid, stages, "needs_clarification", v["messages"][0], cmd, v)
    if not v["ok"]:
        st(stages, "validate", "failed", t0, "rules", cmd, v, "; ".join(v["messages"]))
        return finish(aid, stages, "rejected", "; ".join(v["messages"]), cmd, v)
    if intent == "MATERIAL_ISSUE" and not v["short"] and (u := insights.check_issue(cmd["site"], cmd["material"], v["quantity"], v["unit"])):
        v["insight"] = u[0]
        v["messages"].append(u[1])
    st(stages, "validate", "warning" if v["short"] or v.get("insight") else "success", t0, "rules", cmd, v, "; ".join(v["messages"]) or None)
    if intent in ("ATTENDANCE_IN", "ATTENDANCE_OUT"):
        return attend(aid, stages, cmd, v, _loc(location), t0)
    if intent in ("STATUS_UPDATE", "STATUS_QUERY"):
        return status(aid, stages, cmd, v)
    if intent == "MATERIAL_TRANSFER":
        st(stages, "workflow", "success", provider="code", out={"approval": False})
        r = db.find_material(cmd["site"], cmd["material"])
        return execute(aid, stages, cmd, v, {"intent": intent, "site": cmd["site"], "to_site": cmd["to_site"], "material": cmd["material"],
                                             "quantity": v["quantity"], "unit": r["unit"], "dest_quantity": v["dest_quantity"],
                                             "dest_unit": v["dest_unit"]})
    row = db.find_material(cmd["site"], cmd["material"])
    site, mat, unit, qty = cmd["site"], cmd["material"], row["unit"], v.get("quantity")

    if intent == "STOCK_QUERY":
        st(stages, "workflow", "success", provider="code", out={"approval": False, "action": "stock query"})
        st(stages, "connector", "skipped", note="stock query answered from DB")
        return finish(aid, stages, "answered", f"{mat} at {site}: {row['stock']:g} {fu(row['unit'], row['stock'])} in stock.", cmd, v)

    if intent == "PURCHASE_REQUEST" or v["short"]:
        pq = v["short"] or qty
        proposed = {"intent": "PURCHASE_REQUEST", "site": site, "material": mat, "quantity": pq, "unit": unit}
        msg = (f"Shortage at {site}: {mat} available {v['available']:g}, requested {qty:g}, short {pq:g} {fu(unit, pq)}. "
               f"Approve to raise a purchase request to the manager for {pq:g} {fu(unit, pq)}." if v["short"] else
               f"Purchase request for {pq:g} {fu(unit, pq)} {mat} at {site} needs approval.")
        st(stages, "workflow", "warning", provider="code", out={"approval": True, "proposed": proposed})
        st(stages, "connector", "skipped", note="awaiting approval")
        return finish(aid, stages, "pending_approval", msg, cmd, v, True, proposed=proposed)

    st(stages, "workflow", "success", provider="code", out={"approval": False})
    return execute(aid, stages, cmd, v, {"intent": intent, "site": site, "material": mat, "quantity": qty, "unit": unit})


def execute(aid, stages, cmd, v, payload) -> dict:
    """Call connector, then record ledger / purchase request only when it confirmed."""
    intent = payload["intent"]
    prefix = PREFIX[intent]
    t0 = time.perf_counter()
    r = connector.send({**payload, "action_id": f"a_{aid}"}, f"{prefix}-{1023 + aid}")
    mode = connector.mode()
    inp = {**payload, "mode": mode}
    if not r["ok"]:
        st(stages, "connector", "failed", t0, mode, inp, r, r["error"])
        return finish(aid, stages, "failed", f"Connector failed: {r['error']}", cmd, v, simulated=False)
    ref, extra = r["reference"], None
    if intent in ("ATTENDANCE_IN", "ATTENDANCE_OUT"):
        a = payload["attendance"]
        db.add_attendance(aid, a, payload["headcount"], payload["accuracy"])
        msg, extra = _att_msg(a, payload["headcount"]), {"attendance": a}
    elif intent == "STATUS_UPDATE":
        task, old = db.upsert_work_item(payload["site"], payload["task"], payload["percent"])
        msg = (f"{task[:1].upper()}{task[1:]} at {payload['site']} is now {payload['percent']:g}% done"
               + (f" (was {old:g}%)." if old is not None else "."))
    elif intent == "MATERIAL_TRANSFER":
        site, to, mat, qty, unit = payload["site"], payload["to_site"], payload["material"], payload["quantity"], payload["unit"]
        dst = db.find_material(to, mat)  # canonical name on the destination side
        db.add_ledger(aid, mat, -qty, unit, site, ref)
        db.add_ledger(aid, dst["material"], payload["dest_quantity"], payload["dest_unit"], to, ref)
        a, b = db.find_material(site, mat), db.find_material(to, mat)
        msg = (f"{qty:g} {fu(unit, qty)} of {mat} moved from {site} to {to}. Stock now {a['stock']:g} {fu(a['unit'], a['stock'])} "
               f"at {site}, {b['stock']:g} {fu(b['unit'], b['stock'])} at {to}.")
    elif intent == "PURCHASE_REQUEST":
        site, mat, unit, qty = payload["site"], payload["material"], payload["unit"], payload["quantity"]
        extra = {"request": db.add_purchase_request(aid, site, mat, qty, unit, ref)}
        msg = f"Purchase request {ref} raised to the manager: {qty:g} {fu(unit, qty)} of {mat} for {site}."
    else:
        site, mat, unit, qty = payload["site"], payload["material"], payload["unit"], payload["quantity"]
        db.add_ledger(aid, mat, qty if intent == "MATERIAL_RECEIPT" else -qty, unit, site, ref)
        now = db.find_material(site, mat)["stock"]
        sp = (v or {}).get("spoken")
        conv = f" ({sp['quantity']:g} {fu(sp['unit'], sp['quantity'])} converted)" if sp else ""
        msg = (f"{qty:g} {fu(unit, qty)} of {mat}{conv} {'received for' if intent == 'MATERIAL_RECEIPT' else 'issued at'} {site}. "
               f"Stock now {now:g} {fu(unit, now)}.")
        if (v or {}).get("insight"):
            msg += " " + v["messages"][-1]
            extra = {"insight": v["insight"]}
    st(stages, "connector", "simulated" if r["simulated"] else "success", t0, mode, inp, {"reference": ref, "simulated": r["simulated"]})
    return finish(aid, stages, "completed", msg, cmd, v, reference=ref, simulated=r["simulated"], extra=extra)


def _hm(ts: str) -> str:
    return ts[11:16]


def _att_msg(a, headcount) -> str:
    who = a["person"] + (f" ({headcount} people)" if headcount > 1 else "")
    verb = f"checked in at {a['site']} at {_hm(a['ts'])}" if a["kind"] == "in" else f"checked out of {a['site']} at {_hm(a['ts'])}"
    out = f"{who} {verb}."
    if a["duration_min"] is not None:
        h, m = divmod(a["duration_min"], 60)
        out += f" On site for {f'{h} h ' if h else ''}{m} min."
    ls = a["location_status"]
    if a["distance_m"] is not None:
        out += (f" {ls.capitalize()}, {a['distance_m']:g} m from the site centre"
                + (f" (radius {a['radius_m']:g} m)." if not a["within_radius"] else "."))
    else:
        out += f" Location: {ls}."
    return out


def attend(aid, stages, cmd, v, loc, t0) -> dict:
    kind = "in" if cmd["intent"] == "ATTENDANCE_IN" else "out"
    site = cmd["site"]
    person = cmd["person"] = cmd.get("person") or "You"
    headcount = cmd["headcount"] = cmd.get("headcount") or 1
    s, op, now = db.site_info(site), db.open_checkin(site, person), datetime.now().astimezone()
    a = {"kind": kind, "site": site, "person": person, "ts": now.isoformat(timespec="seconds"), "distance_m": None,
         "radius_m": s["radius_m"], "within_radius": None, "location_status": "not captured", "lat": None, "lng": None,
         "site_lat": s["lat"], "site_lng": s["lng"], "duration_min": None}
    if loc:
        a.update(lat=loc["lat"], lng=loc["lng"], location_status="site has no location")
        v["messages"].append(LOC_NOTE)
        if s["lat"] is not None and s["lng"] is not None:
            a["distance_m"] = round(haversine_m(loc["lat"], loc["lng"], s["lat"], s["lng"]))
            a["within_radius"] = a["distance_m"] <= s["radius_m"]
            a["location_status"] = "inside site" if a["within_radius"] else "outside site"
            v["messages"].append(f"Distance {a['distance_m']:g} m from {site} (radius {s['radius_m']:g} m): {a['location_status']}.")
    v["location"] = {k: a[k] for k in ("location_status", "distance_m", "within_radius", "radius_m")}

    def stop(status, stage_status, msg):
        v.update(ok=stage_status != "failed", messages=[*v["messages"], msg] if stage_status == "warning" else [msg])
        st(stages, "validate", stage_status, t0, "rules", cmd, v, "; ".join(v["messages"]))
        return finish(aid, stages, status, msg, cmd, v, extra={"attendance": a} if stage_status == "warning" else None)

    if kind == "in" and op:
        return stop("warning", "warning", f"Already checked in at {site} since {_hm(op['ts'])}.")
    if kind == "in" and (other := db.open_checkin_elsewhere(site, person)):
        return stop("warning", "warning", f"Already checked in at {other['site']} since {_hm(other['ts'])}. Check out first.")
    if kind == "out" and not op:
        return stop("rejected", "failed", f"No open check-in for {person} at {site}.")
    if op:
        a["duration_min"] = max(0, round((now - datetime.fromisoformat(op["ts"])).total_seconds() / 60))
    st(stages, "validate", "success", t0, "rules", cmd, v, "; ".join(v["messages"]) or None)
    st(stages, "workflow", "success", provider="code", out={"approval": False})
    return execute(aid, stages, cmd, v, {"intent": cmd["intent"], "site": site, "person": person, "headcount": headcount,
                                         "attendance": a, "accuracy": loc["accuracy"] if loc else None})


def status(aid, stages, cmd, v) -> dict:
    site, task = cmd["site"], cmd.get("task")
    if cmd["intent"] == "STATUS_UPDATE":
        old = next((i["percent"] for i in db.work_items(site) if i["task"].lower() == task.lower()), None)
        if old is not None and cmd["percent"] <= old:
            name = f"{task[:1].upper()}{task[1:]} at {site}"
            low = cmd["percent"] < old
            msg = f"{name} is already {old:g}%. Progress cannot go down; delete the entry if it was wrong." if low else f"{name} is already at {old:g}%."
            v.update(ok=not low, messages=[msg])
            st(stages, "validate", "failed" if low else "warning", provider="rules", inp=cmd, out=v, note=msg)
            return finish(aid, stages, "rejected" if low else "warning", msg, cmd, v)
        st(stages, "workflow", "success", provider="code", out={"approval": False})
        return execute(aid, stages, cmd, v, {"intent": "STATUS_UPDATE", "site": site, "task": task, "percent": cmd["percent"]})
    items = db.work_items(site)
    if task:
        items = [i for i in items if i["task"].lower() == task.lower()]
    if not items:
        msg = f"No status recorded for {task} at {site}." if task else f"No work items recorded at {site} yet."
    elif task and len(items) == 1:
        msg = f"{items[0]['task'][:1].upper()}{items[0]['task'][1:]} at {site} is {items[0]['percent']:g}% done."
    else:
        msg = f"Status at {site}: " + ", ".join(f"{i['task']} {i['percent']:g}%" for i in items) + "."
    st(stages, "workflow", "success", provider="code", out={"approval": False, "action": "status query"})
    st(stages, "connector", "skipped", note="status query answered from DB")
    return finish(aid, stages, "answered", msg, cmd, v)


def run_text(text: str, location=None) -> dict:
    stages = new_stages()
    st(stages, "audio", "skipped", note="text input")
    st(stages, "speech", "skipped", note="text input")
    return process(stages, text, language_of(text), location)


def run_voice(audio: bytes, filename: str, lang: str | None, location=None) -> dict:
    stages = new_stages()
    st(stages, "audio", "success", provider="browser", out={"bytes": len(audio), "filename": filename})
    t0 = time.perf_counter()
    provider, _ = stt.select()
    try:
        if not audio:
            raise ValueError("empty audio")
        r = stt.transcribe(audio, filename)
    except stt.KeyNotSet:
        st(stages, "speech", "failed", t0, provider, note="key not set")
        return _fail_voice(stages, f"Speech provider '{provider}': key not set")
    except Exception as e:  # noqa: BLE001
        st(stages, "speech", "failed", t0, provider, note=f"{type(e).__name__}: {str(e)[:200]}")
        return _fail_voice(stages, "Speech transcription failed")
    st(stages, "speech", "success", t0, r.provider, {"lang_hint": lang}, {"transcript": r.text, "language": r.language, **({"english": r.english} if r.english else {})})
    return process(stages, r.text, r.language or lang, location, r.english)


def _fail_voice(stages, msg):
    aid = db.create_action("", None)
    return finish(aid, stages, "failed", msg)


def _load(aid_s):
    m = re.fullmatch(r"a_(\d+)", aid_s)
    row = db.get_action(int(m.group(1))) if m else None
    if not row:
        raise LookupError(aid_s)
    import json
    return row, json.loads(row["result_json"] or "{}")


def _stages_of(stored) -> dict:
    return {s["id"]: s for s in stored["stages"]}


def approve(aid_s: str) -> dict:
    row, stored = _load(aid_s)
    aid = row["id"]
    if row["status"] != "pending_approval" or not db.claim_pending(aid):
        return stored  # idempotent: already executed, return stored result
    stages, res = _stages_of(stored), stored["result"]
    p = res["proposed"]
    if not db.find_material(p["site"], p["material"]):  # site or material deleted since the request was proposed
        st(stages, "connector", "skipped", note="no longer valid")
        return finish(aid, stages, "rejected", f"'{p['material']}' at {p['site']} is no longer set up. Nothing was sent to the ERP.",
                      res["command"], res["validation"])
    db.audit(aid, "approved")
    st(stages, "workflow", "success", out={"approval": True, "approved": True})
    return execute(aid, stages, res["command"], res["validation"], res["proposed"])


def reject(aid_s: str) -> dict:
    row, stored = _load(aid_s)
    aid = row["id"]
    if row["status"] != "pending_approval" or not db.claim_pending(aid):
        return stored
    stages, res = _stages_of(stored), stored["result"]
    st(stages, "workflow", "failed", note="rejected by user")
    st(stages, "connector", "skipped", note="rejected")
    return finish(aid, stages, "rejected", "Rejected by user. Nothing was sent to the ERP.", res["command"], res["validation"])


def patch(aid_s: str, fields: dict) -> dict:
    row, stored = _load(aid_s)
    if row["status"] not in ("pending_approval", "needs_clarification", "rejected") or not stored.get("result", {}).get("command"):
        raise ValueError(f"cannot edit action in status {row['status']}")
    if row["status"] == "rejected" and not stored["result"]["validation"].get("messages"):
        raise ValueError("cannot edit an action rejected by the user")
    allowed = {"site", "material", "quantity", "unit", "intent", "person", "headcount", "task", "percent", "to_site"}
    cmd = normalize({**stored["result"]["command"], **{k: v for k, v in fields.items() if k in allowed}, "needs_clarification": None})
    stages = _stages_of(stored)
    if stages["extract"]["status"] == "warning":
        stages["extract"]["status"], stages["extract"]["note"] = "success", None
    db.audit(row["id"], "edited", fields)
    return evaluate(row["id"], stages, cmd)
