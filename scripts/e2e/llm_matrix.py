#!/usr/bin/env python3
"""Phrase matrix against the real LLM (openai, default model), run in-process against throwaway SQLite files.

Usage: backend/.venv/bin/python scripts/e2e/llm_matrix.py [--scratch DIR] [--cap 350] [--workers 6] [--rules-sample 40]
Needs OPENAI_API_KEY in the repo .env (loaded by the app, never printed). Only extraction calls are made: the localized
reply call is stubbed out so the cap counts exactly the extract calls. No server, no writes to any real database.
"""
import argparse, os, shutil, sys, tempfile, threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
ap = argparse.ArgumentParser()
ap.add_argument("--scratch", default=tempfile.mkdtemp(prefix="matrix-"))
ap.add_argument("--cap", type=int, default=350)
ap.add_argument("--workers", type=int, default=6)
ap.add_argument("--rules-sample", type=int, default=40)
A = ap.parse_args()
os.environ.setdefault("CONNECTOR_WEBHOOK_URL", "")
os.environ["DB_PATH"] = str(Path(A.scratch) / "unused.db")

from app import main as _main  # noqa: E402,F401  (loads .env)
from app import db, pipeline  # noqa: E402
from app.llm import base as llm, openai_llm  # noqa: E402

TL = threading.local()
db.path = lambda: TL.path  # per-thread database file
llm.reply = lambda u, m, l: (m, "none", 0)  # no reply call: cost cap counts extraction only
calls, lock = [0], threading.Lock()
_orig = openai_llm.extract


def counted(t, ctx):
    with lock:
        if calls[0] >= A.cap:
            raise RuntimeError("LLM call cap reached")
        calls[0] += 1
    return _orig(t, ctx)


openai_llm.extract = counted
STD_ITEMS = {"Cement": ("BAG", 50), "Steel": ("TON", 5), "Sand": ("TON", 10), "Bricks": ("NOS", 1000), "Paint": ("LITRE", 40)}
TEMPLATES = {
    "TOWER": {"Tower A": {"Cement": ("BAG", 8), "Steel": ("TON", 2), "Sand": ("TON", 5), "Bricks": ("NOS", 4000)},
              "Tower B": {"Cement": ("BAG", 25), "Steel": ("KG", 500), "Sand": ("TON", 12)},
              "Tower C": {"Cement": ("BAG", 0), "Bricks": ("NOS", 1500), "Paint": ("LITRE", 40)}},
    "BLOCK": {n: STD_ITEMS for n in ("Block A", "Block B", "Block F")},
    "WING": {n: STD_ITEMS for n in ("Wing 1", "Wing 2")},
    "PLOT": {n: STD_ITEMS for n in ("Plot 7", "Plot 12")},
    "LETTER": {n: STD_ITEMS for n in ("A", "B", "C")},
    "ONE": {"Tower A": STD_ITEMS},
}
S = Path(A.scratch)
S.mkdir(parents=True, exist_ok=True)


def build_templates():
    TL.path = str(S / "t.db")
    for name, sites in TEMPLATES.items():
        p = S / f"tpl_{name}.db"
        p.unlink(missing_ok=True)
        TL.path = str(p)
        db.init()
        for s, mats in sites.items():
            db.add_site(s)
            for m, (u, o) in mats.items():
                db.add_material(s, m, u, o)
        for c in db.CHECKPOINTS:
            db.add_checkpoint(c)


def att_in(site):
    return ("att", site)


def pre_apply(pre):
    for kind, *a in pre or []:
        if kind == "att":
            db.add_attendance(0, {"site": a[0], "person": "You", "kind": "in", "ts": datetime.now().astimezone().isoformat(timespec="seconds"), "lat": None, "lng": None,
                                  "distance_m": None, "within_radius": None, "location_status": "not captured", "duration_min": None}, 1, None)
        elif kind == "work":
            db.upsert_work_item(a[0], a[1], a[2])


CASES = []  # (cat, template, phrase, intents, statuses, keys, site, pre)


def C(cat, tpl, phrase, intent, status, keys=(), site=None, pre=None):
    CASES.append((cat, tpl, phrase, {intent} if isinstance(intent, str) else set(intent), {status} if isinstance(status, str) else set(status),
                  tuple(k.lower() for k in keys), site, pre))


T = "TOWER"
# --- receipt
for p, s in [("10 bags of cement received at Tower A", "Tower A"), ("received ten bags of cement at tower b", "Tower B"), ("we got 20 bags cement delivered to Tower C", "Tower C"),
             ("cement truck arrived at Tower A, 15 bags", "Tower A"), ("12 bags cement aa gaya Tower B pe", "Tower B"), ("आज टावर ए पर दस बोरी सीमेंट आई है", "Tower A"),
             ("टावर बी में 20 बोरी सीमेंट आया", "Tower B"), ("Tower C pe 10 bori cement aaya", "Tower C"), ("টাওয়ার এ-তে ১০ বস্তা সিমেন্ট এসেছে", "Tower A"),
             ("টাওয়ার সি তে পনেরো বস্তা সিমেন্ট পৌঁছেছে", "Tower C"), ("delivery done, 3 tons of sand at Tower B", "Tower B"), ("500 ईंट आई हैं टावर सी में", "Tower C")]:
    C("receipt", T, p, "MATERIAL_RECEIPT", "completed", ("received",), s)
# --- issue
for p, s in [("need 5 bags of cement at Tower A", "Tower A"), ("issue 3 tons of sand at Tower A", "Tower A"), ("I need 10 bags of cement for Tower B", "Tower B"),
             ("send 100 bricks to Tower C", "Tower C"), ("टावर ए के लिए 5 बोरी सीमेंट चाहिए", "Tower A"), ("टावर बी में 8 बोरी सीमेंट लगेगी", "Tower B"),
             ("Tower B ko 4 bori cement chahiye", "Tower B"), ("টাওয়ার এ-তে ৫ বস্তা সিমেন্ট লাগবে", "Tower A"), ("টাওয়ার বি তে ২ বস্তা সিমেন্ট দরকার", "Tower B")]:
    C("issue", T, p, "MATERIAL_ISSUE", "completed", ("issued",), s)
for p, s in [("need 15 bags of cement at Tower A", "Tower A"), ("Tower A me 20 bori cement chahiye", "Tower A"), ("टावर ए के लिए 12 बोरी सीमेंट चाहिए", "Tower A"),
             ("টাওয়ার এ-তে ৩০ বস্তা সিমেন্ট লাগবে", "Tower A"), ("issue 40 bags of cement at Tower B", "Tower B")]:
    C("issue-shortage", T, p, "MATERIAL_ISSUE", "pending_approval", ("shortage",), s)
C("purchase-request", T, "please raise a purchase request for 50 bags of cement at Tower A", "PURCHASE_REQUEST", "pending_approval", ("purchase request",), "Tower A")
# --- stock query
for p, s in [("how much cement at Tower A", "Tower A"), ("what is the cement stock at Tower B", "Tower B"), ("टावर ए में कितना सीमेंट है", "Tower A"),
             ("Tower B me kitna cement hai", "Tower B"), ("টাওয়ার এ-তে কত সিমেন্ট আছে", "Tower A"), ("is there any steel left at Tower A?", "Tower A")]:
    C("query-one", T, p, "STOCK_QUERY", "answered", ("in stock",), s)
for p, s in [("how much cement and steel do we have at Tower A", "Tower A"), ("tell me the cement and sand stock at Tower A", "Tower A"),
             ("टावर ए में सीमेंट और स्टील कितना है", "Tower A"), ("টাওয়ার এ-তে সিমেন্ট আর স্টিল কত আছে", "Tower A")]:
    C("query-several", T, p, "STOCK_QUERY", "answered", ("cement", "steel") if "sand" not in p else ("cement", "sand"), s)
for p, s in [("show me all stock at Tower A", "Tower A"), ("what do we have in stock", None), ("how much stock do we have at Tower B", "Tower B"),
             ("सारा स्टॉक बताओ टावर बी का", "Tower B"), ("টাওয়ার এ-এর সব স্টক বলো", "Tower A"), ("stock of everything", None)]:
    C("query-all", T, p, "STOCK_QUERY", "answered", ("stock at",), s)
# --- attendance
IN_ = [("check me in at Tower A", "Tower A"), ("I am entering Tower A", "Tower A"), ("I reached Tower A", "Tower A"), ("sign in at Tower B", "Tower B"),
       ("Tower B pahunch gaya main", "Tower B"), ("मैं टावर ए पहुँच गया", "Tower A"), ("আমি টাওয়ার এ-তে পৌঁছেছি", "Tower A"), ("I have arrived at Tower C for work", "Tower C")]
for p, s in IN_:
    C("attendance-in", T, p, "ATTENDANCE_IN", "completed", ("checked in",), s)
OUT_ = [("check me out of Tower A", "Tower A"), ("I left Tower A", "Tower A"), ("I am leaving Tower A", "Tower A"), ("checking out from Tower B", "Tower B"),
        ("मैं टावर ए से निकल गया", "Tower A"), ("আমি টাওয়ার এ থেকে চলে যাচ্ছি", "Tower A")]
for p, s in OUT_:
    C("attendance-out", T, p, "ATTENDANCE_OUT", "completed", ("checked out",), s, [att_in(s)])
C("attendance-out-no-checkin", T, "I left Tower A", "ATTENDANCE_OUT", "rejected", ("no open check-in",), "Tower A")
C("attendance-out-no-checkin", T, "check me out of Tower B", "ATTENDANCE_OUT", "rejected", ("no open check-in",), "Tower B")
for p, s in [("check me in at Tower B", "Tower B"), ("I am entering Tower B", "Tower B"), ("मैं टावर बी पहुँच गया", "Tower B"), ("আমি টাওয়ার বি-তে পৌঁছেছি", "Tower B")]:
    C("checkin-while-elsewhere", T, p, "ATTENDANCE_IN", "warning", ("already checked in at tower a",), s, [att_in("Tower A")])
C("checkin-twice", T, "check me in at Tower A", "ATTENDANCE_IN", "warning", ("already checked in",), "Tower A", [att_in("Tower A")])
# --- status
UPD = [("slab work at Tower B is 60 percent done", "Slab work", "Tower B"), ("Foundation 100 percent complete at Tower A", "Foundation", "Tower A"),
       ("plastering at Tower C is 25%", "Plastering", "Tower C"), ("टावर बी में स्लैब का काम 60 प्रतिशत हो गया", "Slab work", "Tower B"),
       ("टावर ए में कॉलम वर्क 40 प्रतिशत पूरा", "Column work", "Tower A"), ("टावर ए में प्लास्टर का काम 30 प्रतिशत हुआ", "Plastering", "Tower A"),
       ("টাওয়ার বি-তে স্ল্যাব ওয়ার্ক ৬০ শতাংশ হয়েছে", "Slab work", "Tower B"), ("টাওয়ার এ-তে ইটের কাজ ৫০ শতাংশ শেষ", "Brickwork", "Tower A"),
       ("Tower A me excavation 80 percent ho gaya", "Excavation", "Tower A"), ("electrical work at Tower C is half done", "Electrical", "Tower C")]
for p, task, s in UPD:
    C("status-update", T, p, "STATUS_UPDATE", "completed", (task,), s)
C("status-update-ambiguous", T, "excavation is finished at Tower A", "STATUS_UPDATE", {"completed", "needs_clarification"}, ("excavation",), "Tower A")
C("status-update-no-percent", T, "slab work at Tower B", {"STATUS_UPDATE", "STATUS_QUERY"}, {"needs_clarification", "answered"}, (), "Tower B")
LOW = [("slab work at Tower B is 40 percent done", "rejected", ("cannot go down",)), ("टावर बी में स्लैब का काम 40 प्रतिशत हुआ", "rejected", ("cannot go down",)),
       ("টাওয়ার বি-তে স্ল্যাব ওয়ার্ক ২০ শতাংশ", "rejected", ("cannot go down",)), ("slab work at Tower B is 60 percent done", "warning", ("already at 60",))]
for p, st, k in LOW:
    C("status-lowering", T, p, "STATUS_UPDATE", st, k, "Tower B", [("work", "Tower B", "Slab work", 60)])
for p, s, k in [("what is the status at Tower B", "Tower B", ("slab work",)), ("status of slab work at Tower B", "Tower B", ("60",)), ("टावर बी का स्टेटस क्या है", "Tower B", ("slab work",)),
                ("টাওয়ার বি-তে কাজের অবস্থা কী", "Tower B", ("slab work",)), ("how far is the slab work at Tower B", "Tower B", ("60",))]:
    C("status-query", T, p, "STATUS_QUERY", "answered", k, s, [("work", "Tower B", "Slab work", 60)])
C("status-query-empty", T, "what is the status at Tower C", "STATUS_QUERY", "answered", ("no work items",), "Tower C")
C("status-unknown-task", T, "tiling work at Tower A is 30 percent done", "STATUS_UPDATE", "rejected", ("unknown work item",), "Tower A")
# --- transfer
for p, f, t_ in [("move 5 bags of cement from Tower B to Tower A", "Tower B", "Tower A"), ("transfer 3 tons of sand from Tower B to Tower A", "Tower B", "Tower A"),
                 ("टावर बी से टावर ए में 5 बोरी सीमेंट भेजो", "Tower B", "Tower A"), ("টাওয়ার বি থেকে টাওয়ার এ-তে ৫ বস্তা সিমেন্ট পাঠাও", "Tower B", "Tower A"),
                 ("shift 2 bags of cement from Tower B to Tower C", "Tower B", "Tower C")]:
    C("transfer", T, p, "MATERIAL_TRANSFER", "completed", ("moved",), f)
C("transfer-short", T, "move 100 bags of cement from Tower A to Tower B", "MATERIAL_TRANSFER", "rejected", ("not enough",), "Tower A")
C("transfer-same", T, "move 2 bags of cement from Tower A to Tower A", "MATERIAL_TRANSFER", "rejected", ("same site",), "Tower A")
C("transfer-unknown-dest", T, "move 2 bags of cement from Tower A to Tower Z", "MATERIAL_TRANSFER", "rejected", ("unknown site",), "Tower A")
C("transfer-no-material-at-dest", T, "move 2 tons of sand from Tower A to Tower C", "MATERIAL_TRANSFER", "rejected", ("not set up",), "Tower A")
# --- unknown site / material / unit / conversion / missing / gibberish
for p in ["received 10 bags of cement at Tower Z", "टावर डी पर 10 बोरी सीमेंट आई", "টাওয়ার ডি-তে ১০ বস্তা সিমেন্ট এসেছে", "need 5 bags of cement at Tower D"]:
    C("unknown-site", T, p, {"MATERIAL_RECEIPT", "MATERIAL_ISSUE"}, "rejected", ("unknown site",))
for p, tpl in [("received 10 bags of cement at Gamma Plant", "ONE"), ("received 10 bags of cement at Block Z", "BLOCK"), ("received 10 bags of cement at Wing 9", "WING"),
               ("received 10 bags of cement at Plot 99", "PLOT"), ("received 10 bags of cement at D", "LETTER"), ("check me in at Gamma Plant", "ONE")]:
    C("unknown-site-style", tpl, p, {"MATERIAL_RECEIPT", "ATTENDANCE_IN"}, "rejected", ("unknown site",))
for p in ["received 10 bags of gravel at Tower A", "टावर ए पर 10 बोरी बजरी आई", "need 5 bags of marble at Tower B", "টাওয়ার এ-তে ১০ বস্তা নুড়ি এসেছে"]:
    C("unknown-material", T, p, {"MATERIAL_RECEIPT", "MATERIAL_ISSUE"}, "rejected", ("not set up",))
# a missing material with a compatible unit must not be silently mapped to a similar configured one
for p in ["received 5 tons of gravel at Tower A", "टावर ए पर 5 टन बजरी आई", "টাওয়ার এ-তে ৫ টন পাথর এসেছে", "received 200 pieces of tiles at Tower A",
          "received 10 bags of lime at Tower A", "need 2 tons of aggregate at Tower B", "received 20 litres of thinner at Tower C", "received 30 bags of gypsum at Tower B"]:
    C("unknown-material-compatible-unit", T, p, {"MATERIAL_RECEIPT", "MATERIAL_ISSUE"}, "rejected", ("not set up",))
for p, k in [("received 10 litres of cement at Tower A", "unit mismatch"), ("received 5 tons of bricks at Tower A", "unit mismatch"), ("need 10 pieces of cement at Tower A", "unit mismatch"),
             ("received 4 bags of paint at Tower C", "unit mismatch"), ("टावर ए पर 10 लीटर सीमेंट आया", "unit mismatch"), ("টাওয়ার এ-তে ১০ লিটার সিমেন্ট এসেছে", "unit mismatch")]:
    C("unit-mismatch", T, p, {"MATERIAL_RECEIPT", "MATERIAL_ISSUE"}, "rejected", (k,))
for p, s, k in [("received 500 kg of steel at Tower A", "Tower A", ("converted",)), ("received 2 tons of steel at Tower B", "Tower B", ("converted", "2000")),
                ("issue 2000 kg of sand at Tower A", "Tower A", ("converted", "2")), ("टावर ए पर 500 किलो स्टील आया", "Tower A", ("converted",)),
                ("টাওয়ার এ-তে ৫০০ কেজি স্টিল এসেছে", "Tower A", ("converted",)), ("received 1500 kg of sand at Tower B", "Tower B", ("converted", "1.5"))]:
    C("kg-vs-ton", T, p, {"MATERIAL_RECEIPT", "MATERIAL_ISSUE"}, "completed", k, s)
C("kg-vs-ton", T, "issue 6000 kg of sand at Tower A", "MATERIAL_ISSUE", "pending_approval", ("shortage",), "Tower A")
for p, i in [("received cement at Tower A", "MATERIAL_RECEIPT"), ("need bags of cement at Tower A", "MATERIAL_ISSUE"), ("सीमेंट आई है टावर ए पर", "MATERIAL_RECEIPT"), ("সিমেন্ট এসেছে টাওয়ার এ-তে", "MATERIAL_RECEIPT")]:
    C("missing-quantity", T, p, i, "needs_clarification", ())
for p, i in [("received 10 bags of cement", "MATERIAL_RECEIPT"), ("need 5 bags of cement", "MATERIAL_ISSUE"), ("how much cement do we have", "STOCK_QUERY"),
             ("10 बोरी सीमेंट आई है", "MATERIAL_RECEIPT"), ("check me in", "ATTENDANCE_IN"), ("slab work is 60 percent done", "STATUS_UPDATE")]:
    C("missing-site-several", T, p, i, "needs_clarification", ("which site",))
C("missing-site-single", "ONE", "received 10 bags of cement", "MATERIAL_RECEIPT", "completed", ("tower a",), "Tower A")
for p in ["asdf qwer zxcv", "okay thanks bye", "the weather is nice today", "ज़ज़ ज़ज़ ज़ज़", "ঠিক আছে ধন্যবাদ", "hello", "banana", "what is the capital of France"]:
    C("gibberish", T, p, "UNKNOWN", "needs_clarification", ())
# --- site naming styles
STY = [("BLOCK", "Block F", "block F", "ब्लॉक एफ", "ব্লক এফ"), ("BLOCK", "Block B", "block b", "ब्लॉक बी", "ব্লক বি"), ("WING", "Wing 2", "wing 2", "विंग 2", "উইং ২"),
       ("WING", "Wing 1", "wing one", "विंग एक", "উইং ১"), ("PLOT", "Plot 7", "plot seven", "प्लॉट 7", "প্লট ৭"), ("PLOT", "Plot 12", "plot 12", "प्लॉट 12", "প্লট ১২"),
       ("LETTER", "A", "site A", "साइट ए", "সাইট এ"), ("LETTER", "C", "site C", "साइट सी", "সাইট সি"), ("TOWER", "Tower B", "tower b", "टावर बी", "টাওয়ার বি")]
for tpl, canon, en, hi, bn in STY:
    C("style-receipt", tpl, f"received 10 bags of cement at {en}", "MATERIAL_RECEIPT", "completed", ("received",), canon)
    C("style-receipt", tpl, f"{hi} पर 10 बोरी सीमेंट आई", "MATERIAL_RECEIPT", "completed", ("received",), canon)
    C("style-receipt", tpl, f"{bn}-তে ১০ বস্তা সিমেন্ট এসেছে", "MATERIAL_RECEIPT", "completed", ("received",), canon)
    C("style-query", tpl, f"how much cement is there at {en}", "STOCK_QUERY", "answered", ("in stock",), canon)
    C("style-attendance", tpl, f"check me in at {en}", "ATTENDANCE_IN", "completed", ("checked in",), canon)
    C("style-status", tpl, f"slab work at {en} is 30 percent done", "STATUS_UPDATE", "completed", ("slab",), canon)


def run_case(c, label):
    cat, tpl, phrase, intents, statuses, keys, site, pre = c
    TL.path = str(S / f"{label}_{abs(hash((phrase, tpl)))}_{threading.get_ident()}.db")
    shutil.copy(S / f"tpl_{tpl}.db", TL.path)
    pre_apply(pre)
    try:
        r = pipeline.run_text(phrase)["result"]
    except Exception as e:  # noqa: BLE001
        return c, {"status": "EXC", "message": f"{type(e).__name__}: {e}", "command": {}}, ["exception"]
    cmd, msg, why = r["command"], r["message"], []
    if r["status"] not in statuses:
        why.append(f"status {r['status']} not in {sorted(statuses)}")
    if cmd.get("intent") not in intents:
        why.append(f"intent {cmd.get('intent')} not in {sorted(intents)}")
    for k in keys:
        if k not in msg.lower():
            why.append(f"message lacks '{k}'")
    if site and r["status"] not in ("needs_clarification",) and cmd.get("site") != site and "unknown site" not in msg.lower():
        why.append(f"site {cmd.get('site')!r} != {site!r}")
    return c, r, why


def report(results, title):
    tally = defaultdict(lambda: [0, 0])
    bad = []
    for c, r, why in results:
        tally[c[0]][0 if not why else 1] += 1
        if why:
            bad.append((c, r, why))
    print(f"\n=== {title}: {sum(v[0] for v in tally.values())} pass / {len(bad)} fail of {len(results)} ===")
    print(f"{'category':32}{'pass':>6}{'fail':>6}")
    for k, (p, f) in sorted(tally.items()):
        print(f"{k:32}{p:6}{f:6}")
    if bad:
        print(f"\nFailures ({title}):")
        for c, r, why in bad:
            cmd = {k: v for k, v in r.get("command", {}).items() if v is not None and k not in ("version", "evidence", "confidence")}
            print(f"- [{c[0]}] {c[2]!r}\n    {'; '.join(why)}\n    cmd={cmd}\n    msg={r.get('message')}")
    return len(results) - len(bad), len(bad)


if __name__ == "__main__":
    build_templates()
    if len(CASES) > A.cap - 5:
        sys.exit(f"{len(CASES)} cases exceed cap {A.cap}")
    llm.selected = os.environ.get("MATRIX_LLM", "openai")  # openai | anthropic | local; local needs LLM_BASE_URL
    with ThreadPoolExecutor(A.workers) as ex:
        res = list(ex.map(lambda c: run_case(c, "llm"), CASES))
    print(f"LLM calls used: {calls[0]} (cap {A.cap}); provider {llm.select()[0]}")
    p1, f1 = report(res, "LLM provider: " + llm.selected)
    llm.selected = "rules"
    step = max(1, len(CASES) // A.rules_sample)
    sample = CASES[::step][:A.rules_sample]
    rres = [run_case(c, "rules") for c in sample]
    p2, f2 = report(rres, "offline rules parser, sample")
    print(f"\nSUMMARY llm {p1} pass {f1} fail | rules {p2} pass {f2} fail | llm calls {calls[0]}")
