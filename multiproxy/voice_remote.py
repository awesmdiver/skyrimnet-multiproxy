"""Higgs voice on another device, seen from the main device (2026-10-02): the relay, "where Higgs runs", and installing on a Courier device.

  * `RemoteVoiceEngine` looks like the local engine manager to `voice_service.VoiceService`, but a line goes to the Courier device through the existing
    paired connection (pairing code, home network only) and the audio comes back streamed straight to a file, a piece at a time, never whole in
    memory. The engine on that device listens to that device only; **no new port is opened there**. If that device is asleep or unreachable the answer is
    immediate and says which device and why.
  * `RoutedEngine` is the "where Higgs runs" setting: This device or one named Courier device. Changing it changes where lines go; SkyrimNet never knows.
  * `VoiceRemote` installs and manages Higgs on a Courier device from here: the license step (recorded on both devices), getting the files **from this device** by
    default (downloaded here once, kept, then copied over the shared file transfer: resumable, checksum-verified, real progress) or "download it on that
    Device", disk checks on both ends, and start / stop / restart / uninstall / log.
"""
import asyncio
import base64
import hashlib
import json
import secrets
import shutil
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

import aiohttp

import clips_cache
import download_meter
import file_transfer
import other_pcs
from voice_downloads import DownloadStore, InternetSource
from local_models import LocalModelError, clean_text
from voice_engine import DEFAULT_VOICE_MODEL, EMOTION_STRENGTH_DEFAULT, ENGINE_VERSION, LICENSE_VERSION, VOICE_MODELS, SpeechResult, VoiceEngineError, damaged_file, gb
import readable_json

# ---------------------------------------------------------------------------------------------------------------------------------
# The relay
# ---------------------------------------------------------------------------------------------------------------------------------
class RemoteVoiceEngine:
    """The engine that is on another device. Same face as `voice_engine.VoiceEngine` for what the voice service uses: `status()`, `synthesize()`, `waiting_fn`."""

    def __init__(self, remotes, pc_fn: Callable[[], str], work_dir_fn: Callable[[], Path], log=lambda m: None, strength_fn: Callable[[], int] = lambda: EMOTION_STRENGTH_DEFAULT,
                 moods_fn: Callable[[], dict] = lambda: {}, volume_fn: Optional[Callable[[Optional[str]], dict]] = None):
        self.remotes, self._pc_fn, self._work_dir_fn, self.log = remotes, pc_fn, work_dir_fn, log
        self._strength_fn = strength_fn          # the emotion strength chosen on this device: sent with every line, so the Breeze on that device uses it too
        self._moods_fn = moods_fn                # the player's own mood words (voice_engine.clean_moods): sent with every line and preview, so that device says them too
        self._volume_fn = volume_fn              # a voice's key -> {"on", "step"}: Voice volume as set here for that voice, sent with every line so the Courier evens the sample the same way
        self.waiting_fn: Callable[[], int] = lambda: 0
        self.blocklist = None          # voice_blocklist.Devices: that device is told SkyrimNet's blocklist before its next line
        self.last_relay_ms: Optional[float] = None          # what the relay added on top of the engine's own time, for the last line
        self._freeing: Optional[asyncio.Future] = None      # asking that device to free its voice after a line took too long (free_after_timeout)

    @property
    def pc(self) -> str:
        return self._pc_fn()

    def _remote(self):
        try:
            return self.remotes._courier(self.pc)
        except Exception:
            return None

    def _voice(self) -> dict:
        r = self._remote()
        return dict((r.report or {}).get("voice") or {}) if r else {}

    def _reachable(self) -> bool:
        r = self._remote()
        return bool(r and r.client is not None and r.online is not False)

    def not_ready_message(self) -> str:
        """Why a line can't go there, in plain words that name the device."""
        pc, r, v = self.pc, self._remote(), self._voice()
        name = str(v.get("modelName") or "Higgs voice")
        if r is None:
            return f"Device removed · `{name}` is set to `{pc}`, but `{pc}` isn't in your list anymore. Choose where it runs again."
        if not self._reachable():
            return f"Can't reach `{pc}` · `{name}` runs on `{pc}`, which isn't answering. It may be asleep or turned off."
        if not v.get("installed"):
            return f"Voice not installed · `{name}` isn't installed on `{pc}`."
        if v.get("state") in ("starting", "getting_ready"):
            return f"Voice still starting · `{name}` on `{pc}` is still starting. Try again in a moment."
        return f"Voice not running · `{name}` isn't running on `{pc}`. Start it in MultiProxy."

    # ---- Quick Test (quicktest_voice.py) ----
    def can_quick_test(self) -> bool:
        """The Courier on that device can say what its engine would be given (`hears`) and speak it as written. An older Courier reports no `quickTest`."""
        return self._voice().get("quickTest") is True

    def _quick_fields(self, exact: Optional[dict], test: bool) -> dict:
        """The two request fields of a Quick Test line. "As written" is never sent to a Courier that would work the text over again."""
        if exact is not None and not self.can_quick_test():
            raise VoiceEngineError(409, QUICK_OLD.format(device=self.pc))
        return {**({"exact": exact} if exact is not None else {}), **({"test": True} if test else {})}

    async def hears(self, text: str, moods: Optional[dict] = None) -> dict:
        """What that device's engine would be given for this (already converted) line: its own `spoken_parts`, for its own voice. Works while its voice is stopped.
        `moods`: the mood words to use instead of the saved ones (a Quick Test's own edits, already merged)."""
        r = self._remote()
        if r is None or not self._reachable():
            raise VoiceEngineError(503, self.not_ready_message())
        if not self.can_quick_test():
            raise VoiceEngineError(409, QUICK_OLD.format(device=self.pc))
        try:
            body = self._with_moods({"text": text}) if moods is None else {"text": text, **({"moods": dict(moods)} if moods else {})}
            return await r.client.voice_post("preview", body, timeout=15)
        except Exception as e:
            raise VoiceEngineError(getattr(e, "status", 502), getattr(e, "message", f"Can't reach `{self.pc}` · `{self.pc}` didn't answer."))

    def _with_moods(self, body: dict) -> dict:
        """`body` plus the player's own mood words, when there are any. A Courier too old to know them ignores the field and keeps its built-in words."""
        try:
            moods = self._moods_fn() or {}
        except Exception:
            moods = {}
        if moods:
            body["moods"] = dict(moods)
        return body

    def _with_volume(self, body: dict, voice: Optional[str]) -> dict:
        """`body` plus Voice volume for this line's voice. A Courier too old to know it ignores the field and sends the sample as it is."""
        try:
            v = self._volume_fn(voice) if self._volume_fn is not None else None
        except Exception:
            v = None
        if v:
            body["volume"] = {"on": bool(v.get("on")), "step": int(v.get("step"))}
        return body

    def _strength(self, guidance_scale) -> int:
        """The line's own number (its speaker's, from the voice service) when it came with one, else this device's Everyone number."""
        return int(guidance_scale) if guidance_scale is not None else self._strength_fn()

    # ---- a new voice from a written description, made on that device (NPC voices) ----
    def can_design(self) -> bool:
        """The Courier on that device has the design request. An older one reports no `voiceDesign`."""
        return self._voice().get("voiceDesign") is True

    @property
    def design_can_stop(self) -> bool:
        return self.streaming_entry          # (as on this device: only a streamed design ends when we hang up)

    async def design_clip(self, description: str, sentence: str, seed: int, timeout: float = 90) -> bytes:
        """The same as the local engine's `design_clip`, made by that device's engine (a real line goes first there too)."""
        r = self._remote()
        if r is None or not self._reachable() or not self.status().get("ready"):
            raise VoiceEngineError(503, self.not_ready_message())
        if not self.can_design():
            raise VoiceEngineError(409, DESIGN_OLD.format(device=self.pc))
        try:
            return await r.client.voice_design({"description": description, "sentence": sentence, "seed": int(seed)}, timeout=timeout + 210)          # (a clip that came out wrong is made again there)
        except VoiceEngineError:
            raise
        except asyncio.TimeoutError:
            raise
        except (aiohttp.ClientError, OSError) as e:
            raise VoiceEngineError(503, f"Can't reach `{self.pc}` · `{self.pc}` stopped answering ({e.__class__.__name__}). Make sure it's turned on.")
        except Exception as e:          # (CourierTooOld and anything else the client says)
            raise VoiceEngineError(getattr(e, "status", 409), getattr(e, "message", DESIGN_OLD.format(device=self.pc)))

    # ---- streaming voice through this device (voice_inworld.py, voice_streaming.py) ----
    async def clip_rows(self) -> list:
        """That device's clips list (the Courier's existing `clips` answer): the voices a line can be spoken in there. Raises VoiceEngineError when it can't be asked."""
        r = self._remote()
        if r is None or not self._reachable():
            raise VoiceEngineError(503, self.not_ready_message())
        await self._tell()
        try:
            return list((await r.client.voice_get("clips")).get("clips") or [])
        except Exception as e:
            raise VoiceEngineError(getattr(e, "status", 502), getattr(e, "message", f"Can't reach `{self.pc}` · `{self.pc}` didn't answer."))

    async def _tell(self) -> None:
        """Before a line or a list from that device. Never stops either."""
        if self.blocklist is not None:
            await self.blocklist.tell(self.pc)

    def can_relay_stream(self) -> bool:
        """The Courier on that device passes a streamed line on as it is made. An older Courier has none of the fields it reports for this (`streamRelay`)."""
        return self._voice().get("streamRelay") is True

    @property
    def inworld_door(self) -> bool:
        return bool(self._voice().get("inworldDoor"))

    @property
    def streaming_entry(self) -> bool:
        return bool(self._voice().get("streamingEntry"))

    async def set_streaming(self, on: bool) -> None:
        """Tell that device's Courier to run Breeze as a streaming voice (or not): it restarts Breeze there when that is needed. Never sent to an older Courier."""
        r = self._remote()
        if r is None or not self.can_relay_stream():
            raise VoiceEngineError(409, STREAMING_OLD.format(device=self.pc))
        try:
            await r.client.voice_post("streaming", {"on": bool(on)}, timeout=300)
            self.remotes._apply_report(r, await r.client.fetch_report())
        except VoiceEngineError:
            raise
        except Exception as e:
            raise VoiceEngineError(getattr(e, "status", 502), getattr(e, "message", f"Can't reach `{self.pc}` · `{self.pc}` didn't answer."))

    @asynccontextmanager
    async def open_speech(self, text: str, ref_wav: Optional[bytes] = None, *, temperature: Optional[float] = None, seed: Optional[int] = None, top_p: Optional[float] = None,
                          busy_timeout_ms: Optional[int] = None, timeout: float = 60, voice: Optional[str] = None, guidance_scale: Optional[int] = None, stream: bool = False,
                          exact: Optional[dict] = None, test: bool = False):
        """The same as the local engine's: the answer of that device's engine to be read as it arrives (`async with engine.open_speech(...) as r:`). With `stream` the Courier
        sends the engine's streamed answer piece by piece. The voice clip and its words are the ones kept on that device under `voice` (the registration put them there)."""
        if not self.status().get("ready"):
            raise VoiceEngineError(503, self.not_ready_message())
        if stream and not self.can_relay_stream():
            raise VoiceEngineError(503, f"Courier can't stream yet · `{self.pc}` has an older MultiProxy Courier that can't stream. Update it.")
        body = {"text": text, "temperature": temperature, "top_p": top_p, "seed": seed, "busy_timeout_ms": busy_timeout_ms, "timeout": timeout, "voice": voice, "stream": bool(stream),
                **self._quick_fields(exact, test)}
        strength = self._strength(guidance_scale)
        if strength:
            body["guidance_scale"] = strength          # (1 too: left out, that device would use its own number, which starts higher)
        self._with_moods(body)
        self._with_volume(body, voice)
        if ref_wav is not None:
            body["ref_b64"] = base64.b64encode(ref_wav).decode("ascii")
        await self._tell()
        try:
            async with self._remote().client.voice_speak_open(body, timeout=timeout + 10) as r:
                yield r
        except VoiceEngineError as e:
            if e.status == 504:
                self.free_after_timeout(voice)
            raise
        except asyncio.TimeoutError as e:
            self.log(f"The voice relay to {self.pc} failed: {e.__class__.__name__}")
            self.free_after_timeout(voice)
            raise VoiceEngineError(503, f"Can't reach `{self.pc}` · `{self.pc}` stopped answering. Make sure it's turned on.")
        except (aiohttp.ClientError, OSError) as e:
            self.log(f"The voice relay to {self.pc} failed: {e.__class__.__name__}")
            raise VoiceEngineError(503, f"Can't reach `{self.pc}` · `{self.pc}` stopped answering. Make sure it's turned on.")

    # ---- a line that took too long there: that device frees its voice (2026-12-03) ----
    def free_after_timeout(self, voice: Optional[str]) -> None:
        """A line sent to that device took too long. Its Courier is asked to let the stuck line go (and restart the voice there once if it still won't take a line);
        multiproxy.log gets one line naming the device, the voice and what was done. In the background: the line's own error goes back to SkyrimNet at once."""
        if self._freeing is not None and not self._freeing.done():
            return
        try:
            self._freeing = asyncio.ensure_future(self._free_there(self.pc, voice))
        except RuntimeError:
            pass

    async def _free_there(self, pc: str, voice: Optional[str]) -> None:
        from voice_engine import voice_key_of
        name = voice_key_of(voice)
        r = self._remote()
        if r is None or r.client is None:
            self.log(f"A voice line timed out on {pc} (voice {name}); {pc} can't be reached to free the voice.")
            return
        try:
            out = await r.client.voice_post("free", {"voice": voice or ""}, timeout=300)
        except Exception as e:
            if getattr(e, "status", None) == 404:
                self.log(f"A voice line timed out on {pc} (voice {name}); the Courier on {pc} is too old to free the voice by itself. Update it there.")
            else:
                self.log(f"A voice line timed out on {pc} (voice {name}); asking {pc} to free the voice didn't work: {getattr(e, 'message', e.__class__.__name__)}")
            return
        done, detail = str((out or {}).get("done") or ""), str((out or {}).get("detail") or "").rstrip(". ")
        what = {"cancelled": "the stuck line was let go there and the voice takes lines again",
                "restarted": "the voice still wouldn't take a line, so it was restarted there and is ready again",
                "failed": f"the voice couldn't be freed there ({detail or 'no reason given'}); restart it in the Voice tab",
                "nothing": f"nothing needed doing there ({detail})" if detail else "nothing needed doing there"}.get(done, f"that device answered {done or 'nothing'}")
        self.log(f"A voice line timed out on {pc} (voice {name}): {what}.")

    def status(self) -> dict:
        v, pc = self._voice(), self.pc
        reachable = self._reachable()
        if not reachable:
            return {"state": "unreachable", "label": "Not ready", "detail": self.not_ready_message(), "ready": False, "installed": bool(v.get("installed")),
                    "pc": pc, "linesWaiting": self.waiting_fn(), "relayMs": self.last_relay_ms,
                    "model": v.get("model"), "take": v.get("take")}          # (from its last report, as the decision model's: the Overview still names the voice set up there)
        s = {**v, "pc": pc, "relayMs": self.last_relay_ms}
        waiting = self.waiting_fn()
        s["linesWaiting"] = waiting
        if s.get("state") == "ready" and waiting:
            s["label"] = f"Busy ({waiting} line{'s' if waiting != 1 else ''} waiting)"
        return s

    async def synthesize(self, text: str, ref_wav: Optional[bytes] = None, *, temperature: Optional[float] = None, seed: Optional[int] = None,
                         top_p: Optional[float] = None, busy_timeout_ms: Optional[int] = None, timeout: float = 60, voice: Optional[str] = None,
                         guidance_scale: Optional[int] = None, exact: Optional[dict] = None, test: bool = False) -> SpeechResult:
        if not self.status().get("ready"):
            raise VoiceEngineError(503, self.not_ready_message())
        r = self._remote()
        folder = Path(self._work_dir_fn()) / "relay"
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / f"relay-{secrets.token_hex(6)}.wav"
        body = {"text": text, "temperature": temperature, "top_p": top_p, "seed": seed, "busy_timeout_ms": busy_timeout_ms, "timeout": timeout, "voice": voice,
                **self._quick_fields(exact, test)}
        strength = self._strength(guidance_scale)
        if strength:
            body["guidance_scale"] = strength          # (1 too, as in open_speech; a Courier that is older than this simply ignores it; the device only uses it for a line that carries a direction)
        self._with_moods(body)
        self._with_volume(body, voice)
        if ref_wav is not None:
            body["ref_b64"] = base64.b64encode(ref_wav).decode("ascii")
        await self._tell()
        t0 = time.time()
        try:
            headers = await r.client.voice_speak(body, dest, timeout=timeout + 5)
        except VoiceEngineError as e:
            dest.unlink(missing_ok=True)
            if e.status == 504:
                self.free_after_timeout(voice)
            raise
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
            dest.unlink(missing_ok=True)
            self.log(f"The voice relay to {self.pc} failed: {e.__class__.__name__}")
            if isinstance(e, asyncio.TimeoutError):
                self.free_after_timeout(voice)
            raise VoiceEngineError(503, f"Can't reach `{self.pc}` · `{self.pc}` stopped answering. Make sure it's turned on.")
        except (Exception, asyncio.CancelledError):          # (a line SkyrimNet hung up on stops here too: no half-received clip is left behind)
            dest.unlink(missing_ok=True)
            raise

        def num(k):
            try:
                return float(headers.get(k))
            except (TypeError, ValueError):
                return None
        wall = (time.time() - t0) * 1000
        engine_ms = num("X-AudioCPP-Wall-Ms")
        self.last_relay_ms = max(0.0, wall - engine_ms) if engine_ms is not None else None
        return SpeechResult(wav=b"", path=dest, wall_ms=engine_ms or wall, audio_ms=num("X-AudioCPP-Audio-Duration-Ms"), rtf=num("X-AudioCPP-RTF"))


class RoutedEngine:
    """"Where Higgs runs": This device (`location` is "this") or the Courier device with that nickname. Everything the voice service asks goes to the one chosen."""

    def __init__(self, local, remote: RemoteVoiceEngine, location_fn: Callable[[], str], cloud=None, cloud_fn: Callable[[], bool] = lambda: False):
        self.local, self.remote, self._location_fn = local, remote, location_fn
        self.cloud, self.cloud_fn = cloud, cloud_fn          # Inworld's voice (voice_inworld_cloud.py), used for every line while the player has chosen it
        self._waiting_fn: Callable[[], int] = lambda: 0

    @property
    def location(self) -> str:
        return self._location_fn() or "this"

    def cloud_on(self) -> bool:
        return self.cloud is not None and bool(self.cloud_fn())

    def _active(self):
        if self.cloud_on():
            return self.cloud
        return self.local if self.location == "this" else self.remote

    @property
    def waiting_fn(self):
        return self._waiting_fn

    @waiting_fn.setter
    def waiting_fn(self, fn) -> None:
        self._waiting_fn = fn
        self.local.waiting_fn = fn
        self.remote.waiting_fn = fn
        if self.cloud is not None:
            self.cloud.waiting_fn = fn

    def status(self) -> dict:
        s = dict(self._active().status())
        s["location"] = self.location
        s.setdefault("pc", None)
        return s

    def not_ready_message(self) -> Optional[str]:
        if self.cloud_on():
            return self.cloud.not_ready_message()
        return self.remote.not_ready_message() if self.location != "this" else None

    async def synthesize(self, *args, **kwargs):
        return await self._active().synthesize(*args, **kwargs)

    def line_slots(self) -> int:
        fn = getattr(self._active(), "line_slots", None)
        return int(fn()) if fn else 1


# ---------------------------------------------------------------------------------------------------------------------------------
# Installing and managing Higgs on a Courier device
# ---------------------------------------------------------------------------------------------------------------------------------
@dataclass
class RemoteInstall:
    pc: str
    source: str                      # "gaming-pc" | "that-pc"
    model: str = DEFAULT_VOICE_MODEL     # which voice model this install is for
    state: str = "running"           # running | done | error | cancelled
    stage: str = "preparing"         # preparing (downloading here) | copying | installing | done
    message: str = ""
    done: int = 0
    total: int = 0
    speed: float = 0.0
    error: str = ""
    bad_file: str = ""               # the file that failed its checksum (the Voice tab then offers "Download it again")
    reason: str = ""                 # why that device's install failed, when it said (one plain clause)
    cancel: bool = False
    trail: list = field(default_factory=list)       # every (stage, message) it went through, in order (the screen shows the current one; tests read them all)
    task: Optional[asyncio.Task] = field(default=None, repr=False)
    meter: Any = field(default_factory=download_meter.Meter, repr=False)      # fed with the running total each time the screen asks: the time left comes from it

    def note(self, stage: str, message: str) -> None:
        self.stage, self.message = stage, message
        self.trail.append((stage, message))

    def to_json(self) -> dict:
        self.meter.observe(self.done)
        return {"pc": self.pc, "source": self.source, "model": self.model, "state": self.state, "stage": self.stage, "message": self.message, "done": self.done, "total": self.total,
                "percent": int(self.done * 100 / self.total) if self.total else 0, "speed_bps": int(self.speed), "error": self.error, "badFile": self.bad_file, "reason": self.reason,
                "left": self.meter.text(self.done, self.total) if self.state == "running" and self.stage != "installing" else ""}


QUICK_OLD = "Courier needs update · Update `{device}`'s Courier before using **What the voice hears**. Open **Overview**, press **Update Courier**, then try again."          # Gemini's words (2026-12-04)
STREAMING_OLD = "Courier needs update · Update Courier on `{device}` before it can stream. Press Update Courier in Overview, then try again."
DESIGN_OLD = "Update needed · Update {device} on Other devices first."
TAKES_OLD = "Courier needs update · Update Courier on `{device}` before changing how Breeze sounds. Press Update Courier in Overview, then try again."


# Setting up a voice is refused when that Courier lists other files than this device sends. The first line is only for a Courier that Update Courier can fix
# (`VoiceRemote.update_fixes`); a newer one, or one we can't tell about, gets the second. (Both are shown as plain text: the red line has no bold.)
SETUP_OLD = "Courier needs update · Update Courier on `{device}` before setting up this voice. Press Update Courier in Overview, then try again."
SETUP_OTHER = "Courier version mismatch · Update MultiProxy Courier on `{device}` with the newest download, then try again."
# The cases where neither of those is true (`VoiceRemote.update_facts` says which): an update already on its way, a Courier newer than this MultiProxy, and one that is already
# on this MultiProxy's own build (nothing newer to get, so the log is what helps).
SETUP_UPDATING = "Courier updating · `{device}` is updating. Try again when done."
SETUP_WAITING = "Courier update waiting · `{device}` is busy and will update when free."
SETUP_NEWER = "MultiProxy needs update · MultiProxy on your main device needs to be updated."
SETUP_SAME = "Voice files don't match · `{device}`'s Courier is up to date. Press **Get log** and send the file."
SETUP_WORDS = {"update": SETUP_OLD, "updating": SETUP_UPDATING, "waiting": SETUP_WAITING, "newer": SETUP_NEWER, "same": SETUP_SAME}          # anything else: SETUP_OTHER


def takes_supported(report: Optional[dict]) -> Optional[bool]:
    """Can that Courier change how Breeze sounds? Its voice report carries a `takes` list (empty for another voice) from the build that knows the sound-choice routes; an older
    one has no such key. None when it has not reported a voice yet (nothing to say then)."""
    v = (report or {}).get("voice")
    if not isinstance(v, dict):
        return None
    return "takes" in v


class VoiceRemote:
    def __init__(self, remotes, engine, store: DownloadStore, voice_folder_fn: Callable[[], Path], this_pc_fn: Callable[[], str], log,
                 source_factory: Optional[Callable[[], object]] = None):
        self.remotes, self.engine, self.store, self._folder_fn, self._this_pc_fn, self.log = remotes, engine, store, voice_folder_fn, this_pc_fn, log
        self._source_factory = source_factory or InternetSource          # where files come from when this device doesn't have them yet
        self.jobs: dict[str, RemoteInstall] = {}
        self.words = None          # voice_service.VoiceService, for the words remembered by sound (set by voice_wiring)
        self.clips_cache = clips_cache.RemoteClips()          # each device's clips list between refreshes (clips_cache.py: making it took 8 to 11 s on a device with many voices)
        self.update_fixes: Callable[[Any], bool] = lambda r: False          # would Update Courier fix that device? multiproxy.py hands in UpdateSender.fixes_older; until then: can't tell
        self.update_facts: Callable[[Any], dict] = lambda r: {"state": "update" if self.update_fixes(r) else "other"}          # UpdateSender.facts: what the lines and the log say about it

    # ---- the license record on this side (the Courier keeps its own) ------------------------------------------------------------------
    @property
    def license_file(self) -> Path:
        return Path(self._folder_fn()) / "voice-license.json"

    def _license_data(self) -> dict:
        try:
            d = json.loads(self.license_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return d if isinstance(d, dict) else {}

    def _licenses(self, model: str = DEFAULT_VOICE_MODEL) -> dict:
        """pc -> record, for one voice model. Higgs keeps its original place in the file (`pcs`); the others sit under `models`."""
        d = self._license_data()
        if model == DEFAULT_VOICE_MODEL:
            return d.get("pcs", {}) if isinstance(d.get("pcs"), dict) else {}
        m = (d.get("models") or {}).get(model)
        return m if isinstance(m, dict) else {}

    def _version(self, model: str) -> str:
        vm = VOICE_MODELS.get(model)
        if vm is None:
            raise VoiceEngineError(400, "Unknown voice · MultiProxy doesn't recognize that voice.")
        return LICENSE_VERSION if model == DEFAULT_VOICE_MODEL else vm.license_version

    def license_ok(self, pc: str, model: str = DEFAULT_VOICE_MODEL) -> bool:
        vm = VOICE_MODELS.get(model)
        if vm is not None and vm.custom:
            return True          # (the player's own file: there is no license to ask about)
        rec = self._licenses(model).get(pc.lower())
        return bool(rec) and rec.get("license_version") == self._version(model)

    def license_record(self, pc: str, model: str = DEFAULT_VOICE_MODEL) -> Optional[dict]:
        return self._licenses(model).get(pc.lower())

    def supports(self, pc: str, model: str) -> bool:
        """Can that device's Courier run this voice? (Its report says which voices it knows; one that says nothing runs Higgs only.)"""
        r = self.remotes._courier(pc)
        if not r.report:
            return True                                       # nothing known about it yet: ask it, and let its own answer say
        return model in other_pcs.courier_voice_models(r.report)

    def _log_courier(self, r, why: str) -> dict:
        """Every time a "needs an update" or "mismatch" line is given, the log says why (so the next report answers itself). Returns `update_facts`."""
        f = self.update_facts(r)
        self.log(f"Courier line shown for {r.label}: {why}. Device Courier build {other_pcs.courier_build_of(r.report)}, update carried here {f.get('carried')}, "
                 f"this MultiProxy's Courier {f.get('need')} ({f.get('state')})")
        return f

    def needs_newer_text(self, pc: str, model: str) -> str:
        r = self.remotes._courier(pc)
        self._log_courier(r, f"it does not list the voice '{model}'")
        return f"Courier needs update · Courier on `{r.label}` needs an update."

    async def accept_license(self, pc: str, model: str = DEFAULT_VOICE_MODEL) -> dict:
        """The player accepted a voice model's license for this device: tell it, and keep the record here too (which device, when, which version)."""
        version = self._version(model)
        r = self.remotes._courier(pc)
        if not self.supports(pc, model):
            raise VoiceEngineError(409, self.needs_newer_text(pc, model))
        try:
            await r.client.voice_post("license", {"licenseVersion": version, "from": self._this_pc_fn(), "model": model})
        except Exception as e:
            if "license version" in str(getattr(e, "message", e)):                  # a Courier too old to be asked about its voices: it said so itself
                raise VoiceEngineError(409, self.needs_newer_text(pc, model))
            raise
        d = self._license_data()
        rec = {"pc": r.id, "accepted_at": int(time.time()), "license_version": version}
        if model == DEFAULT_VOICE_MODEL:
            d.setdefault("pcs", {})[r.id.lower()] = rec
        else:
            d.setdefault("models", {}).setdefault(model, {})[r.id.lower()] = rec
        self.license_file.parent.mkdir(parents=True, exist_ok=True)
        self.license_file.write_text(readable_json.text(d), encoding="utf-8")
        await self._refresh(r)
        return rec

    @staticmethod
    def _device_says_accepted(rep: Optional[dict], model: str) -> bool:
        """Does that device's own report say it holds this voice's license? (A Courier from before the voices list said only Higgs's.)"""
        v = (rep or {}).get("voice") or {}
        if isinstance(v.get("licenses"), dict):
            return bool(v["licenses"].get(model))
        return bool(v.get("licenseAccepted")) if model == DEFAULT_VOICE_MODEL else False

    async def ensure_license(self, pc: str, model: str = DEFAULT_VOICE_MODEL) -> bool:
        """The player accepted this voice's license on this device: make sure that device really holds it. Our own note that we told it is not enough (the device may have
        lost its record), so ask the device itself, and tell it again when it doesn't have it. Returns True when it had to be told."""
        r = self.remotes._courier(pc)
        await self._refresh(r)
        if self.license_ok(r.id, model) and self._device_says_accepted(r.report, model):
            return False
        await self.accept_license(pc, model)
        return True

    # ---- what is known about that device ------------------------------------------------------------------------------------------------
    async def _refresh(self, r) -> None:
        try:
            self.remotes._apply_report(r, await r.client.fetch_report())
        except Exception:
            pass

    async def describe(self, pc: str, model: str = DEFAULT_VOICE_MODEL) -> dict:
        r = self.remotes._courier(pc)
        out = {"pc": r.id, "online": r.online is not False, "license": self.license_record(r.id, model), "licenseOk": self.license_ok(r.id, model),
               "licenseVersion": self._version(model), "model": model, "job": self.jobs[r.id].to_json() if r.id in self.jobs else None,
               "voice": (r.report or {}).get("voice"), "keptBytes": self.store.listing()["totalBytes"]}
        if r.online is not False:
            try:
                out["fit"] = await r.client.voice_get(f"fit?model={model}")
            except Exception as e:
                out["fit"] = None
                out["fitError"] = f"Can't reach `{r.label}` · `{r.label}` didn't answer ({getattr(e, 'message', e.__class__.__name__)})."
        return out

    # ---- Hear emotions samples made on that device (voice_emotions.py) --------------------------------------------------------------------
    def device_voice(self, pc: str) -> dict:
        """What the Hear emotions page needs to know about a device: its name, whether it answers, and the voice it reported last ("model", "state")."""
        r = self.remotes._courier(pc)
        return {"label": r.label, "reachable": r.client is not None and r.online is not False, "voice": dict((r.report or {}).get("voice") or {})}

    async def sample(self, pc: str, body: dict) -> tuple:
        """One sample line made by that device's Breeze: (the sound, the timing headers). Raises `courier_client.CourierTooOld` when that Courier doesn't know the request,
        and the plain voice errors for everything else (a device that stops answering becomes "<device> stopped answering...")."""
        import aiohttp
        r = self.remotes._courier(pc)
        try:
            return await r.client.voice_sample(body)
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
            raise VoiceEngineError(503, f"Can't reach `{r.label}` · `{r.label}` stopped answering. Make sure it's turned on.")

    # ---- install ----------------------------------------------------------------------------------------------------------------------
    def start_install(self, pc: str, source: str = "gaming-pc", model: str = DEFAULT_VOICE_MODEL) -> RemoteInstall:
        r = self.remotes._courier(pc)
        if source not in ("gaming-pc", "that-pc"):
            raise VoiceEngineError(400, "Unknown download option · MultiProxy didn't recognize that way to get the files.")
        self._version(model)
        if not self.supports(pc, model):
            raise VoiceEngineError(409, self.needs_newer_text(pc, model))
        live = self.jobs.get(r.id)
        if live and live.state == "running":
            return live
        if not self.license_ok(r.id, model):
            raise VoiceEngineError(403, f"License acceptance needed · Accept the `{VOICE_MODELS[model].name}` license for `{r.label}` first.")
        job = RemoteInstall(r.id, source, model)
        self.jobs[r.id] = job
        job.task = asyncio.ensure_future(self._run(r, job))
        return job

    def cancel(self, pc: str) -> bool:
        job = self.jobs.get(self.remotes._courier(pc).id)
        if job and job.state == "running":
            job.cancel = True
            return True
        return False

    def _gaming_free(self) -> Optional[int]:
        p = self.store.folder
        while not p.exists() and p.parent != p:
            p = p.parent
        try:
            return shutil.disk_usage(p).free
        except OSError:
            return None

    async def _tell_setup_end(self, r, reason: str, cancelled: bool = False) -> None:
        """This device stopped a setup before asking that one to install: tell it why, for its own log. An older Courier has no such request: ignored."""
        try:
            await r.client.voice_post("setup-end", {"reason": clean_text(reason, 300), "cancelled": cancelled}, timeout=5)
        except Exception:
            pass

    async def _run(self, r, job: RemoteInstall) -> None:
        asked_install = False          # once that device is asked to install, it knows how the setup ends
        try:
            try:
                info = await r.client.voice_get(f"fit?model={job.model}&setup={job.source}")          # (`setup`: it writes this one in its log; a look is not)
            except Exception:
                raise VoiceEngineError(502, f"Can't reach `{r.label}` · Turn `{r.label}` on, then press Try again.")
            fit = info["fit"]
            if fit["verdict"] == "refuse":
                raise VoiceEngineError(400, " ".join(fit["reasons"]).replace("this device", r.id))
            if job.source == "gaming-pc":
                await self._get_files_over(r, job, info)
            else:
                job.note("installing", f"{r.label} is downloading the voice files itself…")
            asked_install = True
            await self._install_there(r, job, "kept" if job.source == "gaming-pc" else "internet")
            job.state, job.stage, job.message = "done", "done", ""
            self.log(f"{VOICE_MODELS[job.model].name} is installed on {r.label}")
        except asyncio.CancelledError:
            job.state = "cancelled"
            raise
        except _Cancelled:
            job.state, job.message = "cancelled", ""
            if not asked_install:
                await self._tell_setup_end(r, "", cancelled=True)
            try:
                await r.client.voice_post("cancel")
            except Exception:
                pass
        except file_transfer.TransferError as e:
            job.state, job.error = "error", e.message.replace("{pc}", r.id)
            if e.status == 422 and "safety check" in e.message:
                job.bad_file = damaged_file(e.message)
        except LocalModelError as e:
            job.state, job.error = "error", e.message
            if "safety check" in e.message:
                job.bad_file = damaged_file(e.message)
        except VoiceEngineError as e:
            job.state, job.error = "error", e.message
        except Exception as e:
            job.state, job.error = "error", f"Setup stopped · Setting up the voice on `{r.label}` stopped ({getattr(e, 'message', e.__class__.__name__)})."
            self.log(f"{VOICE_MODELS[job.model].name} install on {r.label} failed: {e.__class__.__name__}: {clean_text(e, 200)}")
        if job.state == "error":
            self.log(f"{VOICE_MODELS[job.model].name} install on {r.label} failed: {clean_text(job.error, 200)}")
            if not asked_install:
                await self._tell_setup_end(r, job.error)
        await self._refresh(r)

    async def engine_check(self, pc: str) -> dict:
        """"Check for an update" for the voice on that device: the engine IT has installed (its own report, asked now) against the one this MultiProxy was tested with.
        `courierOld` is true when its Courier asks for other engine files than this device sends: setting up there would be refused (`_get_files_over`), so the player
        must not be told to uninstall first. `courierFix` says Update Courier would fix it (`update_fixes`)."""
        r = self.remotes._courier(pc)
        try:
            self.remotes._apply_report(r, await r.client.fetch_report())
            v = (r.report or {}).get("voice") or {}
            have = v.get("engineVersion") if v.get("installed") else None
            old = False
            if have and have != ENGINE_VERSION:
                model = str(v.get("model") or DEFAULT_VOICE_MODEL)
                info = await r.client.voice_get(f"fit?model={model}")
                ours = {(f.name, f.size, f.sha256) for b in self.engine.builds.values() for f in b.files}
                old = any((f["name"], f["size"], f["sha256"]) not in ours for f in info["files"] if f.get("role") == "engine")
        except Exception as e:
            raise VoiceEngineError(getattr(e, "status", 502), getattr(e, "message", f"Can't reach `{r.label}` · `{r.label}` didn't answer."))
        out = {"installed": have, "newest": ENGINE_VERSION, "upToDate": have == ENGINE_VERSION, "courierOld": old, "courierFix": old and self.update_fixes(r)}
        if old:
            state = self._log_courier(r, f"it asks for other engine files than {ENGINE_VERSION}").get("state")
            if state not in ("update", "other"):
                out["courierSays"] = SETUP_WORDS[state].format(device=r.label)
        return out

    async def _get_files_over(self, r, job: RemoteInstall, info: dict) -> None:
        """The files this device needs: fetched here first when they aren't kept yet (once), then copied to that device."""
        specs = {f.name: f for b in self.engine.builds.values() for f in b.files}
        for vm in self.engine.catalog.values():
            for f in vm.model_files() + vm.extra_files():
                specs[f.name] = f
        specs[self.engine.model.name] = self.engine.model          # the file this device runs now, under ITS OWN name (tests hand the engine a stand-in): it may be another way's file than the voice's first
        model_names = {f.name for f in self.engine.catalog[job.model].model_files() + self.engine.catalog[job.model].extra_files()}
        wanted = []
        for f in info["files"]:
            spec = specs.get(f["name"])
            if spec is None or spec.size != f["size"] or spec.sha256 != f["sha256"]:
                await self._refresh(r)          # judge the Courier on what it says now, not on a report from before it restarted
                mine = "none of that name" if spec is None else f"size {spec.size}, sha {spec.sha256[:12]}"
                state = self._log_courier(r, f"'{f['name']}' differs (the device: size {f['size']}, sha {str(f['sha256'])[:12]}; here: {mine})").get("state")
                raise VoiceEngineError(409, SETUP_WORDS.get(state, SETUP_OTHER).format(device=r.label))
            if not f["have"]:
                wanted.append(spec)
        if not wanted:
            return
        need_there = sum(s.size for s in wanted)
        free_there = info.get("freeDiskBytes")
        if free_there is not None and free_there < need_there + file_transfer.SPACE_MARGIN_BYTES:
            raise VoiceEngineError(507, f"Not enough disk space · `{r.label}` needs {gb(need_there)} more room, and only has {gb(free_there)} free.")
        need_here = self.store.missing_bytes(wanted)
        free_here = self._gaming_free()
        if need_here and free_here is not None and free_here < need_here + file_transfer.SPACE_MARGIN_BYTES:
            raise VoiceEngineError(507, f"Not enough disk space · Voice files need {gb(need_here)}, and only {gb(free_here)} is free here. "
                                        f"Let `{r.label}` download them itself instead.")
        # stage 1: fetch here, once (nothing to do when they are already kept)
        if need_here:
            job.total, job.done = need_here, 0
            job.note("preparing", "Downloading the voice files on this device (once)…")
            base = 0
            for spec in wanted:
                if self.store.has(spec):
                    continue
                size_before = base

                def on_bytes(n, size_before=size_before):
                    if job.cancel:
                        raise _Cancelled()
                    job.done = max(0, job.done + n)
                await self.store.get(spec, self._source_factory(), on_bytes)
        # stage 2: copy to that device
        job.done, job.total = 0, need_there
        base = 0
        for spec in wanted:
            role_word = "model" if spec.name in model_names else "engine"
            job.note("copying", f"Copying the voice {role_word} from this device to {r.label}…")
            tspec = {"kind": "voice", "model": "higgs-voice", "file": spec.name, "sha256": spec.sha256, "size": spec.size}

            def progress(done, total, speed, base=base):
                job.done, job.speed = base + done, speed

            def paused(msg):
                job.message = f"Waiting for {r.label} to answer. It will finish on its own."
            await file_transfer.send_file(r.client, tspec, self.store.path_of(spec.name), progress, lambda: job.cancel, on_pause=paused)
            base += spec.size
        job.done = job.total

    async def _install_there(self, r, job: RemoteInstall, source: str) -> None:
        job.note("installing", f"Setting up {VOICE_MODELS[job.model].name} on {r.label}…")
        job.done, job.total, job.speed = 0, 0, 0.0
        await r.client.voice_post("install", {"source": source, "model": job.model})
        while True:
            if job.cancel:
                raise _Cancelled()
            st = await r.client.voice_get("status")
            inst = st.get("install") or {}
            job.done, job.total = int(inst.get("done") or 0), int(inst.get("total") or 0)
            if inst.get("state") == "done" or (inst.get("state") is None and st.get("ready")):
                break
            if inst.get("state") in ("error", "cancelled"):
                job.reason = str(inst.get("reason") or "")
                raise VoiceEngineError(502, inst.get("error") or f"Install failed · `{VOICE_MODELS[job.model].name}` didn't install on `{r.label}`.")
            await asyncio.sleep(1.0)

    # ---- the rest of the engine's actions, on that device -------------------------------------------------------------------------------------
    async def act(self, pc: str, action: str, body: Optional[dict] = None, answer_now: bool = False) -> dict:
        """`answer_now` (a start or restart a person asked for): that device answers as soon as it is starting; how it ends arrives in its reports. An older Courier ignores
        it and answers when the loading is done."""
        if action not in ("start", "stop", "restart", "uninstall", "cancel", "select", "take", "design-file", "streaming", "own-remove", "profile-use", "profile-remove", "profile-dismiss"):
            raise VoiceEngineError(400, "Unknown action")
        r = self.remotes._courier(pc)
        if action == "streaming" and r.online is not False and (r.report or {}).get("voice", {}).get("streamRelay") is not True:
            await self._refresh(r)          # (it may have been updated since its last report)
        if action == "streaming" and r.online is not False and (r.report or {}).get("voice", {}).get("streamRelay") is not True:
            self._log_courier(r, "it can't stream")
            raise VoiceEngineError(409, STREAMING_OLD.format(device=r.label))          # (never sent: the older Courier has no such route)
        if action == "take" and r.online is not False and takes_supported(r.report) is False:
            await self._refresh(r)
        if action == "take" and r.online is not False and takes_supported(r.report) is False:
            self._log_courier(r, "it can't change how Breeze sounds")
            raise VoiceEngineError(409, TAKES_OLD.format(device=r.label))          # (never sent: the older Courier has no such route)
        try:
            if answer_now and action in ("start", "restart"):
                body = {**(body or {}), "answerNow": True}
            out = await r.client.voice_post(action, body or {}, timeout=600 if action in ("take", "profile-use") else 300 if action in ("start", "restart", "streaming", "own-remove", "profile-remove") else 60)
        except Exception as e:
            raise VoiceEngineError(getattr(e, "status", 502), getattr(e, "message", f"Can't reach `{r.label}` · `{r.label}` didn't answer."))
        await self._refresh(r)
        return out

    async def take_fit(self, pc: str, take: str) -> dict:
        from urllib.parse import quote
        r = self.remotes._courier(pc)
        if r.online is not False and takes_supported(r.report) is False:
            raise VoiceEngineError(409, TAKES_OLD.format(device=r.label))
        try:
            return await r.client.voice_get(f"take-fit?take={quote(take)}")
        except Exception as e:
            raise VoiceEngineError(getattr(e, "status", 502), getattr(e, "message", f"Can't reach `{r.label}` · `{r.label}` didn't answer."))

    async def engine_output(self, pc: str, since: int = 0, limit: int = 200) -> dict:
        r = self.remotes._courier(pc)
        return await r.client.voice_get(f"output?since={int(since)}&limit={int(limit)}")

    async def engine_log(self, pc: str) -> str:
        r = self.remotes._courier(pc)
        return (await r.client.voice_get("log")).get("log", "")

    # ---- the player's own voice clips: they live on the device that runs Higgs (voice_clips.py); here is how this device reaches those on another device -----------
    async def clips_list(self, pc: str, fresh: bool = False) -> list:
        """That device's clips list. For the screen (`fresh` False) the last list is answered at once and brought up to date in the background (clips_cache.py);
        `fresh` asks the device now (copying clips across needs the list as it is)."""
        r = self.remotes._courier(pc)

        async def ask() -> list:
            told = await self._told(pc)
            rows = (await self._clip_call(r, r.client.voice_get("clips"))).get("clips", [])
            if told:
                return rows
            return [{**row, "hasSkyrimNet": False} for row in rows if row.get("source") == "yours"]          # (its old SkyrimNet clips are never taken or shown)
        if fresh or r.online is False:
            self.clips_cache.forget(pc)
            return await ask()
        model = str(((r.report or {}).get("voice") or {}).get("model") or "")
        return await self.clips_cache.get((str(pc).lower(), model), ask)

    async def clips_audio(self, pc: str, voice: str, which: str = "") -> Optional[bytes]:
        from urllib.parse import quote
        r = self.remotes._courier(pc)
        if not await self._told(pc) and which != "yours":
            return None
        try:
            d = await r.client.voice_get(f"clips/audio?voice={quote(voice)}&which={quote(which)}")
        except Exception as e:
            if getattr(e, "status", None) == 404:
                return None
            raise VoiceEngineError(getattr(e, "status", 502), getattr(e, "message", f"Can't reach `{r.label}` · `{r.label}` didn't answer."))
        return base64.b64decode(d.get("wavB64") or "") or None

    async def clips_add(self, pc: str, voice: str, data: bytes, kind: str = "yours", words: Optional[str] = None, replace: bool = False) -> dict:
        """`replace` (kind "skyrimnet"): a voice SkyrimNet registered again replaces the clip kept there (Courier 40; an older one ignores it and answers without "replaced")."""
        r = self.remotes._courier(pc)
        await self._told(pc)          # (before the clip goes there: telling it afterwards would set the new one aside too)
        return await self._clip_change(pc, r, r.client.voice_post("clips/add", {"voice": voice, "kind": kind, "dataB64": base64.b64encode(data).decode("ascii"), **({"words": words} if words is not None else {}),
                                                                                **({"replace": True} if replace else {})}, timeout=120))

    async def _told(self, pc: str) -> bool:
        """That device knows SkyrimNet's blocklist as it is now (it is told here if not)."""
        return self.blocklist is None or await self.blocklist.tell(pc)

    async def clips_words(self, pc: str, voice: str, words: str) -> Optional[dict]:
        r = self.remotes._courier(pc)
        return (await self._clip_change(pc, r, r.client.voice_post("clips/words", {"voice": voice, "words": words}))).get("clip")

    async def clips_remove(self, pc: str, voice: str) -> dict:
        r = self.remotes._courier(pc)
        return await self._clip_change(pc, r, r.client.voice_post("clips/remove", {"voice": voice}))

    async def clips_forget(self, pc: str, voice: str, everything: bool) -> dict:
        """A deleted voice: SkyrimNet's clip of it goes from that device, or all its files. A Courier too old for it refuses (nothing else is removed instead)."""
        r = self.remotes._courier(pc)
        return await self._clip_change(pc, r, r.client.voice_post("clips/forget", {"voice": voice, "all": bool(everything)}))

    async def _clip_change(self, pc: str, r, coro) -> dict:
        """A clip changes on that device: its remembered list is forgotten before and after, so the next refresh shows the change (never a list asked for in between)."""
        self.clips_cache.forget(pc)
        try:
            return await self._clip_call(r, coro)
        finally:
            self.clips_cache.forget(pc)

    @staticmethod
    async def _clip_call(r, coro) -> dict:
        try:
            return await coro
        except VoiceEngineError:
            raise
        except Exception as e:
            raise VoiceEngineError(getattr(e, "status", 502), getattr(e, "message", f"Can't reach `{r.label}` · `{r.label}` didn't answer."))

    async def carry_clips(self, source: str, target: str) -> int:
        """Moving Higgs from `source` to `target` ("this" or a device's name): copy the player's clips and the kept SkyrimNet clips across, never replacing one
        the target already has and never removing anything from the source. Returns how many clips were copied. Raises when the target can't be reached."""
        if source == target:
            return 0

        async def listing(pc):
            return self.engine.clips.listing() if pc == "this" else await self.clips_list(pc, fresh=True)

        async def audio(pc, voice, which):
            return self.engine.clips.audio(voice, which) if pc == "this" else await self.clips_audio(pc, voice, which)

        have = {row["voice"]: row for row in await listing(target)}
        copied = 0
        for row in await listing(source):
            mine = have.get(row["voice"], {})
            for kind, which, present in (("yours", "yours", row["source"] == "yours" and row["supported"]),
                                         ("skyrimnet", "skyrimnet", row["hasSkyrimNet"])):
                if not present:
                    continue
                if kind == "yours" and mine.get("source") == "yours":
                    continue
                if kind == "skyrimnet" and mine.get("hasSkyrimNet"):
                    continue
                data = await audio(source, row["voice"], which)
                if not data:
                    continue
                words = (row.get("words") or "") if row["source"] == kind else ""          # (the list's words are the ones of the clip in use)
                if target == "this":
                    if kind == "yours":
                        self.engine.clips.add(row["voice"], data, words or None)
                    else:
                        self.engine.clips.keep_skyrimnet(row["voice"], data)
                else:
                    await self.clips_add(target, row["voice"], data, kind, words or None if kind == "yours" else None)
                if kind == "skyrimnet" and self.words is not None:
                    if words:
                        self.words.words_memory.put(hashlib.sha256(data).hexdigest(), row["voice"], words, typed=row.get("wordsFrom") == "typed")
                    if target == "this":
                        self.words.restore_words(self.engine.clips, row["voice"], data)
                    else:
                        await self.words.restore_remote_words(self, target, row["voice"], data)
                copied += 1
        return copied


class _Cancelled(Exception):
    pass
