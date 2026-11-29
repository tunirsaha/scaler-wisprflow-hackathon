#!/usr/bin/env python3
"""Score an OpenAI-compatible server on the extraction + reply tasks. stdlib only.
Usage: python3 scripts/eval_local_llm.py http://localhost:8081/v1 [model-name]"""
import importlib.util
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

spec = importlib.util.spec_from_file_location("prompt", Path(__file__).resolve().parent.parent / "backend/app/llm/prompt.py")
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)

SITES = ["Tower A", "Tower B", "Tower C"]
CAT = [("Tower A", "Cement", "BAG"), ("Tower A", "Steel", "TON"), ("Tower A", "Sand", "TON"), ("Tower A", "Bricks", "NOS"),
       ("Tower B", "Cement", "BAG"), ("Tower B", "Steel", "KG"), ("Tower B", "Sand", "TON"),
       ("Tower C", "Cement", "BAG"), ("Tower C", "Bricks", "NOS"), ("Tower C", "Paint", "LITRE")]
CTX = {"units": ["BAG", "NOS", "KG", "TON", "LITRE"], "sites": SITES,
       "materials": [{"site": s, "material": m, "unit": u} for s, m, u in CAT]}

R, I, Q = "MATERIAL_RECEIPT", "MATERIAL_ISSUE", "STOCK_QUERY"
# (transcript, intent, site, material, quantity, unit)
CASES = [
    ("50 bags of cement arrived at Tower A", R, "Tower A", "Cement", 50, "BAG"),
    ("received 3 ton steel at Tower B", R, "Tower B", "Steel", 3, "TON"),
    ("टावर ए में 20 बोरी सीमेंट आया", R, "Tower A", "Cement", 20, "BAG"),
    ("tower C me 10 bag cement chahiye", I, "Tower C", "Cement", 10, "BAG"),
    ("টাওয়ার বি-তে ৩০ ব্যাগ সিমেন্ট এসেছে", R, "Tower B", "Cement", 30, "BAG"),
    ("tower C e 500 ta eet lagbe", I, "Tower C", "Bricks", 500, "NOS"),
    ("issue 5 bags cement to Tower B", I, "Tower B", "Cement", 5, "BAG"),
    ("how much cement is in Tower B", Q, "Tower B", "Cement", None, None),
    ("Tower C में कितना पेंट बचा है", Q, "Tower C", "Paint", None, None),
    ("টাওয়ার এ-তে কত বালি আছে", Q, "Tower A", "Sand", None, None),
    ("500 kg steel needed at Tower B", I, "Tower B", "Steel", 500, "KG"),
    ("2 ton sand received at Tower A", R, "Tower A", "Sand", 2, "TON"),
    ("40 bags cement arrived at Tower D", R, "Tower D", "Cement", 40, "BAG"),
    ("received 100 bags of cement", R, None, "Cement", 100, "BAG"),
]
REPLIES = [  # (utterance, english message, language, numbers that must appear, script regex)
    ("टावर ए में 20 बोरी सीमेंट आया", "Received 20 BAG of Cement at Tower A. Stock is now 28 BAG.", "hi", ["20", "28"], r"[ऀ-ॿ]"),
    ("টাওয়ার বি-তে ৩০ ব্যাগ সিমেন্ট এসেছে", "Received 30 BAG of Cement at Tower B. Stock is now 55 BAG.", "bn", ["30", "55"], r"[ঀ-৿]"),
]


def chat(base, model, messages, max_tokens, response_format=None):
    body = {"model": model, "messages": messages, "temperature": 0, "max_tokens": max_tokens}
    if response_format:
        body["response_format"] = response_format
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json", "Authorization": "Bearer local"})
    t = time.time()
    with urllib.request.urlopen(req, timeout=300) as r:
        out = json.load(r)["choices"][0]["message"]["content"]
    return out, time.time() - t


def norm(s):
    return None if s is None else str(s).strip().lower()


def main():
    base, model = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "local")
    rf = {"type": "json_schema", "json_schema": {"name": "command", "strict": True, "schema": P.SCHEMA}}
    chat(base, model, [{"role": "user", "content": "hi"}], 1)  # warm-up, not timed
    passed, lat = 0, []
    for tr, *exp in CASES:
        try:
            txt, dt = chat(base, model, [{"role": "system", "content": P.system(CTX)}, {"role": "user", "content": tr}], 150, rf)
            d = json.loads(txt)
            got = [d.get(k) for k in ("intent", "site", "material", "quantity", "unit")]
        except Exception as e:
            got, dt = [f"ERR {e}"] * 5, 0
        lat.append(dt)
        bad = [n for n, g, e in zip(("intent", "site", "material", "qty", "unit"), got, exp)
               if (float(g) != float(e) if e is not None and isinstance(g, (int, float)) else norm(g) != norm(e))]
        passed += not bad
        print(f"{'PASS' if not bad else 'FAIL'} {dt:5.1f}s {tr!r}" + (f"  wrong={bad} got={got}" if bad else ""))
    print(f"\nEXTRACT score {passed}/{len(CASES)}  avg latency {sum(lat) / len(lat):.2f}s")
    for utt, msg, lang, nums, script in REPLIES:
        try:
            txt, dt = chat(base, model, [{"role": "system", "content": P.REPLY_SYSTEM}, {"role": "user", "content": P.reply_user(utt, msg, lang)}], 80)
        except Exception as e:
            txt, dt = f"ERR {e}", 0
        ok_n = all(re.search(rf"(?<!\d){n}(?!\d)", txt) for n in nums)
        ok_l = bool(re.search(script, txt))
        print(f"REPLY[{lang}] numbers={'ok' if ok_n else 'WRONG'} language={'ok' if ok_l else 'WRONG'} {dt:.1f}s -> {txt!r}")


if __name__ == "__main__":
    main()
