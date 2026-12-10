"""Routes for Automatic voices (automatic_voices.py), for the NPC voices card (the next item). This device only (local_guard), like the Ready voices routes.

  GET  /config/voice/automatic                  -> AutomaticVoices.view(): {enabled, where, paused, sight, running, waiting, rows, ready, total, counts, checking, unanswered, made, holding, keptGameVoices}
        rows: only voices still to be made near the player. made: how many Voices made lists. checking: someone near has not been looked at yet. unanswered: SkyrimNet didn't answer about someone.
        a row: {uuid, name, form_id, race, gender, based_on: "profile" | "profile_bio" | "bio" | "job" | "race_sex" | "ai" | "typed" | "edited" | "custom" (made rows) | null, status, locked, strength, game_voice}
        status is one of: Getting ready, Designing..., Waiting
  GET  /config/voice/automatic/made             -> {rows, notice}: every voice made, failed or excluded (AutomaticVoices.made_view); a row's status is
        "ready" | "getting" | "waiting" (made, not yet in SkyrimNet) | "not_made" (saved, no voice yet) | "failed" | "excluded"; `not_added`: why a newer voice could not be given to a "ready" one.
        batch: {n, of, name} | null (Make N voices or Retry N failed is running). stopped: {code: "no-voice" | "credits" | "net" | "key" | "unreached", detail} | null (why one ended early)
  POST /config/voice/automatic/mode             {"mode": "on" | "later" | "off"}            the switch; later: people are saved, nothing is made by itself
  POST /config/voice/automatic/enabled          {"enabled": true | false}                   on or off
  POST /config/voice/automatic/batch            {"kind": "make" | "retry"}                  every "not_made" or "failed" row, one at a time; 409 {"code": "unknown" | "no-voice"}
  POST /config/voice/automatic/batch/stop       keeps what is made
  POST /config/voice/automatic/where            {"where": "pc" | "device" | "cloud", "device"?, "auto"?}   `device`: which other device makes voices; `auto`: not the player's own press
  POST /config/voice/automatic/cloud-if-needed  {"on": true | false}                        Use in cloud if needed
  POST /config/voice/automatic/remake           {"uuid", "description"?}                   another voice, made now (locked ones too); 409 {"code": "unknown" | "busy" | "no-voice"}
  POST /config/voice/automatic/exclude          {"uuid", "anyway"?}                         the original back, no new one, ours kept; 409 {"code": "needs-answer" | "partial" | "unknown"}
  POST /config/voice/automatic/include          {"uuid"}                                    undo Exclude; 409 {"detail"}
  POST /config/voice/automatic/delete           {"uuid", "anyway"?}                         the original back and ours thrown away; 409 like exclude
  POST /config/voice/automatic/locked           {"uuid", "locked": bool}
  POST /config/voice/automatic/keep-game-voice  {"uuid", "keep": bool}
  POST /config/voice/automatic/strength         {"uuid", "strength": 1 to 10 | null}
  POST /config/voice/automatic/volume           {"uuid", "volume": 1 to 10 | null}   (Voice volume: this voice's own step; null = the same as the other voices)
  POST /config/voice/automatic/pause | /resume | /cancel
"""
from typing import Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

import asyncio

import automatic_voices


async def _body(request: Request) -> dict:
    try:
        d = await request.json()
    except Exception:
        return {}
    return d if isinstance(d, dict) else {}


def setup(app: FastAPI, av: "automatic_voices.AutomaticVoices", known: Callable[[str], bool] = lambda device: False) -> None:
    def bad(code: str, status: int = 400):
        return JSONResponse({"detail": code, "code": code}, status_code=status)

    @app.get("/config/voice/automatic")
    async def auto_view():
        return av.view()

    @app.post("/config/voice/automatic/enabled")
    async def auto_enabled(request: Request):
        d = await _body(request)
        if not isinstance(d.get("enabled"), bool):
            return bad("enabled")
        av.set_enabled(d["enabled"])
        return av.view()

    @app.post("/config/voice/automatic/mode")
    async def auto_mode(request: Request):
        d = await _body(request)
        if not av.set_mode(str(d.get("mode") or "")):
            return bad("mode")
        return av.view()

    @app.post("/config/voice/automatic/batch")
    async def auto_batch(request: Request):
        code = av.batch_start(str((await _body(request)).get("kind") or ""))
        return bad(code, 409) if code else av.view()

    @app.post("/config/voice/automatic/batch/stop")
    async def auto_batch_stop():
        av.batch_stop()
        return av.view()

    @app.post("/config/voice/automatic/where")
    async def auto_where(request: Request):
        d = await _body(request)
        device = str(d.get("device") or "")
        if (device and not known(device)) or not av.set_where(str(d.get("where") or ""), device, picked=d.get("auto") is not True):
            return bad("where")
        return av.view()

    @app.post("/config/voice/automatic/cloud-if-needed")
    async def auto_cloud_if_needed(request: Request):
        d = await _body(request)
        if not isinstance(d.get("on"), bool):
            return bad("on")
        av.set_cloud_if_needed(d["on"])
        return av.view()

    @app.get("/config/voice/automatic/made")
    async def auto_made():
        await asyncio.to_thread(av.enrich)
        return av.made_view()

    @app.post("/config/voice/automatic/remake")
    async def auto_remake(request: Request):
        d = await _body(request)
        words = d.get("description")
        code = av.remake(str(d.get("uuid") or ""), words if isinstance(words, str) else None)
        return bad(code, 409) if code else av.view()

    @app.post("/config/voice/automatic/exclude")
    async def auto_exclude(request: Request):
        d = await _body(request)
        code = await av.exclude(str(d.get("uuid") or ""), d.get("anyway") is True)
        return bad(code, 409) if code else av.view()

    @app.post("/config/voice/automatic/include")
    async def auto_include(request: Request):
        code = await av.include(str((await _body(request)).get("uuid") or ""))
        return bad(code, 409) if code else av.view()

    @app.post("/config/voice/automatic/delete")
    async def auto_delete(request: Request):
        d = await _body(request)
        code = await av.delete(str(d.get("uuid") or ""), d.get("anyway") is True)
        return bad(code, 409) if code else av.view()

    @app.post("/config/voice/automatic/locked")
    async def auto_locked(request: Request):
        d = await _body(request)
        if not isinstance(d.get("locked"), bool) or not av.set_locked(str(d.get("uuid") or ""), d["locked"]):
            return bad("uuid")
        return av.view()

    @app.post("/config/voice/automatic/keep-game-voice")
    async def auto_keep(request: Request):
        d = await _body(request)
        if not isinstance(d.get("keep"), bool) or not av.set_keep_game_voice(str(d.get("uuid") or ""), d["keep"]):
            return bad("uuid")
        return av.view()

    @app.post("/config/voice/automatic/strength")
    async def auto_strength(request: Request):
        d = await _body(request)
        if not av.set_strength(str(d.get("uuid") or ""), d.get("strength")):
            return bad("strength")
        return av.view()

    @app.post("/config/voice/automatic/volume")
    async def auto_volume(request: Request):
        d = await _body(request)
        if not av.set_volume(str(d.get("uuid") or ""), d.get("volume")):
            return bad("volume")
        return av.view()

    @app.post("/config/voice/automatic/pause")
    async def auto_pause():
        av.pause()
        return av.view()

    @app.post("/config/voice/automatic/resume")
    async def auto_resume():
        av.carry_on()
        return av.view()

    @app.post("/config/voice/automatic/cancel")
    async def auto_cancel():
        av.cancel()
        return av.view()
