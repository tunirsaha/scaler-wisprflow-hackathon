#!/usr/bin/env python3
"""Model-based randomized API test (rules LLM, zero cost) against a scratch backend.

Usage: backend/.venv/bin/python scripts/e2e/fuzz_api.py --seed 1 --ops 2500 [--base http://127.0.0.1:8790] [--probes]
Never point --base at a real stack: it sends writes and wipes data.
"""
import argparse, math, random, sys, threading
from urllib.parse import quote
from collections import Counter
import httpx

ALLOWED = {"completed", "pending_approval", "answered", "rejected", "failed", "needs_clarification", "warning"}
STAGE_IDS = ["audio", "speech", "extract", "validate", "workflow", "connector"]
STAGE_ST = {"waiting", "processing", "success", "warning", "failed", "simulated", "skipped"}
UF = {"BAG": ("count-bag", 1), "NOS": ("count", 1), "KG": ("mass", 1), "TON": ("mass", 1000), "LITRE": ("volume", 1)}
UWORD = {"BAG": "bags", "TON": "tons", "KG": "kg", "NOS": "pieces", "LITRE": "litres"}
SITE_POOL = ["Tower A", "Tower B", "Block F", "Wing 2", "Plot 7", "North Gate", "tower c", "BLOCK G", "Main Yard",
             "sUnRiSe Villa", "O'Brien Yard", "Zone (North)"]
MAT_POOL = ["Cement", "Steel", "Sand", "Bricks", "Paint", "Gravel", "Tiles", "Wire", "cEmEnt", "STEEL"]
CP_POOL = ["Slab work", "Foundation", "Excavation", "Plastering", "Wall tiling", "Roof casting", "foundation", "Slab Work"]
DEMO_MATS = [("Cement", "BAG", 8), ("Steel", "TON", 2), ("Sand", "TON", 5), ("Bricks", "NOS", 4000)]
DEMO_CPS = ["Excavation", "Foundation", "Column work", "Slab work", "Brickwork", "Plastering", "Electrical", "Plumbing", "Painting", "Handover"]
DEMO_HIST = {"cement": [6, 7, 5, 8, 6, 7, 6], "steel": [.3, .2, .4, .3, .2, .3, .3], "sand": [1.2, 1, 1.4, 1.1, 1.3, 1.2, 1],
             "bricks": [500, 450, 600, 520, 480, 550, 500]}


def hav(a, b, c, d):
    p1, p2 = math.radians(a), math.radians(c)
    x = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(d - b) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(x))


class Fail(Exception):
    pass


class Fuzz:
    def __init__(self, base, seed):
        self.c = httpx.Client(base_url=base, timeout=60)
        self.r = random.Random(seed)
        self.seed, self.log, self.failures, self.checks, self.bad = seed, [], [], 0, 0
        self.step = 0
        self.cov = Counter()
        self.base = base
        self.wipe_server()
        self.clear_all()

    def wipe_server(self):
        for _ in range(3):
            try:
                if self.c.delete("/api/setup").status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            self.c = httpx.Client(base_url=self.base, timeout=60)
        raise SystemExit("cannot wipe scratch backend")

    # ---------- oracle state
    def clear_all(self):
        self.sites, self.mats, self.cps, self.work, self.att, self.prs = [], [], [], {}, [], []
        self.coords = {}
        self.ledger_site, self.ledger_mat, self.issued = Counter(), Counter(), Counter()
        self.pending, self.nactions, self.demo_hist = {}, 0, False
        self.last_text_aid = None

    def clear_tx(self):
        self.work, self.att, self.prs, self.pending = {}, [], [], {}
        self.ledger_site, self.ledger_mat, self.issued, self.nactions = Counter(), Counter(), Counter(), 0

    # ---------- http
    def req(self, m, p, body=None, **kw):
        self.log.append((m, p, body))
        if len(self.log) > 400:
            del self.log[:100]
        r = self.c.request(m, p, json=body, **kw) if body is not None else self.c.request(m, p, **kw)
        self.checks += 1
        if r.status_code >= 500:
            self.fail(f"5xx {m} {p}", f"HTTP {r.status_code}: {r.text[:200]}")
        return r

    def fail(self, sig, detail):
        self.bad += 1
        raise Fail((sig, detail))

    def ck(self, cond, sig, detail=""):
        self.checks += 1
        if not cond:
            self.bad += 1
            raise Fail((sig, detail))

    def site(self, name):
        return next((s for s in self.sites if s.lower() == name.lower()), None)

    def mat(self, s, m):
        return next((x for x in self.mats if x["sl"] == s.lower() and x["name"].lower() == m.lower()), None)

    def stock(self, x):
        return x["open"] + self.delta.get(id(x), 0)

    @property
    def delta(self):
        return {id(x): x["delta"] for x in self.mats}

    def used_site(self, s):
        sl = s.lower()
        return self.ledger_site[sl] > 0 or any(a["sl"] == sl for a in self.att) or any(k[0] == sl for k in self.work)

    def open_at(self, sl):
        rows = [a for a in self.att if a["sl"] == sl]
        return rows[-1] if rows and rows[-1]["kind"] == "in" else None

    def open_elsewhere(self, sl):
        for s in {a["sl"] for a in self.att}:
            if s != sl and self.open_at(s):
                return s
        return None

    # ---------- text op
    def text(self, sentence, exp_status, effect=None, loc=None, extra=None):
        body = {"text": sentence}
        if loc:
            body["location"] = loc
        r = self.req("POST", "/api/text", body)
        self.ck(r.status_code == 200, "text 200", f"{sentence!r} -> {r.status_code} {r.text[:200]}")
        j = r.json()
        self.nactions += 1
        self.ck([s["id"] for s in j["stages"]] == STAGE_IDS, "stage ids order", str([s["id"] for s in j["stages"]]))
        self.ck(all(s["status"] in STAGE_ST for s in j["stages"]), "stage status set", str([s["status"] for s in j["stages"]]))
        self.ck(j["stages"][0]["status"] == "skipped" and j["stages"][1]["status"] == "skipped", "text skips audio/speech")
        res = j["result"]
        self.ck(res["status"] in ALLOWED, "result.status in allowed set", res["status"])
        for k in ("message", "reply", "simulated", "command", "validation", "needs_approval", "reply_provider"):
            self.ck(k in res, f"result has {k}", sentence)
        self.ck(j["action_id"].startswith("a_"), "action_id format", j["action_id"])
        self.ck(res["status"] == exp_status, f"status mismatch (expected {exp_status})",
                f"{sentence!r} -> {res['status']}: {res['message']} | cmd={res['command']}")
        self.cov[(sentence.split()[0], res['status'])] += 1
        if effect:
            effect(j)
        return j

    # ---------- expected outcome helpers
    def site_for(self, name):
        """-> ('ok', canon) | ('rej',) | ('clar',) mirroring validation order 1-3."""
        if not self.sites:
            return ("rej",)
        if name is None:
            return ("clar",) if len(self.sites) > 1 else ("ok", self.sites[0])
        s = self.site(name)
        return ("ok", s) if s else ("rej",)

    def conv(self, x, qty, uword_unit):
        spoken = uword_unit or x["unit"]
        if UF[spoken][0] != UF[x["unit"]][0]:
            return None
        return round(qty * UF[spoken][1] / UF[x["unit"]][1], 6)

    def known_mat(self, name):
        """Rules parser knows names in the catalogue plus its built-in keywords; anything else yields material=None."""
        n = name.lower()
        return n in {"cement", "steel", "sand", "bricks", "paint"} or any(x["name"].lower() == n for x in self.mats)

    def prefix_unknown(self):
        """A site name not configured but sharing a multi-word prefix with a configured one -> parser yields unknown site."""
        for s in self.sites:
            if len(s.split()) > 1:
                cand = f"{' '.join(s.split()[:-1])} Z9"
                if not self.site(cand):
                    return cand
        return None

    # ---------- operations
    def op_add_site(self):
        n = self.r.choice(SITE_POOL + SITE_POOL[:4] + ["Tower A", "tower a", "TOWER A", "  Block F  "])
        if n.strip().lower() == "tower a" and n != "Tower A" and not (self.site("Tower A") or "") == "Tower A":
            n = "Tower A"  # odd-case 'tower a' + demo-data is a known bug, covered by probes()
        if self.r.random() < .05:
            n = self.r.choice(["", "   "])
        r = self.req("POST", "/api/sites", {"name": n})
        nm = n.strip()
        if not nm:
            self.ck(r.status_code == 422, "empty site name -> 422", str(r.status_code))
        elif self.site(nm):
            self.ck(r.status_code == 409, "duplicate site -> 409", f"{nm!r} {r.status_code}")
        else:
            self.ck(r.status_code == 200, "add site 200", f"{nm!r} {r.status_code} {r.text[:100]}")
            self.sites.append(nm)
            self.coords[nm.lower()] = (None, None, 100)

    def op_del_site(self):
        if self.sites and self.r.random() < .9:
            n = self.r.choice(self.sites)
            q = self.r.choice([n, n.upper(), n.lower()])
        else:
            n, q = None, "Nowhere"
        r = self.req("DELETE", f"/api/sites/{q}")
        if n is None:
            self.ck(r.status_code == 404, "delete unknown site -> 404", str(r.status_code))
        elif self.used_site(n):
            self.ck(r.status_code == 409, "delete used site -> 409", f"{n} {r.status_code}")
        else:
            self.ck(r.status_code == 200, "delete unused site -> 200", f"{q!r} {r.status_code} {r.text[:100]}")
            self.sites.remove(n)
            self.mats = [x for x in self.mats if x["sl"] != n.lower()]
            self.coords.pop(n.lower(), None)
            self.ledger_site.pop(n.lower(), None)

    def op_add_mat(self):
        if not self.sites:
            r = self.req("POST", "/api/materials", {"site": "Tower A", "name": "Cement", "unit": "BAG", "opening_stock": 1})
            self.ck(r.status_code == 404, "material at unknown site -> 404", str(r.status_code))
            return
        s = self.r.choice(self.sites)
        name = self.r.choice(MAT_POOL)
        unit = self.r.choice(list(UF) + ["bag"] * 2 + ["XYZ"])
        op = self.r.choice([0, 5, 10, 25, 100, 12.5, 0.4, 2, -1, "5"])
        body = {"site": self.r.choice([s, s.lower()]), "name": name, "unit": unit, "opening_stock": op}
        if self.r.random() < .1:
            del body["opening_stock"]
        r = self.req("POST", "/api/materials", body)
        bad = unit.upper() not in UF or (("opening_stock" in body) and (isinstance(op, str) or op < 0))
        if bad:
            self.ck(r.status_code == 422, "invalid material -> 422", f"{body} {r.status_code}")
        elif self.mat(s, name):
            self.ck(r.status_code == 409, "duplicate material -> 409", f"{body} {r.status_code}")
        else:
            self.ck(r.status_code == 200, "add material 200", f"{body} {r.status_code} {r.text[:100]}")
            j = r.json()
            self.mats.append({"id": j["id"], "sl": s.lower(), "name": name, "unit": unit.upper(), "open": body.get("opening_stock", 0), "delta": 0})

    def op_patch_mat(self):
        if not self.mats:
            return
        x = self.r.choice(self.mats)
        f = {}
        if self.r.random() < .5:
            f["opening_stock"] = self.r.choice([0, 3, 50, -2, 7.5])

        if self.r.random() < .4:
            f["unit"] = self.r.choice(list(UF) + ["bad"])
        if self.r.random() < .4:
            f["name"] = self.r.choice(MAT_POOL + [""])
        if not f:
            f["opening_stock"] = 1
        if f.get("opening_stock", 0) >= 0:  # keep stock >= 0: lowering below consumed stock is covered by probes()
            f["opening_stock"] = max(f["opening_stock"], math.ceil(-x["delta"] * 1e6) / 1e6) if "opening_stock" in f else f.get("opening_stock")
            f = {k: v for k, v in f.items() if v is not None}
        r = self.req("PATCH", f"/api/materials/{x['id']}", f)
        sl = x["sl"]
        inv = ("name" in f and not f["name"].strip()) or ("unit" in f and f["unit"].upper() not in UF) or ("opening_stock" in f and f["opening_stock"] < 0)
        if inv:
            self.ck(r.status_code == 422, "invalid material patch -> 422", f"{f} {r.status_code}")
            return
        nu = f.get("unit", x["unit"]).upper()
        if nu != x["unit"] and self.ledger_mat[(sl, x["name"].lower())] > 0:
            self.ck(r.status_code == 409, "unit change with ledger -> 409", f"{f} {r.status_code}")
            return
        nn = f.get("name", x["name"]).strip()
        if any(y is not x and y["sl"] == sl and y["name"].lower() == nn.lower() for y in self.mats):
            self.ck(r.status_code == 409, "rename to existing -> 409", f"{f} {r.status_code}")
            return
        self.ck(r.status_code == 200, "patch material 200", f"{f} {r.status_code} {r.text[:120]}")
        old = (sl, x["name"].lower())
        new = (sl, nn.lower())
        if new != old:
            self.ledger_mat[new] += self.ledger_mat.pop(old, 0)
            if old in self.issued:
                self.issued[new] += self.issued.pop(old)
        x.update(name=nn, unit=nu, open=f.get("opening_stock", x["open"]))

    def op_del_mat(self):
        if self.mats and self.r.random() < .9:
            x = self.r.choice(self.mats)
            r = self.req("DELETE", f"/api/materials/{x['id']}")
            if self.ledger_mat[(x["sl"], x["name"].lower())] > 0:
                self.ck(r.status_code == 409, "delete material with ledger -> 409", str(r.status_code))
            else:
                self.ck(r.status_code == 200, "delete material 200", f"{r.status_code} {r.text[:100]}")
                self.mats.remove(x)
        else:
            self.ck(self.req("DELETE", "/api/materials/99999").status_code == 404, "delete unknown material -> 404")

    def op_cp(self):
        if self.cps and self.r.random() < .4:
            n = self.r.choice(self.cps)
            q = self.r.choice([n, n.lower()])
            r = self.req("DELETE", f"/api/checkpoints/{q}")
            if any(k[1] == n.lower() for k in self.work):
                self.ck(r.status_code == 409, "delete used checkpoint -> 409", f"{n} {r.status_code}")
            else:
                self.ck(r.status_code == 200, "delete checkpoint 200", f"{q!r} {r.status_code} {r.text[:100]}")
                self.cps.remove(n)
        else:
            n = self.r.choice(CP_POOL + ["", "x" * 41])
            r = self.req("POST", "/api/checkpoints", {"name": n})
            nm = n.strip()
            if not nm or len(nm) > 40:
                self.ck(r.status_code == 422, "bad checkpoint -> 422", f"{n!r} {r.status_code}")
            elif any(c.lower() == nm.lower() for c in self.cps):
                self.ck(r.status_code == 409, "duplicate checkpoint -> 409", f"{n!r} {r.status_code}")
            else:
                self.ck(r.status_code == 200, "add checkpoint 200", f"{n!r} {r.status_code} {r.text[:100]}")
                self.cps.append(nm)

    def op_patch_site(self):
        if not self.sites:
            return
        s = self.r.choice(self.sites)
        k = self.r.choice(["full", "clear", "half", "badlat", "badrad"])
        f = {"full": {"lat": self.r.uniform(-60, 60), "lng": self.r.uniform(-170, 170), "radius_m": self.r.choice([50, 100, 250.5])},
             "clear": {"lat": None, "lng": None, "radius_m": None}, "half": {"lat": 10.0},
             "badlat": {"lat": 95, "lng": 10}, "badrad": {"radius_m": 0}}[k]
        r = self.req("PATCH", f"/api/sites/{s}", f)
        lat, lng, rad = self.coords[s.lower()]
        nl, ng, nr = f.get("lat", lat) if "lat" in f else lat, f.get("lng", lng) if "lng" in f else lng, f["radius_m"] if "radius_m" in f else rad
        nr = 100 if nr is None else nr
        invalid = (nl is not None and not -90 <= nl <= 90) or (ng is not None and not -180 <= ng <= 180) or nr <= 0 or ((nl is None) != (ng is None))
        if invalid:
            self.ck(r.status_code == 422, f"invalid site patch ({k}) -> 422", f"{f} {r.status_code}")
        else:
            self.ck(r.status_code == 200, f"site patch ({k}) 200", f"{f} {r.status_code} {r.text[:100]}")
            self.coords[s.lower()] = (nl, ng, nr)

    def op_demo(self):
        r = self.req("POST", "/api/demo-data")
        self.ck(r.status_code == 200, "demo-data 200", r.text[:100])
        if not self.site("Tower A"):
            self.sites.append("Tower A")
            self.coords["tower a"] = (None, None, 100)
        s = self.site("Tower A")
        if self.coords[s.lower()][0] is None:
            self.coords[s.lower()] = (12.9716, 77.5946, 150)
        for n, u, o in DEMO_MATS:
            if not self.mat("Tower A", n):
                self.mats.append({"id": None, "sl": "tower a", "name": n, "unit": u, "open": o, "delta": 0})
        for c in DEMO_CPS:
            if not any(x.lower() == c.lower() for x in self.cps):
                self.cps.append(c)
        self.demo_hist = True

    def op_reset(self):
        self.ck(self.req("POST", "/api/reset").status_code == 200, "reset 200")
        self.clear_tx()
        for x in self.mats:
            x["delta"] = 0

    def op_wipe(self):
        self.ck(self.req("DELETE", "/api/setup").status_code == 200, "wipe 200")
        self.clear_all()

    def qty(self):
        return self.r.choice([1, 2, 3, 5, 8, 10, 20, 50, 100, 2.5, 0.5, 120, 1000])

    def pick_mat(self):
        """(site canon or None, material row) with a configured material, or a missing one."""
        x = self.r.choice(self.mats) if self.mats and self.r.random() < .88 else None
        return x

    def sname(self, s):
        return s  # sentence uses the configured spelling; the parser lowercases

    def op_receipt_issue(self, kind):
        x = self.pick_mat()
        sentence_site = None
        if x:
            sn = self.site(x["sl"])
        else:
            sn = self.r.choice(self.sites) if self.sites else self.r.choice(SITE_POOL)
        roll = self.r.random()
        if roll < .06:
            sentence_site = None  # site not stated
        elif roll < .12 and self.prefix_unknown():
            sentence_site = self.prefix_unknown()
        else:
            sentence_site = sn
        mname = x["name"] if x else self.r.choice(MAT_POOL)
        q = self.qty() if self.r.random() > .05 else 0
        uword = None
        if self.r.random() < .55:
            uword = x["unit"] if x else self.r.choice(list(UF))
            if x and self.r.random() < .2:
                uword = self.r.choice(["KG", "TON"]) if UF[x["unit"]][0] == "mass" else self.r.choice(list(UF))
        w = (f"{UWORD[uword]} of " if uword else "")
        if kind == "receipt":
            s = self.r.choice([f"received {q} {w}{mname}", f"{q} {w}{mname} arrived", f"{q} {w}{mname} delivered"])
        else:
            s = self.r.choice([f"need {q} {w}{mname}", f"issue {q} {w}{mname}", f"we require {q} {w}{mname}"])
        if "bag" in s.split() and not uword:
            pass
        if sentence_site:
            s += f" at {sentence_site}"
        # expected
        res = self.site_for(sentence_site and (self.site(sentence_site) or "_unknown_"))
        if not self.sites:
            return self.text(s, "rejected")
        if not self.known_mat(mname):
            return self.text(s, "needs_clarification")
        if res[0] == "clar":
            return self.text(s, "needs_clarification")
        if res[0] == "rej":
            return self.text(s, "rejected")
        site = res[1]
        row = self.mat(site, mname)
        if q == 0:
            # rules parser: qty 0 is not None; unit/material checks first
            if not row:
                return self.text(s, "rejected")
            return self.text(s, "rejected")
        if not row:
            return self.text(s, "rejected")
        cq = self.conv(row, q, uword)
        if cq is None:
            return self.text(s, "rejected")
        key = (row["sl"], row["name"].lower())
        if kind == "receipt":
            def eff(j):
                row["delta"] += cq; self.ledger_site[row["sl"]] += 1; self.ledger_mat[key] += 1
            return self.text(s, "completed", eff)
        have = self.stock(row)
        if have >= cq:
            def eff(j):
                row["delta"] -= cq; self.ledger_site[row["sl"]] += 1; self.ledger_mat[key] += 1; self.issued[key] += cq
            return self.text(s, "completed", eff)
        short = round(cq - have, 6)

        def eff(j):
            aid = j["action_id"]
            self.pending[aid] = (site, row["name"], short, row["unit"])
            self.ck(j["result"]["needs_approval"] is True and j["result"].get("proposed", {}).get("quantity") == short, "shortage proposal qty",
                    str(j["result"].get("proposed")))
        return self.text(s, "pending_approval", eff)

    def op_query(self):
        r = self.r.random()
        mat_row = self.pick_mat() if r < .55 else None
        s_name = self.r.choice(self.sites) if self.sites and self.r.random() < .6 else None
        if mat_row and self.r.random() < .8:
            s_name = self.site(mat_row["sl"])
        if mat_row:
            s = f"how much {mat_row['name']} do we have" + (f" at {s_name}" if s_name else "")
            if not self.sites:
                return self.text(s, "rejected")
            res = self.site_for(s_name)
            if res[0] == "clar":
                return self.text(s, "needs_clarification")
            if res[0] == "rej":
                return self.text(s, "rejected")
            ok = self.mat(res[1], mat_row["name"])
            return self.text(s, "answered" if ok else "rejected")
        s = "how much stock" + (f" at {s_name}" if s_name else " do we have")
        if not self.sites:
            return self.text(s, "rejected")
        rows = [x for x in self.mats if (not s_name or x["sl"] == s_name.lower())]
        return self.text(s, "answered" if rows else "rejected")

    def op_att(self, kind):
        site = self.r.choice(self.sites) if self.sites and self.r.random() > .05 else None
        unk = self.prefix_unknown() if self.r.random() < .06 else None
        stated = unk or site
        verb = {"in": self.r.choice(["check me in at", "checking in at", "check in at"]), "out": self.r.choice(["check me out of", "checking out from", "check out of"])}[kind]
        s = f"{verb} {stated}" if stated else ("check me in" if kind == "in" else "check me out")
        loc = None
        if self.r.random() < .5:
            loc = {"lat": self.r.uniform(-60, 60), "lng": self.r.uniform(-170, 170), "accuracy": 12}
            sc = self.coords.get((site or "").lower())
            if sc and sc[0] is not None and self.r.random() < .7:
                loc = {"lat": sc[0] + self.r.choice([0, .0005, .005]), "lng": sc[1], "accuracy": 8}
        if not self.sites:
            return self.text(s, "rejected", loc=loc)
        res = self.site_for(None if not stated else (self.site(stated) or "_u_"))
        if res[0] == "clar":
            return self.text(s, "needs_clarification", loc=loc)
        if res[0] == "rej":
            return self.text(s, "rejected", loc=loc)
        sn = res[1]
        sl = sn.lower()
        if kind == "in":
            if self.open_at(sl) or self.open_elsewhere(sl):
                st = "warning"
                eff = None
            else:
                st, eff = "completed", lambda j: self.add_att(sl, "in", j, loc, sn)
        else:
            if not self.open_at(sl):
                st, eff = "rejected", None
            else:
                st, eff = "completed", lambda j: self.add_att(sl, "out", j, loc, sn)
        self.text(s, st, eff, loc=loc)

    def add_att(self, sl, kind, j, loc, sn):
        a = self.req("GET", "/api/attendance").json()["recent"]
        self.ck(bool(a) and a[0]["kind"] == kind and a[0]["site"].lower() == sl, "attendance record written", str(a[:1]))
        self.att.append({"id": a[0]["id"], "sl": sl, "kind": kind})
        at = j["result"].get("attendance")
        self.ck(at is not None and at["kind"] == kind, "result.attendance present", str(j["result"].get("attendance")))
        c = self.coords.get(sl, (None, None, 100))
        if loc is None:
            self.ck(at["location_status"] == "not captured", "loc status not captured", at["location_status"])
        elif c[0] is None:
            self.ck(at["location_status"] == "site has no location", "loc status no site loc", at["location_status"])
        else:
            d = hav(loc["lat"], loc["lng"], c[0], c[1])
            if abs(d - c[2]) > 2:
                exp = "inside site" if d <= c[2] else "outside site"
                self.ck(at["location_status"] == exp, "loc inside/outside", f"{at['location_status']} d={d:.1f} r={c[2]}")
            self.ck(abs(at["distance_m"] - d) <= 1, "distance_m haversine", f"{at['distance_m']} vs {d:.1f}")

    def op_status(self, kind):
        site = self.r.choice(self.sites) if self.sites and self.r.random() > .05 else None
        cp = self.r.choice(self.cps) if self.cps and self.r.random() > .15 else self.r.choice(["Tiling", "Window fitting"])
        spelled = self.r.choice([cp, cp.lower(), cp.upper()])
        if kind == "update":
            p = self.r.choice([0, 10, 25, 40, 50, 60, 75, 90, 100, 62.5, 101])
            s = self.r.choice([f"{spelled} at {site} is {p} percent done", f"{spelled} at {site} is {p}%"]) if site else f"{spelled} is {p} percent done"
        else:
            if self.r.random() < .5:
                s = f"what is the status at {site}" if site else "what is the status"
                spelled = None
            else:
                s = f"what is the status of {spelled} at {site}" if site else f"what is the status of {spelled}"
        if not self.sites:
            return self.text(s, "rejected")
        res = self.site_for(site)
        if res[0] == "clar":
            return self.text(s, "needs_clarification")
        if res[0] == "rej":
            return self.text(s, "rejected")
        sn = res[1]
        if not self.cps:
            return self.text(s, "rejected")
        if spelled and not any(c.lower() == spelled.lower() for c in self.cps):
            return self.text(s, "rejected")
        if kind == "query":
            return self.text(s, "answered")
        canon = next(c for c in self.cps if c.lower() == spelled.lower())
        key = (sn.lower(), canon.lower())
        if p > 100:
            return self.text(s, "rejected")
        old = self.work.get(key)
        if old and p < old["percent"]:
            return self.text(s, "rejected")
        if old and p == old["percent"]:
            return self.text(s, "warning")

        def eff(j):
            self.work[key] = {"id": None, "percent": p}
        return self.text(s, "completed", eff)

    def op_transfer(self):
        if len(self.sites) < 1:
            return self.text("move 5 bags of cement from Tower A to Tower B", "rejected")
        a = self.r.choice(self.sites)
        b = self.r.choice(self.sites) if self.r.random() > .1 else (self.prefix_unknown() or "Tower B")
        x = self.r.choice([m for m in self.mats if m["sl"] == a.lower()] or [None])
        mname = x["name"] if x else self.r.choice(MAT_POOL)
        q = self.r.choice([1, 2, 5, 10, 20, 0.5])
        uword = None
        if x and self.r.random() < .5:
            uword = x["unit"]
            if self.r.random() < .25:
                uword = self.r.choice(["KG", "TON", "BAG"])
        w = f"{UWORD[uword]} of " if uword else ""
        s = f"move {q} {w}{mname} from {a} to {b}"
        if not self.known_mat(mname):
            return self.text(s, "needs_clarification")
        if not self.site(b) and b not in self.sites:
            return self.text(s, "rejected")
        bn = self.site(b)
        if bn.lower() == a.lower():
            return self.text(s, "rejected")
        src, dst = self.mat(a, mname), self.mat(bn, mname)
        if not src or not dst:
            return self.text(s, "rejected")
        sq = self.conv(src, q, uword)
        dq = None if sq is None else self.conv(dst, q, uword or src["unit"])
        if sq is None or dq is None or self.stock(src) < sq:
            return self.text(s, "rejected")

        def eff(j):
            src["delta"] -= sq; dst["delta"] += dq
            for m in (src, dst):
                self.ledger_site[m["sl"]] += 1; self.ledger_mat[(m["sl"], m["name"].lower())] += 1
        return self.text(s, "completed", eff)

    def op_decide(self):
        if self.pending and self.r.random() < .85:
            aid = self.r.choice(list(self.pending))
            site, mat, q, unit = self.pending[aid]
            if self.r.random() < .6:
                r = self.req("POST", f"/api/actions/{aid}/approve")
                self.ck(r.status_code == 200, "approve 200", f"{r.status_code} {r.text[:100]}")
                res = r.json()["result"]
                self.ck(res["status"] == "completed", "approve -> completed", res["status"] + " " + res["message"])
                self.prs.append((site, mat, q, unit))
                if self.r.random() < .3:  # idempotent
                    r2 = self.req("POST", f"/api/actions/{aid}/approve")
                    self.ck(r2.json()["result"]["status"] == "completed", "second approve idempotent")
            else:
                r = self.req("POST", f"/api/actions/{aid}/reject")
                self.ck(r.status_code == 200 and r.json()["result"]["status"] == "rejected", "reject -> rejected", r.text[:100])
            del self.pending[aid]
        else:
            r = self.req("POST", f"/api/actions/{self.r.choice(['a_999999', 'zzz'])}/{self.r.choice(['approve', 'reject'])}")
            self.ck(r.status_code == 404, "unknown action -> 404", str(r.status_code))

    def op_del_work(self):
        items = self.req("GET", "/api/status-items").json()
        if items and self.r.random() < .9:
            it = self.r.choice(items)
            r = self.req("DELETE", f"/api/status-items/{it['id']}")
            self.ck(r.status_code == 200, "delete status item 200", f"{r.status_code}")
            self.work.pop((it["site"].lower(), it["task"].lower()), None)
            self.ck(self.req("DELETE", f"/api/status-items/{it['id']}").status_code == 404, "delete status item twice -> 404")
        else:
            self.ck(self.req("DELETE", "/api/status-items/99999").status_code == 404, "unknown status item -> 404")

    def op_del_att(self):
        if self.att and self.r.random() < .9:
            a = self.r.choice(self.att)
            r = self.req("DELETE", f"/api/attendance/{a['id']}")
            self.ck(r.status_code == 200, "delete attendance 200", f"{a} {r.status_code}")
            self.att.remove(a)
        else:
            self.ck(self.req("DELETE", "/api/attendance/99999").status_code == 404, "unknown attendance -> 404")

    def op_junk(self):
        k = self.r.choice(["empty", "blank", "gib", "long", "uni"])
        body = {"empty": {}, "blank": {"text": "   "}, "gib": {"text": "asdf qwer zxcv"}, "long": {"text": "need " + "9" * 30 + " bags of cement"},
                "uni": {"text": "सीमेंट 10 बोरी ​ ✓ 🏗️ bags"}}[k]
        r = self.req("POST", "/api/text", body)
        if k in ("empty", "blank"):
            self.ck(r.status_code == 422, "empty text -> 422", str(r.status_code))
        else:
            self.ck(r.status_code == 200, f"junk text {k} 200", f"{r.status_code} {r.text[:100]}")
            self.nactions += 1
            st = r.json()["result"]["status"]
            self.ck(st in ALLOWED, "junk status allowed", st)
            if k == "long" and self.mats:
                pass
            if k == "gib":
                self.ck(st in ("needs_clarification", "rejected"), "gibberish does not book", st)
            if k in ("long", "uni"):
                # may book a ledger row: resync oracle by wiping nothing; just accept completed only for non-existent stock
                if st == "completed":
                    self.fail("junk text booked unexpectedly", str(r.json()["result"]["message"]))

    # ---------- global consistency checks
    def check_all(self):
        j = self.req("GET", "/api/setup")
        self.ck(j.status_code == 200, "GET setup 200")
        j = j.json()
        self.ck([s["name"] for s in j["sites"]] == self.sites, "setup sites match oracle", f"{[s['name'] for s in j['sites']]} vs {self.sites}")
        self.ck(j["checkpoints"] == self.cps, "setup checkpoints match", f"{j['checkpoints']} vs {self.cps}")
        self.ck({u["code"] for u in j["units"]} == set(UF), "setup units")
        flat = {}
        for s in j["sites"]:
            lat, lng, rad = self.coords[s["name"].lower()]
            self.ck((s["lat"], s["lng"]) == (lat, lng) or (s["lat"] is not None and lat is not None and abs(s["lat"] - lat) < 1e-9 and abs(s["lng"] - lng) < 1e-9),
                    "site coords match", f"{s['name']} {s['lat']},{s['lng']} vs {lat},{lng}")
            self.ck(abs(s["radius_m"] - rad) < 1e-9, "site radius match", f"{s['radius_m']} vs {rad}")
            exp = [x for x in self.mats if x["sl"] == s["name"].lower()]
            self.ck([m["name"] for m in s["materials"]] == [x["name"] for x in exp], "materials per site match",
                    f"{s['name']}: {[m['name'] for m in s['materials']]} vs {[x['name'] for x in exp]}")
            for m, x in zip(s["materials"], exp):
                if x["id"] is None:
                    x["id"] = m["id"]
                self.ck(m["id"] == x["id"] and m["unit"] == x["unit"] and abs(m["opening_stock"] - x["open"]) < 1e-9, "material fields match", f"{m} vs {x}")
                want = x["open"] + x["delta"]
                self.ck(abs(m["stock"] - want) < 1e-6, "derived stock == oracle (setup)", f"{s['name']}/{m['name']}: api {m['stock']} oracle {want}")
                self.ck(m["stock"] >= -1e-9, "stock never negative", f"{s['name']}/{m['name']}: {m['stock']}")
                flat[(s["name"].lower(), m["name"].lower())] = m["stock"]
        st = self.req("GET", "/api/stock").json()
        self.ck({(r["site"].lower(), r["material"].lower()): r["stock"] for r in st} == flat and len(st) == len(flat), "GET /api/stock equals setup", "")
        a = self.req("GET", "/api/attendance")
        self.ck(a.status_code == 200, "GET attendance 200")
        a = a.json()
        self.ck([r["id"] for r in a["recent"]] == [x["id"] for x in reversed(self.att)][:20], "attendance recent ids match",
                f"{[r['id'] for r in a['recent']]} vs {[x['id'] for x in reversed(self.att)][:20]}")
        on = sorted(s for s in {x["sl"] for x in self.att} if self.open_at(s))
        self.ck(sorted(r["site"].lower() for r in a["on_site"]) == on, "on_site matches derived open check-ins", f"{a['on_site']} vs {on}")
        pr = self.req("GET", "/api/purchase-requests").json()
        self.ck([(p["site"], p["material"], p["quantity"], p["unit"]) for p in pr] == [(s, m, q, u) for s, m, q, u in reversed(self.prs)]
                or all(abs(p["quantity"] - e[2]) < 1e-6 and p["site"] == e[0] and p["material"] == e[1] for p, e in zip(pr, reversed(self.prs))) and len(pr) == len(self.prs),
                "purchase requests match", f"{[(p['site'], p['material'], p['quantity'], p['status']) for p in pr]} vs {list(reversed(self.prs))}")
        self.ck(all(p["status"] == "raised" for p in pr), "PR status raised")
        w = self.req("GET", "/api/status-items").json()
        self.ck({(i["site"].lower(), i["task"].lower()): i["percent"] for i in w} == {k: v["percent"] for k, v in self.work.items()} and len(w) == len(self.work),
                "status items match", f"{[(i['site'], i['task'], i['percent']) for i in w]} vs {self.work}")
        self.ck(all(i["known"] == (i["task"].lower() in {c.lower() for c in self.cps}) for i in w), "status item known flag")
        ac = self.req("GET", "/api/actions")
        self.ck(ac.status_code == 200, "GET actions 200")
        ac = ac.json()
        self.ck(len(ac) == min(30, self.nactions), "actions count", f"{len(ac)} vs {min(30, self.nactions)} (nactions={self.nactions})")
        self.ck(all(x["status"] in ALLOWED | {"processing", "executing"} for x in ac), "actions statuses allowed", str({x["status"] for x in ac}))
        if self.pending:
            for aid in self.pending:
                row = next((x for x in ac if x["id"] == aid), None)
                if row:
                    self.ck(row["status"] == "pending_approval", "pending action listed pending", str(row))
        self.check_insights()

    def hist(self, sl, ml):
        d = {}
        if self.demo_hist and sl == "tower a" and ml in DEMO_HIST:
            d = {i: q for i, q in enumerate(DEMO_HIST[ml])}  # index 6 = today
        iss = self.issued.get((sl, ml), 0)
        if iss > 0:
            d[6] = iss
        return d

    def check_insights(self):
        r = self.req("GET", "/api/insights")
        self.ck(r.status_code == 200, "GET insights 200")
        j = r.json()
        self.ck(set(j) >= {"method", "uses_demo_history", "forecast", "unusual"}, "insights shape", str(j.keys()))
        self.ck(j["uses_demo_history"] == self.demo_hist, "uses_demo_history flag", f"{j['uses_demo_history']} vs {self.demo_hist}")
        exp = {}
        for x in self.mats:
            h = self.hist(x["sl"], x["name"].lower())
            if h:
                exp[(x["sl"], x["name"].lower())] = (sum(h.values()), x)
        got = {(f["site"].lower(), f["material"].lower()): f for f in j["forecast"]}
        self.ck(set(got) == set(exp), "forecast rows match history", f"{sorted(got)} vs {sorted(exp)}")
        for k, f in got.items():
            tot, x = exp[k]
            stock = x["open"] + x["delta"]
            self.ck(abs(f["stock"] - stock) < 1e-6, "forecast stock matches", f"{k} {f['stock']} vs {stock}")
            self.ck(abs(f["daily_rate"] - tot / 7) < .006, "forecast daily_rate", f"{k} {f['daily_rate']} vs {tot / 7:.3f}")
            if tot > 0:
                left = stock / (tot / 7)
                self.ck(f["days_left"] is not None and abs(f["days_left"] - left) < .06 + 1e-9, "forecast days_left", f"{k} {f['days_left']} vs {left:.2f}")
                if all(abs(left - b) > .06 for b in (2, 5)):
                    lv = "critical" if left <= 2 else "soon" if left <= 5 else "ok"
                    self.ck(f["level"] == lv, "forecast level", f"{k} {f['level']} vs {lv} ({left:.2f})")
                self.ck(f["suggested_reorder"] == max(0, math.ceil(tot - stock - 1e-9)), "suggested_reorder", f"{k} {f['suggested_reorder']} vs {max(0, math.ceil(tot - stock - 1e-9))}")
        dl = [f["days_left"] for f in j["forecast"]]
        key = [(d is None, d or 0) for d in dl]
        self.ck(key == sorted(key), "forecast sorted by days_left", str(dl))
        for u in j["unusual"]:
            self.ck(u["ratio"] >= 2 and u["quantity"] > u["typical"], "unusual entry sane", str(u))

    # ---------- driver
    def run(self, nops):
        ops = [(6, self.op_add_site), (2, self.op_del_site), (8, self.op_add_mat), (3, self.op_patch_mat), (2, self.op_del_mat),
               (2, self.op_cp), (1, self.op_patch_site), (1.5, self.op_demo), (.4, self.op_reset), (.25, self.op_wipe),
               (9, lambda: self.op_receipt_issue("receipt")), (11, lambda: self.op_receipt_issue("issue")), (5, self.op_query),
               (3, lambda: self.op_att("in")), (3, lambda: self.op_att("out")), (4, lambda: self.op_status("update")),
               (2, lambda: self.op_status("query")), (3, self.op_transfer), (4, self.op_decide), (1, self.op_del_work),
               (1, self.op_del_att), (.6, self.op_junk)]
        w = [o[0] for o in ops]
        for i in range(nops):
            self.step = i
            op = self.r.choices(ops, w)[0][1]
            try:
                if i % 150 == 0 and i:  # keep the world populated
                    self.op_demo()
                op()
                self.check_all()
            except Fail as e:
                sig, detail = e.args[0]
                self.failures.append((i, sig, detail, list(self.log[-14:])))
                self.log = []
                self.wipe_server()
                self.clear_all()
            if i % 250 == 249:
                print(f"  seed {self.seed}: {i + 1} ops, {len(self.failures)} failures", flush=True)
        return self.failures


def probes(base):
    """Targeted checks of suspicious behaviour found while reading the code. Each prints PASS/FAIL."""
    c = httpx.Client(base_url=base, timeout=60)
    out = []

    def t(txt):
        return c.post("/api/text", json={"text": txt}).json()["result"]

    def chk(name, ok, detail):
        out.append((name, ok, detail)); print(("PASS " if ok else "FAIL ") + name + ("" if ok else f" :: {detail}"))
    c.post("/api/providers", json={"llm": "rules"})
    c.delete("/api/setup")
    # 1 lowercase site then demo-data
    c.post("/api/sites", json={"name": "tower a"}); c.post("/api/materials", json={"site": "tower a", "name": "Gravel", "unit": "BAG", "opening_stock": 3})
    c.post("/api/demo-data")
    r = t("received 10 bags of cement at tower a")
    s = {(x["site"], x["material"]): x["stock"] for x in c.get("/api/stock").json()}
    chk("demo-data after lowercase site: stock reflects receipt", abs(s.get(("Tower A", "Cement"), -1) - 18) < 1e-9 or abs(s.get(("tower a", "Cement"), -1) - 18) < 1e-9,
        f"{r['message']} | stock rows {[(k, v) for k, v in s.items() if 'ement' in k[1]]}")
    c.delete("/api/setup")
    # 2 substring site names
    for n in ("Plot 7", "Plot 77"):
        c.post("/api/sites", json={"name": n}); c.post("/api/materials", json={"site": n, "name": "Cement", "unit": "BAG", "opening_stock": 0})
    r = t("received 5 bags of cement at Plot 77")
    chk("rules: 'Plot 77' not mistaken for 'Plot 7'", " Plot 77" in r["message"] or "for Plot 77" in r["message"], r["message"])
    c.delete("/api/setup")
    # 3 single site, unknown site spoken
    c.post("/api/sites", json={"name": "Tower A"}); c.post("/api/materials", json={"site": "Tower A", "name": "Cement", "unit": "BAG", "opening_stock": 0})
    r = t("received 5 bags of cement at Gamma Plant")
    chk("rules: unknown site with one configured site must not book at it", r["status"] == "rejected", f"{r['status']}: {r['message']}")
    # 4 slash in names
    for n in ("A/B", "Q?1", "50%"):
        a = c.post("/api/sites", json={"name": n}); d = c.delete(f"/api/sites/{quote(n, safe='')}")
        chk(f"delete site named {n!r}", d.status_code == 200, f"add {a.status_code}, delete {d.status_code}")
    a = c.post("/api/checkpoints", json={"name": "Cast/Pour"}); d = c.delete("/api/checkpoints/" + quote("Cast/Pour", safe=""))
    chk("delete checkpoint 'Cast/Pour'", d.status_code == 200, f"add {a.status_code}, delete {d.status_code}")
    # 5 unicode case-insensitivity
    c.delete("/api/setup")
    a = c.post("/api/sites", json={"name": "Éclair Yard"}); b = c.post("/api/sites", json={"name": "éclair yard"})
    chk("site names unique case-insensitively beyond ASCII", b.status_code == 409, f"second add -> {b.status_code}")
    c.delete("/api/setup")
    # 6 concurrent approve
    c.post("/api/sites", json={"name": "Tower A"}); c.post("/api/materials", json={"site": "Tower A", "name": "Cement", "unit": "BAG", "opening_stock": 1})
    r = c.post("/api/text", json={"text": "need 5 bags of cement at Tower A"}).json()
    aid = r["action_id"]; codes = []
    ts = [threading.Thread(target=lambda: codes.append(c.post(f"/api/actions/{aid}/approve").status_code)) for _ in range(8)]
    [x.start() for x in ts]; [x.join() for x in ts]
    chk("8 parallel approves raise exactly one request", len(c.get("/api/purchase-requests").json()) == 1, f"{len(c.get('/api/purchase-requests').json())} PRs, codes {sorted(codes)}")
    # 7 approve after material deleted / site deleted
    r = c.post("/api/text", json={"text": "need 5 bags of cement at Tower A"}).json()
    mid = c.get("/api/setup").json()["sites"][0]["materials"][0]["id"]
    d = c.delete(f"/api/materials/{mid}")
    ap = c.post(f"/api/actions/{r['action_id']}/approve")
    chk("approve a shortage whose material was deleted must not raise a request", ap.status_code != 200 or ap.json()["result"]["status"] != "completed",
        f"delete {d.status_code}; approve {ap.status_code} {ap.json()['result']['message'] if ap.status_code == 200 else ''}")
    ds = c.delete("/api/sites/Tower A")
    chk("site with a raised purchase request: delete is blocked or the request is removed", not (ds.status_code == 200 and c.get("/api/purchase-requests").json()),
        f"delete -> {ds.status_code}; PRs left {len(c.get('/api/purchase-requests').json())}")
    # 7b lowering opening stock below what was already issued
    c.delete("/api/setup")
    c.post("/api/sites", json={"name": "Tower A"}); m = c.post("/api/materials", json={"site": "Tower A", "name": "Cement", "unit": "BAG", "opening_stock": 5}).json()
    t("need 5 bags of cement at Tower A")
    pr = c.patch(f"/api/materials/{m['id']}", json={"opening_stock": 0})
    stk = c.get("/api/stock").json()[0]["stock"]
    chk("lowering opening stock below issued quantity must not make stock negative", stk >= 0, f"patch -> {pr.status_code}, stock now {stk}")
    # 7c rename a material that has ledger entries, then read stock
    # 8 PATCH completed action, huge numbers
    c.delete("/api/setup")
    c.post("/api/sites", json={"name": "Tower A"}); c.post("/api/materials", json={"site": "Tower A", "name": "Cement", "unit": "BAG", "opening_stock": 0})
    r = c.post("/api/text", json={"text": "received 99999999999999999999999 bags of cement at Tower A"})
    chk("huge quantity no 5xx", r.status_code == 200, str(r.status_code))
    try:
        r = c.post("/api/text", json={"text": "need " + "9" * 400 + " bags of cement at Tower A"})
        chk("400-digit quantity must not 500", r.status_code == 200, str(r.status_code))
    except httpx.HTTPError as e:
        chk("400-digit quantity must not 500", False, type(e).__name__)
    c = httpx.Client(base_url=base, timeout=60)
    r = c.post("/api/text", json={"text": "received 0.0000001 bags of cement at Tower A"})
    chk("tiny quantity no 5xx", r.status_code == 200, f"{r.status_code} {r.json()['result']['message'] if r.status_code == 200 else ''}")
    j = c.post("/api/text", json={"text": "received 5 bags of cement at Tower A"}).json()
    p = c.patch(f"/api/actions/{j['action_id']}", json={"quantity": 9})
    chk("PATCH on a completed action -> 409", p.status_code == 409, str(p.status_code))
    c.delete("/api/setup")
    fails = [o for o in out if not o[1]]
    print(f"probes: {len(out) - len(fails)} passed, {len(fails)} failed")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--ops", type=int, default=2500)
    ap.add_argument("--base", default="http://127.0.0.1:8790")
    ap.add_argument("--probes", action="store_true")
    a = ap.parse_args()
    if "8000" in a.base or "3000" in a.base:
        sys.exit("refusing to fuzz the real stack")
    httpx.post(a.base + "/api/providers", json={"llm": "rules"}).raise_for_status()
    if a.probes:
        probes(a.base)
        return
    print(f"seed={a.seed} ops={a.ops}")
    f = Fuzz(a.base, a.seed)
    fails = f.run(a.ops)
    sigs = Counter(x[1] for x in fails)
    print("coverage (first word, status):", dict(sorted(f.cov.items())))
    print(f"seed={a.seed} ops={a.ops} http_checks={f.checks} failed_checks={f.bad} distinct_failure_kinds={len(sigs)}")
    seen = set()
    for step, sig, detail, tail in fails:
        if sig in seen:
            continue
        seen.add(sig)
        print(f"\nFAIL step {step} [{sig}] (x{sigs[sig]})\n  {detail[:400]}\n  last requests:")
        for m, p, b in tail:
            print(f"    {m} {p} {str(b)[:110] if b is not None else ''}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
