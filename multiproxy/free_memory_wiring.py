"""Routes for Free memory while you play (free_memory.py); the card is a later item. This PC only.

  GET  /config/free-memory            -> FreeMemory.view()   ({"supported": false, "why": "windows" | "admin"} where it does not work)
  POST /config/free-memory/options    {"on": bool}  and/or  {"reopen": bool}
  POST /config/free-memory/tick       {"id": "<an id from the list>", "ticked": bool}
  POST /config/free-memory/hide       {"id": "<an id from the list>", "hidden": bool}     (Don't show this app / Show again)
  POST /config/free-memory/close      {}     (Close them now)
  POST /config/free-memory/reopen     {}     (Reopen all)
  Every one answers the view. No GET changes anything.

Protection, on top of local_guard (exact Host, own Origin, X-MultiProxy on a change, JSON only, no CORS): the caller must be on this PC, and every request here,
the listing too, carries `X-MultiProxy-Run: <RUN_KEY>`, a secret made fresh each start that only the dashboard page is given (`window.MP_RUN_KEY`).
The page names apps only by ids this list gave out: never a process number, a path or a command line.
"""
import asyncio
import hmac
import secrets

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

import local_guard

RUN_KEY = secrets.token_urlsafe(24)
KEY_HEADER = "x-multiproxy-run"
_LOOPBACK = ("127.0.0.1", "::1", "localhost", "testclient")

MESSAGES = {
    "unknown": "Program not found · Press Refresh.",
    "locked": "Can't be closed",
    "playing": "Skyrim is running · Change your ticks after you quit.",
    "windows": "Not available · This only works on Windows.",
    "admin": "Not available · MultiProxy is running as administrator.",
    "bad": "Couldn't read data · MultiProxy couldn't read the data sent to it.",
}


def _refused(request: Request):
    host = request.client.host if request.client else ""
    given = request.headers.get(KEY_HEADER, "")
    if host not in _LOOPBACK or not hmac.compare_digest(given.encode("utf-8", "replace"), RUN_KEY.encode()):
        return JSONResponse({"detail": local_guard.REFUSAL, "code": "key"}, status_code=403)          # (a page left open over a restart reloads on "key")
    return None


def _say(code: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"detail": MESSAGES[code], "code": code}, status_code=status)


def _browser(user_agent: str):
    for mark, exe in (("Edg/", "msedge.exe"), ("OPR/", "opera.exe"), ("Firefox/", "firefox.exe"), ("Chrome/", "chrome.exe")):
        if mark in user_agent:
            return exe
    return None


async def _body(request: Request):
    try:
        d = await request.json()
    except Exception:
        return None
    return d if isinstance(d, dict) else None


def setup(app: FastAPI, svc) -> None:
    async def view(request: Request):
        return await asyncio.to_thread(svc.view, _browser(request.headers.get("user-agent", "")))

    async def change(request: Request):
        """(refusal, body) for a change: the key, a JSON object, and the feature working here."""
        bad = _refused(request)
        if bad:
            return bad, None
        body = await _body(request)
        if body is None:
            return _say("bad"), None
        why = await asyncio.to_thread(svc.unavailable)
        if why:
            return _say(why, 409), None
        return None, body

    @app.get("/config/free-memory")
    async def listing(request: Request):
        return _refused(request) or await view(request)

    @app.post("/config/free-memory/options")
    async def options(request: Request):
        bad, body = await change(request)
        if bad:
            return bad
        values = {k: body[k] for k in ("on", "reopen") if k in body}
        if not values or any(not isinstance(v, bool) for v in values.values()):
            return _say("bad")
        await asyncio.to_thread(svc.set_options, **values)
        return await view(request)

    @app.post("/config/free-memory/tick")
    async def tick(request: Request):
        bad, body = await change(request)
        if bad:
            return bad
        aid, ticked = body.get("id"), body.get("ticked")
        if not isinstance(aid, str) or not isinstance(ticked, bool):
            return _say("bad")
        code = await asyncio.to_thread(svc.tick, aid, ticked)
        if code:
            return _say(code, 409 if code == "playing" else 400)
        return await view(request)

    @app.post("/config/free-memory/hide")
    async def hide(request: Request):
        bad, body = await change(request)
        if bad:
            return bad
        aid, hidden = body.get("id"), body.get("hidden")
        if not isinstance(aid, str) or not isinstance(hidden, bool):
            return _say("bad")
        code = await asyncio.to_thread(svc.hide, aid, hidden)
        if code:
            return _say(code)
        return await view(request)

    @app.post("/config/free-memory/close")
    async def close(request: Request):
        bad, _ = await change(request)
        if bad:
            return bad
        await asyncio.to_thread(svc.close_now)
        return await view(request)

    @app.post("/config/free-memory/reopen")
    async def reopen(request: Request):
        bad, _ = await change(request)
        if bad:
            return bad
        await asyncio.to_thread(svc.reopen)
        return await view(request)
