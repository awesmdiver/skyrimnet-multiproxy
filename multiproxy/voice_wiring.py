"""Higgs voice, on this device: the small amount of glue that puts the voice engine manager and the SkyrimNet-facing routes into MultiProxy (2026-10-02).

Everything real lives in `voice_engine.py` (manager), `voice_downloads.py` (kept downloads) and `voice_service.py` (SkyrimNet's voice language).
This file only decides where things live on disk (two settings, both a folder the player may choose, shown on the Voice tab in a later item)
and exposes the manager's actions as plain routes the Voice tab will call. No dashboard screen is built here.

Settings (in config.json): `voice_folder` (where the engine, the model, the player's clips and the log live; default `<Local models folder>/voice`, or `<settings folder>/voice`
with no models folder), `voice_downloads_folder` (the kept downloads; default `<Local models folder>/voice/downloads`, see `downloads_plan`) and `voice_location` (where Higgs runs: `this` or the
nickname of a Courier device; step 2, see voice_remote.py).
"""
import asyncio
import disk_reads
import base64
import clips_cache
import hashlib
import json
import re
import time
from pathlib import Path
from urllib.parse import quote
from typing import Callable, Optional

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

import autostart_retry
import courier_events
import courier_restarts
import courier_system
import local_models
import manual_start
import other_pcs
import poll_cache
import readable_json
import safe_paths
from voice_clips import BAD_CLIP, CLIP_MAX_BYTES, FORMATS_SAY, SOUND_EXTENSIONS, ClipFormatError, voice_key
from voice_downloads import DownloadStore, default_voice_folder, downloads_plan
from voice_engine import DEFAULT_VOICE_MODEL, ENGINE_VERSION, LICENSE_VERSION, VOICE_MODELS, VoiceEngine, VoiceEngineError
import voice_blocklist
import voice_emotions
import voice_own
import voice_profile
import voice_engine
import voice_remote
from voice_streaming import StreamingChoice
import voice_backups_wiring
from voice_remote import RemoteVoiceEngine, RoutedEngine, VoiceRemote
from stt_xai import CONFIG_KEY as STT_CONFIG_KEY, XAI_URL as XAI_STT_URL, XaiStt
import stt_local
import stt_remote
from stt_inworld import CONFIG_KEY as STT_INWORLD_KEY, INWORLD_URL as INWORLD_STT_URL, InworldStt
from voice_service import VoiceService, mount


# Where the player reads the model's full license (the model's own page; the file is called LICENSE there).
LICENSE_URL = "https://huggingface.co/bosonai/higgs-tts-3-4b/blob/main/LICENSE"


def endpoint_address(port: int) -> str:
    """The address SkyrimNet's OpenAI-Compatible voice engine takes in its Endpoint box: the one documented way (2026-12-01), shown by the Voice card, Settings, the welcome
    steps and the Overview's SkyrimNet card (skyrimnet_urls.py). The bare address still works; it is just no longer shown."""
    return f"http://127.0.0.1:{port}/voice"


STT_LOCATION_KEY = "stt_location"          # in config.json: where "On a device" runs speech to text ("this" or a Courier device's id); missing = this device (older settings)


def stt_address(port: int) -> str:
    """The address SkyrimNet's External Whisper box takes. The Speech to text card and Settings > SkyrimNet connection both show this one."""
    return f"http://127.0.0.1:{port}/v1/audio/transcriptions"


class ServiceLog:
    """The voice service's log: a call is WARNING (something went wrong), `.info` is INFO (a line that worked). Both also go to the Voice tab's Log."""

    def __init__(self, logger, engine):
        self._logger, self._engine = logger, engine

    def __call__(self, message: str) -> None:
        self._logger.warning(message)
        self._engine.log(message)

    def info(self, message: str) -> None:
        self._logger.info(message)
        self._engine.log(message)


class VoiceHandles:
    def __init__(self, engine: VoiceEngine, service: VoiceService, store: DownloadStore, remote: Optional[VoiceRemote] = None,
                 routed: Optional[RoutedEngine] = None, autostart: Optional[Callable] = None):
        self.engine, self.service, self.store, self.remote, self.routed = engine, service, store, remote, routed
        self._autostart = autostart
        self.streaming = None                                     # the Voice tab's Standard | Streaming switch (voice_streaming.StreamingChoice)
        self.license_ok: Callable[[], bool] = lambda: False       # whether the voice model's licence is accepted on this device (Set me up reads it; it never accepts one)

    async def autostart(self, hold=None) -> None:
        """At MultiProxy's start: start Higgs voice on this device if the player turned on "Start with this device" and it is installed."""
        if self._autostart is not None:
            await self._autostart(hold)


CONFIRM_KEY = "voice_inworld_confirmed"      # in config.json: the player has said yes, once, to sending lines and voice samples to Inworld (an Inworld voice already on counts as yes)
from voice_backups import AHEAD_ASKED_KEY, AHEAD_KEY          # yes to copying ahead, and that it was asked
CLOUD_KEY = "voice_cloud"                # in config.json: "inworld" while the player has chosen Inworld's voice for every line
INWORLD_NOT_ALLOWED = "Inworld needs your OK · Choose Inworld for Voice in Quick Switch to allow it."
TEST_LINE = "The road north is long, but the inn ahead will have a warm fire."        # (one plain, neutral sentence)
TEST_NEEDS_CLIP = "Clip needed to test · Add a voice clip below to test it."
TEST_FAILED = "Voice test failed · The voice couldn't speak a line. Click **Log** to see why."


def plain_test_failure(message: str) -> str:
    """The voice rows' own plain sentences pass; anything that looks like raw program output (braces, a bare status code) is replaced by one short sentence."""
    m = str(message or "").strip()
    if not m or re.search(r"[{}\[\]]|\(\d{3}\)|Traceback|Error:", m):
        return TEST_FAILED
    return m


def license_first(vm) -> str:
    """The sentence a refused install says (HTTP 403): Breeze has its own wording (the Gemini pass of 2026-11-16), the others keep theirs."""
    return "License acceptance needed · Accept the Breeze license first." if vm.key == "breeze" else f"License acceptance needed · Accept the `{vm.name}` license first."


def setup(app: FastAPI, load_cfg: Callable[[], dict], save_cfg: Callable[[dict], None], settings_dir: Callable[[], str],
          redact: Callable[[str], str], logger, remotes=None, this_pc: Callable[[], str] = lambda: "this device", engine: Optional[VoiceEngine] = None,
          source_factory=None, main_port: Callable[[], int] = lambda: 8000, open_folder: Optional[Callable[[str], None]] = None,
          enable_tags: Optional[Callable[[], bool]] = None, pick_file: Optional[Callable[..., Optional[str]]] = None,
          gpu_choice_fn: Callable[[], Optional[dict]] = lambda: None, cards_fn: Optional[Callable[[], list]] = None,
          xai_key: Callable[[], Optional[str]] = lambda: None, stt_url: str = XAI_STT_URL, stt_source_factory=None,
          inworld_key: Callable[[], Optional[str]] = lambda: None, inworld_stt_url: str = INWORLD_STT_URL, inworld_slots: Callable[[], int] = lambda: 4,
          inworld_base: Optional[str] = None, npc_of_voice: Callable[[], dict] = lambda: {}) -> VoiceHandles:
    """`main_port`: MultiProxy's own port (the address SkyrimNet is given: no separate voice port). `open_folder`: shows a folder in the file manager.
    `enable_tags`: switches on "My NPCs use the Higgs voice engine" and says whether it changed anything (the Voice tab then says so).
    `pick_file`: a native file dialog (title, filetypes) -> a path or None, for "Add a clip..."."""
    def models_folder() -> Optional[str]:
        return (load_cfg().get("local_models") or {}).get("folder") or None

    def voice_folder() -> Path:
        return Path(load_cfg().get("voice_folder") or default_voice_folder(settings_dir(), models_folder()))

    def plan() -> dict:
        return downloads_plan(settings_dir(), models_folder(), load_cfg().get("voice_downloads_folder"))

    def downloads_folder() -> Path:
        return plan()["folder"]

    def location() -> str:
        return str(load_cfg().get("voice_location") or "this")

    store = engine.store if engine is not None else DownloadStore(downloads_folder)
    engine = engine or VoiceEngine(voice_folder, store, redact=redact, gpu_choice_fn=gpu_choice_fn,
                                    **({"cards_fn": cards_fn} if cards_fn else {}))      # (tests hand in one with a fake release behind it)
    import voice_breezecpp                      # the optional second Breeze engine (off unless chosen; audio.cpp stays the default): main device only
    engine.second = voice_breezecpp.SecondEngine(engine)
    remote_engine = RemoteVoiceEngine(remotes, lambda: location() if location() != "this" else "", lambda: voice_folder() / "work", log=lambda m: logger.warning(m),
                                     strength_fn=lambda: engine.emotion_strength, moods_fn=lambda: engine.mood_words,
                                     volume_fn=engine.line_volume_for)
    import voice_inworld_cloud
    cloud = voice_inworld_cloud.InworldVoice(inworld_key, lambda: engine.clips, lambda: Path(settings_dir()) / "inworld_voices.json", lambda m: (logger.info(m), engine.log(m)),
                                             slots=inworld_slots, model=lambda: str(load_cfg().get("inworld_voice_model") or voice_inworld_cloud.DEFAULT_TTS_MODEL),
                                             **({"base": inworld_base} if inworld_base else {}))          # Inworld's cloud voice: used for every line while the player has chosen it
    cloud.moods_fn = lambda: engine.mood_words
    routed = RoutedEngine(engine, remote_engine, location, cloud, lambda: load_cfg().get(CLOUD_KEY) == "inworld")
    service = VoiceService(routed, lambda: voice_folder() / "work", log=ServiceLog(logger, engine))
    # SkyrimNet's voice blocklist (voice_blocklist.py): multiproxy.py says where SkyrimNet is (`handles.blocklist.folder_fn`); until then nothing is looked at
    blocklist = voice_blocklist.Watch(lambda: engine.clips, log=lambda m: (logger.info(m), engine.log(m)))
    engine.clips.look = blocklist.check
    service.look_fn = blocklist.check

    def own_clip_sha(key: str) -> Optional[str]:
        data = engine.clips.audio(key, "yours")
        return hashlib.sha256(data).hexdigest() if data else None

    def made_from_old_clips(voices: set) -> None:
        service.set_aside_registrations(voices)
        cloud.set_aside(own_clip_sha)
        clips_cache.forget_local()
    blocklist.after.append(made_from_old_clips)
    if remotes is not None:
        devices = voice_blocklist.Devices(remotes, blocklist.current, log=lambda m: (logger.warning(m), engine.log(m)))
        remote_engine.blocklist = devices
    service.strength_for = engine.strength_for          # each game line's emotion strength: its speaker's own number, or Everyone's
    stt =XaiStt(load_cfg, xai_key, service.log, url=stt_url)          # speech to text through xAI: off unless the player turns it on (stt_xai.py)

    def stt_where() -> str:
        """The device "On a device" runs speech to text on: "this", or a Courier device's id (one at a time)."""
        return str(load_cfg().get(STT_LOCATION_KEY) or "this")
    stt_far = stt_remote.RemoteStt(remotes, stt_where, log=logger.warning) if remotes is not None else None
    stt_mgr = stt_remote.SttRemote(remotes, log=logger.info) if remotes is not None else None
    stt_here = stt_local.LocalStt(load_cfg, save_cfg, engine, store, voice_folder, lambda m: (logger.info(m), engine.log(m)), source_factory=stt_source_factory,
                                  here_fn=lambda: stt_where() == "this" or stt_far is None, remote=stt_far)          # speech to text on this PC, or relayed to a device (stt_local.py, stt_remote.py)
    stt_inworld = InworldStt(load_cfg, inworld_key, service.log, url=inworld_stt_url)          # speech to text through Inworld: the same kind of choice (stt_inworld.py)
    mount(app, service, stt_local.SttSwitch(stt, stt_here, stt_inworld))
    engine.after_take_start = service.prep.prepare_saved           # (the clips are prepared again after a change of "How it should sound": a restart forgets them)
    engine.on_voice_ready = lambda key: service.prep.note_spoken(key, None)          # (a last-used voice the engine made ready again itself: the clip preparer counts it as done)
    remote =VoiceRemote(remotes, engine, store, voice_folder, this_pc, logger.info, source_factory) if remotes is not None else None
    if remote is not None:
        remote.words = service          # (clips carried to another device take their words along)
    voice_emotions.setup(app, engine, settings_dir, remote, speakers_fn=lambda: service.speakers)          # Breeze's Emotion strength and the Hear emotions samples (made on the device where Breeze runs: this one, or a Courier device)

    streaming = StreamingChoice(engine, service, location, after_start=service.prep.prepare_saved)          # the Voice tab's Standard | Streaming switch (voice_streaming.py)

    def err(e: VoiceEngineError):
        return JSONResponse({"detail": e.message}, status_code=e.status)

    async def body_of(request: Request) -> dict:
        try:
            d = await request.json()
        except Exception:
            return {}
        return d if isinstance(d, dict) else {}

    @app.get("/config/voice/fit")
    async def voice_fit(model: str = ""):
        """Can this device run the voice model (default: the chosen one), and how: {verdict: ok|warn|refuse, build, reasons[], warnings[], needDiskBytes, speedCheck}."""
        try:
            return await asyncio.to_thread(lambda: engine.fit_check(model or None).to_json())
        except VoiceEngineError as e:
            return err(e)

    @app.post("/config/voice/volume")
    async def voice_volume_set(request: Request):
        """Voice volume (voice_volume.py): {"on"?: true | false, "step"?: 1 to 10}. What is left out stays as it is; a step outside 1 to 10 is brought into it. Applies from the next line."""
        data = await body_of(request)
        on = data.get("on") if isinstance(data.get("on"), bool) else None
        return engine.set_volume(on, data.get("step"))

    @app.post("/config/voice/model")
    async def voice_model_choose(request: Request):
        """Choose which voice model this device uses: {"model": "higgs" | "qwen3tts" | "voxcpm2" | "mossnano" | "chatterbox" | "breeze"}. A running voice is stopped (it is not started again by itself)."""
        data = await body_of(request)
        try:
            await engine.select_model(str(data.get("model") or ""))
        except VoiceEngineError as e:
            return err(e)
        return service.status()

    @app.get("/config/voice/take-fit")
    async def voice_take_fit(take: str = ""):
        """Can this device run the chosen voice the way `take` says ("How it should sound"): the graphics memory against that way's own figure, and the room for its file."""
        try:
            return await asyncio.to_thread(lambda: engine.take_fit(take).to_json())
        except VoiceEngineError as e:
            return err(e)

    @app.post("/config/voice/take")
    async def voice_take_choose(request: Request):
        """Choose how the chosen voice sounds on this device: {"take": "quickest" | "standard" | "more" | "most"}. A file that is already here is switched to now (a running voice is
        stopped and started again); one that is not is downloaded first, the voice running as it is, and the switch happens when it is in place."""
        data = await body_of(request)
        key = str(data.get("take") or "")
        try:
            vm = engine.catalog[engine.model_key]
            t = vm.take(key)
            if (key == voice_own.PINNED or key.startswith(voice_own.PREFIX)) and not this_license_ok():
                return JSONResponse({"detail": license_first(engine.vmodel)}, status_code=403)
            if t is not None and key != engine.take_key and not (engine.models_dir / vm.with_take(key).file.name).is_file() and engine.installed() and not this_license_ok():
                return JSONResponse({"detail": license_first(engine.vmodel)}, status_code=403)
            if t is not None and data.get("again") is True:              # "Download it again" after a file failed its check: forget the kept copy first
                await asyncio.to_thread(store.discard, vm.with_take(key).file.name)
            await engine.choose_take(key)
        except VoiceEngineError as e:
            return err(e)
        return service.status()

    own_sender = voice_own.OwnSender(remotes, engine.catalog, logger) if remotes is not None else None          # a player's own voice file on its way to another device
    if remotes is not None and hasattr(remotes, "report_hooks"):
        remotes.report_hooks.append(lambda r: voice_engine.learn_profiles(((r.report or {}).get("voice") or {}).get("profiles")))
    for entry in (load_cfg().get("voice_last_known") or {}).values():
        voice_engine.learn_profiles(entry.get("profiles") if isinstance(entry, dict) else None)

    @app.post("/config/voice/own/add")
    async def voice_own_add(request: Request):
        """Add the player's own voice model file: {"pc": "this" | "<device>", "voice": "<key>", "path": "<full path on THIS device>"}. Here it is used where it is; for
        another device it is sent there (progress in /config/voice/overview)."""
        data = await body_of(request)
        pc, voice, path = str(data.get("pc") or "this"), str(data.get("voice") or engine.model_key), str(data.get("path") or "")
        if voice not in engine.catalog:
            return JSONResponse({"detail": "Unknown voice · MultiProxy doesn't recognize that voice."}, status_code=400)
        try:
            if pc == "this":
                if not this_license_ok(voice):
                    return JSONResponse({"detail": license_first(engine.catalog[voice])}, status_code=403)
                await asyncio.to_thread(engine.add_own, path, voice)
                return service.status()
            if own_sender is None:
                return JSONResponse({"detail": "Courier not installed · Install MultiProxy Courier on that device first."}, status_code=404)
            rem = need_remote()
            if not this_license_ok(voice) and not rem.license_ok(pc, voice):
                return JSONResponse({"detail": license_first(engine.catalog[voice])}, status_code=403)
            if this_license_ok(voice):
                await rem.ensure_license(pc, voice)
            return own_sender.start(pc, voice, path).to_json()
        except VoiceEngineError as e:
            return err(e)
        except voice_own.OwnFileError as e:
            return JSONResponse({"detail": e.message}, status_code=e.status)
        except Exception as e:
            return pc_error(e)

    # ---- a model that is not on the list (voice_profile.py) -------------------------------------------------------------------------
    def own_pc(pc: str):
        """That device's Courier, which must be answering and new enough to run a model that is not on the list."""
        r = remotes._courier(pc)
        if r.online is False or r.client is None:
            raise voice_own.OwnFileError(502, voice_own.NOT_ANSWERING.format(device=r.label))
        if ((r.report or {}).get("voice") or {}).get("ownKinds") is not True:
            raise voice_own.OwnFileError(409, voice_own.OLD_COURIER.format(device=r.label))
        return r

    def listed_family(family: str) -> bool:
        return any(vm.family == family for vm in engine.catalog.values() if not vm.custom)

    def picked_family(path: str):
        """(the file, its kind). Read here, before anything is sent or started."""
        p = Path(str(path or "").strip().strip('"'))
        if not str(path or "").strip() or p.suffix.lower() != ".gguf":
            raise voice_own.OwnFileError(400, voice_own.NOT_VOICE)
        if not p.is_file():
            raise voice_own.OwnFileError(400, voice_own.NOT_FOUND)
        family = voice_own.family_of(p)
        if family is None:
            raise voice_own.OwnFileError(400, voice_own.NOT_VOICE)
        return p, family

    async def kind_on(pc: str, family: str) -> dict:
        """What that device's engine says about the kind (a refusal when it doesn't know it)."""
        if pc == "this":
            return await asyncio.to_thread(engine.describe_kind, family)
        r = own_pc(pc)
        try:
            return await r.client.voice_post("profile-describe", {"family": family})
        except Exception as e:
            raise voice_own.OwnFileError(getattr(e, "status", 502), getattr(e, "message", "") or voice_own.NOT_ANSWERING.format(device=r.label))

    def own_failure(e: Exception):
        if isinstance(e, VoiceEngineError):
            return err(e)
        if isinstance(e, (voice_own.OwnFileError, voice_profile.ProfileError)):
            return JSONResponse({"detail": e.message}, status_code=e.status)
        return pc_error(e)

    @app.post("/config/voice/own/inspect")
    async def voice_own_inspect(request: Request):
        """{"pc", "path", "key"?}: what the picked file is. {"listed": true}: a file of a listed voice (added as before). Otherwise {"profile": ...}: the form for a model
        that is not on the list, from the description of its kind in the engine of THAT device."""
        data = await body_of(request)
        pc = str(data.get("pc") or "this")
        try:
            p, family = picked_family(data.get("path"))
            if listed_family(family):
                return {"listed": True}
            desc = await kind_on(pc, family)
            names = [vm.label for vm in engine.catalog.values()]
            if pc != "this":
                names += [str(x.get("name")) for x in (own_pc(pc).report or {}).get("voice", {}).get("profiles") or []]
            return {"listed": False, "profile": {**voice_profile.public(desc), "name": voice_profile.suggest_name(desc["model"], p.name, names)}}
        except Exception as e:
            return own_failure(e)

    @app.post("/config/voice/own/test")
    async def voice_own_test(request: Request):
        """"Add and test": {"pc", "key"? (Edit), "name", "path", "deps": {id: path}, "clone", "transcript", "moods": "remove"|"keep", "settings": "name=value ..."}. The
        device pauses its voice, speaks one line with the new one and puts the voice back; how it went is in that device's `trial` (/config/voice/overview). Another
        device is sent the files first."""
        data = await body_of(request)
        pc = str(data.get("pc") or "this")
        asked = {k: data.get(k) for k in ("key", "name", "clone", "transcript", "moods", "settings")}
        deps = data.get("deps") if isinstance(data.get("deps"), dict) else {}
        try:
            if pc == "this":
                row = await asyncio.to_thread(engine.build_profile, {**asked, "path": data.get("path"), "deps": deps})
                engine.start_trial(row)
                return {"ok": True}
            p, family = picked_family(data.get("path"))
            if listed_family(family):
                raise voice_own.OwnFileError(400, voice_own.NOT_VOICE)
            desc = await kind_on(pc, family)
            voice_profile.parse_settings(asked.get("settings"), desc)
            files = [("", p)] + [(n["id"], picked_family_of_need(deps.get(n["id"]))) for n in desc["needs"]]
            if desc["canClone"] and asked.get("clone") is not False:          # a device with no voice clips is given a copy first, as for Test
                rows = await need_remote().clips_list(pc, True)
                if not any(r.get("supported") for r in rows):
                    await carry_clips(location(), pc)
            if own_sender is None:
                raise voice_own.OwnFileError(404, "Courier not installed · Install MultiProxy Courier on that device first.")
            cfg = load_cfg()
            sources = cfg.get("voice_own_sources") if isinstance(cfg.get("voice_own_sources"), dict) else {}
            sources[f"{pc}|{p.name}"] = {"path": str(p), "deps": {k: str(v) for k, v in deps.items()}}          # (so Edit can offer the same files again)
            cfg["voice_own_sources"] = sources
            save_cfg(cfg)
            return own_sender.start_profile(pc, files, asked).to_json()
        except Exception as e:
            return own_failure(e)

    def picked_family_of_need(path) -> Path:
        p = Path(str(path or "").strip().strip('"'))
        if not str(path or "").strip() or p.suffix.lower() != ".gguf":
            raise voice_own.OwnFileError(400, voice_own.NOT_VOICE)
        if not p.is_file():
            raise voice_own.OwnFileError(400, voice_own.NOT_FOUND)
        return p

    @app.post("/config/voice/own/use")
    async def voice_own_use(request: Request):
        """"Use this voice": {"pc", "key"}."""
        data = await body_of(request)
        pc, key = str(data.get("pc") or "this"), str(data.get("key") or "")
        try:
            if pc == "this":
                await engine.use_profile(key)
                service.prep.prepare_saved()
                return service.status()
            return await need_remote().act(pc, "profile-use", {"key": key})
        except Exception as e:
            return own_failure(e)

    @app.post("/config/voice/own/dismiss")
    async def voice_own_dismiss(request: Request):
        """"Keep <voice>", or closing the form: {"pc"}. A tested profile stays added."""
        pc = str((await body_of(request)).get("pc") or "this")
        try:
            if pc == "this":
                engine.dismiss_trial()
                return {"ok": True}
            return await need_remote().act(pc, "profile-dismiss")
        except Exception as e:
            return own_failure(e)

    @app.get("/config/voice/own/audio")
    async def voice_own_audio(pc: str = "this"):
        """The test line's sound, for the Play button."""
        try:
            wav = engine.trial_audio if pc == "this" else base64.b64decode((await own_pc(pc).client.voice_post("profile-audio", {}, timeout=60)).get("audio") or "")
        except Exception as e:
            return own_failure(e)
        if not wav:
            return JSONResponse({"detail": "Test line gone · Press **Edit** and test it again."}, status_code=404)
        return Response(content=wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    @app.post("/config/voice/own/remove")
    async def voice_own_remove(request: Request):
        """Take an added file off a device: {"pc", "file"}, or {"pc", "key"} for a model that is not on the list. The player's original file is never deleted."""
        data = await body_of(request)
        pc, name, key = str(data.get("pc") or "this"), str(data.get("file") or ""), str(data.get("key") or "")
        try:
            if key:
                if pc == "this":
                    await engine.remove_profile(key)
                    return service.status()
                return await need_remote().act(pc, "profile-remove", {"key": key})
            if pc == "this":
                await engine.remove_own(name)
                return service.status()
            return await need_remote().act(pc, "own-remove", {"file": name})
        except VoiceEngineError as e:
            return err(e)
        except Exception as e:
            return pc_error(e)

    @app.post("/config/voice/own/cancel")
    async def voice_own_cancel(request: Request):
        data = await body_of(request)
        try:
            if own_sender is not None:
                own_sender.cancel(str(data.get("pc") or ""))
            return {"ok": True}
        except Exception as e:
            return pc_error(e)

    shut_down_here: set = manual_start.shut_down(load_cfg(), "voice") & {"this"}          # holds "this" after a Shut down on this PC, until Start (also after a restart)

    def note_off(place: str, on: bool) -> None:
        manual_start.note_shut_down(load_cfg, save_cfg, "voice", place, on)

    @app.post("/config/voice/install")
    async def voice_install(request: Request):
        data = await body_of(request)
        try:
            if data.get("model"):
                await engine.select_model(str(data["model"]))
        except VoiceEngineError as e:
            return err(e)
        if not this_license_ok():
            return JSONResponse({"detail": license_first(engine.vmodel)}, status_code=403)
        try:
            job = engine.start_install()
        except VoiceEngineError as e:
            return err(e)
        shut_down_here.clear()
        note_off("this", False)
        when_installed(job, "this")
        return service.status()

    @app.post("/config/voice/cancel")
    async def voice_cancel():
        return {"cancelled": engine.cancel_install()}

    @app.post("/config/voice/start")
    async def voice_start():
        shut_down_here.clear()
        note_off("this", False)
        try:
            await engine.start()
            service.prep.prepare_saved()
        except VoiceEngineError as e:
            return err(e)
        return service.status()

    @app.post("/config/voice/stop")
    async def voice_stop():
        shut_down_here.add("this")
        note_off("this", True)
        await engine.stop()
        return service.status()

    @app.post("/config/voice/restart")
    async def voice_restart():
        shut_down_here.clear()
        note_off("this", False)
        try:
            await engine.restart()
        except VoiceEngineError as e:
            return err(e)
        return service.status()

    @app.post("/config/voice/uninstall")
    async def voice_uninstall(request: Request):
        try:
            data = await request.json()
        except Exception:
            data = {}
        try:
            key = str(data.get("model") or "") or None
            installed_before = engine.installed_models()
            freed = await engine.uninstall(keep_clips=not bool(data.get("alsoClips")), model_key=key)
            if data.get("deleteFiles") is True and key in engine.catalog:        # "Remove, delete files": that voice's kept downloads go too, never a file another installed voice uses
                def files_of(k):
                    vm = engine.catalog[k]
                    return {f.name for f in vm.model_files()} | {f.name for f in vm.extra_files()}
                still = set().union(*[files_of(k) for k in installed_before if k != key and k in engine.catalog])
                freed += await asyncio.to_thread(engine.store.clear, sorted(files_of(key) - still))
        except VoiceEngineError as e:
            return err(e)
        cfg = load_cfg()
        if cfg.pop("voice_tags_switched_on", None) is not None:
            save_cfg(cfg)
        return {"freedBytes": freed, **service.status()}

    @app.get("/config/voice/log")
    async def voice_log():
        return {"log": engine.log_tail(200)}

    @app.get("/config/voice/output")
    async def voice_output(since: int = 0, limit: int = 200):
        """The Engine output window for the voice on this device: what the engine printed after line `since` (the last `limit` lines when 0)."""
        return engine.output_since(since, limit)

    @app.get("/config/voice/downloads")
    async def voice_downloads():
        return store.listing()

    @app.post("/config/voice/downloads/clear")
    async def voice_downloads_clear():
        freed = await asyncio.to_thread(store.clear)
        return {"freedBytes": freed, **store.listing()}

    @app.post("/config/voice/downloads/open-folder")
    async def voice_downloads_open_folder():
        """Show the folder the kept downloads are in (the one in use now, nothing else can be asked for)."""
        folder = store.folder
        if open_folder is None:
            return JSONResponse({"detail": "Couldn't open folder · MultiProxy couldn't open that folder."}, status_code=500)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            open_folder(str(folder))
        except Exception as e:
            return JSONResponse({"detail": getattr(e, "detail", None) or "Couldn't open folder · MultiProxy couldn't open that folder."}, status_code=500)
        return {"status": "opened"}

    @app.post("/config/voice/downloads/move")
    async def voice_downloads_move(request: Request):
        """The offer "Move your kept voice downloads to <folder>?": {"move": true} moves them (checked first), {"move": false} is "Not now" (asked once)."""
        data = await request.json()
        cfg = load_cfg()
        if not data.get("move"):
            cfg["voice_downloads_move_declined"] = True
            save_cfg(cfg)
            return {"declined": True}
        pl = plan()
        if not pl["offer"]:
            return JSONResponse({"detail": "There is nothing to move."}, status_code=409)
        if engine.job and engine.job.state == "running":
            return JSONResponse({"detail": "Wait for the install to finish before moving files."}, status_code=409)
        old = DownloadStore(lambda: pl["old"])
        try:
            out = await asyncio.to_thread(old.move_kept, pl["target"])
        except OSError:
            return JSONResponse({"detail": "Files weren't moved · The files couldn't be moved, so they stayed where they were."}, status_code=500)
        return {**out, "folder": str(downloads_folder())}

    @app.post("/config/voice/folders")
    async def voice_folders(request: Request):
        """Choose where Higgs voice lives and/or where its downloads are kept: {"voiceFolder": "...", "downloadsFolder": "..."}."""
        data = await request.json()
        cfg = load_cfg()
        for key, cfg_key in (("voiceFolder", "voice_folder"), ("downloadsFolder", "voice_downloads_folder")):
            if key in data:
                p = str(data[key] or "").strip()
                if p:
                    if cfg_key == "voice_folder" and engine.installed():
                        return JSONResponse({"detail": f"Uninstall {engine.voice_name} before moving it to a new folder."}, status_code=409)
                    if not safe_paths.is_local_fixed(p):
                        return JSONResponse({"detail": safe_paths.NOT_LOCAL_SENTENCE}, status_code=400)
                    try:
                        Path(p).mkdir(parents=True, exist_ok=True)
                    except OSError:
                        return JSONResponse({"detail": "Can't use that folder · MultiProxy can't use that folder."}, status_code=400)
                    cfg[cfg_key] = p
                else:
                    cfg.pop(cfg_key, None)
        save_cfg(cfg)
        return {"voiceFolder": str(voice_folder()), "downloadsFolder": str(downloads_folder())}

    # ---- the Voice tab: the license on this device, one overview for the screen, and the small extras ------------------------------------------
    def license_version_of(model: str) -> str:
        return LICENSE_VERSION if model == DEFAULT_VOICE_MODEL else VOICE_MODELS[model].license_version

    def this_license_file(model: Optional[str] = None) -> Path:
        model = model or engine.model_key
        return voice_folder() / ("voice-license-this-pc.json" if model == DEFAULT_VOICE_MODEL else f"voice-license-this-pc-{model}.json")      # (Higgs keeps its original file)

    def this_license(model: Optional[str] = None) -> Optional[dict]:
        try:
            d = json.loads(this_license_file(model).read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else None
        except (OSError, ValueError):
            return None

    def this_license_ok(model: Optional[str] = None) -> bool:
        if (model or engine.model_key).startswith(voice_engine.PROFILE_PREFIX):
            return True          # (the player's own file: there is no license to ask about)
        rec = this_license(model)
        return bool(rec) and rec.get("license_version") == license_version_of(model or engine.model_key)

    @app.post("/config/voice/license")
    async def voice_license(request: Request):
        """The player accepted a voice model's license for THIS device (default: the chosen model; the other devices: /config/voice/pc/license). Saved: which device, when, which version."""
        model = str((await body_of(request)).get("model") or "") or engine.model_key
        if model not in VOICE_MODELS:
            return JSONResponse({"detail": "Unknown voice · MultiProxy doesn't recognize that voice."}, status_code=400)
        rec = {"pc": this_pc(), "accepted_at": int(time.time()), "license_version": license_version_of(model), "model": model}
        this_license_file(model).parent.mkdir(parents=True, exist_ok=True)
        this_license_file(model).write_text(readable_json.text(rec), encoding="utf-8")
        return {"license": rec, "licenseOk": True}

    def tags_on() -> None:
        """Installing Higgs turns on the Higgs voice-tag fixing (once it is installed); the tab says so when it did. Uninstalling leaves it as it is."""
        if enable_tags is None:
            return
        try:
            changed = enable_tags()
        except Exception as e:
            logger.warning(f"Couldn't switch on the Higgs voice setting: {e.__class__.__name__}")
            return
        if changed:
            cfg = load_cfg()
            cfg["voice_tags_switched_on"] = True
            save_cfg(cfg)

    async def stop_here_after_move() -> str:
        """The voice moved off this device: stop the copy here (it would otherwise keep holding graphics memory for nothing). Returns a short warning when it would not stop, else ""."""
        try:
            await engine.stop()
        except Exception as e:
            logger.warning(f"Couldn't stop the voice on this PC after moving it: {getattr(e, 'message', e)}")
            return "Couldn't stop old model · Stop the model manually on this PC."
        return ""

    def has_voice(where: str) -> bool:
        """Is a voice set up on this device or that other one (one that is off: what it last said)."""
        if str(where).lower() == "this":
            return bool(engine.installed())
        r = next((x for x in courier_pcs() if x.id.lower() == str(where).lower()), None)
        if r is None:
            return False
        v = (r.report or {}).get("voice") or note_last_known().get(r.id) or {}
        return bool(v.get("installed"))

    def when_installed(job, pc: str = "this") -> None:
        """When an install finishes well the tag fixing is on, and the voice runs on that device ONLY when the primary has none: setting up another device never moves a
        voice that is set up (**Make primary** does that). A device set up as a backup (voice_backups.py) has its voice started; any other has the voice its install
        started stopped again, unless it makes the NPC voices."""
        def done(_t) -> None:
            if job.state != "done":
                return
            if pc != "this":
                stopped_pcs.discard(pc)          # (installed there by the player: an earlier Shut down is over)
                note_off(pc, False)
            came_from = location()
            if pc in covering.extra() and pc != came_from:
                tags_on()
                asyncio.ensure_future(autostart_here() if pc == "this" else start_after_move(pc))
                return
            if pc != came_from and has_voice(came_from):
                tags_on()
                asyncio.ensure_future(covering.stop_unused(pc, just_installed=True))
                return
            cfg = load_cfg()
            if pc == "this":
                cfg.pop("voice_location", None)
            else:
                cfg["voice_location"] = pc
            save_cfg(cfg)
            tags_on()
            if came_from != pc:
                asyncio.ensure_future(covering.moved(came_from, pc))
                asyncio.ensure_future(carry_clips(came_from, pc, record=True))
        if job is not None and getattr(job, "task", None) is not None:
            job.task.add_done_callback(done)

    async def autostart(hold=None) -> None:
        cfg = load_cfg()
        covering.start()          # voice backups: the background look, their engines and their voice files
        backup = "this" in covering.extra()
        why = ("is switched off in the Voice menu" if not cfg.get("voice_autostart") else "is not installed" if not engine.installed()
               else "is off because it was shut down" if "this" in shut_down_here
               else "is set to run on another device" if location() != "this" and not backup else f"is held back because {manual_start.TITLE} is on" if manual_start.is_on(cfg)
               else "is set to use the cloud voice" if cfg.get(CLOUD_KEY) == "inworld" and not backup else "")
        if why:
            logger.info(f"The voice was not started with MultiProxy: starting it with this PC {why}.")
        if not why:
            async def go() -> None:
                try:
                    await engine.start()
                    service.prep.prepare_saved()
                except VoiceEngineError as e:
                    logger.warning(f"Higgs voice didn't start with MultiProxy: {e.message}")
            if hold is not None:          # never begin loading what cannot fit (gpu_guard.hold_service): it starts when there is room
                need_mb = (getattr(getattr(engine, "vmodel", None), "vram_bytes", 0) or 0) / (1024 * 1024)
                if await hold("voice", getattr(engine, "voice_name", "The voice"), need_mb, go,
                              lambda: "this" not in shut_down_here and getattr(engine, "state", "") == "stopped" and (location() == "this" or "this" in covering.extra())):
                    return
            await go()

    async def autostart_here() -> None:
        """The voice came back to this device: start it here again (not with "Start this PC's models myself" on: the person presses Start)."""
        shut_down_here.clear()
        note_off("this", False)          # (the player moved or installed it here: an earlier Shut down is over)
        if manual_start.is_on(load_cfg()):
            return
        try:
            await engine.start()
            service.prep.prepare_saved()
        except VoiceEngineError as e:
            logger.warning(f"Higgs voice didn't start after moving back: {e.message}")

    def running_on(where: str) -> bool:
        """Is the voice running (ready or starting) on this device or on that other one right now? A stopped or failed voice is not."""
        if str(where).lower() == "this":
            return getattr(engine, "state", "") in ("ready", "starting", "getting_ready")
        r = next((x for x in courier_pcs() if x.id.lower() == str(where).lower()), None)
        return bool(r) and r.online is not False and ((r.report or {}).get("voice") or {}).get("state") in ("ready", "starting", "getting_ready")

    async def start_after_move(pc: str) -> None:
        """The voice was running and moved to another device: start it there, the way the Voice card's Start does. Not installed there: nothing starts (the setup flow
        is the way in). A failure is one log line; the card shows the device's own failure and the move stays done."""
        r = next((x for x in courier_pcs() if x.id.lower() == pc.lower()), None)
        v = ((r.report or {}).get("voice") or {}) if r else {}
        if r is None or not v.get("installed") or not v.get("licenseAccepted") or manual_start.other_is_on(load_cfg()):
            return
        stopped_pcs.discard(r.id)
        note_off(r.id, False)
        try:
            await courier_events.asked_as("moved", need_remote().act(r.id, "start", {}))
        except Exception as e:
            logger.warning(f"The voice didn't start on {r.label} after moving there: {local_models.clean_text(getattr(e, 'message', e.__class__.__name__), 200)}")

    stopped_pcs: set = manual_start.shut_down(load_cfg(), "voice") - {"this"}        # devices whose voice the player stopped: left alone, also after a restart, until the player starts it

    manual_logged_pcs: set = set()    # devices already named once in the log for "Start other devices' models myself"

    def pc_autostart(pc: str) -> bool:
        raw = load_cfg().get("voice_autostart_pcs")
        v = raw.get(pc) if isinstance(raw, dict) else None
        return True if v is None else bool(v)          # on unless the player switched it off for that device

    retries = autostart_retry.Retries(logger)

    async def autostart_step(r, first: bool) -> None:
        """One try at starting the voice there by itself, every condition checked afresh (a later try changes nothing the first one would not). A failure that can pass raises
        `Retryable`; anything else returns, and a retry that finds a condition false ends quietly."""
        if not first and r.online is False:
            return
        v = (r.report or {}).get("voice") or {}
        skipped = ("off_for_device" if not pc_autostart(r.id) else "elsewhere" if str(location()).lower() != r.id.lower() and r.id not in covering.extra() else "stopped_by_hand" if r.id in stopped_pcs
                   else "not_installed" if not v.get("installed") else "no_licence" if not v.get("licenseAccepted")
                   else "installing" if v.get("state") == "installing" else "running" if v.get("state") in ("ready", "starting", "getting_ready") else "")
        if skipped:
            if first:
                await courier_events.tell_skipped(logger, r, "voice", skipped, "the voice")          # (the line that explains a voice that is not running after the device started)
            return
        if manual_start.other_is_on(load_cfg()):
            rs = courier_restarts.of(remotes)
            if not first or (rs is not None and rs.coming_back(r.id, "voice")):          # (it was running when the Courier was updated: started again from there)
                return
            await courier_events.note_only(r, "voice", "manual_start")          # nothing starts by itself on another device (read live)
            if r.id not in manual_logged_pcs:
                manual_logged_pcs.add(r.id)
                logger.info(f"{manual_start.OTHER_TITLE} is on: not starting the engines on {r.label}")
            return
        rs = courier_restarts.of(remotes)
        if rs is not None and rs.hold(r.id, "voice", "voice"):          # (its Courier is updating: started when the update ends, never lost to the restart)
            return
        if first:
            logger.info(f"Starting the voice on {r.label} automatically")
        try:
            await courier_events.asked_as("autostart", need_remote().act(r.id, "start", {}))
        except Exception as e:
            why = local_models.clean_text(getattr(e, 'message', e.__class__.__name__), 200)
            if autostart_retry.retryable(e):
                raise autostart_retry.Retryable(why)          # (the device did not answer, timed out or was still starting: tried again a little later)
            logger.warning(f"The voice didn't start on {r.label} by itself: {why}")
            return
        after_v = (r.report or {}).get("voice") or {}
        if after_v.get("state") in ("died", "error"):          # (the Courier took the request but the voice did not come up)
            raise autostart_retry.Retryable(local_models.clean_text(after_v.get("detail") or "the voice stopped while starting", 200))
        if rs is not None:
            rs.watch(r, "voice", "voice")          # (lost to a Courier restart: sent again once; "starting" for too long: asked afresh)

    async def autostart_pc(r) -> None:
        """A device came online (or MultiProxy started and it answered): start the voice there when the player asked for that, it is installed with its license accepted, it is the
        voice in use and it is not already running. The player's own Stop is respected. A failure that can pass is tried again after 15 s, 45 s and 2 minutes, each time re-checking
        every condition (autostart_retry.py); a device that goes offline and comes back starts afresh."""
        retries.start((r.id, "voice"), "voice", r.label, lambda first: autostart_step(r, first))

    def on_online(r) -> None:
        if r.kind != "courier":
            return
        try:
            asyncio.get_running_loop().create_task(autostart_pc(r))
        except RuntimeError:
            pass
    if remotes is not None:
        remotes.online_hooks.append(on_online)

    # ---- after a Courier update: the voice and speech to text that ran there start again (courier_restarts.py) ----
    def restart_read_voice(rep: dict) -> dict:
        v = rep.get("voice") or {}
        return {"voice": ("voice", v.get("state"), None)} if v.get("installed") else {}

    async def restart_start_voice(r, key, arg) -> None:
        stopped_pcs.discard(r.id)
        await courier_events.asked_as("update", need_remote().act(r.id, "start", {}))

    def restart_read_stt(rep: dict) -> dict:
        b = rep.get("stt") or {}
        return {"stt": ("speech to text", b.get("state"), b.get("running"))} if b.get("running") else {}

    async def restart_start_stt(r, key, model) -> None:
        if stt_mgr is not None and model:
            await stt_mgr.act(r.id, "use", str(model))
    _rs = courier_restarts.of(remotes)
    if _rs is not None:
        _rs.register("voice", restart_read_voice, restart_start_voice)
        _rs.register("stt", restart_read_stt, restart_start_stt)

    @app.post("/config/voice/autostart")
    async def voice_autostart(request: Request):
        """"Start with this device": start Higgs voice on this device whenever MultiProxy starts. {"on": true|false}. With "pc": the same for the voice on that other device: it starts
        when MultiProxy starts and that device is online, and whenever it comes online later."""
        data = await request.json()
        cfg = load_cfg()
        pc = str(data.get("pc") or "this").strip()
        if pc not in ("", "this"):
            raw = dict(cfg.get("voice_autostart_pcs") if isinstance(cfg.get("voice_autostart_pcs"), dict) else {})
            if data.get("on"):
                raw.pop(pc, None)                      # on is the default: nothing is written
            else:
                raw[pc] = False
            if raw:
                cfg["voice_autostart_pcs"] = raw
            else:
                cfg.pop("voice_autostart_pcs", None)
            save_cfg(cfg)
            return {"autostart": pc_autostart(pc), "pc": pc}
        if data.get("on"):
            cfg["voice_autostart"] = True
        else:
            cfg.pop("voice_autostart", None)
        save_cfg(cfg)
        return {"autostart": bool(cfg.get("voice_autostart"))}

    @app.get("/config/voice/engine-check")
    async def voice_engine_check(pc: str = "this"):
        """"Check for a newer engine": MultiProxy only ever moves to engine versions it has been tested with, so this reads the version on this device
        (or, with `pc`, on that other device) against the one MultiProxy is built for (no internet needed)."""
        if pc not in ("", "this"):
            try:
                return await need_remote().engine_check(pc)
            except VoiceEngineError as e:
                return JSONResponse({"detail": e.message}, status_code=e.status)
        have = engine._read_state().get("engine") if engine.installed() else None
        return {"installed": have, "newest": ENGINE_VERSION, "upToDate": bool(have) and have == ENGINE_VERSION}

    def read_card() -> dict:
        """Ask the graphics driver and the system for this device's card and memory (starts a program: only ever called on a worker thread)."""
        gpu, ram, notice = None, None, None
        try:
            hw = engine.hardware()
            gpu = hw.gpu.to_json() if hw.gpu else None
            notice = hw.driver_notice
        except Exception:
            pass
        try:
            m = courier_system.read_pc_memory()
            ram = round(m["total_mb"] / 1024, 1) if m and m.get("total_mb") else None
        except Exception:
            pass
        return {"name": this_pc(), "gpu": gpu, "ramGb": ram, "driverNotice": notice}

    # Read at most every 30 seconds, never on the event loop, and never waited for by a poll after the first one (see decision_wiring).
    card = poll_cache.SlowValue(read_card, 30.0)

    def this_pc_card() -> dict:
        return card.get()

    def uninstall_frees_bytes() -> int:
        """What uninstalling would give back: the engine and the model, except a model file that is also a kept download (that part comes back
        only when the kept downloads are cleared: the tab says so)."""
        total = 0
        for d in (engine.engine_dir, engine.models_dir):
            if d.is_dir():
                for p in d.rglob("*"):
                    try:
                        if p.is_file() and not p.is_symlink() and (p.stat().st_nlink <= 1 or d != engine.models_dir):
                            total += p.stat().st_size
                    except OSError:
                        pass
        return total

    # What uninstalling frees walks every file of the engine and the model: read on a worker thread at most every 10 s, never waited for by a poll.
    frees = poll_cache.SlowValue(uninstall_frees_bytes, 10.0)

    def model_row(m) -> dict:
        """One voice model as the Setup step's picker shows it."""
        file = engine.model if m.key == engine.model_key else m.file
        return {"key": m.key, "name": m.name, "label": m.label, "oneLine": m.one_line, "sizeBytes": file.size, "licenseWho": m.license_who, "licenseUrl": m.license_url,
                "licenseNote": m.license_note, "licenseVersion": license_version_of(m.key), "clones": True, "needsWords": bool(m.needs_words), "needsGpuGb": round(m.vram_bytes / 1024**3, 1),
                "isNew": bool(m.new), "retired": bool(m.retired), "warning": m.warning, "builtWith": m.built_with}

    def stt_devices() -> list:
        """Every Courier device, with what it says about speech to text (nothing from one too old to run it: `hasStt` false)."""
        out = []
        for r in courier_pcs():
            rep = r.report or {}
            out.append({"id": r.id, "name": r.label, "online": r.online is not False and r.client is not None, "gpu": r.gpu, "heard": bool(rep),
                        "hasStt": stt_remote.has_support(rep) or not rep, "stt": rep.get("stt"), "job": stt_jobs.get(r.id)})
        return out

    @disk_reads.for_status
    def stt_card() -> dict:
        here, xai, iw = stt_here.status(), stt.status(), stt_inworld.status()
        choice = "xai" if stt.enabled() else ("inworld" if stt_inworld.enabled() else ("local" if here["local"] else "off"))
        latest = min((x for x in (xai["last"], iw["last"], here["last"]) if x), key=lambda x: x["ago"], default=None)          # the most recent request of any kind
        return {**xai, "last": latest, "address": stt_address(main_port()), "choice": choice, "here": here, "hasInworldKey": iw["hasKey"],
                "location": stt_where(), "devices": stt_devices(), "thisJob": stt_jobs.get("this")}

    stt_jobs: dict = {}            # device -> the model an install there will switch to when it finishes ("Install" in a device block)

    async def stt_stop_on(pc: str) -> None:
        if pc != "this" and stt_mgr is not None:
            courier_restarts.note_stopped(remotes, pc, "stt")
            try:
                await stt_mgr.act(pc, "stop")
            except Exception as e:
                logger.info(f"Speech to text: couldn't stop it on {pc} ({getattr(e, 'message', e.__class__.__name__)})")

    async def stt_move(pc: str, key: str) -> None:
        """Speech to text runs `key` on `pc` from now on, and nowhere else (one device at a time, as Decisions). Raises when that device says no: nothing changed then."""
        old = stt_where()
        if pc != "this":
            if stt_mgr is None:
                raise local_models.LocalModelError(400, "Device was removed · That device is no longer in your list.")
            await stt_mgr.act(pc, "use", key)
        cfg = load_cfg()
        cfg[STT_LOCATION_KEY] = pc
        cfg[stt_local.CONFIG_KEY] = key
        cfg.pop(STT_CONFIG_KEY, None)
        cfg.pop(STT_INWORLD_KEY, None)
        save_cfg(cfg)
        await stt_here.settle()                     # this device starts it, or stops it when another device took it
        if old != pc:
            await stt_stop_on(old)

    async def stt_install_then_use(pc: str, key: str) -> None:
        try:
            if pc == "this":
                job = stt_here.jobs.get(key)
                if job and job.task:
                    try:
                        await asyncio.shield(job.task)
                    except BaseException:
                        pass
                ok = bool(job and job.state == "done")
            else:
                ok = await stt_mgr.wait_installed(pc, key)
            cfg = load_cfg()
            if ok and not cfg.get(STT_CONFIG_KEY) and not cfg.get(STT_INWORLD_KEY):          # (a cloud choice made while it downloaded wins)
                await stt_move(pc, key)
        except Exception as e:
            logger.warning(f"Speech to text: switching to {pc} after the install failed ({getattr(e, 'message', e.__class__.__name__)})")
        finally:
            if stt_jobs.get(pc) == key:
                stt_jobs.pop(pc, None)

    def stt_pc(data: dict) -> str:
        pc = str(data.get("pc") or "this")
        if pc != "this" and (stt_mgr is None or not any(r.id == pc for r in courier_pcs())):
            raise local_models.LocalModelError(404, "Device was removed · That device is no longer in your list.")
        return pc

    def stt_err(e) -> JSONResponse:
        return JSONResponse({"detail": getattr(e, "message", None) or str(e)}, status_code=getattr(e, "status", 502) or 502)

    def cloud_card() -> dict:
        last = cloud.last_line
        cfg = load_cfg()
        return {"on": cfg.get(CLOUD_KEY) == "inworld", "confirmed": bool(cfg.get(CONFIRM_KEY)) or cfg.get(CLOUD_KEY) == "inworld", "hasKey": bool((inworld_key() or "").strip()), "problem": cloud.problem or cloud.copy_problem, "full": cloud.full, "askAhead": covering.ask_ahead(),
                "last": {"ago": max(0.0, cloud.clock() - last["at"]), "took": last["took"], "ok": last["ok"]} if last else None}

    @app.post("/config/voice/inworld")
    async def voice_inworld_set(request: Request):
        """{"on": true|false, "confirm": true}: lines are made by Inworld's voice (true, needs the Inworld key saved on the Providers tab) or by the voice chosen above (false).
        "confirm": true records the player's one-time yes to sending lines and voice samples to Inworld (the page asks first; it is remembered, never asked twice)."""
        data = await body_of(request)
        cfg = load_cfg()
        if data.get("aheadAsked") is True:          # "Cancel" on the question asked once more: nothing else changes
            cfg[AHEAD_ASKED_KEY] = True
            save_cfg(cfg)
            return cloud_card()
        if data.get("confirm") is True and data.get("words") == 2:          # the box itself, with the words that cover copying ahead (a remembered yes sends no `words`)
            cfg[AHEAD_KEY] = True
        if "on" not in data and data.get("confirm") is True:          # the yes alone (Routing, adding Inworld as a backup): who makes the lines stays as it was
            cfg[CONFIRM_KEY] = True
        elif data.get("on") is True:
            if not (inworld_key() or "").strip():
                return JSONResponse({"detail": "Add your Inworld key in the Providers tab first."}, status_code=400)
            cfg[CLOUD_KEY] = "inworld"
            if data.get("confirm") is True:
                cfg[CONFIRM_KEY] = True
        else:
            cfg.pop(CLOUD_KEY, None)
        save_cfg(cfg)
        if CLOUD_KEY not in cfg:
            streaming.left_cloud()
        return cloud_card()

    def set_cloud(on: bool) -> None:
        """Quick Switch, a saved setup and Undo: Inworld's voice for every line (True) or the device voice (False). It is never turned on before the player has said yes
        to sending voice samples to Inworld (the page asks, and saves the yes through the route above)."""
        cfg = load_cfg()
        was = cfg.get(CLOUD_KEY) == "inworld"
        if was:
            cfg[CONFIRM_KEY] = True          # (a voice that is on counts as the yes: kept when it is turned off)
        if on:
            if not (inworld_key() or "").strip():
                raise VoiceEngineError(400, voice_inworld_cloud.NO_KEY)
            if not cfg.get(CONFIRM_KEY):
                raise VoiceEngineError(409, INWORLD_NOT_ALLOWED)
            cfg[CLOUD_KEY] = "inworld"
        else:
            cfg.pop(CLOUD_KEY, None)
        save_cfg(cfg)
        if was and not on:
            streaming.left_cloud()

    @app.get("/config/voice/inworld/voices")
    async def voice_inworld_voices():
        """What the saved Inworld key can see (one read of the voice list; nothing is made or changed): {ok, count, names, error}."""
        return await cloud.voices()

    @app.post("/config/voice/stt")
    async def voice_stt(request: Request):
        """The Speech to text choice: {"choice": "off" | "xai" | "inworld" | "local", "model": key} (a local choice names its model; none given = the one chosen before, else Qwen3-ASR).
        The old {"on": true|false} still means xAI on or off. xAI needs the key saved on the Providers tab. Only one of the two is ever on."""
        data = await body_of(request)
        choice = data.get("choice") or ("xai" if data.get("on") is True else "off")
        cfg = load_cfg()
        if choice == "xai":
            if not xai_key():
                return JSONResponse({"detail": "Add your xAI key in the Providers tab first."}, status_code=400)
            cfg[STT_CONFIG_KEY] = True
            cfg.pop(stt_local.CONFIG_KEY, None)
            cfg.pop(STT_INWORLD_KEY, None)
        elif choice == "inworld":
            if not inworld_key():
                return JSONResponse({"detail": "Add your Inworld key in the Providers tab first."}, status_code=400)
            cfg[STT_INWORLD_KEY] = True
            cfg.pop(stt_local.CONFIG_KEY, None)
            cfg.pop(STT_CONFIG_KEY, None)
        elif choice == "local":
            key = str(data.get("model") or cfg.get(stt_local.CONFIG_KEY) or "qwen3asr")
            if key not in stt_local.MODELS:
                return JSONResponse({"detail": "Unknown model · MultiProxy doesn't recognize that model."}, status_code=400)
            try:
                pc = stt_pc({"pc": data.get("pc") or stt_where()})
                if pc != "this" or stt_where() != "this":          # on another device, or back from one: that device starts it first, then the old one stops
                    await stt_move(pc, key)
                    return stt_card()
            except Exception as e:
                return stt_err(e)
            cfg[stt_local.CONFIG_KEY] = key
            cfg.pop(STT_CONFIG_KEY, None)
            cfg.pop(STT_INWORLD_KEY, None)
        elif choice == "off":
            cfg.pop(STT_CONFIG_KEY, None)
            cfg.pop(STT_INWORLD_KEY, None)
            cfg.pop(stt_local.CONFIG_KEY, None)
        else:
            return JSONResponse({"detail": "Unknown choice · MultiProxy doesn't recognize that choice."}, status_code=400)
        save_cfg(cfg)
        if choice != "local" and stt_where() != "this":
            asyncio.ensure_future(stt_stop_on(stt_where()))          # turned off (or a cloud chosen): the device that ran it stops it too
        asyncio.ensure_future(stt_here.settle())          # the chosen installed model starts (and anything else stops); the card shows it loading
        return stt_card()

    @app.post("/config/voice/stt/install")
    async def voice_stt_install(request: Request):
        """{"model", "pc"}: install that model on that device (this one when no pc is given); when it is done, speech to text runs it there ("Install" in a device block)."""
        data = await body_of(request)
        key = str(data.get("model") or "")
        try:
            pc = stt_pc(data)
            if key not in stt_local.MODELS:
                raise local_models.LocalModelError(400, "Unknown model · MultiProxy doesn't recognize that model.")
            if pc == "this":
                stt_here.start_install(key)
            else:
                await stt_mgr.act(pc, "install", key)
        except Exception as e:
            return stt_err(e)
        if data.get("use", True) is not False:
            stt_jobs[pc] = key
            asyncio.ensure_future(stt_install_then_use(pc, key))
        return stt_card()

    @app.post("/config/voice/stt/cancel")
    async def voice_stt_cancel(request: Request):
        data = await body_of(request)
        key = str(data.get("model") or "")
        try:
            pc = stt_pc(data)
            stt_jobs.pop(pc, None)
            if pc == "this":
                stt_here.cancel_install(key)
            else:
                await stt_mgr.act(pc, "cancel", key)
        except Exception as e:
            return stt_err(e)
        return stt_card()

    @app.post("/config/voice/stt/uninstall")
    async def voice_stt_uninstall(request: Request):
        data = await body_of(request)
        try:
            pc = stt_pc(data)
            if pc == "this":
                await stt_here.uninstall(str(data.get("model") or ""))
            else:
                await stt_mgr.act(pc, "uninstall", str(data.get("model") or ""))
        except Exception as e:
            return stt_err(e)
        return stt_card()

    @app.post("/config/voice/stt/act")
    async def voice_stt_act(request: Request):
        """{"pc", "action": "restart" | "stop"}: Restart the device that runs it, or shut down one that still runs it but isn't in use."""
        data = await body_of(request)
        action = str(data.get("action") or "")
        try:
            pc = stt_pc(data)
            if action not in ("restart", "stop"):
                raise local_models.LocalModelError(400, "Unknown action")
            if pc == "this":
                await stt_here.stop()
                if action == "restart":
                    await stt_here.settle()
            else:
                if action == "stop":
                    courier_restarts.note_stopped(remotes, pc, "stt")
                await stt_mgr.act(pc, action)
        except Exception as e:
            return stt_err(e)
        return stt_card()

    @app.get("/config/voice/stt/fit")
    async def voice_stt_fit(pc: str = "this", model: str = "qwen3asr"):
        """Does that model fit on that device, next to what already runs there: {verdict: ok | warn | refuse, reasons, warnings}."""
        try:
            pc = stt_pc({"pc": pc})
            return await asyncio.to_thread(stt_here.fit, model) if pc == "this" else await stt_mgr.fit(pc, model)
        except Exception as e:
            return stt_err(e)

    @app.get("/config/voice/stt/log")
    async def voice_stt_log(pc: str = "this"):
        try:
            pc = stt_pc({"pc": pc})
            return {"log": stt_here.log_tail() if pc == "this" else await stt_mgr.log_text(pc)}
        except Exception as e:
            return stt_err(e)

    @app.post("/config/voice/streaming")
    async def voice_streaming(request: Request):
        """The choice "Standard voice" or "Streaming voice": {"on": true|false}. The voice restarts by itself (the switch's status dot says so until it is done). Answers the card's data."""
        data = await body_of(request)
        if not isinstance(data.get("on"), bool):
            return JSONResponse({"detail": "Unknown choice · MultiProxy doesn't recognize that choice."}, status_code=400)
        try:
            return await streaming.choose(data["on"])
        except VoiceEngineError as e:
            return err(e)

    def own_voice_rows(pcs: list) -> list:
        """The players' own voices as entries of each device's "Voice on this device" list (`device`: the only row that offers it)."""
        cfg = load_cfg()
        sources = cfg.get("voice_own_sources") if isinstance(cfg.get("voice_own_sources"), dict) else {}
        out = []
        for device, rows in [("this", engine.profile_rows())] + [(p["id"], (p["voice"] or p["lastKnown"] or {}).get("profiles") or []) for p in pcs]:
            for x in rows:
                key = str(x.get("key") or "")
                if not key.startswith(voice_engine.PROFILE_PREFIX):
                    continue
                name = voice_profile.plain_text(x.get("name"))
                mine = x if device == "this" else sources.get(f"{device}|{x.get('file')}") or {}
                deps = mine.get("deps") or {}
                if device == "this":
                    deps = {d["id"]: d["path"] for d in deps or []}
                out.append({"key": key, "name": name, "label": f"{name} (yours)", "custom": True, "device": device, "oneLine": "", "sizeBytes": 0, "licenseWho": "", "licenseUrl": "",
                            "licenseNote": "", "licenseVersion": "", "needsGpuGb": 0, "isNew": False, "retired": False, "warning": "",
                            "profile": {**{k: x.get(k) for k in ("file", "clone", "transcript", "moods", "settings")}, "path": mine.get("path") or "", "deps": deps}})
        return out

    @app.get("/config/voice/overview")
    async def voice_overview():
        """Everything the Voice tab shows, in one cheap read (no hardware probing: `/config/voice/fit` and `/config/voice/pc` do that, on demand)."""
        with disk_reads.status():
            here_installed = engine.installed()
        if here_installed:
            await frees.ensure()
        await card.ensure()        # (the card read starts a program, 190-880 ms every 30 s: on a worker thread, kept 30 s; see decision_wiring)
        pcs = []
        last_known = note_last_known()
        for r in courier_pcs():
            rep = r.report or {}
            mem = (rep.get("pc_memory") or {}).get("total_mb")
            pcs.append({"id": r.id, "name": r.label, "online": r.online is not False, "gpu": r.gpu, "ramGb": round(mem / 1024, 1) if mem else None,
                        "voice": rep.get("voice"), "lastKnown": last_known.get(r.id), "hasVoice": "voice" in rep or (not rep and (r.id in last_known or r.online is False)),          # (no report at all from a device that is off says nothing about its voice: never "older Courier")
                         "supportedModels": other_pcs.courier_voice_models(rep), "takesSupported": voice_remote.takes_supported(rep) if r.online is not False else None, "courierOlder": other_pcs.courier_is_older(rep), "licenseOk": remote.license_ok(r.id, engine.model_key) if remote else False,
                        "licenses": {k: (remote.license_ok(r.id, k) if remote else False) for k in VOICE_MODELS}, "autostart": pc_autostart(r.id),
                        "job": remote.jobs[r.id].to_json() if remote and r.id in remote.jobs else None, "ownSend": own_sender.job_json(r.id) if own_sender else None})
        with disk_reads.status():          # (what follows reads the voice folders: a busy drive must not hold the server)
            cfg = load_cfg()
            status = service.status()
            vm = engine.vmodel
            pm = voice_emotions.people_and_moods(engine, lambda: service.speakers)
            mine = own_voice_rows(pcs)
            for p in pcs:
                p["licenses"].update({r["key"]: True for r in mine})
            return {"emotionStrength": engine.emotion_strength, "volume": engine.volume_setting(), "emotionPeople": pm["people"], "moodWords": engine.mood_words, "recentNames": pm["recentNames"], "stt": stt_card(), "streaming": (streaming.sync(), streaming.card())[1], "inworld": cloud_card(), "backups": {"has": covering.backups.has(), "cover": covering.cover(), "chain": covering.backups.chain()}, "status": status, "location": location(), "pcs": pcs,"thisPc": {**this_pc_card(), "licenseOk": this_license_ok(), "license": this_license(),
                                                                                     "licenses": {**{k: this_license_ok(k) for k in VOICE_MODELS}, **{r["key"]: True for r in mine}},
                                                                                     "installedModels": engine.installed_models(), "autostart": bool(cfg.get("voice_autostart"))},
                    "model": vm.key, "models": [model_row(m) for m in engine.catalog.values() if not m.custom] + mine,
                    "thisEngine": status if location() == "this" else engine.status(),
                    "carried": last_carry.pop("v", None), "address": endpoint_address(main_port()), "licenseUrl": vm.license_url, "licenseVersion": license_version_of(vm.key),
                    "modelBytes": engine.model.size + engine._companion_size(), "downloads": store.listing(), "tagsSwitchedOn": bool(cfg.get("voice_tags_switched_on")),
                    "uninstallFreesBytes": frees.get() if engine.installed() else 0, "voiceFolder": str(voice_folder()), "downloadsFolder": str(store.folder),
                    "moveOffer": ({"to": str(plan()["target"])} if plan()["offer"] and not cfg.get("voice_downloads_move_declined") else None)}

    @app.post("/config/voice/open-folder")
    async def voice_open_folder():
        """Show the folder the engine lives in (for adding it to antivirus's allowed list)."""
        folder = engine.folder
        if open_folder is None or not folder.is_dir():
            return JSONResponse({"detail": "Folder not found · That folder isn't there yet."}, status_code=404)
        try:
            open_folder(str(folder))
        except Exception as e:
            return JSONResponse({"detail": getattr(e, "detail", None) or "Couldn't open folder · MultiProxy couldn't open that folder."}, status_code=500)
        return {"status": "opened"}

    # ---- your own voice clips (voice_clips.py): they live on the device that runs Higgs; from here they are reached on that device through the Courier ------------
    def clips_pc() -> str:
        return location()

    last_carry: dict = {}     # the install's own move (nobody is waiting for its answer): the Voice tab reads it once, from the overview

    async def carry_clips(source: str, target: str, record: bool = False):
        """Higgs moved from `source` to `target`: copy the clips across. (count, plain reason or ""). `record`: keep the result for the overview."""
        if source == target or remote is None:
            return 0, ""
        try:
            n = await remote.carry_clips(source, target)
            if record:
                last_carry["v"] = {"pc": target, "count": n, "error": ""}
            if n:
                logger.info(f"Voice clips: {n} copied to {'this device' if target == 'this' else target}")
            return n, ""
        except Exception as e:
            logger.warning(f"Voice clips couldn't be copied to {target}: {getattr(e, 'message', e.__class__.__name__)}")
            say = f"Clips weren't copied · Couldn't copy voice clips to {'this device' if target == 'this' else target} ({getattr(e, 'message', "it didn't answer")})."
            if record:
                last_carry["v"] = {"pc": target, "count": 0, "error": say}
            return 0, say

    @app.get("/config/voice/clips")
    async def voice_clips_list():
        """{pc, onThisPc, formats, folder, clips: [{voice, source: "yours"|"skyrimnet", file, seconds, supported, hasSkyrimNet}]} for the device Higgs runs on."""
        pc = clips_pc()
        try:
            clips = clips_cache.local_rows(engine) if pc == "this" else await need_remote().clips_list(pc)
        except Exception as e:
            return pc_error(e)
        try:
            who = npc_of_voice() or {}
        except Exception:
            who = {}
        if who:          # (the list may be a cached one: rows are copied, never changed)
            clips = [{**r, "npc": who[str(r.get("voice") or "").lower()]} if str(r.get("voice") or "").lower() in who else r for r in clips]
        return {"pc": pc, "onThisPc": pc == "this", "formats": FORMATS_SAY, "folder": str(engine.clips_dir) if pc == "this" else None, "clips": clips}

    @app.post("/config/voice/clips/pick")
    async def voice_clips_pick():
        """The native "choose a sound file" window (on this device, in front of everything). {path} or {path: null} when cancelled / no screen."""
        if pick_file is None:
            return {"path": None}
        return {"path": await asyncio.to_thread(pick_file, "Choose a voice clip", [("WAV sound files", "*.wav"), ("All files", "*.*")])}

    @app.post("/config/voice/clips/add")
    async def voice_clips_add(request: Request):
        """Use a clip for a voice: {"voice": "femalenord", "path": "<a file on this device>"} (or "dataB64"). The old clip of the player's, if any, is moved aside."""
        data = await request.json()
        voice = str(data.get("voice") or "").strip()
        if not voice_key(voice):
            return JSONResponse({"detail": "Voice needed · Choose which voice this clip is for."}, status_code=400)
        blob = None
        if data.get("dataB64"):
            import base64
            try:
                blob = base64.b64decode(str(data["dataB64"]), validate=True)
            except Exception:
                return JSONResponse({"detail": "Couldn't read clip · MultiProxy couldn't read that voice clip."}, status_code=400)
        else:
            path = Path(str(data.get("path") or ""))
            if not path.is_file():
                return JSONResponse({"detail": "File not found · That file isn't there."}, status_code=400)
            if path.suffix.lower() not in SOUND_EXTENSIONS:
                return JSONResponse({"detail": BAD_CLIP}, status_code=400)
            if path.stat().st_size > CLIP_MAX_BYTES:
                return JSONResponse({"detail": "Clip too large · That clip is too big. A short, clear recording is plenty."}, status_code=400)
            blob = await asyncio.to_thread(path.read_bytes)
        pc = clips_pc()
        words = str(data["words"]) if data.get("words") is not None else None          # the words spoken in the clip (the Qwen3-TTS voice needs them)
        try:
            if pc != "this" and covering.backups.has():
                row = await covering.keep(pc, voice, lambda: engine.clips.add(voice, blob, words), lambda: need_remote().clips_add(pc, voice, blob, "yours", words))
            else:
                row = engine.clips.add(voice, blob, words) if pc == "this" else await need_remote().clips_add(pc, voice, blob, "yours", words)
        except (VoiceEngineError, ClipFormatError) as e:
            return err(e)
        except Exception as e:
            return pc_error(e)
        service.clip_changed(voice)          # (here or on another device: what was made ready with the old clip or words goes)
        return {"clip": row, "pc": pc}

    @app.post("/config/voice/clips/words")
    async def voice_clips_words(request: Request):
        """Change the words spoken in a voice's clip, without choosing a file: {"voice": "femalenord", "words": "..."}. Typed words always win over the ones the voice worked out."""
        data = await request.json()
        voice, pc = str(data.get("voice") or "").strip(), clips_pc()
        if not voice_key(voice):
            return JSONResponse({"detail": "Voice needed · Choose which voice this clip is for."}, status_code=400)
        words = str(data.get("words") or "")
        try:
            if pc != "this" and covering.backups.has():
                row = await covering.keep(pc, voice, lambda: engine.clips.set_words_row(voice, words), lambda: need_remote().clips_words(pc, voice, words))
            else:
                row = engine.clips.set_words_row(voice, words) if pc == "this" else await need_remote().clips_words(pc, voice, words)
        except Exception as e:
            return pc_error(e)
        service.words_typed(voice, row)
        service.clip_changed(voice)
        return {"clip": row, "pc": pc}

    @app.post("/config/voice/clips/remove")
    async def voice_clips_remove(request: Request):
        """Back to SkyrimNet's clip for that voice: {"voice": "femalenord"}. The player's clip is moved to the replaced folder, not deleted."""
        data = await request.json()
        pc, voice = clips_pc(), str(data.get("voice") or "")
        try:
            if pc != "this" and covering.backups.has():
                out = {"removed": await covering.keep(pc, voice, lambda: engine.clips.remove(voice), lambda: need_remote().clips_remove(pc, voice))}
            else:
                out = {"removed": engine.clips.remove(voice)} if pc == "this" else await need_remote().clips_remove(pc, voice)
        except Exception as e:
            return pc_error(e)
        service.clip_changed(voice)
        return {**out, "pc": pc}

    @app.get("/config/voice/clips/audio")
    async def voice_clips_audio(voice: str = "", which: str = ""):
        """One clip's sound (`which`: "yours" or "skyrimnet"; empty is the one in use), for the Play button."""
        pc = clips_pc()
        try:
            wav = engine.clips.audio(voice, which) if pc == "this" else await need_remote().clips_audio(pc, voice, which)
        except Exception as e:
            return pc_error(e)
        if not wav:
            return JSONResponse({"detail": "No sample clip · That voice doesn't have a sample clip."}, status_code=404)
        return Response(content=wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    # ---- the Test button: one short line, made the way SkyrimNet's lines are, played in the page --------------------------------------------------------
    @app.post("/config/voice/test")
    async def voice_test(request: Request):
        """{"voice": "<a clip>", "pc": "this" | "<device>"} (both optional). The sound of one short line made with the installed voice, on the device it runs on (a Courier relays it
        like any line), using the player's own clip (the one asked for, else the first), else the first clip SkyrimNet sent. With no clip at all: `{"needsClip": true, "detail": ...}`
        and nothing is made. "pc": a device that is not the one speaking (its row's Test); a device with no clips gets a copy of them first."""
        data = await body_of(request)
        asked = str(data.get("pc") or "")
        other = None
        if asked:
            match = "this" if asked == "this" else next((r.id for r in courier_pcs() if r.id.lower() == asked.lower()), None)
            if match is None:
                return JSONResponse({"detail": "Courier not installed · Install MultiProxy Courier on that device first."}, status_code=404)
            asked = match
            if routed.cloud_on() or asked != location():
                other = covering.engine_of(asked)
        st = (other or service).status()
        if not st.get("ready"):
            why = other.not_ready_message() if other is not None and asked != "this" else None if other is not None else routed.not_ready_message()
            return JSONResponse({"detail": why or "Voice not running · The voice isn't running right now."}, status_code=409)
        pc = asked if other is not None else clips_pc()

        async def listed(fresh: bool = False) -> list:
            return clips_cache.local_rows(engine) if pc == "this" else await need_remote().clips_list(pc, fresh)
        try:
            rows = await listed()
            if other is not None and pc != location() and not any(r.get("supported") for r in rows):
                await carry_clips(location(), pc)
                rows = await listed(True)
        except Exception as e:
            return pc_error(e)
        usable = [r for r in rows if r.get("supported")]
        mine = [r for r in usable if r.get("source") == "yours"]
        kept = [r for r in usable if r.get("source") == "skyrimnet"]
        want = str(data.get("voice") or "")
        pick = next((r for r in mine if r.get("voice") == want), None) or (mine[0] if mine else (kept[0] if kept else None))
        if pick is None:
            return {"needsClip": True, "detail": TEST_NEEDS_CLIP}
        try:
            wav = await service.speak_test(TEST_LINE, str(pick.get("voice") or ""), engine=other)
        except VoiceEngineError as e:
            status = e.status if isinstance(e.status, int) and 400 <= e.status < 600 else 502
            return JSONResponse({"detail": plain_test_failure(e.message)}, status_code=status)
        except Exception as e:
            logger.warning(f"The voice test line failed: {e.__class__.__name__}")
            return JSONResponse({"detail": TEST_FAILED}, status_code=502)
        return Response(content=wav, media_type="audio/wav", headers={"Cache-Control": "no-store", "X-Voice-Clip": quote(str(pick.get("voice") or ""))})

    @app.post("/config/voice/clips/open-folder")
    async def voice_clips_open_folder():
        """Show the clips folder (on this device, when Higgs runs here)."""
        if clips_pc() != "this":
            return JSONResponse({"detail": f"The clips folder is on {clips_pc()}. Click Add a clip… to send one there."}, status_code=400)
        if open_folder is None:
            return JSONResponse({"detail": "Couldn't open folder · MultiProxy couldn't open that folder."}, status_code=500)
        engine.clips_dir.mkdir(parents=True, exist_ok=True)
        try:
            open_folder(str(engine.clips_dir))
        except Exception as e:
            return JSONResponse({"detail": getattr(e, "detail", None) or "Couldn't open folder · MultiProxy couldn't open that folder."}, status_code=500)
        return {"status": "opened"}

    # ---- where Higgs runs, and Higgs on another device (voice_remote.py) --------------------------------------------------------------------
    def courier_pcs() -> list:
        return [r for r in (remotes.all() if remotes is not None else []) if r.kind == "courier"]

    LAST_KNOWN_KEY = "voice_last_known"

    def note_last_known() -> dict:
        """The voice each other device last said it had (which model, which are installed, its state), kept in MultiProxy's own settings so a device that is off or still starting shows
        THAT voice, never a default. Updated only from a device that answered; a device that was removed is forgotten. Nothing else about the device is kept (no keys, no clips)."""
        def shape(rep: dict) -> Optional[dict]:
            v = rep.get("voice")
            if not isinstance(v, dict) or not v.get("model"):
                return None
            out = {"model": str(v["model"]), "installedModels": [str(x) for x in (v.get("installedModels") or [])], "installed": bool(v.get("installed"))}
            if v.get("profiles"):          # (the names and rules of the player's own voices there, so a device that is off still shows them)
                out["profiles"] = [{k: x.get(k) for k in ("key", "name", "file", "clone", "transcript", "moods", "needsClip")} for x in v["profiles"] if isinstance(x, dict)]
            return out
        return other_pcs.remember_last_known(load_cfg, save_cfg, LAST_KNOWN_KEY, courier_pcs(), shape, keep_all=remotes is None)          # (shared with the decision model: other_pcs.py)

    def need_remote() -> VoiceRemote:
        if remote is None:
            raise VoiceEngineError(404, "Other devices unavailable · Other devices aren't available here.")
        return remote

    async def enroll_where_it_runs(key: str, data: bytes, words: str) -> bool:
        """A voice SkyrimNet registers (`POST /v1/audio/voices`) is kept on the device the voice runs on: here, or sent to that Courier device with its words. A new
        sound under the same name replaces the clip and words kept there (Courier 40, `replace`: before it, the first SkyrimNet clip stayed and the voice kept its old
        sound, 2026-12-04). A Courier before 40 answers without "replaced": it keeps its first clip, and the words go the old way.
        True when SkyrimNet sent no words and the ones remembered for this sound went with it (voice_service.WordsMemory)."""
        pc = location()
        restored = False
        in_cloud = routed.cloud_on()

        def keep_here() -> None:
            engine.clips.enroll(key, data, words)
            if not words:
                service.restore_words(engine.clips, key, data)
        if pc == "this":
            engine.clips.enroll(key, data, words)
            return not words and service.restore_words(engine.clips, key, data)
        if in_cloud:
            keep_here()          # (Inworld copies a voice from the clip kept on this device; the device that last spoke gets it too, when it can)
        r = need_remote()
        if covering.files is not None:
            await covering.files.registering(pc, key)

        async def send() -> None:
            nonlocal restored
            out = await r.clips_add(pc, key, data, "skyrimnet", words or "", replace=True)
            if isinstance(out, dict) and out.get("replaced"):
                restored = not words and await service.restore_remote_words(r, pc, key, data)
                return
            if words:
                await r.clips_words(pc, key, words)
        if covering.backups.has():
            await covering.keep(pc, key, keep_here, send)
        elif in_cloud:
            try:
                await send()
            except Exception as e:          # that device is not speaking: its being away never refuses a voice Inworld can speak
                logger.info(f"The clip for {key} wasn't sent to {pc} ({e.__class__.__name__}).")
        else:
            await send()
        return restored

    service.enroll_hook = enroll_where_it_runs

    def pc_error(e: Exception):
        status = getattr(e, "status", 500)
        return JSONResponse({"detail": getattr(e, "message", str(e))}, status_code=status if isinstance(status, int) and 400 <= status < 600 else 500)

    @app.get("/config/voice/location")
    async def voice_location_get():
        """{location: "this" | <PC>, pcs: [{id, online, voice}]}: where Higgs runs now, and which of the other devices could run it."""
        return {"location": location(), "pcs": [{"id": r.id, "online": r.online is not False, "voice": (r.report or {}).get("voice")} for r in courier_pcs()],
                "status": service.status()}

    @app.post("/config/voice/location")
    async def voice_location_set(request: Request):
        """Move Higgs to another device (or back): {"pc": "this"} or {"pc": "<nickname>"}. SkyrimNet's Endpoint doesn't change."""
        data = await request.json()
        pc = str(data.get("pc") or "this").strip()
        if pc.lower() != "this":
            match = next((r for r in courier_pcs() if r.id.lower() == pc.lower()), None)
            if match is None:
                return JSONResponse({"detail": "Courier not installed · Install MultiProxy Courier on that device first."}, status_code=404)
            pc = match.id
        came_from = location()
        was_running = running_on(came_from)          # read before anything changes: a voice that was running keeps running on the new device
        cfg = load_cfg()
        if pc.lower() == "this":
            cfg.pop("voice_location", None)
        else:
            cfg["voice_location"] = pc
        save_cfg(cfg)
        if came_from != "this" and location().lower() != str(came_from).lower():
            courier_restarts.note_stopped(remotes, came_from, "voice")          # (moved away: not brought back there by an update under way)
        if pc.lower() != "this" and pc in covering.extra():          # a backup became the first place: it is not listed twice
            cfg = load_cfg()
            rest = [p for p in covering.extra() if p != pc]
            cfg["voice_backups"] = rest
            if not rest:
                cfg.pop("voice_backups")
            save_cfg(cfg)
        carried, carry_error = await carry_clips(came_from, location())          # the clips go along (copied; the old device keeps its own)
        warn = await covering.moved(came_from, location()) if location().lower() != str(came_from).lower() else ""          # the device it left stops once this one speaks
        if location() == "this" and came_from != "this" and engine.installed():
            asyncio.ensure_future(autostart_here())
        elif location() != "this" and was_running and location().lower() != str(came_from).lower():
            asyncio.ensure_future(start_after_move(location()))
        return {"location": location(), "status": service.status(), "clipsCarried": carried, "clipsError": carry_error, "moveWarning": warn}

    @app.get("/config/voice/pc")
    async def voice_pc(id: str = "", model: str = DEFAULT_VOICE_MODEL):
        try:
            return await need_remote().describe(id, model or DEFAULT_VOICE_MODEL)
        except Exception as e:
            return pc_error(e)

    @app.post("/config/voice/pc/license")
    async def voice_pc_license(request: Request):
        """The player accepted a voice model's license for that device: {"id": "<device>", "model": "higgs" (default) | "qwen3tts" | "voxcpm2" | "mossnano" | "chatterbox" | "breeze"}."""
        data = await request.json()
        try:
            return await need_remote().accept_license(str(data.get("id", "")), str(data.get("model") or DEFAULT_VOICE_MODEL))
        except Exception as e:
            return pc_error(e)

    @app.post("/config/voice/pc/install")
    async def voice_pc_install(request: Request):
        """Install a voice model on that device: {"id": "<device>", "source": "gaming-pc" (default) | "that-pc", "model": "higgs" (default) | "qwen3tts" | "voxcpm2" | "mossnano" | "chatterbox" | "breeze"}."""
        data = await request.json()
        model = str(data.get("model") or DEFAULT_VOICE_MODEL)
        try:
            rem = need_remote()
            if this_license_ok(model):
                await rem.ensure_license(str(data.get("id", "")), model)        # asked once per model: what was accepted on this device covers the other devices (a newer license asks again); the device is asked what it really holds, so a lost record is sent again
            job = rem.start_install(str(data.get("id", "")), str(data.get("source") or "gaming-pc"), model)
            when_installed(job, job.pc)
            return job.to_json()
        except Exception as e:
            return pc_error(e)

    @app.post("/config/voice/redownload")
    async def voice_redownload(request: Request):
        """"Download it again" after a file failed its check: forget that kept file, then install again (it is fetched fresh, then carried on).
        {"pc": "this" | "<PC>", "file": "<file name>"}."""
        data = await request.json()
        pc, name = str(data.get("pc") or "this"), str(data.get("file") or "")
        known = {f.name for b in engine.builds.values() for f in b.files} | {engine.model.name} | {f.name for m in engine.catalog.values() for f in m.model_files()} | {f.name for m in engine.catalog.values() for f in m.extra_files()}
        if name not in known:
            return JSONResponse({"detail": "That is not a voice file."}, status_code=400)
        model = engine.model_key
        if pc != "this" and remote is not None and pc in remote.jobs:          # the voice that device was getting, which need not be the one this device runs
            model = remote.jobs[pc].model
        if not (this_license_ok(model) or (pc != "this" and remote is not None and remote.license_ok(pc, model))):          # (accepted here, or for that device)
            return JSONResponse({"detail": license_first(engine.catalog[model])}, status_code=403)
        await asyncio.to_thread(store.discard, name)
        try:
            if pc == "this":
                job = engine.start_install()
                when_installed(job, "this")
                return service.status()
            rem = need_remote()
            await rem.ensure_license(pc, model)
            job = rem.start_install(pc, "gaming-pc", model)
            when_installed(job, job.pc)
            return job.to_json()
        except VoiceEngineError as e:
            return err(e)
        except Exception as e:
            return pc_error(e)

    @app.get("/config/voice/pc/job")
    async def voice_pc_job(id: str = ""):
        try:
            r = need_remote().remotes._courier(id)
        except Exception as e:
            return pc_error(e)
        job = remote.jobs.get(r.id)
        return job.to_json() if job else {"state": "none"}

    @app.post("/config/voice/pc/{action}")
    async def voice_pc_action(action: str, request: Request):
        """cancel | start | stop | restart | uninstall on that device: {"id": "<PC>"} (uninstall: {"alsoClips": true} to remove the player's clips too)."""
        data = await request.json()
        try:
            rem = need_remote()
            if action == "stop":
                stopped_pcs.add(str(data.get("id", "")))              # a deliberate Stop is respected until the player starts it again
                note_off(str(data.get("id", "")), True)
                courier_restarts.note_stopped(remotes, str(data.get("id", "")), "voice")
            elif action in ("start", "restart"):
                stopped_pcs.discard(str(data.get("id", "")))
                note_off(str(data.get("id", "")), False)
            if action == "cancel" and rem.cancel(str(data.get("id", ""))):
                return {"cancelled": True}
            return await rem.act(str(data.get("id", "")), action, data, answer_now=data.get("wait") is not True)          # ("wait": Hear emotions keeps its button until the voice is up)
        except Exception as e:
            return pc_error(e)

    @app.get("/config/voice/pc-take-fit")
    async def voice_pc_take_fit(id: str = "", take: str = ""):
        try:
            return await need_remote().take_fit(id, take)
        except Exception as e:
            return pc_error(e)

    @app.get("/config/voice/pc-log")
    async def voice_pc_log(id: str = ""):
        try:
            return {"log": await need_remote().engine_log(id)}
        except Exception as e:
            return pc_error(e)

    @app.get("/config/voice/pc-output")
    async def voice_pc_output(id: str = "", since: int = 0, limit: int = 200):
        try:
            return await need_remote().engine_output(id, since, limit)
        except Exception as e:
            if getattr(e, "status", None) == 404:
                return JSONResponse({"detail": "Courier needs update · Update MultiProxy Courier on that device with the newest download to view engine output."}, status_code=404)
            return pc_error(e)

    def held_by_switch() -> str:
        """The hover words when a "Start ... myself" switch is the one thing keeping the stopped voice from starting by itself, else "". The switch that applies is the one for
        where the voice runs; a voice that would not start anyway (its own autostart off, shut down by hand, not installed, failed) has another reason."""
        cfg = load_cfg()
        where = location()
        if str(where).lower() == "this":
            held = (manual_start.is_on(cfg) and bool(cfg.get("voice_autostart")) and engine.installed() and "this" not in shut_down_here
                    and getattr(engine, "state", "") == "stopped")
            return manual_start.WORDS["heldHere"] if held else ""
        r = next((x for x in courier_pcs() if x.id.lower() == str(where).lower()), None)
        v = ((r.report or {}).get("voice") or {}) if r else {}
        held = (r is not None and manual_start.other_is_on(cfg) and pc_autostart(r.id) and r.id not in stopped_pcs and r.online is not False
                and bool(v.get("installed")) and bool(v.get("licenseAccepted")) and v.get("state") == "stopped")
        return manual_start.WORDS["heldOther"] if held else ""

    # ---- speech to text starts with the Courier by itself, so each Courier is told whether it may (it keeps the answer for its next start) ----
    async def tell_stt_start(r) -> None:
        if r.kind != "courier" or r.client is None or not (r.report or {}).get("stt"):
            return
        try:
            await r.client.stt_post("by-hand" if manual_start.other_is_on(load_cfg()) else "by-itself", {}, timeout=10)
        except Exception:
            pass          # (an older Courier has no such route; an offline one is told when it comes back)

    async def tell_stt_start_all() -> None:
        await asyncio.gather(*(tell_stt_start(r) for r in courier_pcs() if r.online is not False))

    def stt_on_online(r) -> None:
        try:
            asyncio.get_running_loop().create_task(tell_stt_start(r))
        except RuntimeError:
            pass
    if remotes is not None:
        remotes.online_hooks.append(stt_on_online)

    covering = voice_backups_wiring.Wiring(load_cfg, save_cfg, settings_dir, engine, cloud, remote, routed, service, remotes, inworld_key, courier_pcs, logger,
                                           stopped_pcs, shut_down_here, pc_autostart, stop_here_after_move, autostart_here, start_after_move)
    async def stop_on_pc(pc: str, running: bool = False) -> None:
        """A device nothing uses stops its voice (it is not marked as stopped by hand, so adding it again starts it). `running`: known to be, whatever its last report says."""
        if not running and not running_on(pc):
            return
        courier_restarts.note_stopped(remotes, pc, "voice")
        try:
            await need_remote().act(pc, "stop", {})
        except Exception as e:
            logger.warning(f"The voice didn't stop on {pc}: {local_models.clean_text(getattr(e, 'message', e.__class__.__name__), 200)}")

    covering.stop_on = stop_on_pc
    covering.mount(app)

    handles = VoiceHandles(engine, service, store, remote, routed, autostart)
    handles.blocklist = blocklist
    if remotes is not None and remote is not None:
        remote.blocklist = devices
        devices.after_tell = remote.clips_cache.forget
    handles.backups = covering
    handles.held_by_switch = held_by_switch
    handles.tell_stt_start = tell_stt_start_all
    handles.streaming = streaming          # (Quick Test reads the choice and why it can't stream now; it never changes it)
    handles.license_ok = lambda: this_license_ok()
    handles.stt_local = stt_here
    handles.cloud = cloud
    handles.cloud_card = cloud_card
    handles.set_cloud = set_cloud
    covering.left_cloud = streaming.left_cloud
    return handles
