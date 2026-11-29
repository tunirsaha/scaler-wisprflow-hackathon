"""Deterministic stock/permission rules. The LLM never decides these."""
from .units import UNITS, fu

_MQ = ("material", "quantity")
NEED = {"MATERIAL_RECEIPT": _MQ, "MATERIAL_ISSUE": _MQ, "PURCHASE_REQUEST": _MQ, "STOCK_QUERY": ("material",),
        "ATTENDANCE_IN": (), "ATTENDANCE_OUT": (), "STATUS_UPDATE": (), "STATUS_QUERY": (),
        "MATERIAL_TRANSFER": (*_MQ, "to_site")}  # fields that must be present per intent


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _transfer(v, cmd, known, sites, find, stop):
    to = next((s for s in sites if s.lower() == str(cmd["to_site"]).lower()), None)
    if not to:
        return stop("rejected", f"Unknown site '{cmd['to_site']}'. Known sites: {', '.join(sites)}.")
    if to == known:
        return stop("rejected", f"Source and destination are the same site ({known}).")
    rows = []
    for s in (known, to):
        r = find(s, cmd["material"])
        if r is None:
            return stop("rejected", f"'{cmd['material']}' is not set up at {s}. Add it in setup.")
        rows.append(r)
    src, dst = rows
    cmd["to_site"], cmd["material"] = to, src["material"]
    spoken, qty = cmd.get("unit") or src["unit"], cmd.get("quantity")
    if spoken not in UNITS:
        return stop("rejected", f"Unknown unit '{spoken}'")
    for r, s in ((src, known), (dst, to)):
        if UNITS[spoken][0] != UNITS[r["unit"]][0]:
            return stop("rejected", f"Unit mismatch: {r['material'].lower()} at {s} is tracked in {fu(r['unit'])}, you said {fu(spoken)}")
    if not _num(qty) or qty <= 0:
        return stop("rejected", "Quantity must be a positive number")
    q, dq = (round(qty * UNITS[spoken][1] / UNITS[r["unit"]][1], 6) for r in (src, dst))
    v.update(available=src["stock"], unit=src["unit"], requested=q)
    if src["stock"] < q:
        return stop("rejected", f"Not enough {src['material']} at {known}: {src['stock']:g} {fu(src['unit'], src['stock'])} available, "
                                f"{q:g} requested.")
    v.update(ok=True, status="ok", quantity=q, dest_quantity=dq, dest_unit=dst["unit"], converted=spoken != src["unit"])
    return v


def validate(cmd: dict, sites: list[str], find, checkpoints: list[str] = ()) -> dict:
    """Round 2 order. Mutates cmd site/material to catalogue names. find(site, material) -> row with derived stock | None.
    On success v['quantity'] / v['unit'] are in the catalogue unit; v['converted'] is True when the spoken unit differed."""
    v = {"ok": False, "status": None, "messages": [], "available": None, "requested": None, "short": None}

    def stop(status, msg):
        v.update(status=status, messages=[msg])
        return v

    if not sites:  # 1
        return stop("rejected", "No sites set up yet. Add a site or load demo data.")
    intent, qty = cmd.get("intent"), cmd.get("quantity")
    if intent != "UNKNOWN" and intent not in NEED:
        return stop("rejected", f"Unsupported intent: {intent}")
    ask = cmd.get("needs_clarification")
    if intent != "UNKNOWN" and not ask:
        missing = [k for k in NEED[intent] if cmd.get(k) in (None, "")]
        ask = f"Please specify: {', '.join(missing)}" if missing else None
    if intent == "UNKNOWN" or ask:
        return stop("needs_clarification", ask or "Could not understand the request")

    site = cmd.get("site")  # 2
    if not site:
        if len(sites) > 1:
            return stop("needs_clarification", f"Which site? {' / '.join(sites)}")
        site = sites[0]
    known = next((s for s in sites if s.lower() == str(site).lower()), None)  # 3
    if not known:
        return stop("rejected", f"Unknown site '{site}'. Known sites: {', '.join(sites)}.")
    cmd["site"] = known
    if intent == "MATERIAL_TRANSFER":
        return _transfer(v, cmd, known, sites, find, stop)
    if intent in ("STATUS_UPDATE", "STATUS_QUERY"):
        if not checkpoints:
            return stop("rejected", "No work checkpoints set up yet. Add them in setup or load demo data.")
        task = str(cmd.get("task") or "").strip()
        if not task and intent == "STATUS_UPDATE":
            return stop("needs_clarification", f"Which work item? {' / '.join(checkpoints)}")
        if task:
            cp = next((c for c in checkpoints if c.lower() == task.lower()), None)
            if not cp:
                return stop("rejected", f"Unknown work item '{task}'. Known: {', '.join(checkpoints)}")
            cmd["task"] = cp
        if intent == "STATUS_UPDATE":
            if cmd.get("percent") is None:
                return stop("needs_clarification", "Please specify: percent")
            if not (_num(cmd["percent"]) and 0 <= cmd["percent"] <= 100):
                return stop("rejected", "Percent must be a number between 0 and 100")
    if intent not in ("MATERIAL_RECEIPT", "MATERIAL_ISSUE", "STOCK_QUERY", "PURCHASE_REQUEST"):
        v.update(ok=True, status="ok")  # attendance / status: remaining checks need the DB, done in the pipeline
        return v
    row = find(known, cmd["material"])  # 4
    if row is None:
        return stop("rejected", f"'{cmd['material']}' is not set up at {known}. Add it in setup.")
    cmd["material"] = row["material"]
    v["available"], v["unit"] = row["stock"], row["unit"]
    if intent == "STOCK_QUERY":
        v.update(ok=True, status="ok")
        return v
    spoken = cmd.get("unit") or row["unit"]  # 5
    if spoken not in UNITS:
        return stop("rejected", f"Unknown unit '{spoken}'")
    if UNITS[spoken][0] != UNITS[row["unit"]][0]:
        return stop("rejected", f"Unit mismatch: {row['material'].lower()} is tracked in {fu(row['unit'])}, you said {fu(spoken)}")
    if not _num(qty) or qty <= 0:  # 6
        return stop("rejected", "Quantity must be a positive number")
    q = round(qty * UNITS[spoken][1] / UNITS[row["unit"]][1], 6)
    v.update(ok=True, status="ok", quantity=q, converted=spoken != row["unit"], requested=q)
    if v["converted"]:
        v["spoken"] = {"quantity": qty, "unit": spoken}
    if intent == "MATERIAL_ISSUE" and row["stock"] < q:
        v["short"] = round(q - row["stock"], 6)
        v["messages"].append(f"Shortage: available {row['stock']:g}, requested {q:g}, short {v['short']:g}")
    return v
