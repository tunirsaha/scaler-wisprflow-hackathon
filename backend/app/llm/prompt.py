"""JSON schema and prompt text shared by the LLM adapters."""

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["version", "intent", "site", "material", "quantity", "unit", "confidence", "evidence", "needs_clarification",
                 "person", "headcount", "task", "percent", "to_site", "materials"],
    "properties": {
        "version": {"type": "integer", "enum": [1]},
        "intent": {"type": "string", "enum": ["MATERIAL_RECEIPT", "MATERIAL_ISSUE", "STOCK_QUERY", "PURCHASE_REQUEST", "ATTENDANCE_IN",
                                          "ATTENDANCE_OUT", "STATUS_UPDATE", "STATUS_QUERY", "MATERIAL_TRANSFER", "UNKNOWN"]},
        "site": {"type": ["string", "null"]},
        "material": {"type": ["string", "null"]},
        "quantity": {"type": ["number", "null"]},
        "unit": {"type": ["string", "null"]},
        "confidence": {"type": "number"},
        "evidence": {"type": "string"},
        "needs_clarification": {"type": ["string", "null"]},
        "person": {"type": ["string", "null"]},
        "headcount": {"type": ["integer", "null"]},
        "task": {"type": ["string", "null"]},
        "percent": {"type": ["number", "null"]},
        "to_site": {"type": ["string", "null"]},
        "materials": {"type": ["array", "null"], "items": {"type": "string"}},
    },
}


def system(ctx: dict) -> str:
    cat: dict[str, list[str]] = {}
    for m in ctx.get("materials", []):
        cat.setdefault(m["site"], []).append(f"{m['material']} {m['unit']}")
    lines = "\n".join(f"{s}: {', '.join(cat.get(s, []))}" for s in ctx.get("sites", []))
    return (
        "Map a site voice transcript (en/hi/bn, any script) to the JSON command. Translate only; never decide stock.\n"
        "intent: MATERIAL_RECEIPT=goods arrived, MATERIAL_ISSUE=goods needed/required/taken for use, STOCK_QUERY (one item: material; several named items: materials list, material null; all items: both null), PURCHASE_REQUEST=only an explicit ask to buy/order, "
        "ATTENDANCE_IN=the speaker reached/entered/checked in at a site, ATTENDANCE_OUT=the speaker left/exited/checked out of a site (no material involved), "
        "STATUS_UPDATE=work task percent done, STATUS_QUERY, MATERIAL_TRANSFER=move between sites, UNKNOWN.\n"
        "Site, material and work-item names are user-defined: never assume a naming pattern or any fixed word. "
        "site/material/task: always output the catalogue spelling (Latin script) of the name that sounds or means the same, even if spoken in Hindi/Bengali "
        "(match by sound or meaning, letters/numbers across scripts: बी=B, ২=2); only if nothing in the catalogue is the SAME item (synonym or translation), copy the spoken text unchanged; a different material is no match (gravel is not sand, thinner is not paint); never substitute another name. No site said: null. "
        "Transfer: site=from, to_site=to. person only if named; headcount, task, percent 0-100 when said. "
        "task=exact Work items name (any language); no match: copy spoken text; never include site or filler words.\n"
        "unit: as spoken, one of " + ",".join(ctx.get("units", [])) + "; null if none; no conversion. "
        "Unstated: null; missing/uncertain material or quantity: short needs_clarification question. version 1; evidence=quoted phrase.\n"
        + lines
        + ("\nWork items: " + ", ".join(ctx["checkpoints"]) if ctx.get("checkpoints") else "")
    )


REPLY_SYSTEM = ("Rewrite Message as a 1-2 sentence friendly reply in the language and script of Utterance. "
                "Mention every item of Message (do not drop any). Write numbers with digits 0-9 only, and keep site and material names. "
                "Add nothing. Output only the reply.")


def reply_user(utterance: str, message: str, language: str | None) -> str:
    return f"Utterance: {utterance}\n" + (f"Language: {language}\n" if language else "") + f"Message: {message}"
