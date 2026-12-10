"""The NPC voices card's own small routes (5.1; design/mockup-npc-voices-r4.html; the screen is npc_voices_ui.py).

The card draws from three places that already exist: Automatic voices (`/config/voice/automatic`, automatic_voices_wiring.py), Custom voice (`/config/custom-voice/*`, custom_voice.py) and
this file's one state read:

  GET  /config/npc-voices/state          {cloudReady, cloudOff, makers: [{id, name, ready}], canDesign, voiceName, first: {pc, cloud},
                                          places: {location, pc: {off}, device: {off, tip}}, canMake, line}
        `cloudReady` is `cloud_voice.cloud_voice_ready()` (a cloud provider is set up and its check passed); until it is true the card keeps **Cloud voice** switched off and shows `cloudOff`.
        `canDesign`, `voiceName`: the voice where an NPC's voice would be made (Breeze, Fish Audio, VoxCPM2 and Qwen3-TTS can; the card says so when it can't). `canMake`: it can be made there now.
        `line`: the one warning when it can't ("" otherwise). `designFile`: the extra download Qwen3-TTS needs there, while it is missing (voice_places.design_file_at). `places`: voice_places.VoicePlaces.state() (why a local choice is switched off).
  POST /config/npc-voices/design-file {pc, cancel}  the person pressed Download (or Cancel) for the extra file Qwen3-TTS needs, on that device
  POST /config/npc-voices/first {where}  the person has seen the first-time dialog for "pc" | "cloud" and turned Automatic voices on: it is not shown again for that one
  POST /config/npc-voices/play  {uuid}   a short sample (WAV) in the voice MultiProxy made for this NPC (the row's play button); a voice waiting for SkyrimNet: its kept clip
"""
import os
from pathlib import Path
from typing import Callable, Optional

import cloud_voice
import one_settings
import readable_json
import voice_engine

FILE = "npc-voices-card.json"
WHERES = ("pc", "cloud")


def can_design(key: str) -> bool:
    """That voice model can make a new voice (an unknown one isn't said to be unable)."""
    model = voice_engine.VOICE_MODELS.get(key)
    return model is None or bool(voice_engine.design_way(model))


class NpcVoicesCard:
    """`folder`: the npc-voices settings folder. `model_fn()` -> (key, short name) of the voice where NPC voices would be made. `places_fn()` -> {places, canMake, line}. `cloud_fn()` -> bool (default: cloud_voice.cloud_voice_ready)."""

    def __init__(self, folder, model_fn: Callable[[], tuple] = lambda: ("", ""), cloud_fn: Callable[[], bool] = cloud_voice.cloud_voice_ready,
                 makers_fn: Callable[[], list] = lambda: list(cloud_voice.MAKERS), places_fn: Optional[Callable[[], dict]] = None):
        self.places_fn = places_fn
        self.path = Path(folder) / FILE
        self.model_fn, self.cloud_fn, self.makers_fn = model_fn, cloud_fn, makers_fn

    def _load(self) -> dict:
        try:
            d = one_settings.load(self.path)
        except (OSError, ValueError):
            d = {}
        first = d.get("first") if isinstance(d, dict) and isinstance(d.get("first"), dict) else {}
        return {"first": {w: first.get(w) is True for w in WHERES}}

    def mark_first(self, where: str) -> bool:
        if where not in WHERES:
            return False
        d = self._load()
        d["first"][where] = True
        if one_settings.save(self.path, d):
            return True
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(readable_json.text(d), encoding="utf-8")
        os.replace(tmp, self.path)
        return True

    def state(self) -> dict:
        try:
            key, name = self.model_fn()
        except Exception:
            key, name = "", ""
        try:
            makers = [{"id": m.id, "name": m.name, "ready": bool(m.ready())} for m in self.makers_fn()]
        except Exception:
            makers = []
        ready = any(m["ready"] for m in makers)
        out = {"cloudReady": ready, "cloudOff": cloud_voice.OFF_WORDS, "makers": makers, "canDesign": can_design(key), "voiceName": name, "first": self._load()["first"]}
        return {**out, **self.places_fn()} if self.places_fn is not None else out


def setup(app, card: NpcVoicesCard, auto, speak: Callable, design_file: Optional[Callable] = None):
    """`auto`: automatic_voices.AutomaticVoices (its store holds each NPC's voice). `speak(voice_key)` (async) -> WAV bytes."""
    from fastapi import Request
    from fastapi.responses import JSONResponse, Response

    async def body(request: Request) -> dict:
        try:
            d = await request.json()
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    @app.get("/config/npc-voices/state")
    async def npc_state():
        return card.state()

    @app.post("/config/npc-voices/design-file")
    async def npc_design_file(request: Request):
        d = await body(request)
        try:
            await design_file(str(d.get("pc") or "this"), d.get("cancel") is True)
        except Exception as e:
            return JSONResponse({"detail": getattr(e, "message", "Download failed · Press **Download** to try again.")}, status_code=getattr(e, "status", 500))
        return card.state()

    @app.post("/config/npc-voices/first")
    async def npc_first(request: Request):
        if not card.mark_first(str((await body(request)).get("where") or "")):
            return JSONResponse({"detail": "where", "code": "where"}, status_code=400)
        return card.state()

    @app.post("/config/npc-voices/play")
    async def npc_play(request: Request):
        uuid = str((await body(request)).get("uuid") or "")
        key = auto.store.by_uuid(uuid)
        kept = auto.kept_clip(key) if key else None          # waiting for SkyrimNet: the clip itself
        if kept:
            return Response(content=kept, media_type="audio/wav", headers={"Cache-Control": "no-store"})
        voice = auto.store.npc(key).get("voice") if key else None
        if not voice:
            return JSONResponse({"detail": "Nothing to play · No voice made for this NPC yet."}, status_code=404)
        try:
            wav = await speak(voice)
        except Exception:
            return JSONResponse({"detail": "Playback failed · The voice couldn't play that."}, status_code=502)
        return Response(content=wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})
