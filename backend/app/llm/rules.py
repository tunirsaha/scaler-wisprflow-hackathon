"""SIMULATED keyword parser for the three scripted scenarios (en / hi / hi-Latn / bn). Not an AI model."""
import re

DIGITS = str.maketrans("०१२३४५६७८९০১২৩৪৫৬৭৮৯", "01234567890123456789")

# regex fragments; ASCII ones get a leading \b, Indic ones match as substrings
MATERIALS = {
    "Cement": ["cement", "सीमेंट", "सीमेन्ट", "সিমেন্ট", "seement", "simant"],
    "Steel": ["steel", "सरिया", "स्टील", "স্টিল", "ইস্পাত", "saria"],
    "Sand": ["sand", "रेत", "बालू", "বালি", "ret\\b", "baalu", "balu"],
    "Bricks": ["brick", "ईंट", "ইট", "eent", "int\\b"],
    "Paint": ["paint", "पेंट", "पेन्ट", "পেইন্ট", "রং", "rang\\b"],
}
UNITS = {
    "BAG": ["bag", "sack", "बोरी", "बोरे", "बोरा", "बैग", "ব্যাগ", "বস্তা", "bori", "bora", "bosta"],
    "TON": ["ton", "टन", "টন"],
    "NOS": ["nos\\b", "pieces?", "pcs", "नग", "टुकड़े"],
    "KG": ["kgs?\\b", "kilos?\\b", "किलो", "কেজি", "কিলো"],
    "LITRE": ["litres?\\b", "liters?\\b", "लीटर", "লিটার"],
}
LETTERS = {"a": ["a", "ए", "এ"], "b": ["b", "बी", "বি"], "c": ["c", "सी", "সি"], "d": ["d", "डी", "ডি"],
           "e": ["e", "ई", "ই"], "f": ["f", "एफ", "এফ"], "g": ["g", "जी", "জি"], "h": ["h", "एच", "এইচ"]}
QUERY = ["how much", "how many", "what is the stock", "stock", "kitna", "kitni", "kitne", "कितना", "कितनी", "कितने", "কত", "\\?"]
RECEIPT = ["receiv", "arrived", "delivered", "aaya", "aaye", "aayi", "aa gaya", "mila", "mili", "pahunch",
           "आया", "आए", "आई", "आ गया", "आ गई", "आ गये", "मिला", "मिली", "प्राप्त", "पहुँच", "पहुंच",
           "এসেছে", "এসেছি", "পেয়েছি", "পৌঁছেছে", "পৌঁছেছি", "এল\\b"]
ISSUE = ["need", "require", "issue", "want", "send", "chahiye", "zarurat", "jarurat", "lagega", "lagbe", "dorkar", "chai\\b",
         "चाहिए", "चाहिये", "चाहिए", "ज़रूरत", "जरूरत", "লাগবে", "দরকার", "প্রয়োজন", "চাই"]


def _has(t: str, frags: list[str]) -> bool:
    return any(re.search(("\\b" if f[0].isascii() and f[0].isalnum() else "") + f, t) for f in frags)


_EDGE = r"(?![a-z0-9\u0900-\u09ff])"


def _prefixes(sites: list[str]) -> list[str]:
    """Words before the last token of the configured sites (taken from setup, never hardcoded), in setup order."""
    return list(dict.fromkeys(" ".join(n.split()[:-1]) for n in sites if len(n.split()) > 1))


# shortcut: the simulated parser cannot transliterate a site's own words (Hindi/Bengali for "Wing", "Plot"...);
# it matches the full configured name, or an Indic spelling of the final letter. The LLM providers have no such limit.
def _site(t: str, sites: list[str], orig: str = "") -> str | None:
    """Configured site: full name at word boundaries, else the Indic spelling of its final letter. Unknown: shared prefix + spoken letter.
    With orig (the cased transcript), a capitalised phrase after at/in/to that matches nothing is returned as spoken so validation rejects it."""
    for name in sorted(sites, key=len, reverse=True):
        if re.search(rf"(?<![a-z0-9]){re.escape(name.lower())}{_EDGE}", t):
            return name
    letters = {k: [f for f in v if not f.isascii()] for k, v in LETTERS.items()}
    for name in sites:
        last = name.lower().split()[-1]
        if last in letters and re.search(rf"(?:{'|'.join(letters[last])}){_EDGE}", t):
            return name
    for pre in _prefixes(sites):
        if m := re.search(rf"\b{re.escape(pre.lower())}\s+([a-z0-9]+){_EDGE}", t):
            return f"{pre} {m.group(1).upper()}"
        for letter, forms in letters.items():
            if re.search(rf"(?:{'|'.join(forms)}){_EDGE}", t):
                return f"{pre} {letter.upper()}"
    if m := re.search(r"\b(?i:at|in|to)\s+([A-Z][A-Za-z0-9]*(?:\s+[A-Z0-9][A-Za-z0-9]*)*)", orig):
        return m.group(1)
    return None


ATT = re.compile(r"\b(?:check|clock|sign)(?:ing|ed)?[\s-]*(?:me\s+)?(in|out)\b")
PCT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|percent|per cent)")
FILLER = r"\b(?:is|are|now|done|complete[d]?|finished|the|has|been|what|what's|whats|status|progress|of|on|about|update|how|much|at|in|for)\b"
MOVE = re.compile(r"\b(?:move|moved|transfer|shift|send)\b.*?\bfrom\s+(.+?)\s+to\s+(.+)$")


def _task(t: str, sites: list[str]) -> str | None:
    """Work-item name: what is left after dropping the percent, site and filler words."""
    t = PCT.sub(" ", t)
    for s in sites:
        t = t.replace(s.lower(), " ")
    return re.sub(r"\s+", " ", re.sub(FILLER, " ", re.sub(r"[?.!,]", " ", t))).strip() or None


def _cp(t: str, ctx: dict) -> str | None:
    """Longest configured checkpoint named in the text, else the leftover words (validation rejects them)."""
    hit = [c for c in ctx.get("checkpoints", []) if re.search(r"\b" + re.escape(c.lower()) + r"\b", t)]
    return max(hit, key=len) if hit else _task(t, ctx.get("sites", []))


def _basic(t: str, ctx: dict, transcript: str) -> dict:
    """English-only intents beyond stock: attendance, status, transfer. {} when none matches."""
    sites, base = ctx.get("sites", []), {"version": 1, "confidence": 0.6, "evidence": transcript.strip(), "needs_clarification": None}
    if m := ATT.search(t):
        return {**base, "intent": "ATTENDANCE_IN" if m.group(1) == "in" else "ATTENDANCE_OUT", "site": _site(t, sites, transcript)}
    if m := PCT.search(t):
        return {**base, "intent": "STATUS_UPDATE", "site": _site(t, sites), "task": _cp(t, ctx), "percent": float(m.group(1))}
    if m := MOVE.search(t):
        names = {r["material"] for r in ctx.get("materials", [])}
        mat = (next((n for n in names if re.search(r"\b" + re.escape(n.lower()) + r"\b", t)), None)
               or next((k for k, f in MATERIALS.items() if _has(t, f)), None))
        q = re.search(r"\d+(?:\.\d+)?", t)
        return {**base, "intent": "MATERIAL_TRANSFER", "site": _site(m.group(1), sites), "to_site": _site(m.group(2), sites),
                "material": mat, "quantity": float(q.group()) if q else None,
                "unit": next((u for u, f in UNITS.items() if _has(t, f)), None)}
    if re.search(r"\b(?:status|progress)\b", t):
        return {**base, "intent": "STATUS_QUERY", "site": _site(t, sites), "task": _cp(t, ctx)}
    return {}


def extract(transcript: str, ctx: dict) -> dict:
    t = transcript.translate(DIGITS).lower()
    if basic := _basic(t, ctx, transcript):
        return basic
    intent = ("STOCK_QUERY" if _has(t, QUERY) else "MATERIAL_RECEIPT" if _has(t, RECEIPT)
              else "MATERIAL_ISSUE" if _has(t, ISSUE) else "UNKNOWN")
    names = {r["material"] for r in ctx.get("materials", [])}
    material = (next((n for n in names if re.search(r"\b" + re.escape(n.lower()) + r"\b", t)), None)
                or next((m for m, f in MATERIALS.items() if _has(t, f)), None))
    unit = next((u for u, f in UNITS.items() if _has(t, f)), None)
    m = re.search(r"\d+(?:\.\d+)?", t)
    qty = float(m.group()) if m else None
    if qty is not None and qty.is_integer():
        qty = int(qty)
    site = _site(t, ctx.get("sites", []), transcript)  # None when not stated; validation decides
    ask = None
    if intent == "UNKNOWN":
        ask = "Sorry, I could not understand. Please say what material and how many."
    elif material is None and intent != "STOCK_QUERY":  # a stock query without a material is an overview
        ask = "Which material?"
    elif intent != "STOCK_QUERY" and qty is None:
        ask = "How many?"
    several = [m for m in MATERIALS if _has(t, MATERIALS[m]) or m.lower() in t] if intent == "STOCK_QUERY" else []
    if len(several) > 1:  # "how much cement and steel": a stock query about several items
        return {"version": 1, "intent": intent, "site": site, "material": None, "materials": several, "quantity": None, "unit": None,
                "confidence": 0.6, "evidence": transcript.strip(), "needs_clarification": None}
    return {"version": 1, "intent": intent, "site": site, "material": material,
            "quantity": None if intent == "STOCK_QUERY" else qty, "unit": None if intent == "STOCK_QUERY" else unit,
            "confidence": 0.6, "evidence": transcript.strip(), "needs_clarification": ask}
