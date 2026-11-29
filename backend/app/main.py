"""FastAPI app: REST routes for setup, providers, voice and text actions, and demo data."""

import json
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")  # repo-root .env; silently skipped when absent

from fastapi import Body, FastAPI, File, Form, HTTPException, UploadFile  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402

from . import connector, db, insights, pipeline, providers  # noqa: E402
from .llm import base as llm  # noqa: E402
from .stt import base as stt  # noqa: E402


@asynccontextmanager
async def lifespan(_):
    db.init()
    yield


app = FastAPI(title="NirmaanVoiceKit", lifespan=lifespan)


for _exc, _code in ((db.Conflict, 409), (db.Invalid, 422), (db.NotFound, 404)):
    app.add_exception_handler(_exc, lambda _r, e, c=_code: JSONResponse({"detail": str(e.args[0]) if e.args else "not found"}, c))


@app.get("/api/health")
def health():
    sp, sm = stt.select()
    lp, lm = llm.select()
    return {"stt": {"provider": sp, "mode": sm}, "llm": {"provider": lp, "mode": lm, **({"model": providers.model(lp)} if providers.model(lp) else {})},
            "connector": {"mode": "webhook" if connector.mode() == "webhook" else "simulated"}, "db": db.health()}


@app.get("/api/providers")
def get_providers():
    return providers.get()


@app.post("/api/providers")
def set_providers(body: dict = Body(...)):
    try:
        providers.set_(body)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return providers.get()


@app.post("/api/voice")
async def voice(audio: UploadFile = File(...), lang: str | None = Form(None), location: str | None = Form(None)):
    try:
        loc = json.loads(location) if location else None
    except ValueError:
        loc = None
    return pipeline.run_voice(await audio.read(), audio.filename or "audio.webm", lang, loc)


@app.post("/api/text")
def text(body: dict = Body(...)):
    t = str(body.get("text") or "").strip()
    if not t:
        raise HTTPException(422, "text required")
    if len(t) > 2000:
        raise HTTPException(422, "text too long (max 2000 characters)")
    return pipeline.run_text(t, body.get("location"))


def _wrap(fn, *a):
    try:
        return fn(*a)
    except LookupError:
        raise HTTPException(404, "action not found")
    except ValueError as e:
        raise HTTPException(409, str(e))


@app.post("/api/actions/{aid}/approve")
def approve(aid: str):
    return _wrap(pipeline.approve, aid)


@app.post("/api/actions/{aid}/reject")
def reject(aid: str):
    return _wrap(pipeline.reject, aid)


@app.patch("/api/actions/{aid}")
def patch(aid: str, body: dict = Body(...)):
    return _wrap(pipeline.patch, aid, body)


@app.get("/api/insights")
def get_insights():
    return insights.report()


@app.get("/api/stock")
def stock():
    return db.stock()


@app.get("/api/actions")
def actions():
    return db.list_actions()


@app.get("/api/setup")
def get_setup():
    return db.setup()


@app.post("/api/sites")
def add_site(body: dict = Body(...)):
    return db.add_site(body.get("name"))


@app.patch("/api/sites/{name:path}")
def patch_site(name: str, body: dict = Body(...)):
    return db.update_site(name, body)


@app.get("/api/attendance")
def get_attendance():
    return db.attendance()


@app.get("/api/status-items")
def get_status_items():
    return db.work_items()


@app.delete("/api/status-items/{wid}")
def delete_status_item(wid: int):
    return db.delete_work_item(wid)


@app.delete("/api/attendance/{rid}")
def delete_attendance(rid: int):
    return db.delete_attendance(rid)


@app.get("/api/purchase-requests")
def get_purchase_requests():
    return db.purchase_requests()


@app.post("/api/checkpoints")
def add_checkpoint(body: dict = Body(...)):
    return db.add_checkpoint(body.get("name"))


@app.delete("/api/checkpoints/{name:path}")
def delete_checkpoint(name: str):
    return db.delete_checkpoint(name)


@app.delete("/api/sites/{name:path}")
def delete_site(name: str):
    return db.delete_site(name)


@app.post("/api/materials")
def add_material(body: dict = Body(...)):
    return db.add_material(body.get("site"), body.get("name"), body.get("unit"), body.get("opening_stock", 0))


@app.patch("/api/materials/{mid}")
def patch_material(mid: int, body: dict = Body(...)):
    return db.update_material(mid, body)


@app.delete("/api/materials/{mid}")
def delete_material(mid: int):
    return db.delete_material(mid)


@app.post("/api/demo-data")
def demo_data():
    db.demo()
    return db.setup()


@app.post("/api/reset")
def reset():
    db.reset()
    return {"ok": True}


@app.delete("/api/setup")
def wipe():
    db.wipe()
    return {"ok": True}
