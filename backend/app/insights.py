"""Round 10 insights: 7-day moving-average forecast and a robust outlier check. Pure Python, estimates only."""
from datetime import date, timedelta
from math import ceil
from statistics import median

from . import db
from .units import fu

METHOD = "7-day moving average and a robust outlier check; estimates only"


def forecast(daily: dict, today: date, stock: float) -> dict:
    """daily: {date: qty issued}. Rate = last 7 days (today included) / 7."""
    total = sum(q for d, q in daily.items() if 0 <= (today - d).days <= 6)
    rate = total / 7
    left = stock / rate if rate > 0 else None
    return {"daily_rate": round(rate, 2), "days_left": None if left is None else round(left, 1),
            "suggested_reorder": max(0, ceil(total - stock - 1e-9)),  # 7 * rate - stock, without float noise
            "level": "ok" if left is None or left > 5 else "critical" if left <= 2 else "soon"}


def outlier(qty: float, prior: list):
    """prior: daily totals of the preceding days. Returns {typical, ratio} when qty is unusually large, else None."""
    if len(prior) < 5:
        return None
    med = median(prior)
    mad = max(median(abs(x - med) for x in prior), 0.1 * med)
    if med <= 0 or mad <= 0 or qty <= med or qty < 2 * med or 0.6745 * (qty - med) / mad <= 3.5:
        return None
    return {"typical": round(med, 2), "ratio": round(qty / med, 1)}


def _prior(daily, day):
    return [q for d, q in daily.items() if 1 <= (day - d).days <= 14]


def check_issue(site, material, qty, unit):
    """For the pipeline: (insight dict, message) for a new issue today, or None."""
    o = outlier(qty, _prior(db.daily_usage(site, material), db.today()))
    if not o:
        return None
    t = o["typical"]
    return {"kind": "unusual", **o}, (f"Unusual: {qty:g} {fu(unit, qty)} is about {o['ratio']:.0f}x the typical daily use of "
                                      f"{t:g} {fu(unit, t)}.")


def report() -> dict:
    today, cache, fc, un = db.today(), {}, [], []
    for r in db.stock():
        d = cache[(r["site"].lower(), r["material"].lower())] = db.daily_usage(r["site"], r["material"])
        if d:
            fc.append({"site": r["site"], "material": r["material"], "unit": r["unit"], "stock": r["stock"], **forecast(d, today, r["stock"])})
    fc.sort(key=lambda f: (f["days_left"] is None, f["days_left"] or 0))
    for r in db.issue_rows():
        k = (r["site"].lower(), r["material"].lower())
        d = cache[k] if k in cache else cache.setdefault(k, db.daily_usage(r["site"], r["material"]))
        q = -r["delta"]
        o = outlier(q, _prior(d, date.fromisoformat(r["created_at"][:10])))
        if o:
            un.append({"site": r["site"], "material": r["material"], "unit": r["unit"], "quantity": q, **o,
                       "ts": r["created_at"], "action_id": f"a_{r['action_id']}"})
            if len(un) == 10:
                break
    return {"method": METHOD, "uses_demo_history": db.has_demo_usage(), "forecast": fc, "unusual": un}
