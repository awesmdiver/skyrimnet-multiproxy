"""Routes for Ready voices (ready_voices.py), used by the Voice tab's card and Settings > Ready voices (ready_voices_ui.py). This device only (local_guard).

  GET  /config/voice/ready            -> ReadyVoices.view(), plus "mod": skyrim_mod_check.check()'s {state, line} (every route here answers the same)
  POST /config/voice/ready/mode       {"mode": "off" | "close" | "nearby" | "area"}
  POST /config/voice/ready/ranges     {"ranges": {"close": m, "nearby": m, "area": m}}   400 {"code": "number" | "close" | "nearby"}: nothing saved
  POST /config/voice/ready/pin        {"name": "Serana"}
  POST /config/voice/ready/unpin      {"name": "Lydia"}
"""
from typing import Callable, Optional

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

import ready_voices

_NO_MOD_LINE = {"state": "", "line": ""}


async def _body(request: Request) -> dict:
    try:
        d = await request.json()
    except Exception:
        return {}
    return d if isinstance(d, dict) else {}


def setup(app: FastAPI, rv: "ready_voices.ReadyVoices", mod_fn: Optional[Callable[[], dict]] = None) -> None:
    def view() -> dict:
        v = rv.view()
        try:
            v["mod"] = mod_fn() if mod_fn else dict(_NO_MOD_LINE)          # the Skyrim mod missing or out of date (skyrim_mod_check.py): the card's reserved line says so first
        except Exception:
            v["mod"] = dict(_NO_MOD_LINE)
        return v

    @app.get("/config/voice/ready")
    async def ready_view():
        return view()

    @app.post("/config/voice/ready/mode")
    async def ready_mode(request: Request):
        if not rv.set_mode(str((await _body(request)).get("mode") or "")):
            return JSONResponse({"detail": "Unknown choice · MultiProxy doesn't recognize that choice.", "code": "mode"}, status_code=400)
        return view()

    @app.post("/config/voice/ready/ranges")
    async def ready_ranges(request: Request):
        code = rv.set_ranges((await _body(request)).get("ranges"))
        if code:
            return JSONResponse({"detail": code, "code": code}, status_code=400)
        return view()

    @app.post("/config/voice/ready/pin")
    async def ready_pin(request: Request):
        name = (await _body(request)).get("name")
        if not isinstance(name, str) or not name.strip() or not rv.store.pin(name):
            return JSONResponse({"detail": "Character name needed · Type a character's name first.", "code": "name"}, status_code=400)
        return view()

    @app.post("/config/voice/ready/unpin")
    async def ready_unpin(request: Request):
        name = (await _body(request)).get("name")
        if isinstance(name, str):
            rv.store.unpin(name)
        return view()
