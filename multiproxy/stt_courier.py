"""Speech to text on a Courier device (2026-12-03): the same engines as on the main device (Qwen3-ASR and Moonshine, `stt_local.LocalStt`), run by the same audio.cpp
engine program the voices use (the voice engine's own copy when Voice is installed here, else its own copy, downloaded once from the same pinned archives).

What this device does, behind the pairing code and the home-network rule like everything else the Courier answers:

  * installs a model: this device downloads the pinned file itself (name, size and checksum checked before it is used), the way "download it on that device" works for
    the voices. The engine listens to THIS device only (a loopback port from 19000 to 19049): **no new port is opened**.
  * runs one model, the one the main device chose (`use`), and keeps that choice in its own settings so it starts again with the Courier.
  * says whether a model fits next to what already runs here (`fit`: its own free graphics memory and drive).
  * answers a clip the main device already checked (`transcribe`): {soundB64, language, prompt} in, {"text"} out, or a plain error with a `type` the main device
    understands. The sound and the words are never kept or logged.

Nothing here knows about MultiProxy's web app; `courier.py` only wires the routes.
"""
import asyncio
import base64
import binascii
from pathlib import Path
from typing import Callable

from aiohttp import web

import courier_events
import manual_start
import stt_local
from local_models import LocalModelError

MAX_CLIP_BYTES = 12 * 1024 * 1024 + 1024          # the main device refuses bigger ones before they get here (stt_xai.MAX_BYTES)


def _error(kind: str, message: str, status: int, **extra) -> web.Response:
    return web.json_response({"error": {"type": kind, "message": message, **extra}}, status=status)


class CourierStt:
    def __init__(self, settings, engine, store, folder_fn: Callable[[], Path], log, changed: Callable[[], None] = lambda: None):
        """`settings` has `load_cfg()` / `save_cfg()` (the Courier's settings file: the chosen model is kept under `stt_local`, as on the main device). `engine` is this
        device's voice engine manager (its hardware, its builds and its engine program are shared)."""
        self.changed = changed
        self.stt = stt_local.LocalStt(settings.load_cfg, settings.save_cfg, engine, store, folder_fn, lambda m: log.info(m))

    # ---- what the report and the status route say ----
    def status_json(self) -> dict:
        return self.stt.status()

    # ---- actions ----
    async def act(self, action: str, model: str = "") -> dict:
        s = self.stt
        if action == "install":
            s.start_install(model)
            asyncio.ensure_future(self._signal_when_done(model))
        elif action == "cancel":
            s.cancel_install(model)
        elif action == "uninstall":
            await s.uninstall(model)
        elif action == "use":                           # the main device moved speech to text here: this model runs, nothing else does
            if model not in stt_local.MODELS:
                raise LocalModelError(400, "Unknown model · MultiProxy doesn't recognize that model.")
            cfg = s.load_cfg()
            cfg[stt_local.CONFIG_KEY] = model
            s.save_cfg(cfg)
            await s.settle()
        elif action == "stop":                          # moved away, or Shut down: it stays stopped, also after a restart of the Courier
            cfg = s.load_cfg()
            cfg.pop(stt_local.CONFIG_KEY, None)
            s.save_cfg(cfg)
            await s.stop()
        elif action == "restart":
            await s.stop()
            await s.settle()
        elif action in ("by-hand", "by-itself"):        # the main device's "Start other devices' models myself": kept here for the next start of this Courier; nothing starts or stops now
            cfg = s.load_cfg()
            if action == "by-hand":
                cfg[manual_start.OTHER_KEY] = True
            else:
                cfg.pop(manual_start.OTHER_KEY, None)
            s.save_cfg(cfg)
        else:
            raise LocalModelError(400, "Unknown action")
        self.changed()
        return self.status_json()

    async def _signal_when_done(self, model: str) -> None:
        job = self.stt.jobs.get(model)
        if job and job.task:
            try:
                await asyncio.shield(job.task)
            except BaseException:
                pass
        self.changed()

    async def fit(self, model: str) -> dict:
        return await asyncio.to_thread(self.stt.fit, model)

    # ---- a clip, relayed ----
    async def transcribe(self, request: web.Request) -> web.Response:
        if (request.content_length or 0) > MAX_CLIP_BYTES * 2:
            return _error("too_big", "Recording too large · That recording is too big.", 413)
        try:
            body = await request.json()
            sound = base64.b64decode(str((body or {}).get("soundB64") or ""), validate=True)
        except (ValueError, binascii.Error):
            return _error("error", "Not a recording · That wasn't a recording.", 400)
        if not sound or len(sound) > MAX_CLIP_BYTES:
            return _error("error", "Not a recording · That wasn't a recording.", 400)
        lang = str(body.get("language") or "")[:16]
        try:
            data = await self.stt.answer_clip(sound, lang, str(body.get("prompt") or ""))
        except stt_local.RemoteRefused as e:
            return _error("not_running", e.message, e.status)
        except asyncio.TimeoutError:
            return _error("timeout", stt_local.NO_WORDS, 504)
        except stt_local._EngineRefused as e:
            return _error("not_read", stt_local.NOT_READ, 502, engineStatus=e.status)
        finally:
            del sound
        return web.json_response(data)

    async def start(self) -> None:
        """The model chosen here starts with the Courier (not when the main device said its models are started by hand)."""
        if (self.stt.load_cfg() or {}).get(manual_start.OTHER_KEY):
            self.stt.log(f"Speech to text was not started by itself: {courier_events.SKIPPED['manual_start']}.")
            return
        try:
            await self.stt.settle()
        except Exception as e:
            self.stt.log(f"Speech to text didn't start ({getattr(e, 'message', e.__class__.__name__)})")

    async def close(self) -> None:
        await self.stt.stop()
