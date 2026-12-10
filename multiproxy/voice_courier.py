"""Higgs voice on a Courier device (2026-10-02): the Courier manages the voice engine on its own device, using the same engine manager the main device uses.

What the Courier device does here, all behind the pairing code and the home-network rule like everything else the Courier answers:

  * runs the engine manager (`voice_engine.VoiceEngine`: fit check, install, start, stop, restart, uninstall, status, log). The engine listens to
    THIS device only (a loopback port from 18950 to 18999); **no new port is opened**: the main device reaches it through the Courier's one door.
  * keeps the license record for the voice model and **refuses the model until the main device says the player accepted the license for this device**.
  * takes the voice files (engine build, model) **from the main device** ("download once, share at home"): the main device pushes them through the
    shared file transfer (`file_transfer.py`, kind `voice`); this module only decides where each file goes and refuses anything that isn't one of the
    pinned files (name, size and checksum all have to match what the engine manager knows). The player may instead choose "download it on that device".
  * relays a line: `speak` hands one line to the engine and streams the audio straight back, a piece at a time, never holding it whole in memory.

Nothing here knows about MultiProxy's web app; `courier.py` only wires the routes.
"""
import asyncio
import base64
import clips_cache
import json
import time
from pathlib import Path
from typing import Callable, Optional

from aiohttp import web

import courier_loglines
import file_transfer
import voice_own
from local_models import LocalModelError
from voice_downloads import DownloadStore, FileSpec, Source
import voice_volume
from voice_engine import (design_way, DEFAULT_VOICE_MODEL, ENGINE_VERSION, DIRECTIONS, LICENSE_VERSION, LINE_MOODS, EngineBusy, EngineRefusedBusy, EngineTokenLimit, VoiceEngine, VoiceEngineError, WORDS_HEADER,
                          WORDS_NOTE, clean_moods, gb)


def set_line_volume(body) -> "object":
    """Voice volume as the main device chose it for this line's voice (`volume`: {"on", "step"}), for this request only; a request without it uses this device's own. Returns the
    token to reset with (`LINE_VOLUME.reset`)."""
    sent = voice_volume.clean_setting((body or {}).get("volume")) if isinstance(body, dict) else None
    return voice_volume.LINE_VOLUME.set(sent)


def set_line_moods(body) -> "object":
    """The player's own mood words the main device sent with a line or a preview (`moods`), for this request only; a request without them uses this device's own. Returns the
    token to reset with (`LINE_MOODS.reset`). Anything that isn't a list of known moods is ignored."""
    moods = (body or {}).get("moods") if isinstance(body, dict) else None
    return LINE_MOODS.set(clean_moods(moods) if isinstance(moods, dict) else None)

LICENSE_REQUIRED = "License not synced yet · This device hasn't received your license acceptance. On your main device, press Next: Download again."
STABLE_STATES = ("ready", "stopped", "not_installed", "died", "error", "too_slow")
SAMPLE_MIN_WORDS, SAMPLE_MAX_WORDS = 10, 40          # a Hear emotions sample line (the main device checks the same limits; a Courier does not trust it)
SAMPLE_MAX_CLIP = 2 * 1024 * 1024                    # the made-up reference voice sent with a sample (the two that ship are about 0.5 MB each)
SAMPLE_MAX_WORDS_CHARS = 2000                        # the words that clip says
SAMPLE_MAX_BODY = 4 * 1024 * 1024                    # the whole request, base64 included
DESIGN_MAX_DESCRIPTION = 1000                        # a voice made from a written description (NPC voices): the description, the line to say, the whole request
DESIGN_MAX_SENTENCE = 1000
DESIGN_MAX_BODY = 64 * 1024
STATUS_CACHE_SECONDS = 3.0           # the engine's status asks the graphics card for its memory use: not on every report


class NotCopiedYet(Source):
    """"Use what the main device sent": never fetches anything itself, so an install that is missing a file says so instead of going to the internet."""

    async def fetch(self, spec: FileSpec, dest: Path, on_bytes: Callable[[int], None]) -> None:
        raise LocalModelError(409, f"File not copied yet · `{spec.name}` isn't on this device yet. Start the install from your main device.")


def _error_body(kind: str, message: str) -> dict:
    return {"error": {"type": kind, "message": message}}


def license_mismatch_text(sent: str, mine: str) -> str:
    """This Courier was sent a license version it does not know. A newer one than its own means this Courier is the older one (update it here); an older one than its
    own means the main device is (update MultiProxy there). Anything that cannot be compared points at this Courier: it is the one that said no."""
    try:
        if int(sent) < int(mine):
            return "MultiProxy needs update · MultiProxy on your main device needs to be updated."
    except (TypeError, ValueError):
        pass
    return "Courier needs update · The Courier on this device needs an update."


class _SaysDownloads:
    """The internet source, saying in this device's log which file (and which engine version) it starts to download. A file already kept is never asked for."""

    def __init__(self, source: Source, log):
        self.source, self.log = source, log

    async def fetch(self, spec: FileSpec, dest: Path, on_bytes) -> None:
        self.log.info(f"Download started: voice file {spec.name} ({courier_loglines._size(spec.size)}, for audio.cpp {ENGINE_VERSION})")
        await self.source.fetch(spec, dest, on_bytes)


class CourierVoice:
    def __init__(self, folder_fn: Callable[[], Path], downloads_fn: Callable[[], Path], log, redact: Callable[[str], str] = lambda s: s,
                 engine: Optional[VoiceEngine] = None, store: Optional[DownloadStore] = None, changed: Callable[[], None] = lambda: None,
                 gpu_choice_fn: Callable[[], Optional[dict]] = lambda: None, cards_fn: Optional[Callable[[], list]] = None):
        self.log, self.changed = log, changed
        self.store = store or (engine.store if engine else DownloadStore(downloads_fn))
        self.engine = engine or VoiceEngine(folder_fn, self.store, redact=redact, gpu_choice_fn=gpu_choice_fn, **({"cards_fn": cards_fn} if cards_fn else {}))
        self._cache: Optional[tuple] = None
        self.setup = courier_loglines.VoiceSetup(log)          # what a setup asked for and how it ended, in this device's log
        self.sweep_own_partials(older_than=file_transfer.OWN_IDLE_SECONDS)
        self.sweep_profile_files()          # (a sent file no profile uses any more, for example one an Edit replaced)

    # ---- what the log says about a setup -----------------------------------------------------------------------------------------------
    def log_setup(self, info: dict, source: str) -> None:
        """The main device asked for a setup: one line for what (voice and way), one per file with its size. `info` is what `files_needed` answered. Never raises."""
        try:
            vm = self.engine.model_for(info.get("model"))
            way = ""
            if vm.takes:
                key = self.engine.take_key if vm.key == self.engine.model_key else self.engine._saved_take(vm)
                t = vm.take(key)
                way = t.label if t else ""
            fit = info.get("fit") or {}
            self.setup.asked(vm.name, way, source, info.get("files") or [], str(fit.get("build") or ""), ENGINE_VERSION,
                             fit.get("reasons") or [], refused=fit.get("verdict") == "refuse")
        except Exception as e:
            self.log.info(f"Voice setup asked, but its details could not be written ({e.__class__.__name__})")

    # ---- the license record (which device asked, when, which version) ------------------------------------------------------------------
    @property
    def license_file(self) -> Path:
        return self.engine.folder / "voice-license.json"

    def _license_data(self) -> dict:
        try:
            d = json.loads(self.license_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return d if isinstance(d, dict) else {}

    def license_record(self, model: Optional[str] = None) -> Optional[dict]:
        """The accepted-license record for a voice model (None: the chosen one). Higgs's record keeps its original place in the file (older Couriers wrote only that)."""
        key = model or self.engine.model_key
        d = self._license_data()
        rec = d if key == DEFAULT_VOICE_MODEL and d.get("accepted") else (d.get("models") or {}).get(key)
        return rec if isinstance(rec, dict) and rec.get("accepted") else None

    def license_ok(self, model: Optional[str] = None) -> bool:
        if self.engine.model_for(model).custom:
            return True          # (the player's own file: MultiProxy has no license to ask about)
        rec = self.license_record(model)
        return bool(rec) and rec.get("license_version") == self.engine.model_for(model).license_version

    def accept_license(self, gaming_pc: str, license_version: str, model: Optional[str] = None) -> dict:
        vm = self.engine.model_for(model)
        if license_version != vm.license_version:
            raise VoiceEngineError(409, license_mismatch_text(license_version, vm.license_version))
        rec = {"accepted": True, "accepted_at": int(time.time()), "license_version": license_version, "from": str(gaming_pc or "")[:60]}
        d = self._license_data()
        if vm.key == DEFAULT_VOICE_MODEL:
            d.update(rec)
        else:
            d.setdefault("models", {})[vm.key] = rec
        self.engine.folder.mkdir(parents=True, exist_ok=True)
        self.license_file.write_text(json.dumps(d, indent=1), encoding="utf-8")
        self.log.info(f"The {vm.name} license was accepted for this device from {rec['from'] or 'the main device'} (version {license_version})")
        self.invalidate()
        return rec

    # ---- which files, and where they go --------------------------------------------------------------------------------------------
    def _specs(self) -> dict:
        listed = [vm for vm in self.engine.catalog.values() if not vm.custom]
        specs = {f.name: f for vm in listed for f in vm.model_files()}          # (every way a voice can run has its file in the list)
        specs.update({f.name: f for vm in listed for f in vm.extra_files()})
        if not self.engine.vmodel.custom:
            specs[self.engine.model.name] = self.engine.model
        for b in self.engine.builds.values():
            for f in b.files:
                specs[f.name] = f
        return specs

    def resolve_voice_dest(self, spec: dict) -> Path:
        """Where a voice file sent from the main device goes: only the pinned files, only with the size and checksum the engine manager expects, and the
        model only after the license."""
        known = self._specs().get(str(spec.get("file", "")))
        if not known:
            raise file_transfer.TransferError(400, "File name not allowed · MultiProxy doesn't send files with that name.")
        try:
            size = int(spec.get("size"))
        except (TypeError, ValueError):
            size = -1
        if size != known.size or str(spec.get("sha256", "")).lower() != known.sha256:
            raise file_transfer.TransferError(400, "Wrong voice file · That isn't the file this MultiProxy version needs for voices.")
        users = []                                              # the voices that use this file: it waits for the license of one of them
        for key, vm in self.engine.catalog.items():
            if vm.custom:
                continue
            names = (self.engine.model.name if key == self.engine.model_key else vm.file.name,) + tuple(f.name for f in vm.model_files()) + tuple(f.name for f in vm.extra_files())
            if known.name in names:
                users.append(key)
        if users and not any(self.license_ok(k) for k in users):          # (a file two voices share needs one of the two, never both)
            raise file_transfer.TransferError(403, LICENSE_REQUIRED)
        return self.store.path_of(known.name)

    def on_voice_file_done(self, inc) -> None:
        known = self._specs().get(inc.file)
        if known:
            self.store.adopt(known)
        self.invalidate()

    # ---- a player's own voice file, sent by the main device (voice_own.py) -----------------------------------------------------------
    def sweep_own_partials(self, keep: str = "", older_than: float = 0) -> None:
        """Half-arrived own files nobody is sending any more (a Courier or main device that was closed mid-way) are deleted; `keep` is the one being sent."""
        own = self.engine.models_dir / voice_own.FOLDER
        for p in list(own.glob("*.partial*")) + list(own.glob(voice_own.KINDS_FOLDER + "/*/*.partial*")):
            if not keep or not p.name.startswith(keep + ".partial"):
                try:
                    if time.time() - p.stat().st_mtime >= older_than:
                        p.unlink()
                except OSError:
                    pass

    def resolve_own_dest(self, spec: dict, busy: tuple = ()) -> Path:
        """Where an own voice file goes: always `<voice models folder>/own/<plain name>`, only for a voice installed here whose license was accepted, never over another
        file. `busy`: the names being received right now (their half files are left alone)."""
        if spec.get("kind") == voice_own.PROFILE_KIND:
            return self.profile_dest(str(spec.get("file", "")), str(spec.get("sha256", "")))
        voice, name = str(spec.get("voice", "")), str(spec.get("file", ""))
        if voice not in self.engine.catalog or not file_transfer.valid_gguf_name(name) or name != voice_own.clean_name(name) or name.lower() in voice_own.pinned_names(self.engine.catalog):
            raise file_transfer.TransferError(400, file_transfer.BAD_FILE)
        if not self.license_ok(voice):
            raise file_transfer.TransferError(403, LICENSE_REQUIRED)
        if voice not in self.engine.installed_models():
            raise file_transfer.TransferError(409, f"Voice not installed · `{self.engine.catalog[voice].name}` isn't installed yet.")
        dest = self.engine.models_dir / voice_own.FOLDER / name
        same = next((r for k in self.engine.catalog for r in self.engine.own_files(k) if r["name"].lower() == name.lower()), None)
        if same is not None:
            if same.get("copy") and same.get("sha256") == str(spec.get("sha256", "")).lower():
                return Path(same["path"])          # this very file arrived already (the answer was lost): the transfer says "done"
            raise file_transfer.TransferError(409, "Already there · `{pc}` has a file with this name.")
        if name not in busy:
            dest.unlink(missing_ok=True)          # (not on the list: left over, never the player's: only this module writes here)
        if not busy:
            self.sweep_own_partials(keep=name)
        return dest

    def check_own_file(self, inc) -> str:
        """After the checksum, before the file gets its name: is it really that voice's model? "" when it is."""
        if inc.kind == voice_own.PROFILE_KIND:          # the model must be the kind the sender said, and this engine must know it; a needed file only has to be a model file
            if inc.spec.get("role") == "need":
                with open(inc.partial, "rb") as f:
                    return "" if f.read(4) == b"GGUF" else voice_own.NOT_VOICE
            family = voice_own.family_of(inc.partial)
            if family is None or family != inc.spec.get("family"):
                return voice_own.NOT_VOICE
            try:
                self.engine.describe_kind(family)
            except VoiceEngineError as e:
                return e.message
            return ""
        voice = str(inc.spec.get("voice", ""))
        family = voice_own.family_of(inc.partial)
        if family is None:
            return voice_own.NOT_VOICE
        vm = self.engine.catalog[voice]
        return "" if family == vm.family else voice_own.wrong_kind(family, vm.label, self.engine.catalog)

    def on_own_file_done(self, inc) -> None:
        if inc.kind == voice_own.PROFILE_KIND:          # (it joins a profile only when the main device asks for the test, once every file is here)
            return
        try:
            self.engine.add_own(str(inc.dest), str(inc.spec.get("voice", "")), copy=True, sha256=inc.sha256)
        except VoiceEngineError as e:
            inc.dest.unlink(missing_ok=True)
            self.log.warning(f"Couldn't add the voice file {inc.file}: {e.message}")
        self.invalidate()

    # ---- a model that is not on the list (voice_profile.py): its files, then its test ----------------------------------------------
    def profile_dest(self, name: str, sha256: str) -> Path:
        """Always `models/own/kinds/<checksum>/<plain name>`: a file that is already here is not sent again, and nothing in the request chooses a folder."""
        sha = sha256.lower()
        if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha) or not file_transfer.valid_gguf_name(name) or name != voice_own.clean_name(name):
            raise file_transfer.TransferError(400, file_transfer.BAD_FILE)
        self.engine.engine_ready_for_profiles()
        return self.engine.models_dir / voice_own.FOLDER / voice_own.KINDS_FOLDER / sha[:16] / name

    def add_profile(self, body: dict) -> None:
        """Test a profile made of files already sent here. Only names and checksums are taken from the request, never a path."""
        def here(row) -> str:
            row = row if isinstance(row, dict) else {}
            return str(self.profile_dest(str(row.get("file") or ""), str(row.get("sha256") or "")))
        asked = {k: body.get(k) for k in ("key", "name", "clone", "transcript", "moods", "settings")}
        asked["path"] = here(body.get("model"))
        asked["deps"] = {str(d.get("id")): here(d) for d in body.get("deps") or [] if isinstance(d, dict)}
        self.engine.start_trial(self.engine.build_profile(asked, copy=True))

    def sweep_profile_files(self) -> None:
        """Delete sent files no profile uses (a send that was stopped part way)."""
        if self.engine.testing():
            return
        root = self.engine.models_dir / voice_own.FOLDER / voice_own.KINDS_FOLDER
        used = {Path(x["path"]).resolve() for r in self.engine.profiles().values() for x in [r] + list(r.get("deps") or [])}
        for p in root.glob("*/*.gguf"):
            try:
                if p.resolve() not in used and not p.is_symlink():
                    p.unlink()
                    p.parent.rmdir()
            except OSError:
                pass

    def files_needed(self, model: Optional[str] = None) -> dict:
        """What installing needs here and what is already here: the build for this device (by its graphics card and driver), the model, and the room."""
        vm = self.engine.model_for(model)
        take = None
        if vm.key != self.engine.model_key and vm.takes:          # a voice this device isn't running now: installing it picks up the way remembered for it here, so list that way's file
            take = self.engine._saved_take(vm)
            vm = vm.with_take(take)
        fit = self.engine.fit_check(vm.key, take)
        out = {"fit": fit.to_json(), "licenseOk": self.license_ok(vm.key), "licenseVersion": vm.license_version, "files": [],
               "freeDiskBytes": None, "installed": self.engine.installed() and vm.key == self.engine.model_key, "model": vm.key}
        if fit.build:
            hw = self.engine.hardware()
            out["freeDiskBytes"] = hw.free_disk_bytes
            for spec in list(self.engine.builds[fit.build].files) + [vm.file] + list(vm.extra_files()):
                out["files"].append({"name": spec.name, "size": spec.size, "sha256": spec.sha256, "have": self.store.has(spec),
                                     "role": "engine" if spec in self.engine.builds[fit.build].files else "model"})
        return out

    # ---- install and run (the engine manager's own actions) -----------------------------------------------------------------------
    def start_install(self, source: str = "kept", model: Optional[str] = None) -> dict:
        if source not in ("kept", "internet"):
            raise VoiceEngineError(400, "Unknown download option · MultiProxy didn't recognize that way to get the files.")
        if model:
            self.engine.model_for(model)                          # a plain 400 for a voice we don't know
            if model != self.engine.model_key:
                raise VoiceEngineError(409, "Voice needed · Choose that voice first.")      # (the Courier's route chooses it before it gets here)
        if not self.license_ok():
            raise VoiceEngineError(403, LICENSE_REQUIRED)
        from voice_downloads import InternetSource
        if source == "kept":
            files = NotCopiedYet()
        else:
            internet = InternetSource()
            internet.log, internet.what = self.log.info, "the voice files"          # (a retry or a failure is written in this device's log)
            files = _SaysDownloads(internet, self.log)
        job = self.engine.start_install(files)
        courier_loglines.watch_job(self.log, job, f"Voice setup of {self.engine.voice_name}")
        self.invalidate()
        return self.status_json(fresh=True)

    # ---- what the report says ------------------------------------------------------------------------------------------------------
    def invalidate(self) -> None:
        self._cache = None
        self.changed()

    def status_json(self, fresh: bool = False, receiving: Optional[dict] = None) -> dict:
        now = time.monotonic()
        busy = self.engine.job is not None and self.engine.job.state == "running"
        if not fresh and not busy and self._cache and now - self._cache[0] < STATUS_CACHE_SECONDS:
            base = self._cache[1]
        else:
            base = self.engine.status()
            if base.get("state") in STABLE_STATES:               # a state that is still changing (starting, installing...) is never remembered
                self._cache = (now, base)
        rec = self.license_record()
        return {**base, "ownFiles": True, "ownKinds": True, "quickTest": True, "voiceDesign": True, "designModels": [k for k, vm in self.engine.catalog.items() if design_way(vm)], "streamRelay": True, "inworldDoor": bool(self.engine.inworld_door), "streamingEntry": bool(self.engine.streaming_entry),          # (an older Courier has none of these: that is how the main device knows it cannot stream)
                "licenseAccepted": self.license_ok(), "licenseVersion": self.engine.vmodel.license_version, "licenseRecord": rec,
                "licenses": {k: self.license_ok(k) for k in self.engine.catalog}, "supportedModels": list(self.engine.catalog), "receiving": receiving or {}}

    # ---- a line, relayed -------------------------------------------------------------------------------------------------------------
    async def speak(self, request: web.Request) -> web.StreamResponse:
        """POST /courier/v1/voice/speak: one line in, the engine's audio streamed straight back. Errors come back as JSON with a `type` the main device understands
        (busy, token_limit, not_running, error); the audio is only started once the engine has accepted the line, so a refusal is always a plain error."""
        try:
            body = await request.json()
        except ValueError:
            return web.json_response(_error_body("error", "Not a voice request · That wasn't a valid voice request."), status=400)
        text = str((body or {}).get("text") or "")
        if not text.strip():
            return web.json_response(_error_body("error", "No text to speak · Enter some text to speak first."), status=400)
        ref = None
        if body.get("ref_b64"):
            try:
                ref = base64.b64decode(body["ref_b64"], validate=True)
            except Exception:
                return web.json_response(_error_body("error", "Couldn't read sample · The voice sample couldn't be read."), status=400)
        exact = body.get("exact") if isinstance(body.get("exact"), dict) else None          # Quick Test's "Speak changes": the words (and direction) as written
        test = body.get("test") is True          # a Quick Test line: it is never counted among this device's game lines or times
        t0 = time.time()
        # streaming voice: the engine's own streamed answer is passed on piece by piece, as it is made. An engine that was not started with a streaming entry REFUSES a streamed request (500,
        # "speech streaming requires a model configured with mode=streaming": measured on audio.cpp v0.9.6), so the line is then asked for the ordinary way and arrives as one WAV.
        stream = body.get("stream") is True and bool(getattr(self.engine, "streaming_entry", False) or self.engine.second.active())
        moods = set_line_moods(body)          # the player's own mood words from the main device, for this line only
        volume = set_line_volume(body)          # and its Voice volume for that voice
        try:
            async with self.engine.open_speech(text, ref, temperature=body.get("temperature"), seed=body.get("seed"), top_p=body.get("top_p"),
                                               busy_timeout_ms=body.get("busy_timeout_ms"), timeout=float(body.get("timeout") or 60),
                                               voice=str(body["voice"]) if body.get("voice") else None, guidance_scale=body.get("guidance_scale"), stream=stream,
                                               **({"exact": exact} if exact is not None else {})) as r:
                headers = {"Content-Type": (r.headers.get("Content-Type") or "audio/wav") if stream else "audio/wav"}
                for k in ("X-AudioCPP-Wall-Ms", "X-AudioCPP-Audio-Duration-Ms", "X-AudioCPP-RTF", "X-Sample-Rate"):
                    if r.headers.get(k) is not None:
                        headers[k] = r.headers[k]
                if WORDS_NOTE.get():
                    headers[WORDS_HEADER] = WORDS_NOTE.get()          # (the main device's log entry for the line says it; an older main device ignores it)
                resp = web.StreamResponse(status=200, headers=headers)
                await resp.prepare(request)
                try:
                    async for chunk in (r.content.iter_any() if stream else r.content.iter_chunked(64 * 1024)):
                        await resp.write(chunk)
                    await resp.write_eof()
                except (ConnectionResetError, ConnectionError):
                    return resp          # the main device stopped listening (a conversation ended, a line cancelled): the engine's answer is closed with this block, so it stops making the line

                def num(k):
                    try:
                        return float(r.headers.get(k))
                    except (TypeError, ValueError):
                        return None
                if not test:
                    self.engine.note_line_done(num("X-AudioCPP-Wall-Ms") or (time.time() - t0) * 1000, num("X-AudioCPP-RTF"))
                return resp
        except EngineBusy as e:
            return web.json_response(_error_body("busy", e.message), status=503)
        except EngineTokenLimit as e:
            return web.json_response(_error_body("token_limit", e.message), status=502)
        except EngineRefusedBusy as e:
            return web.json_response(_error_body("refused_busy", e.message), status=503)
        except VoiceEngineError as e:
            kind = "not_running" if e.status == 503 and "isn't running" in e.message else "error"
            return web.json_response(_error_body(kind, e.message), status=e.status)
        finally:
            LINE_MOODS.reset(moods)
            voice_volume.LINE_VOLUME.reset(volume)

    # ---- Quick Test's "What the voice hears" -------------------------------------------------------------------------------------
    def preview(self, body: dict) -> dict:
        """POST /courier/v1/voice/preview {"text"}: what THIS device's engine would be given for a line the main device has already converted. Nothing is spoken or kept."""
        text = str((body or {}).get("text") or "")[:20000]
        moods = set_line_moods(body)
        try:
            words, how = self.engine.spoken_parts(text)
        finally:
            LINE_MOODS.reset(moods)
        return {"words": words, "how": how, "takesHow": bool(self.engine.vmodel.directions), "model": self.engine.model_key}

    # ---- a Hear emotions sample (Breeze only) ----------------------------------------------------------------------------------------
    async def sample(self, body: dict) -> web.Response:
        """POST /courier/v1/voice/sample: one sample line for the Hear emotions page, made on this device's own Breeze with the clip and its words that come with the request
        ({"text", "tag" (a direction the engine manager knows, like "emotion:anger"), "strength" (1 to 10), "seed", "ref_b64", "words"}). The finished sound comes back whole.
        Refused: anything that is not a Breeze voice running here, a line outside 10 to 40 words, a direction it does not know, a clip that is too big or not readable.
        (Errors use 400, 409 or 503, never 404: a main device reads a plain 404 as "this Courier is too old to know this request".)"""
        text = " ".join(str((body or {}).get("text") or "").split())
        n = len(text.split())
        if n < SAMPLE_MIN_WORDS or n > SAMPLE_MAX_WORDS:
            return web.json_response(_error_body("error", f"Sample length out of range · Keep the sample line between {SAMPLE_MIN_WORDS} and {SAMPLE_MAX_WORDS} words."), status=400)
        tag = body.get("tag")
        if not isinstance(tag, str) or tag not in DIRECTIONS:
            return web.json_response(_error_body("error", "Unknown voice direction · That isn't a direction this voice knows."), status=400)
        strength = body.get("strength")
        if isinstance(strength, bool) or not isinstance(strength, int) or not 1 <= strength <= 10:
            return web.json_response(_error_body("error", "Invalid strength value · Strength must be a whole number from 1 to 10."), status=400)
        seed = body.get("seed")
        if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 4294967295):
            return web.json_response(_error_body("error", "Invalid seed · That value isn't a valid seed."), status=400)
        words = body.get("words")
        if not isinstance(words, str) or not words.strip() or len(words) > SAMPLE_MAX_WORDS_CHARS:
            return web.json_response(_error_body("error", "Sample words missing · The words of the voice sample are missing."), status=400)
        try:
            ref = base64.b64decode(str(body.get("ref_b64") or ""), validate=True)
        except Exception:
            return web.json_response(_error_body("error", "Couldn't read sample · The voice sample couldn't be read."), status=400)
        if not ref or len(ref) > SAMPLE_MAX_CLIP:
            return web.json_response(_error_body("error", "Sample missing or too big · The voice sample is missing or too big."), status=400)
        if self.engine.model_key != "breeze":
            return web.json_response(_error_body("not_breeze", "Breeze not running · This device isn't running Breeze right now."), status=409)
        try:
            res = await self.engine.speak_sample(f"<|{tag}|> {text}", ref, words.strip(), strength, seed=seed)
        except EngineBusy as e:
            return web.json_response(_error_body("busy", e.message), status=503)
        except EngineRefusedBusy as e:
            return web.json_response(_error_body("refused_busy", e.message), status=503)
        except EngineTokenLimit as e:
            return web.json_response(_error_body("token_limit", e.message), status=502)
        except VoiceEngineError as e:
            kind = "not_running" if e.status == 503 else "error"
            return web.json_response(_error_body(kind, e.message), status=e.status if e.status != 404 else 502)
        wav = res.wav
        if not wav and res.path:
            wav = await asyncio.to_thread(Path(res.path).read_bytes)
        headers = {"X-AudioCPP-Wall-Ms": f"{res.wall_ms:.1f}"} if res.wall_ms is not None else {}
        return web.Response(body=wav, content_type="audio/wav", headers=headers)

    # ---- a new voice from a written description (NPC voices) -------------------------------------------------------------------------
    async def design(self, body: dict, gone: Callable[[], bool] = lambda: False) -> web.Response:
        """POST /courier/v1/voice/design {"description", "sentence", "seed"}: the same design request the main device gives its own engine (VoiceEngine.design_clip), made on
        this device's voice; the clip comes back whole and nothing is kept here. A real line still goes first. When the main device hangs up (`gone`), the design is let go.
        (Errors use 400, 409 or 503, never 404: a main device reads a plain 404 as "this Courier is too old to know this request".)"""
        description, sentence, seed = (body or {}).get("description"), (body or {}).get("sentence"), (body or {}).get("seed")
        if not isinstance(description, str) or not description.strip() or len(description) > DESIGN_MAX_DESCRIPTION:
            return web.json_response(_error_body("error", "Description needed · Write what the voice is like, in fewer than 1000 characters."), status=400)
        if not isinstance(sentence, str) or not sentence.strip() or len(sentence) > DESIGN_MAX_SENTENCE:
            return web.json_response(_error_body("error", "No text to speak · Enter some text to speak first."), status=400)
        if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 4294967295:
            return web.json_response(_error_body("error", "Invalid seed · That value isn't a valid seed."), status=400)
        work = asyncio.ensure_future(self.engine.design_clip(description, sentence, seed))
        try:
            while not work.done():
                await asyncio.wait({work}, timeout=0.25)
                if not work.done() and gone():
                    return web.json_response(_error_body("busy", "Voice is busy · The voice is busy right now."), status=503)          # (nobody is left to read it)
            wav = work.result()
        except EngineBusy as e:
            return web.json_response(_error_body("busy", e.message), status=503)
        except EngineRefusedBusy as e:
            return web.json_response(_error_body("refused_busy", e.message), status=503)
        except EngineTokenLimit as e:
            return web.json_response(_error_body("token_limit", e.message), status=502)
        except VoiceEngineError as e:
            self.log.info(f"A voice could not be made from its description: {e.message}")
            return web.json_response(_error_body("not_running" if e.status == 503 else "error", e.message), status=e.status if e.status != 404 else 502)
        finally:
            work.cancel()          # (nothing to do when it has finished)
        return web.Response(body=wav, content_type="audio/wav")

    # ---- the player's own voice clips on this device (voice_clips.py): the main device lists, adds, removes and plays them through these ------------------------
    def clips_listing(self) -> dict:
        return {"clips": clips_cache.local_rows(self.engine)}          # (made again only when a clip file changed, the voice changed or a minute passed: clips_cache.py, Courier 35)

    def clips_audio(self, voice: str, which: str) -> Optional[bytes]:
        return self.engine.clips.audio(voice, which)

    def clips_add(self, voice: str, kind: str, data_b64: str, words: Optional[str] = None, replace: bool = False) -> dict:
        """`kind` "yours": the player's clip for that voice (the old one, if any, is moved aside). `kind` "skyrimnet": the clip SkyrimNet first sent for it
        (kept only when this device has none yet), sent along when Higgs moves here; with `replace`, a voice SkyrimNet registered again (new sound, same name): it
        replaces the kept clip and its words (`words`, or none, so they are worked out again). The answer then says "replaced" (Courier 40; an older Courier keeps
        its first clip and the main device sends the words the old way)."""
        try:
            data = base64.b64decode(data_b64 or "", validate=True)
        except Exception:
            raise VoiceEngineError(400, "Couldn't read clip · MultiProxy couldn't read that voice clip.")
        if kind == "skyrimnet" and replace:
            self.engine.clips.enroll(voice, data, words or "")
            return {"voice": voice, "kept": True, "replaced": True}
        if kind == "skyrimnet":
            self.engine.clips.keep_skyrimnet(voice, data)
            return {"voice": voice, "kept": True}
        return self.engine.clips.add(voice, data, words)

    def clips_remove(self, voice: str) -> dict:
        return {"removed": self.engine.clips.remove(voice)}

    def clips_blocklist(self, revision: str) -> dict:
        """The main device says which revision of SkyrimNet's voice blocklist it is at. A revision new to this device sets its kept SkyrimNet clips aside."""
        voices = self.engine.clips.apply_blocklist(revision)
        if voices is not None:
            clips_cache.forget_local()
            self.engine.log(f"SkyrimNet's voice blocklist changed: {len(voices)} kept SkyrimNet voice clip(s) set aside, to be learned again.")
        return {"setAside": len(voices or ())}

    def clips_forget(self, voice: str, everything: bool) -> dict:
        """The main device deleted this voice: SkyrimNet's clip of it goes (the player's own clip stays), or with `everything` (a voice MultiProxy made) all its files."""
        (self.engine.clips.delete if everything else self.engine.clips.forget_enrolled)(voice)
        return {"forgotten": True}

    def clips_words(self, voice: str, words: str) -> dict:
        return {"clip": self.engine.clips.set_words_row(voice, words)}

    async def close(self) -> None:
        await self.engine.close()
