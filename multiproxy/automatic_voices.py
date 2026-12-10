"""Automatic voices: the NPCs near the player get voices of their own, in the background (5.1, "NPC voices" job 1; design/mockup-npc-voices-r4.html).

Built on the shipped spike (part 1: `npc_voice_swap.py`, `npc_voice_design.py`). Every write into SkyrimNet goes through `NpcVoiceSwapper` (backup, journal, restore, recover), so nothing
is written without its backup. This module only decides WHO, WHEN and WHAT the voice is based on.

  * Who: SkyrimNet's nearby list (`Dashboard.nearby`), within the Ready voices range; nearest first; one at a time. Only characters SkyrimNet has a character for. A custom recording or a
    voice already chosen in SkyrimNet is kept (`check_eligibility`: doubt means keep). Only an NPC whose game voice type ships with the game or its official add-ons gets one
    (`game_voice_types`): any other type is a mod's own voice, and no type at all is doubt. Custom voice, chosen by hand, is not limited by this.
  * Someone SkyrimNet has no character for yet (a first meeting) is asked about again after `NO_CHARACTER_SECONDS`, and at once when a line is said under their name (`heard`).
    These asks have their own small allowance (`_unknown_due`), so they never take the place of someone not looked at yet.
  * The list shows only voices still to be made (waiting, being designed, getting ready). Everyone left alone is not listed; the log says why, once per NPC and reason.
  * The switch (`AutoStore.mode`): "on" | "later" | "off". Later looks at who is near and saves them, and designs and warms nothing by itself.
  * Everyone is saved first (On and Later): an eligible NPC with no voice is stored as soon as they are seen (`_save_for_later`: facts, the written description, what it is based
    on; `unmade`), so they can be made later with SkyrimNet closed. Voices made lists them as "not_made".
  * Make N voices and Retry N failed (`batch_start`): every "not_made" or "failed" row, one at a time, by hand, whatever the switch says. When the place itself stops working
    (not running, out of credits, unreachable) the batch ends, nobody else is marked, and `made_view` says why (`stopped`).
  * **Voices made** (`made_view`) is every NPC with a voice of ours, near or not, plus the failed and the excluded. The journal says what is in place in SkyrimNet (`sync`), so voices kept by
    Custom voice, by Fix this voice and by earlier versions are all there. Exclude puts the original back and keeps ours; Include again gives the same one back; Delete throws it away;
    a remake replaces the sound in place, so one that fails keeps the voice that was there.
  * A voice that fails is listed on Voices made and is not tried again by itself: the player presses its retry, or Retry N failed.
  * What it is based on (`based_on`): the written profile and/or the biography SkyrimNet holds (as written, shortened, never filled in), else race and sex, with a job when SkyrimNet
    plainly states one (`nvd.job_hint`). The reader is `profile_fn(dash, npc, key)` -> (text or None, "profile" | "profile_bio" | "bio" | None). A missing profile never stops a voice.
  * Background only: before EACH design (and each warm-up) `BackgroundGate.wait_reason()` is asked; a real line always wins (`busy_fn`).
  * Only in a quiet moment (`quiet_moment.QuietMoment`): no talk for 20 seconds and no fight. Talk or a fight stops a design that can be stopped (`Designer.can_stop`: This PC with
    Breeze loaded for Streaming voice); it is made again when quiet, and is no failure. One that can't be stopped (Standard voice, Cloud voice) finishes and its
    clip is HELD (`_held`): nothing is written to SkyrimNet until it is quiet, and the row reads Waiting meanwhile. The same holds a Cloud voice that was already asked for. A voice
    the player asked for by hand (a remake, an include) is not held.
  * SkyrimNet closed: the retry and Save & remake still make the voice, from what is stored for the NPC (the saved description; without one, one written from race and sex). The clip
    is KEPT on disk (`waiting/<name>.wav`, the entry's `waiting`), the row reads Added when you play, and `deliver` gives it the next time SkyrimNet answers, with the checks the
    swapper always does. A voice that was there stays until then. SkyrimNet's side changed meanwhile: nothing is overwritten and the row says why. SkyrimNet not answering, or not
    having the character (another save), is never a failure: it goes on waiting. The loop keeps a clip the same way when SkyrimNet goes away before it can be given, and
    starts no new design while SkyrimNet doesn't answer.
  * Warm at once: right after a voice is kept, it is made ready through Ready voices' own path (`warm_fn(voice_key)`), still one at a time and behind the same gate.
  * Where (voice_places.py): `pc` (this device), `device` (another device, `device` in the settings) or `cloud`. Until the player picks (`picked`), a local choice follows the
    speaking voice (`settle_where`), never to the cloud. A picked place stays, also while it is off.
    When nothing can make a voice there (`blocked_fn`), nobody is marked Failed: making waits. A voice that failed that way (also before this rule: an engine failure without
    `final`) is made again once a place works (`again`), near or not.
  * Use in cloud if needed (`cloud_if_needed`, default off): with a local choice, the cloud makes the one voice the local place can't (blocked, or the make failed), or the one that
    has waited `CLOUD_AFTER_BUSY_SECONDS` for a busy graphics card. The choice does not move and the next voice tries the local place again. The cloud's own troubles apply.
  * Settings: a small store in the settings folder (`automatic-voices.json`, atomic writes): `enabled` (On; default off), `later`, `where`, `device`, `picked`, `cloud_if_needed`, and per NPC `locked`, `keep_game_voice`,
    `strength` (1 to 10 or none).
  * Off means nothing new is made by itself: no look, no design, no write. A voice already given to SkyrimNet still finishes getting ready, and one the player asked for by hand
    that is waiting for SkyrimNet is still given (turning it off drops the clips the loop itself kept). What is saved for later stays listed.
"""
import asyncio
import dataclasses
import hashlib
import json
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import cloud_voice
import game_voice_types
import npc_voice_design as nvd
import npc_voice_swap as nvs
import one_settings
import readable_json
from skyrimnet_dashboard import DashboardError, Incompatible, Npc, game_id
from voice_engine import VoiceEngineError

FILE = "automatic-voices.json"
WHERES = ("pc", "device", "cloud")
DEFAULT_WHERE = "pc"
BASED_ON = ("profile", "profile_bio", "bio", "job", "race_sex")
POLL_SECONDS = 15.0
CHECK_AGAIN_SECONDS = 300.0         # an NPC left alone is looked at again after this long (and everyone is after a restart or an update: nothing about it is saved)
ASK_AGAIN_SECONDS = 30.0            # SkyrimNet didn't answer about this NPC: asked again after this long
NO_CHARACTER_SECONDS = 30.0         # SkyrimNet has no character for them yet: asked again after this long (`_unknown_due` says how many at a time)
HEARD_LOOK_SECONDS = 5.0            # a line from someone with no character brings the next look forward, unless they were asked about this recently
COMBAT_LOOK = 4                     # the nearest NPCs asked whether they are fighting
CHECKS_PER_STEP = 8                 # characters looked at (three small reads each) in one go
RETRY_SECONDS = 120.0               # an NPC whose voice failed is tried again after this long
CREDITS_CHECK_SECONDS = 1800.0      # Cloud voice out of credits: the balance is looked at this often (about every 30 minutes)
NET_BACKOFF = (30.0, 60.0, 120.0, 300.0, 600.0)          # Cloud voice can't be reached: wait this long, then longer, then every 10 minutes
DEFAULT_RADIUS_UNITS = 2000
IN_PLACE = ("done", "restore-pending", "restore-partial", "running")          # journal states in which our voice may still be what SkyrimNet has
DESCRIPTION_MAX = 1000             # Made from, edited by hand
REMAKE_WAIT_SECONDS = 300.0        # a remake by hand waits at most this long for a line, or the background design, to finish
WATCH_SECONDS = 0.25               # while a design that can be stopped runs, talk is looked for this often
WATCH_COMBAT_SECONDS = 2.0         # ...and SkyrimNet is asked about a fight this often
NOTICE_SECONDS = 30.0
CLOUD_AFTER_BUSY_SECONDS = 120.0   # Use in cloud if needed: a voice that has waited this long for a busy graphics card is made in the cloud
STEP_IN_WHY = {"not_running": "the voice on this device isn't running", "no_device": "the other device's voice isn't running", "too_old": "the other device needs an update",
               "cant": "the running voice can't make one", "no_file": "the voice needs one more download to make one", "busy": "the graphics card stayed busy for 2 minutes", "failed": "the local make failed"}          # (log only)

# Statuses (quoted in the handoff; the screen shows them as they are).
ST_READY, ST_GETTING, ST_DESIGNING, ST_WAITING = "Ready", "Getting ready", "Designing...", "Waiting"
ST_FAILED = "Failed"
MODES = ("on", "later", "off")
WORDS = {"cloud_missing": "Cloud voices aren't available yet.",
         "remake_failed": "Couldn't make a new voice · The one that was there is still in place."}
FAILS = {          # Voices made: (the summary on hover, "Why it failed")
    "timeout": ("Voice engine didn't answer", "Voice engine did not answer."),
    "engine": ("Voice engine couldn't make it", "Voice engine couldn't make this voice."),
    "cloud": ("Cloud couldn't make it", "Cloud couldn't make this voice."),
    "skyrimnet": ("SkyrimNet didn't take it", "SkyrimNet didn't take the voice."),
    "facts": ("Not enough saved about them", "Not enough saved to make a voice. Try again while Skyrim runs."),
}
CLOUD_WHY = {"credits": "Breeze's free credits for today are used up.", "net": "Can't reach Breeze right now.", "key": "Breeze says the key doesn't work. Check it in Providers."}
NOT_GIVEN = {          # why SkyrimNet's side no longer takes a voice (the swapper's short reasons, as whole sentences)
    nvs.WORDS["recording"]: "SkyrimNet now has a custom recording for them.",
    nvs.WORDS["voice"]: "SkyrimNet now has a voice chosen for them.",
    nvs.WORDS["ours"]: "SkyrimNet now has a voice chosen for them.",
}
CLIP_GONE = "The saved voice clip is missing, so nothing was changed."
WAITING_DIR = "waiting"          # clips made while SkyrimNet didn't answer
KEPT_FIELDS = ("description", "based_on", "traits", "edited", "homeland", "based_hold", "where", "seed", "made_at")


def latest(e: dict) -> dict:
    """The entry as its newest voice: one waiting for SkyrimNet is told over the one in place."""
    w = e.get("waiting")
    return {**e, **{k: w.get(k) for k in KEPT_FIELDS}} if w else e


def engine_why(ex: Exception) -> str:
    """What a failed make says on the row: the engine's own reason when it gave one, else "" (the standard line)."""
    return " ".join(str(ex.message).replace("**", "").split())[:300] if isinstance(ex, VoiceEngineError) else ""


def excluded(e: dict) -> bool:
    """Left on their original voice by the player (Exclude; the earlier "keep their game voice" and bin count too)."""
    return bool(not e.get("op") and (e.get("excluded") or e.get("removed") or e.get("keep_game_voice")))


# ---- the designer ----
class Designer:
    """Makes one clip from a written description. `design(description, sentence, seed) -> wav bytes`. `can_stop`: cancelling it really ends the work."""

    can_stop = False

    async def design(self, description: str, sentence: str, seed: int) -> bytes:
        raise NotImplementedError


class PcDesigner(Designer):
    """A voice engine's own `design_clip`: this device's, or the one on the other device (voice_remote.RemoteVoiceEngine)."""

    def __init__(self, engine):
        self.engine = engine

    @property
    def can_stop(self) -> bool:
        return bool(getattr(self.engine, "design_can_stop", False))

    async def design(self, description: str, sentence: str, seed: int) -> bytes:
        return await self.engine.design_clip(description, sentence, seed)


class CloudBehind(Designer):
    """A take the player asks for with Use in cloud if needed ticked: the local maker, and the cloud when it can't. When the cloud can't either, the local reason is what is said."""

    def __init__(self, auto: "AutomaticVoices", local: Designer, why_not: str):
        self.auto, self.local, self.why_not = auto, local, why_not
        if why_not:          # (known up front: the cloud's short line is used)
            self.sentence = cloud_voice.AUTO_SENTENCE

    async def design(self, description: str, sentence: str, seed: int) -> bytes:
        failed: Optional[Exception] = None
        if not self.why_not:
            try:
                return await self.local.design(description, sentence, seed)
            except Exception as ex:
                failed = ex
                self.auto.log(f"Automatic voices: a voice could not be designed ({why_failed(ex)}).")
        other = await self.auto.stand_in("failed" if failed else self.auto.blocked_fn(self.auto.store.where))
        if other is not None:
            try:
                return await other.design(description, sentence, seed)
            except cloud_voice.CloudTrouble as ex:
                self.auto._cloud_trouble(ex.code)
                self.auto.log(f"Automatic voices: Cloud voice trouble ({ex.code}).")
        if failed is not None:
            raise failed
        raise VoiceEngineError(409, self.why_not)


def why_failed(ex: Exception) -> str:
    """What a failed make says in the log: the engine's own message, else the kind of error."""
    return " ".join(str(getattr(ex, "message", "") or f"{ex.__class__.__name__}: {ex}").split())[:300].rstrip(" :")


def clean_strength(v) -> Optional[int]:
    if v is None or isinstance(v, bool):
        return None
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if 1 <= n <= 10 else None


# ---- the settings ----
class AutoStore:
    """`<folder>/automatic-voices.json`: {"enabled", "where", "cloud_if_needed", "npcs": {key: {"uuid", "name", "locked", "keep_game_voice", "strength", "volume", "seed", "op", "voice", "based_on", "removed"}}}.
    Written atomically (a temp file, then replace); a damaged file reads as the defaults."""

    def __init__(self, folder):
        self.path = Path(folder) / FILE
        self._lock = threading.RLock()
        self.data = self._load()

    def _load(self) -> dict:
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            d = {}
        d = d if isinstance(d, dict) else {}
        npcs = d.get("npcs") if isinstance(d.get("npcs"), dict) else {}
        if one_settings.redirected(self.path):          # the switches are in the settings file; the file keeps the NPCs
            try:
                d = one_settings.load(self.path)
            except (OSError, ValueError):
                d = {}
            d = d if isinstance(d, dict) else {}
        return {"enabled": d.get("enabled") is True, "later": d.get("later") is True, "where": d.get("where") if d.get("where") in WHERES else DEFAULT_WHERE, "cloud_if_needed": d.get("cloud_if_needed") is True,
                "device": str(d.get("device") or ""), "picked": d.get("picked") is True,
                "npcs": {str(k): v for k, v in npcs.items() if isinstance(v, dict)}}

    def _save(self) -> None:
        with self._lock:
            data = self.data
            if one_settings.save(self.path, {k: data[k] for k in ("enabled", "later", "where", "cloud_if_needed", "device", "picked")}):
                try:                                    # the file's own switches stay as they were (an earlier version still reads them)
                    old = json.loads(self.path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    old = {}
                data = {**(old if isinstance(old, dict) else {}), "npcs": data["npcs"]}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(readable_json.text(data), encoding="utf-8")
            os.replace(tmp, self.path)

    @property
    def enabled(self) -> bool:
        return self.data["enabled"]

    @property
    def mode(self) -> str:
        """The switch: "on" | "later" | "off". (`enabled` is only On, so an earlier version reads Later as off.)"""
        return "on" if self.data["enabled"] else "later" if self.data["later"] else "off"

    @property
    def where(self) -> str:
        return self.data["where"]

    @property
    def cloud_if_needed(self) -> bool:
        return self.data["cloud_if_needed"]

    def set(self, **fields) -> None:
        with self._lock:
            self.data.update(fields)
            self._save()

    def npc(self, key: str) -> dict:
        return self.data["npcs"].get(key) or {}

    def update_npc(self, key: str, **fields) -> dict:
        with self._lock:
            e = self.data["npcs"].setdefault(key, {})
            e.update(fields)
            self._save()
            return e

    def replace_npc(self, key: str, entry: dict) -> None:
        with self._lock:
            self.data["npcs"][key] = entry
            self._save()

    def by_uuid(self, uuid: str) -> Optional[str]:
        for k, e in self.data["npcs"].items():
            if e.get("uuid") == uuid:
                return k
        return None

    def strength_for_name(self, name: Optional[str]) -> Optional[int]:
        """The strength of the one NPC with this name (a name two NPCs share is never matched: names are labels)."""
        if not name:
            return None
        hits = [e for e in self.data["npcs"].values() if str(e.get("name", "")).casefold() == name.strip().casefold()]
        return clean_strength(hits[0].get("strength")) if len(hits) == 1 else None

    def strength_for_voice(self, voice_key: Optional[str]) -> Optional[int]:
        if not voice_key:
            return None
        for e in self.data["npcs"].values():
            if e.get("voice") == voice_key and e.get("op") and not e.get("removed"):
                return clean_strength(e.get("strength"))
        return None

    def volume_for_voice(self, voice_key: Optional[str]) -> Optional[int]:
        """The Custom volume step (1 to 10) of the NPC whose voice this is, or None for "Same as the other voices" (Voice volume, voice_volume.py)."""
        if not voice_key:
            return None
        for e in self.data["npcs"].values():
            if e.get("voice") == voice_key and e.get("op") and not e.get("removed"):
                return clean_strength(e.get("volume"))
        return None

    def kept_game_voices(self) -> list:
        """The game voices (voice types) some NPC has asked to keep: Automatic voices gives none of them to anyone else."""
        return sorted({str(e["game_voice"]) for e in self.data["npcs"].values() if e.get("keep_game_voice") and e.get("game_voice")})


@dataclass
class _Seen:
    npc: object
    key: Optional[str] = None
    verdict: Optional[object] = None
    checked: float = -1e9


class AutomaticVoices:
    """`dashboard_fn()` -> Dashboard. `swapper_fn(dash)` -> NpcVoiceSwapper. `designer_fn(where)` -> Designer or None. `warm_fn(voice_key)` (async) -> bool makes a kept voice ready
    (Ready voices' path). `gate` is background_gate.BackgroundGate. `busy_fn()` says a real line is being made or waits. `radius_fn()` is the Ready voices range in game units."""

    def __init__(self, store: AutoStore, dashboard_fn: Callable, swapper_fn: Callable, designer_fn: Callable, warm_fn: Optional[Callable] = None, gate=None,
                 busy_fn: Callable[[], bool] = lambda: False, radius_fn: Callable[[], int] = lambda: DEFAULT_RADIUS_UNITS, log: Callable[[str], None] = lambda m: None,
                 profile_fn: Optional[Callable] = None, clock: Callable[[], float] = time.monotonic, forget_fn: Optional[Callable] = None,
                 on_changed: Callable = lambda uuid: None, wall: Callable[[], float] = time.time, quiet=None,
                 location_fn: Callable[[], str] = lambda: "this", blocked_fn: Callable[[str], str] = lambda where: ""):
        self.location_fn, self.blocked_fn = location_fn, blocked_fn          # voice_places.VoicePlaces: where the voice runs, and why a local choice can't make one now
        self.quiet = quiet                # quiet_moment.QuietMoment (None: never held)
        self.first_fn: Callable[[], bool] = lambda: False          # a pinned voice is still getting ready (ready_voices.ReadyVoices.waiting): that comes first
        self.on_stopped: Callable[[], None] = lambda: None          # a design really ended for talk or a fight (the timing notes)
        self._held: dict = {}             # character key -> a finished design waiting for a quiet moment
        self._writing = asyncio.Lock()    # a kept clip being given, and Exclude / Delete putting a voice back: one at a time
        self._handing: Optional[str] = None      # character key whose kept clip is being given now
        self._deliver_at = -1e9           # when SkyrimNet was last tried for the kept clips
        self._by_hand: set = set()        # voice keys the player asked for: made ready without waiting for quiet
        self._combat_at = -1e9
        self.forget_fn, self.on_changed, self.wall = forget_fn, on_changed, wall          # forget_fn(voice_key, npc name) throws a deleted voice's files away
        self.folder = store.path.parent
        self.voices = nvd.VoiceStore(self.folder)
        self._getting: set = set()        # voice keys given to SkyrimNet and not yet made ready
        self._remaking: dict = {}         # character key -> the task of a remake asked for by hand
        self._giving: Optional[str] = None       # uuid whose background voice is being given to SkyrimNet
        self._basis: dict = {}            # uuid -> (what the voice being designed is based on, the hold used or None)
        self._homes: dict = {}            # key -> homeland told now, for a voice made before it was saved with it
        self._homes_sure: set = set()     # ... and those SkyrimNet could see when asked (the others are asked again later)
        self._enriched: set = set()       # character keys whose game ID, race and voice were asked for
        self._notice: tuple = ("", -1e9)
        self._batch: Optional[dict] = None       # Make N voices / Retry N failed: {"keys", "at", "key", "stop", "task"}
        self._batch_stopped: tuple = (None, -1e9)      # why a batch ended early: ({"code", "detail"}, when)
        self._writing_by_hand: set = set()       # character keys whose by-hand voice is being given to SkyrimNet now (never cancelled there)
        self._synced: tuple = ()          # the journal as last read by `sync`
        self._op_types: dict = {}         # {op id: the plain Type word saved with that voice when it was made} (npc_type), from the journal
        self.store, self.dashboard_fn, self.swapper_fn, self.designer_fn, self.warm_fn = store, dashboard_fn, swapper_fn, designer_fn, warm_fn
        self.gate, self.busy_fn, self.radius_fn, self.log, self.clock = gate, busy_fn, radius_fn, log, clock
        self.profile_fn = profile_fn or default_profile
        self.seen: dict = {}              # uuid -> _Seen (everyone from the last good look, nearest first in `order`)
        self.order: list = []
        self.sight = "waiting"            # "ok" | "cant_see" | "waiting"
        self.paused = False
        self.designing: Optional[str] = None     # uuid being designed
        self.warming: Optional[str] = None       # voice key being made ready
        self.waiting_why: Optional[str] = None
        self._cancelled: set = set()      # uuids skipped until the player carries on or turns it off and on
        self._failed: dict = {}           # uuid -> when its voice last failed
        self._told: set = set()           # (uuid, reason) already written to the log
        self._heard: set = set()          # names (casefolded) of people with no character who have just had a line
        self._warm_failed: dict = {}      # voice key -> when making it ready last failed
        self._game_voice: dict = {}       # character key -> the voice type the game gave them (from SkyrimNet's actor route; the nearby read often has none)
        self._to_warm: list = []          # voice keys kept and not yet made ready
        self._warm: set = set()           # voice keys known to be ready
        self._last_poll = -1e9
        self._poke = False
        self._task: Optional[asyncio.Task] = None     # the design in progress (the only thing cancel() stops)
        self._runner = None
        self._abort = False
        self._recovered = False
        self._announced = False
        self._said: set = set()
        self._credits_at = -1e9          # when the balance was last looked at
        self._net_until = -1e9           # Cloud voice unreachable: no new try before this
        self._net_fails = 0
        self._busy_since: Optional[float] = None          # when the voice now waiting first found the graphics card busy
        self.trouble: Optional[str] = None     # a cloud maker's trouble for the card's status line: "credits" | "net" | "key" (None: none; the cloud designer sets it when it lands)

    # ---- settings the screen changes ----
    def set_enabled(self, on: bool) -> None:
        self.set_mode("on" if on else "off")

    def set_mode(self, mode: str) -> bool:
        """On, Later or Off. Never stops a voice the player asked for by hand."""
        if mode not in MODES:
            return False
        self.store.set(enabled=mode == "on", later=mode == "later")
        self._cancelled.clear()
        self._poke = True
        if mode != "on":
            self.cancel_current()
            self.waiting_why = None
            self._held.clear()
            self._to_warm = [v for v in self._to_warm if v in self._getting]          # (a voice already given still gets ready)
        if mode == "off":
            self.seen, self.order, self.sight, self._announced = {}, [], "waiting", False
            for key, e in list(self.store.data["npcs"].items()):
                if (e.get("waiting") or {}).get("auto"):
                    self._drop_kept(key)
        return True

    def set_where(self, where: str, device: str = "", picked: bool = False) -> bool:
        """`picked`: the player pressed it (it then stays where they put it). `device`: the other device they chose to make voices."""
        if where not in WHERES:
            return False
        self.store.set(where=where, **({"picked": True} if picked else {}), **({"device": device} if device else {}))
        self._poke = True
        self.trouble, self._net_fails, self._net_until = None, 0, -1e9          # (a trouble belongs to the maker that had it)
        return True

    # ---- use in cloud if needed ----
    def set_cloud_if_needed(self, on: bool) -> None:
        self.store.set(cloud_if_needed=bool(on))
        self._busy_since, self._poke = None, True

    def cloud_behind(self) -> bool:
        """The box is ticked, the choice is a local one and a cloud maker is set up and checked."""
        return self.store.cloud_if_needed and self.store.where != "cloud" and self.designer_fn("cloud") is not None

    def covered(self) -> bool:
        """The cloud would step in right now (its credits are not used up, and it is not being waited out)."""
        return self.cloud_behind() and self.trouble != "credits" and not (self.trouble == "net" and self.clock() < self._net_until)

    async def stand_in(self, why: str, name: str = "") -> Optional[Designer]:
        """The cloud maker for one voice the local place can't make, or None. The log says that it stepped in, and why."""
        if not self.cloud_behind() or not await self._cloud_can_go():
            return None
        designer = self.designer_fn("cloud")
        if designer is not None:
            self.log(f"Automatic voices: the cloud is making {name + chr(39) + 's voice' if name else 'a voice'} ({STEP_IN_WHY.get(why, why)}).")
        return designer

    def with_cloud(self, designer, why: str) -> tuple:
        """(maker, why not) for a take the player asks for: with the box ticked, the cloud stands behind the local maker."""
        if designer is None or not self.covered():
            return designer, why
        return CloudBehind(self, designer, why), ""

    def settle_where(self) -> str:
        """Until the player picks a place, a local choice follows where the voice runs (this device, or another one). The cloud is never chosen by itself: it costs money."""
        where = self.store.where
        if where != "cloud" and not self.store.data["picked"]:
            here = "pc" if str(self.location_fn() or "this") == "this" else "device"
            if where != here:
                self.set_where(here)
                return here
        return where

    def _nobody_could(self, where: str, ex: Optional[Exception] = None) -> bool:
        """The failure is the place's, not this NPC's: the voice isn't running, the device is gone or too old, or it stayed busy."""
        return where != "cloud" and bool(self.blocked_fn(where) or getattr(ex, "status", None) in (409, 503))

    def _revive(self) -> None:
        """A place works: the voices that failed only because there was none are made again. (A failure made while the place did work says `final`; older ones say nothing.)"""
        for key, e in list(self.store.data["npcs"].items()):
            f = e.get("failed")
            if (f and not e.get("again") and not f.get("final") and f.get("summary") == FAILS["engine"][0] and e.get("where") != "cloud"
                    and e.get("uuid") and not e.get("op") and not excluded(e)):
                self.store.update_npc(key, again=True)
                self._failed.pop(e["uuid"], None)
                self._reset_verdict(e["uuid"])
                self._poke = True

    def _key_of(self, uuid: str) -> Optional[str]:
        s = self.seen.get(uuid)
        return (s.key if s else None) or self.store.by_uuid(uuid)

    def _entry(self, uuid: str, **fields) -> Optional[dict]:
        key = self._key_of(uuid)
        if not key:
            return None
        s = self.seen.get(uuid)
        base = {"uuid": uuid, "name": s.npc.name if s else self.store.npc(key).get("name", "")}
        return self.store.update_npc(key, **{**{k: v for k, v in base.items() if not self.store.npc(key).get(k)}, **fields})

    def set_locked(self, uuid: str, locked: bool) -> bool:
        return self._entry(uuid, locked=bool(locked)) is not None

    def set_keep_game_voice(self, uuid: str, keep: bool) -> bool:
        s = self.seen.get(uuid)
        extra = {"game_voice": getattr(s.npc, "voice", None)} if s and getattr(s.npc, "voice", None) else {}
        return self._entry(uuid, keep_game_voice=bool(keep), **extra) is not None

    def set_volume(self, uuid: str, volume) -> bool:
        """Give one voice its own volume step (1 to 10), or None for "Same as the other voices"."""
        if volume is not None and clean_strength(volume) is None:
            return False
        return self._entry(uuid, volume=clean_strength(volume)) is not None

    def set_strength(self, uuid: str, strength) -> bool:
        if strength is not None and clean_strength(strength) is None:
            return False
        return self._entry(uuid, strength=clean_strength(strength)) is not None

    # ---- controls for what is running ----
    def pause(self) -> None:
        self.paused = True

    def carry_on(self) -> None:
        self.paused = False
        self._cancelled.clear()
        self._poke = True

    def cancel_current(self) -> None:
        if self._task is not None and not self._task.done():
            self._abort = True
            self._task.cancel()

    def _reset_verdict(self, uuid: str) -> None:
        s = self.seen.get(uuid)
        if s:
            s.verdict, s.checked = None, -1e9

    def cancel(self) -> None:
        """Stop the design in progress and leave everyone still waiting alone until the player carries on."""
        self._cancelled |= {u for u in self.order if self._wants(u)}
        if self.designing:
            self._cancelled.add(self.designing)
        self._held.clear()
        self.cancel_current()

    # ---- clips waiting for SkyrimNet ----
    def _kept_path(self, key: str) -> Path:
        return self.folder / WAITING_DIR / (nvd.safe_name(key) + ".wav")

    def _keep(self, key: str, wav: bytes, record: dict, **facts) -> None:
        """Keep a finished clip on disk until SkyrimNet answers. The voice that is in place, if any, is not touched."""
        path = self._kept_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(wav)
        os.replace(tmp, path)
        waiting = {**record, "op": self.store.npc(key).get("op"), "sha256": hashlib.sha256(wav).hexdigest(), "made_at": self.wall()}
        self.store.update_npc(key, **facts, waiting=waiting, failed=None, again=False, not_added=None)
        self._deliver_at = -1e9
        self.log(f"Automatic voices: {self.store.npc(key).get('name') or key}'s voice is made and waits for SkyrimNet.")

    def kept_clip(self, key: str) -> Optional[bytes]:
        w = self.store.npc(key).get("waiting")
        if not w:
            return None
        try:
            wav = self._kept_path(key).read_bytes()
        except OSError:
            return None
        return wav if hashlib.sha256(wav).hexdigest() == w.get("sha256") else None

    def _unlink_kept(self, key: str) -> None:
        try:
            self._kept_path(key).unlink(missing_ok=True)
        except OSError:
            pass          # (a file left behind is never used: the entry no longer names it)

    def _drop_kept(self, key: str) -> None:
        if self.store.npc(key).get("waiting"):
            self.store.update_npc(key, waiting=None)
            self._unlink_kept(key)

    @staticmethod
    def _answers(dash) -> bool:
        try:
            dash.check_compatible()
            return True
        except DashboardError:
            return False

    async def deliver(self) -> Optional[str]:
        """Give one kept clip to SkyrimNet, if it answers now. "added", "not added" (SkyrimNet's side changed: the row says why) or None (nothing to do, or still waiting)."""
        keys = [k for k, e in list(self.store.data["npcs"].items()) if e.get("waiting") and not excluded(e) and k not in self._remaking]
        if not keys or self.clock() - self._deliver_at < POLL_SECONDS:
            return None
        self._deliver_at = self.clock()
        own = [k for k in keys if self.store.npc(k)["waiting"].get("auto")]          # the loop's own: not while it is off, and only in a quiet moment
        watching = self.store.mode != "off"
        if own and watching and not self.paused and self.quiet is not None:
            await asyncio.to_thread(self.look_for_combat)
        if not watching or self.paused or self._noisy():
            keys = [k for k in keys if k not in own]
        if not keys:
            return None
        try:
            dash = await asyncio.to_thread(self.dashboard_fn)
        except DashboardError:
            return None
        if not await asyncio.to_thread(self._answers, dash):
            return None
        self.sync()
        for key in keys:
            async with self._writing:
                self._handing = key
                try:
                    got = await self._hand_over(dash, key)
                except DashboardError as ex:
                    self.log(f"Automatic voices: a waiting voice could not be given yet ({ex.message}).")
                    got = None
                finally:
                    self._handing = None
            if got:
                self._deliver_at = -1e9          # (the next one at once)
                return got
        return None

    async def _hand_over(self, dash, key: str) -> Optional[str]:
        e = self.store.npc(key)
        w = e.get("waiting")
        if not w or excluded(e) or key in self._remaking:
            return None
        had = bool(w.get("op"))
        if e.get("op") != w.get("op"):
            return self._not_added(key, bool(e.get("op")), nvs.WORDS["changed_since"])
        wav = self.kept_clip(key)
        if wav is None:
            return self._not_added(key, had, CLIP_GONE)
        swapper = self.swapper_fn(dash)
        clip = (wav, w["sentence"], w["description"])
        if had:
            res = await swapper.replace_clip(w["op"], *clip, w["seed"])
        else:
            for op in list(swapper.journal.load()["ops"].values()):          # SkyrimNet went away in the middle of giving it: that is put back first
                if op.get("key") == key and op.get("state") == "restore-pending":
                    await swapper.restore(op["id"])
            npc = await asyncio.to_thread(self._npc_of, dash, key)
            note = {"auto": True, **{k: w.get(k) for k in ("based_on", "where", "traits", "edited", "homeland", "based_hold")}}
            res = await swapper.swap(npc, w["seed"], clip=clip, note=note, wanted=lambda: self.store.npc(key).get("waiting") == w and not excluded(self.store.npc(key)))
        if res.ok:
            self.store.update_npc(key, op=res.op_id, voice=res.voice_id, source="auto", failed=None, again=False, saved=True, removed=False, not_added=None, waiting=None,
                                  made_at=self.wall(), unmade=False, **{k: w.get(k) for k in KEPT_FIELDS if k != "made_at"})
            self._unlink_kept(key)
            if not w.get("auto"):
                self._by_hand.add(res.voice_id)
            self._queue_warm(res.voice_id)
            self._changed(e.get("uuid") or "")
            self.log(f"Automatic voices: {e.get('name') or key}'s waiting voice was given to SkyrimNet.")
            return "added"
        # (not having the character is not a change: another save may be loaded, or none yet)
        if res.state in ("unreached", "deferred", "cancelled") or res.reason in (nvs.WORDS["no_answer"], nvs.WORDS["no_character"]) or not await asyncio.to_thread(self._answers, dash):
            return None
        return self._not_added(key, had, res.reason)

    def _not_added(self, key: str, had: bool, reason: str) -> str:
        """A kept clip SkyrimNet's side no longer takes: nothing there is overwritten, the clip is dropped and the row says why."""
        why = NOT_GIVEN.get(reason, reason or FAILS["skyrimnet"][1])
        self.log(f"Automatic voices: {self.store.npc(key).get('name') or key}'s voice could not be given to SkyrimNet ({why}).")
        self._drop_kept(key)
        if had:
            self.store.update_npc(key, not_added=why)
        else:
            self._mark_failed(key, "skyrimnet", why=why)
        return "not added"

    # ---- what the journal says is in place ----
    def journal(self) -> nvs.Journal:
        return nvs.Journal(self.folder)

    def sync(self) -> None:
        """Bring the list in step with SkyrimNet's journal: a voice kept by Custom voice, Fix this voice or an earlier version appears, and one put back elsewhere counts as excluded."""
        with self.store._lock:
            try:
                st = (self.folder / nvs.JOURNAL).stat()
                stamp = (st.st_mtime_ns, st.st_size)
            except OSError:
                return
            if stamp == self._synced:          # (asked for every row of every screen: only a changed journal is read again)
                return
            ops = self.journal().load()["ops"]
            self._op_types = {i: o["type"] for i, o in ops.items() if isinstance(o.get("type"), str) and o["type"]}
            newest: dict = {}
            for op in ops.values():
                k = op.get("key")
                if k and op.get("state") == "done" and (k not in newest or op.get("started", 0) >= newest[k].get("started", 0)):
                    newest[k] = op
            for key, e in list(self.store.data["npcs"].items()):
                op = ops.get(e.get("op") or "")
                if op is not None and op.get("state") not in IN_PLACE and key not in newest:
                    self._drop_kept(key)
                    self.store.update_npc(key, op=None, excluded=True, saved=True)
            for key, op in newest.items():
                e = self.store.npc(key)
                if e.get("op") == op["id"] and e.get("made_at"):
                    continue
                got = self.voices.load(key)
                voice = (op.get("wrote") or {}).get("voice_id")
                auto = bool(op.get("auto"))
                new = {"op": op["id"], "voice": voice, "uuid": op.get("uuid") or e.get("uuid"), "name": op.get("name") or e.get("name", ""), "excluded": False, "removed": False,
                       "keep_game_voice": False, "failed": None, "saved": True, "made_at": op.get("finished") or op.get("started"), "where": op.get("where") or "pc",
                       "based_on": op.get("based_on"), "homeland": op.get("homeland"), "based_hold": op.get("based_hold"), "source": "auto" if auto else op.get("source") or "other", "traits": op.get("traits"), "edited": bool(op.get("edited"))}
                if op.get("type"):
                    new["type"] = op["type"]
                if got:
                    new["description"], new["seed"] = got[0].description, got[0].seed
                if e.get("op") != op["id"]:          # another voice was given since: it wins over one still waiting
                    self._drop_kept(key)
                    new["not_added"] = None
                self.store.update_npc(key, **new)
            self._synced = stamp

    def _facts(self, npc) -> dict:
        """What Voices made shows about the person, from what SkyrimNet said (nothing it did not say)."""
        f = {"uuid": npc.uuid, "name": npc.name, "race": npc.race, "gender": npc.gender, "form_id": game_id(npc.form_id), "game_voice": npc.voice}
        return {k: v for k, v in f.items() if v}

    def enrich(self) -> None:
        """Game ID, race, original voice and source plugin for voices recorded without them. Blocking reads: run it off the event loop. Never raises."""
        self.sync()
        listed = [(k, e) for k, e in list(self.store.data["npcs"].items()) if self._listed(k, e)]
        todo = [k for k, e in listed if k not in self._enriched and not (e.get("form_id") and e.get("race") and e.get("game_voice"))]
        homeless = [k for k, e in listed if e.get("homeland") is None and k not in self._homes_sure]          # made before the homeland was saved: told now, the voice is left alone
        if not todo and not homeless:
            return
        try:
            dash = self.dashboard_fn()
            ids = {c.uuid: game_id(c.form_id) for c in dash.characters()} if todo else {}
            for key in todo:
                e = self.store.npc(key)
                info = dash.actor_info(key)
                got = {"form_id": ids.get(e.get("uuid")), "race": info.race, "gender": info.gender, "game_voice": info.voice_type, "plugin": info.plugin}
                self.store.update_npc(key, **{k: v for k, v in got.items() if v and not e.get(k)})
                self._enriched.add(key)
            for key in homeless:
                e = self.store.npc(key)
                try:
                    info = dash.actor_info(key)
                except Incompatible:          # an odd answer about this one person: the others are still told
                    continue
                near = Npc(e.get("uuid") or "", e.get("name") or "")
                try:
                    text = self.profile_fn(dash, near, key)[0]
                except Exception:
                    text = None
                self._homes[key] = nvd.homeland(info.race or e.get("race"), info.factions, text).label
                if info.race:
                    self._homes_sure.add(key)
        except DashboardError:
            pass

    def _npc_of(self, dash, key: str) -> Npc:
        e = self.store.npc(key)
        near = next((n for n in dash.nearby() if n.uuid == e.get("uuid")), None)
        if near is not None:
            return near if near.voice or not e.get("game_voice") else dataclasses.replace(near, voice=e["game_voice"])
        return self._stored_npc(key)

    def _stored_npc(self, key: str) -> Npc:
        e = self.store.npc(key)
        return Npc(e.get("uuid") or "", e.get("name") or "", race=e.get("race"), gender=e.get("gender"), voice=e.get("game_voice"), form_id=e.get("form_id"))

    def _queue_warm(self, voice: Optional[str]) -> None:
        if voice and self.warm_fn is not None:
            self._warm.discard(voice)
            self._getting.add(voice)
            if voice not in self._to_warm:
                self._to_warm.append(voice)

    def _drop_warm(self, voice: Optional[str]) -> None:
        self._warm.discard(voice)
        self._getting.discard(voice)
        if voice in self._to_warm:
            self._to_warm.remove(voice)
        self._by_hand.discard(voice)

    def _changed(self, uuid: str) -> None:
        self._reset_verdict(uuid)
        self._cancelled.discard(uuid)
        self._poke = True
        try:
            self.on_changed(None)          # (Ready voices looks at them again)
        except Exception:
            pass

    def _stop_making(self, uuid: str, key: str) -> None:
        task = self._remaking.pop(key, None)
        if task is not None and not task.done():
            task.cancel()
        if uuid == self.designing:
            self.cancel_current()

    # ---- exclude, include again, delete ----
    async def _put_back(self, key: str, anyway: bool) -> str:
        """The original voice back. "" when it is, else "needs-answer" or "partial" (our voice still counts as in place)."""
        e = self.store.npc(key)
        if not e.get("op"):
            return ""
        dash = await asyncio.to_thread(self.dashboard_fn)
        res, stopped = await self.swapper_fn(dash).restore_all(key, ask=lambda m: bool(anyway))
        if stopped:
            self.store.update_npc(key, op=stopped)
            return res.state
        self._drop_warm(e.get("voice"))
        return ""

    async def exclude(self, uuid: str, anyway: bool = False) -> str:
        """Back to the original voice, and no new one. Ours stays saved. Returns "" or "unknown" | "needs-answer" | "partial"."""
        self.sync()
        key = self._key_of(uuid)
        if not key:
            return "unknown"
        self._entry(uuid)
        s = self.seen.get(uuid)
        if s:
            self.store.update_npc(key, **self._facts(s.npc))
        if uuid == self._giving:                       # it is being written this moment: `_make` puts it back as soon as it is
            self.store.update_npc(key, excluded=True)
            return ""
        self._stop_making(uuid, key)
        async with self._writing:
            had = bool(self.store.npc(key).get("op"))
            waiting = self.store.npc(key).get("waiting")
            if had:
                self._drop_kept(key)
            elif waiting:          # made and never given: it is all there is of their voice, so it stays saved (and is the player's from now on)
                self.store.update_npc(key, waiting={**waiting, "auto": False})
            code = await self._put_back(key, anyway)
        if code:
            return code
        saved = had or bool(waiting) or bool(excluded(self.store.npc(key)) and self.store.npc(key).get("saved"))
        self.store.update_npc(key, excluded=True, removed=False, keep_game_voice=False, op=None, failed=None, not_added=None, saved=saved, made_at=self.store.npc(key).get("made_at") or self.wall())
        self._changed(uuid)
        return ""

    async def include(self, uuid: str) -> str:
        """Undo Exclude: the saved voice goes back to SkyrimNet (locked as it was). With none saved, Automatic voices may make one. Returns "" or a plain reason."""
        key = self._key_of(uuid)
        e = self.store.npc(key) if key else {}
        if not key or not excluded(e):
            return "unknown"
        if e.get("waiting"):          # the clip that never reached SkyrimNet: given like any other waiting one
            self.store.update_npc(key, excluded=False, removed=False, keep_game_voice=False)
            self._deliver_at = -1e9
            self._changed(uuid)
            return ""
        got = self.voices.load(key) if e.get("saved") else None
        if got is None:
            self.store.update_npc(key, excluded=False, removed=False, keep_game_voice=False, saved=False, made_at=None)
            self._changed(uuid)
            return ""
        voice, wav = got
        try:
            dash = await asyncio.to_thread(self.dashboard_fn)
            npc = await asyncio.to_thread(self._npc_of, dash, key)
        except DashboardError as ex:
            return ex.message
        note = {"auto": e.get("source") == "auto", "source": e.get("source"), "based_on": e.get("based_on"), "homeland": e.get("homeland"), "based_hold": e.get("based_hold"), "where": e.get("where"), "traits": e.get("traits"), "edited": e.get("edited")}
        res = await self.swapper_fn(dash).swap(npc, voice.seed, clip=(wav, voice.words, voice.description), note=note, replace=e.get("source") == "custom-voice")
        if not res.ok:
            return res.reason or nvs.WORDS["odd"]
        self.store.update_npc(key, op=res.op_id, voice=res.voice_id, excluded=False, removed=False, keep_game_voice=False)
        self._by_hand.add(res.voice_id)
        self._queue_warm(res.voice_id)
        self._changed(uuid)
        return ""

    async def delete(self, uuid: str, anyway: bool = False) -> str:
        """The original back, and our voice thrown away; Automatic voices may make a new one later. Nothing is deleted unless the put-back worked. Returns "" or a code."""
        self.sync()
        key = self._key_of(uuid)
        if not key or not self.store.npc(key):
            return "unknown"
        self._stop_making(uuid, key)
        self._drop_kept(key)
        async with self._writing:
            code = await self._put_back(key, anyway)
        if code:
            return code
        e = self.store.npc(key)
        voice = e.get("voice")
        shared = voice and any(k != key and o.get("voice") == voice for k, o in self.store.data["npcs"].items())
        if voice and not shared:
            self._drop_warm(voice)
            if self.forget_fn is not None:
                try:
                    self.forget_fn(voice, e.get("name") or "")
                except Exception as ex:
                    self.log(f"Automatic voices: a deleted voice's files stayed ({ex.__class__.__name__}).")
        self.voices.delete(key)
        self.store.replace_npc(key, {"uuid": uuid, "name": e.get("name", ""), "seed": int(e.get("seed") or 0) + 1})          # (the next one made for them is another voice)
        self._changed(uuid)
        return ""

    # ---- another voice, by hand ----
    def remake(self, uuid: str, description: Optional[str] = None) -> str:
        """The retry and "Save & remake": another voice for this NPC, locked or not, near or not, made now. Returns "" or "unknown" | "busy" | "no-voice"."""
        self.sync()
        key = self._key_of(uuid)
        e = self.store.npc(key) if key else {}
        if not key or excluded(e) or not (e.get("op") or e.get("failed") or e.get("waiting") or e.get("unmade")):
            return "unknown"
        if key in self._remaking or key == self._handing or e.get("voice") in self._getting:
            return "busy"
        where = self.settle_where()
        if where != "cloud" and self.blocked_fn(where) and not self.covered():
            return "no-voice"
        words = nvd.fit(description, DESCRIPTION_MAX)
        self._notice = ("", -1e9)
        self._remaking[key] = asyncio.ensure_future(self._remake(key, words or None))
        return ""

    # ---- Make N voices, Retry N failed ----
    def batch_start(self, kind: str) -> str:
        """Every "not_made" ("make") or "failed" ("retry") row, one at a time, whatever the switch says. Pressed while one runs, its rows join the end.
        Returns "" or "unknown" (nothing to do) | "no-voice" (nowhere to make them)."""
        self.sync()
        want = {"make": "not_made", "retry": "failed"}.get(kind)
        rows = [(k, e) for k, e in list(self.store.data["npcs"].items()) if e.get("uuid") and want and self._listed(k, e) == want]
        keys = [k for k, e in sorted(rows, key=lambda ke: -(ke[1].get("made_at") or 0))]          # (as the table first shows them)
        if not keys:
            return "unknown"
        where = self.settle_where()
        if where != "cloud" and self.blocked_fn(where) and not self.covered():
            return "no-voice"
        self._batch_stopped = (None, -1e9)
        b = self._batch
        if b is not None and not b["stop"]:
            b["keys"] += [k for k in keys if k not in b["keys"]]
            return ""
        b = self._batch = {"keys": keys, "at": 0, "key": None, "stop": False}
        b["task"] = asyncio.ensure_future(self._run_batch(b))
        return ""

    def batch_stop(self) -> None:
        """Keep what is made. The one being designed is given up (it stays as it was); one already being written into SkyrimNet is finished."""
        b = self._batch
        if b is None:
            return
        b["stop"] = True
        task = self._remaking.get(b["key"])
        if task is not None and b["key"] not in self._writing_by_hand:
            task.cancel()
            del self._remaking[b["key"]]

    async def _run_batch(self, b: dict) -> None:
        try:
            while b["at"] < len(b["keys"]) and not b["stop"]:
                key = b["keys"][b["at"]]
                e = self.store.npc(key)
                if key not in self._remaking and self._listed(key, e) in ("not_made", "failed"):          # (made, excluded or deleted meanwhile: left)
                    b["key"] = key
                    task = self._remaking[key] = asyncio.ensure_future(self._remake(key, None, batch=True))
                    await asyncio.wait({task})
                    if self._remaking.get(key) is task:
                        del self._remaking[key]
                    stopped = None if task.cancelled() else task.result()
                    if stopped:
                        self._batch_stopped = ({"code": stopped[0], "detail": stopped[1]}, self.clock())
                        self.log(f"Automatic voices: stopped making the list ({stopped[0]}).")
                        return
                b["at"] += 1
        finally:
            if self._batch is b:
                self._batch = None

    async def _remake(self, key: str, description: Optional[str], batch: bool = False) -> Optional[tuple]:
        """One voice by hand. In a batch, returns (code, detail) when the place itself can't make voices (nothing is marked then), else None."""
        e = dict(self.store.npc(key))
        first = bool(e.get("unmade")) and not (e.get("op") or e.get("failed") or e.get("waiting"))          # (never made: their first voice, not another one)
        had = bool(e.get("op"))
        keeps = had or bool(e.get("waiting"))          # (a voice stays when this one fails)
        e = latest(e)
        self.store.update_npc(key, not_added=None)
        where = self.store.where
        made_in = where          # ("cloud" when it steps in for a local place)
        try:
            end = time.monotonic() + REMAKE_WAIT_SECONDS
            while (self.busy_fn() or self.designing) and time.monotonic() < end:
                await asyncio.sleep(0.2)
            seed = int(e.get("seed") or 0) + (0 if first else 1)
            designer = self.designer_fn(where)
            blocked = "" if where == "cloud" else self.blocked_fn(where)
            if blocked:
                other = await self.stand_in(blocked, e.get("name") or "")
                if other is not None:
                    designer, made_in = other, "cloud"
                elif batch:
                    return "no-voice", ""
            if designer is None:
                if batch:
                    return ("key" if where == "cloud" else "no-voice"), ""
                return self._remake_failed(key, keeps, "cloud" if where == "cloud" else "engine")
            dash = await asyncio.to_thread(self.dashboard_fn)
            try:
                npc, online = await asyncio.to_thread(self._npc_of, dash, key), True
            except DashboardError:          # SkyrimNet is closed: made from what is stored, and given later
                npc, online = self._stored_npc(key), False
            reuse = description or (e.get("description") if e.get("edited") or (had and e.get("source") != "auto") else None)
            home, used = e.get("homeland"), e.get("based_hold") if reuse and reuse == e.get("description") else None          # (their own words: the homeland stays theirs)
            if reuse:
                had_words = e.get("description") or ""
                same = bool(description) and description in (nvd.fit(had_words, DESCRIPTION_MAX), nvd.fit(shown(e)[0], DESCRIPTION_MAX))          # (as saved, or as the box showed it)
                if not description or same:
                    based_on = e.get("based_on")
                else:
                    based_on = "typed" if e.get("based_on") == "typed" else nvd.prompt_source(reuse, had_words, None)          # (their own words stay their own)
                words, traits, edited = reuse, None, True
                if same:
                    traits, edited = e.get("traits"), bool(e.get("edited")) or bool(had and e.get("source") != "auto")          # (a Make a voice voice stays the player's words)
            elif online:
                words, based_on, traits, home, used = await self._written(dash, npc, key, seed)
                edited = False
            elif e.get("description"):
                words, based_on, traits, used, edited = e["description"], e.get("based_on"), e.get("traits"), e.get("based_hold"), False
            elif npc.race or npc.gender:
                trade, born = nvd.job_hint(npc.name, ()), nvd.homeland(npc.race, (), None)
                words = nvd.describe(key, npc.race, npc.gender, trade, None, seed, born)
                based_on, traits, edited = "job" if trade else "race_sex", nvd.traits(key, npc.race, seed), False
                home, used = home or born.label, born.hold
            else:
                return self._remake_failed(key, keeps, "facts")
            sentence = getattr(designer, "sentence", nvd.SENTENCE)
            if self.gate is not None:
                self.gate.started()
            try:
                wav = await designer.design(words, sentence, nvd.engine_seed(key, seed))
            except Exception as ex:
                other = None if made_in == "cloud" else await self.stand_in("failed", npc.name)
                if other is None:
                    raise
                self.log(f"Automatic voices: a voice could not be designed ({why_failed(ex)}).")
                made_in, sentence = "cloud", getattr(other, "sentence", nvd.SENTENCE)
                wav = await other.design(words, sentence, nvd.engine_seed(key, seed))
            if made_in == "cloud":
                self.trouble, self._net_fails = None, 0          # (it worked: whatever was wrong is over)
            record = {"auto": False, "sentence": sentence, "description": words, "seed": seed, "based_on": based_on, "traits": traits, "edited": edited, "where": made_in,
                      "homeland": home, "based_hold": used}
            if not online:
                return self._keep(key, wav, record)
            swapper = self.swapper_fn(dash)
            self._writing_by_hand.add(key)
            if had:
                res = await swapper.replace_clip(self.store.npc(key)["op"], wav, sentence, words, seed)
            else:
                res = await swapper.swap(npc, seed, clip=(wav, sentence, words), note={"auto": True, "based_on": based_on, "where": made_in, "traits": traits, "edited": edited,
                                                                                        "homeland": home, "based_hold": used})
            if not res.ok:
                # (it went away while the voice was being made, has no character loaded for them, or a line is being spoken: no failure, it is given later)
                if res.state != "unreached" and (res.state == "deferred" or res.reason == nvs.WORDS["no_character"] or not await asyncio.to_thread(self._answers, dash)):
                    return self._keep(key, wav, record)
                self.log(f"Automatic voices: {npc.name}'s voice could not be given to SkyrimNet ({res.reason or res.state}).")
                if res.state == "unreached":
                    self._remake_waits(keeps)
                    return ("unreached", res.reason) if batch else None
                return self._remake_failed(key, keeps, "skyrimnet", res.reason if had else "", why=NOT_GIVEN.get(res.reason, res.reason))
            self.store.update_npc(key, op=res.op_id, voice=res.voice_id, seed=seed, description=words, based_on=based_on, traits=traits, edited=edited, where=made_in, source="auto",
                                  homeland=home, based_hold=used, failed=None, again=False, saved=True, made_at=self.wall(), waiting=None, unmade=False)
            self._unlink_kept(key)
            self._held.pop(key, None)
            self._by_hand.add(res.voice_id)
            self._queue_warm(res.voice_id)
            self._changed(npc.uuid)
        except asyncio.CancelledError:
            raise
        except cloud_voice.CloudTrouble as ex:
            self._cloud_trouble(ex.code)
            if where == "cloud":
                if batch:          # (the cloud's own trouble, not this NPC's. "busy": only this one is left for another time)
                    return None if ex.code == "busy" else (ex.code, "")
                self._remake_failed(key, keeps, "cloud", why=CLOUD_WHY.get(ex.code, ""))
            else:          # (it was standing in: the local place's own story is told)
                self.log(f"Automatic voices: Cloud voice trouble ({ex.code}).")
                if self._nobody_could(where):
                    self._remake_waits(keeps)
                    return ("no-voice", "") if batch else None
                else:
                    self._remake_failed(key, keeps, "engine")
        except DashboardError as ex:          # SkyrimNet's side, never the voice engine's
            self.log(f"Automatic voices: a voice could not be given to SkyrimNet ({ex.message}).")
            self._remake_failed(key, keeps, "skyrimnet", why=ex.message)
        except Exception as ex:
            self.log(f"Automatic voices: a voice could not be designed ({why_failed(ex)}).")
            if self._nobody_could(where, ex):
                self._remake_waits(keeps)
                return ("no-voice", engine_why(ex)) if batch else None
            self._remake_failed(key, keeps, "timeout" if isinstance(ex, (TimeoutError, asyncio.TimeoutError)) else "engine", why=engine_why(ex))
        finally:
            self._writing_by_hand.discard(key)
            if self._remaking.get(key) is asyncio.current_task():
                del self._remaking[key]

    def _remake_failed(self, key: str, had: bool, code: str, reason: str = "", why: str = "") -> None:
        if had:          # the voice that was there stays; the card says it once
            self._notice = (reason if reason == nvs.WORDS["changed_since"] else WORDS["remake_failed"], self.clock())
        else:
            self._mark_failed(key, code, why=why)

    def _remake_waits(self, had: bool) -> None:
        """No place to make it: nothing is marked. A voice that was there stays, and the card says so once."""
        if had:
            self._notice = (WORDS["remake_failed"], self.clock())

    def _mark_failed(self, key: str, code: str, why: str = "", **fields) -> None:
        summary, plain = FAILS[code]
        self.store.update_npc(key, failed={"summary": summary, "why": why or plain, "final": True}, again=False, made_at=self.wall(), **fields)

    async def _written(self, dash, npc, key: str, seed: int) -> tuple:
        return await asyncio.to_thread(self._write_words, dash, npc, key, seed)

    def _write_words(self, dash, npc, key: str, seed: int) -> tuple:
        """(description, based_on, traits, homeland, the hold used or None): what the voice maker is told about this NPC, and where they are from. Blocking reads."""
        try:
            profile, kind = self.profile_fn(dash, npc, key)
        except Exception:
            profile, kind = None, None
        try:
            info = dash.actor_info(key)
            factions, race = info.factions, npc.race or info.race
        except Exception:
            factions, race = (), npc.race
        trade = npc.klass or nvd.job_hint(npc.name, factions)
        based_on = kind if profile else ("job" if trade else "race_sex")
        home = nvd.homeland(race, factions, profile)
        return nvd.describe(key, npc.race, npc.gender, trade, profile, seed, home), based_on, nvd.traits(key, npc.race, seed), home.label, home.hold

    # ---- who ----
    def _save_for_later(self, dash, s: _Seen) -> None:
        """Someone who could be given a voice and has none: everything making it needs is saved now, so it can be made later, with SkyrimNet closed too. Once per NPC."""
        key = s.key
        e = self.store.npc(key)
        if excluded(e) or any(e.get(f) for f in ("unmade", "op", "waiting", "failed")) or key in self._remaking:
            return
        seed = int(e.get("seed") or 0)
        try:
            description, based_on, traits, home, used = self._write_words(dash, s.npc, key, seed)
        except Exception as ex:
            self.log(f"Automatic voices: {s.npc.name} could not be saved for later ({ex.__class__.__name__}).")
            return
        try:
            info = dash.actor_info(key)          # (remembered from the look just made)
            more = {"plugin": info.plugin, "race": info.race, "gender": info.gender, "game_voice": info.voice_type}
        except Exception:
            more = {}
        facts = {**{k: v for k, v in more.items() if v}, **self._facts(s.npc)}
        self.store.update_npc(key, **facts, description=description, based_on=based_on, traits=traits, homeland=home, based_hold=used, edited=False, seed=seed, unmade=True)

    def _wants(self, uuid: str) -> bool:
        s = self.seen.get(uuid)
        if not s or not s.key:
            return False
        e = self.store.npc(s.key)
        if excluded(e) or e.get("op") or e.get("waiting") or (e.get("failed") and not e.get("again")) or s.key in self._remaking:
            return False
        return bool(s.verdict is not None and s.verdict.eligible) and uuid not in self._cancelled

    def heard(self, name: Optional[str]) -> None:
        """A line was said under this name, so SkyrimNet may have a character now for someone it had none for. Everyone of that name is asked about by their own id at the
        next look, which is brought forward. A name only says whom to ask about: a key is never made from it. Asks SkyrimNet nothing itself."""
        low = str(name or "").strip().casefold()
        if not low or self.store.mode == "off":
            return
        hits = [s for s in list(self.seen.values()) if _no_character(s) and s.npc.name.strip().casefold() == low]
        if hits:
            self._heard.add(low)
            if any(self.clock() - s.checked >= HEARD_LOOK_SECONDS for s in hits):
                self._poke = True

    def _unknown_due(self, now: float) -> set:
        """Whom to ask about in this look, of those SkyrimNet had no character for: everyone just heard; of the rest that have waited NO_CHARACTER_SECONDS, the nearest
        and the one who has waited longest (so a crowd of them costs two small reads a look), and anyone not asked for CHECK_AGAIN_SECONDS."""
        heard, self._heard = self._heard, set()
        unknown = [u for u in self.order if _no_character(self.seen[u])]          # (nearest first)
        due = set([u for u in unknown if self.seen[u].npc.name.strip().casefold() in heard][:CHECKS_PER_STEP])
        waiting = [u for u in unknown if u not in due and now - self.seen[u].checked >= NO_CHARACTER_SECONDS]
        if waiting:
            due.add(waiting[0])
            if waiting[1:]:
                due.add(min(waiting[1:], key=lambda u: self.seen[u].checked))
            due.update([u for u in waiting if now - self.seen[u].checked >= CHECK_AGAIN_SECONDS][:CHECKS_PER_STEP])
        return due

    def poll(self) -> None:
        """Ask SkyrimNet who is near (blocking: run it off the event loop). Never raises."""
        import skyrimnet_dashboard as sd
        self._last_poll, self._poke = self.clock(), False
        try:
            dash = self.dashboard_fn()
            npcs = dash.nearby(radius=int(self.radius_fn()))
        except sd.Unreachable:
            self._stopped("SkyrimNet did not answer", "unreachable")
            self.sight = "cant_see"
            return
        except sd.DashboardError as e:
            self._stopped("SkyrimNet answered in a way this version does not know", getattr(e, "what", "") or e.code)
            self.sight = "cant_see"
            return
        except Exception as e:
            self._stopped("the look failed", e.__class__.__name__)
            self.sight = "cant_see"
            return
        self.sight = "ok"
        self._said.discard("stopped")
        self.sync()
        ranked = sorted(enumerate(npcs), key=lambda iv: (iv[1].distance is None, iv[1].distance or 0.0, iv[0]))
        fresh = {}
        for _, n in ranked:
            if n.name == "Narrator":
                continue
            old = self.seen.get(n.uuid)
            key = old.key if old else None
            if key and not n.voice and self._game_voice.get(key):
                n = dataclasses.replace(n, voice=self._game_voice[key])
            fresh[n.uuid] = _Seen(n, key, old.verdict if old else None, old.checked if old else -1e9)
        for key, e in list(self.store.data["npcs"].items()):          # voices to be made again, whether or not they are near: after everyone who is
            uid = e.get("uuid")
            if e.get("again") and uid and uid not in fresh and not e.get("op") and not e.get("waiting") and not excluded(e):
                old = self.seen.get(uid)
                away = Npc(uid, e.get("name") or "", race=e.get("race"), gender=e.get("gender"), voice=e.get("game_voice"), form_id=e.get("form_id"))
                fresh[uid] = _Seen(away, key, old.verdict if old else None, old.checked if old else -1e9)
        self.seen, self.order = fresh, list(fresh)
        now, looked, list_read_again = self.clock(), 0, False
        due = self._unknown_due(now)
        for uid in self.order:
            s = self.seen[uid]
            unknown = _no_character(s)
            if unknown:
                if uid not in due:
                    continue
            else:
                again = s.verdict is None or (not s.verdict.eligible and now - s.checked >= (ASK_AGAIN_SECONDS if s.verdict.code == "no-answer" else CHECK_AGAIN_SECONDS))
                if not again or looked >= CHECKS_PER_STEP:
                    continue
                looked += 1
            try:
                if s.key is None:
                    s.key = dash.canonical_key(s.npc)
                if s.key is None:
                    s.verdict = nvs.Verdict(False, "no-character", nvs.WORDS["no_character"])
                else:
                    if unknown and not list_read_again:          # a character that is new may come with a new profile file: the remembered list is read again, once a look
                        dash.forget()
                        list_read_again = True
                    if not s.npc.voice and s.key not in self._game_voice:
                        gv = dash.game_voice(s.key) if hasattr(dash, "game_voice") else None
                        if gv:
                            self._game_voice[s.key] = gv
                            s.npc = dataclasses.replace(s.npc, voice=gv)
                    ours = self.store.npc(s.key).get("voice") or self._ours(s.key)
                    s.verdict = nvs.check_eligibility(dash, s.npc, ours)
                    if s.verdict.eligible:          # only the game's own voices are replaced
                        voice_type = dash.actor_info(s.key).voice_type
                        if not voice_type and self.store.npc(s.key).get("again"):
                            voice_type = self.store.npc(s.key).get("game_voice")          # (SkyrimNet may not say for someone far away: it did when the voice first failed)
                        if not game_voice_types.is_standard(voice_type):
                            why = f"has a mod's own voice, {voice_type}" if voice_type else "SkyrimNet gave no game voice type"
                            s.verdict = nvs.Verdict(False, "mod-voice" if voice_type else "no-voice-type", why, s.key)
            except DashboardError:
                s.verdict = nvs.Verdict(False, "no-answer", nvs.WORDS["no_answer"], s.key)
            s.checked = now
        for uid in self.order:
            s = self.seen[uid]
            e = self.store.npc(s.key) if s.key else {}
            if e.get("op"):
                v = e.get("voice")          # a voice made in an earlier run is made ready again
                if v and self.store.enabled and self.warm_fn is not None and v not in self._warm and v not in self._to_warm and now - self._warm_failed.get(v, -1e9) >= RETRY_SECONDS:
                    self._to_warm.append(v)
            elif excluded(e):
                self._tell(uid, s, "excluded", "you excluded them")
            elif s.verdict is not None and not s.verdict.eligible:
                self._tell(uid, s, s.verdict.code, s.verdict.reason)
                if e.get("again") and s.verdict.code != "no-answer":          # (they can't be given one any more: it stays Failed)
                    self.store.update_npc(s.key, again=False, failed={**(e.get("failed") or {}), "final": True})
                if e.get("unmade") and s.verdict.code not in ("no-answer", "no-character"):          # (they can't be given one any more: no longer "Not made yet")
                    self.store.update_npc(s.key, unmade=False)
            elif s.verdict is not None:
                self._save_for_later(dash, s)

    def _tell(self, uid: str, s: _Seen, code: str, why: str) -> None:
        if (uid, code) not in self._told:
            self._told.add((uid, code))
            self.log(f"Automatic voices: {s.npc.name} is left alone ({why}).")

    def _ours(self, key: str) -> Optional[str]:
        try:
            return self.swapper_fn(None).journal.ours_for(key)
        except Exception:
            return None

    def _stopped(self, why: str, what: str) -> None:
        if "stopped" not in self._said:
            self._said.add("stopped")
            self.log(f"Automatic voices: stopped answering ({why}: {what}).")

    # ---- a quiet moment ----
    def _noisy(self) -> Optional[str]:
        """"combat" | "conversation" | None. A line being made or waiting is conversation too."""
        why = self.quiet.reason() if self.quiet is not None else None
        return why or ("conversation" if self.quiet is not None and self.busy_fn() else None)

    def look_for_combat(self) -> None:
        """Ask SkyrimNet whether there is a fight, and tell `quiet`: the player's own flag, else the few nearest NPCs (followers and attackers). Blocking: run it off the event loop.
        When SkyrimNet can't say, nothing is held for combat. Never raises."""
        self._combat_at = self.clock()
        try:
            dash = self.dashboard_fn()
            fighting = dash.player_in_combat(int(self.radius_fn()))
            if fighting is not True:
                near = [s.key for s in (self.seen.get(u) for u in list(self.order)) if s is not None and s.key][:COMBAT_LOOK]
                fighting = any(dash.actor_info(k, fresh=True).in_combat is True for k in near)
        except Exception:
            fighting = False
        self.quiet.combat("skyrimnet", bool(fighting))

    async def _watched(self, designer) -> bytes:
        """The clip of the design in `_task`. One that can be stopped is given up the moment there is talk or a fight."""
        task = self._task
        if self.quiet is not None and getattr(designer, "can_stop", False):
            looked = time.monotonic()
            try:
                while not task.done():
                    await asyncio.wait({task}, timeout=WATCH_SECONDS)
                    if not task.done() and time.monotonic() - looked >= WATCH_COMBAT_SECONDS:
                        await asyncio.to_thread(self.look_for_combat)
                        looked = time.monotonic()
                    if not task.done() and self._noisy():
                        task.add_done_callback(lambda t: self.on_stopped() if t.cancelled() else None)
                        self.cancel_current()
                        break
            except asyncio.CancelledError:
                task.cancel()          # (the loop itself was stopped)
                raise
        return await task

    def _has_work(self) -> bool:
        return bool(self._to_warm or self._held or self.designing or any(self._wants(u) for u in self.order))

    # ---- the loop ----
    def _gate_wait(self, uses_card: bool = True, by_hand: bool = False) -> Optional[str]:
        """Talk and combat first (unless the player asked for this one), then speech, always. The graphics card's quiet only counts for work that uses the card; Cloud voice waits
        for the line queue alone."""
        why = None if by_hand else self._noisy()
        if why:
            return why
        if self.busy_fn() or (not by_hand and self.first_fn()):
            return "after a line"
        if self.gate is None:
            return None
        return self.gate.wait_reason() if uses_card else getattr(self.gate, "line_wait_reason", self.gate.wait_reason)()

    async def _cloud_can_go(self) -> bool:
        """Cloud voice: False while it is out of credits (the balance is looked at every ~30 minutes), can't be reached (backed off) or has no working key."""
        now = self.clock()
        if self.trouble == "key":
            if self.designer_fn("cloud") is None:
                return False
            self.trouble = None          # (the key works again)
        if self.trouble == "credits":
            if now - self._credits_at < CREDITS_CHECK_SECONDS:
                return False
            self._credits_at = now
            designer = self.designer_fn("cloud")
            try:
                back = bool(designer and await designer.recheck())
            except cloud_voice.CloudTrouble as e:
                self._cloud_trouble(e.code)
                return False
            if not back:
                return False
            self.trouble = None
        if self.trouble == "net" and now < self._net_until:
            return False
        return True

    def _cloud_trouble(self, code: str) -> None:
        """A cloud maker's trouble, for the status line. Out of credits stops quietly until the balance is back; no connection backs off; a bad key stops until it is fixed in Providers."""
        if code == "credits":
            self.trouble, self._credits_at = "credits", self.clock()
        elif code == "net":
            self.trouble = "net"
            self._net_until = self.clock() + NET_BACKOFF[min(self._net_fails, len(NET_BACKOFF) - 1)]
            self._net_fails += 1
        elif code == "key":
            self.trouble = "key"
        # "busy" (the plan's one-at-a-time limit, still busy after waiting): nothing to say, the NPC is simply tried again soon

    async def step(self) -> Optional[str]:
        """One look: do the one next thing (warm a kept voice, or design the nearest NPC without one). Returns what was done ("warmed", "designed", "kept", "failed") or None."""
        on, watching = self.store.enabled, self.store.mode != "off"
        if watching:
            if not self._announced:
                self._announced = True
                self.log("Automatic voices: started.")
            if not self._recovered:
                self._recovered = True
                try:
                    dash = await asyncio.to_thread(self.dashboard_fn)
                    await self.swapper_fn(dash).recover()          # a run that was killed in the middle is put back first
                except Exception:
                    pass
            self.settle_where()
            if self.clock() - self._last_poll >= POLL_SECONDS or self._poke:
                await asyncio.to_thread(self.poll)
        got = await self.deliver()          # also when off or paused: a voice asked for by hand is still given
        if got:
            return got
        if on:
            if self.paused:
                self.waiting_why = None
                return None
            if self.quiet is not None and self.clock() - self._combat_at >= POLL_SECONDS and self._has_work():
                await asyncio.to_thread(self.look_for_combat)
        # 1. warm a kept voice at once (behind the same gate); also when off, for one already given to SkyrimNet
        voice, why = None, None
        if self._to_warm and self.warm_fn is not None:
            voice = next((v for v in self._to_warm if v in self._by_hand), self._to_warm[0])
            why = self._gate_wait(by_hand=voice in self._by_hand)
            self.waiting_why = why
            if why:
                if not (on and why == "busy" and self.cloud_behind()):          # (a warm-up waiting for the card doesn't hold up a voice the cloud could make)
                    return None
                voice = None
        if voice is not None:
            if self.gate is not None:
                self.gate.started()
            self.warming = voice
            try:
                ok = await self.warm_fn(voice)
            except Exception:
                ok = False
            finally:
                self.warming = None
            if voice in self._to_warm:
                self._to_warm.remove(voice)
            self._getting.discard(voice)          # (tried: it is given either way, and never sits reading "Getting ready")
            self._by_hand.discard(voice)
            if ok:
                self._warm.add(voice)
            else:
                self._warm_failed[voice] = self.clock()
            return "warmed" if ok else None
        # 2. the nearest NPC that still needs a voice
        if not on or self._remaking or self._batch is not None:
            self.waiting_why, self._busy_since = None, None
            return None
        now = self.clock()
        cloud = self.store.where == "cloud"
        blocked = "" if cloud else self.blocked_fn(self.store.where)
        stepping = bool(blocked) and self.cloud_behind() and await self._cloud_can_go()          # the local place can't: the cloud makes this one
        can_design = await self._cloud_can_go() if cloud else not blocked or stepping
        if can_design:
            self._revive()
        for uid in self.order:
            if not self._wants(uid) or now - self._failed.get(uid, -1e9) < RETRY_SECONDS:
                continue
            held = self.seen[uid].key in self._held          # already made: only has to be given
            if not held and (not can_design or self.sight == "cant_see"):          # (SkyrimNet doesn't answer: nothing new is made from a list it can't confirm)
                continue
            step_in = blocked if stepping and not held else ""
            why = self._noisy() if held else self._gate_wait(uses_card=not (cloud or step_in))
            if why == "busy" and not (held or cloud or step_in):
                if self._busy_since is None:
                    self._busy_since = now
                elif now - self._busy_since >= CLOUD_AFTER_BUSY_SECONDS and self.cloud_behind() and await self._cloud_can_go():
                    step_in = "busy"
                    why = self._gate_wait(uses_card=False)
            self.waiting_why = why
            if why:
                return None
            return await self._make(uid, step_in)
        self.waiting_why, self._busy_since = None, None
        return None

    async def _make(self, uid: str, step_in: str = "") -> str:
        """Design this NPC's voice and give it. `step_in`: why the cloud is making this one although the choice is a local one ("" otherwise)."""
        s = self.seen[uid]
        npc, key = s.npc, s.key
        e = self.store.npc(key)
        seed = int(e.get("seed") or 0)
        where = self.store.where
        self._busy_since = None          # (the next voice waits for the card afresh)
        held = self._held.pop(key, None)
        if held is not None and held["seed"] == seed:
            return await self._give(uid, s, held)
        designer = self.designer_fn(where)
        if step_in:
            other = await self.stand_in(step_in, npc.name)
            if other is None:
                return "waiting"
            designer, where = other, "cloud"
        if designer is None:
            if where == "cloud":
                self.trouble = "key"          # no cloud maker is set up and checked any more (its key stopped working): nothing runs until it is fixed in Providers, or This PC is chosen
                return "failed"
            self.log("Automatic voices: " + WORDS["cloud_missing"])
            self._failed[uid] = self.clock()
            self._mark_failed(key, "engine", **self._facts(npc))
            return "failed"
        if e.get("unmade") and e.get("description"):          # saved when they were first seen: SkyrimNet is not asked again
            description, based_on, traits, home, used, plugin = (e.get(f) for f in ("description", "based_on", "traits", "homeland", "based_hold", "plugin"))
        else:
            dash = await asyncio.to_thread(self.dashboard_fn)
            description, based_on, traits, home, used = await self._written(dash, npc, key, seed)
            try:
                plugin = (await asyncio.to_thread(dash.actor_info, key)).plugin
            except Exception:
                plugin = None
        self.designing, self._basis[uid] = uid, (based_on, used)
        if self.gate is not None:
            self.gate.started()
        sentence = getattr(designer, "sentence", nvd.SENTENCE)          # (Cloud voice: a short line, since its cost follows the length)
        self._task = asyncio.ensure_future(designer.design(description, sentence, nvd.engine_seed(key, seed)))
        facts = {**self._facts(npc), **({"plugin": plugin} if plugin else {}), "homeland": home, "based_hold": used}
        try:
            try:
                wav = await self._watched(designer)
            except cloud_voice.CloudTrouble:
                raise
            except Exception as ex:
                wanted = self.store.enabled and uid not in self._cancelled and not excluded(self.store.npc(key))
                other = await self.stand_in("failed", npc.name) if wanted and where != "cloud" else None
                if other is None:
                    raise
                self.log(f"Automatic voices: a voice could not be designed ({why_failed(ex)}).")
                designer, where, step_in = other, "cloud", "failed"
                sentence = getattr(designer, "sentence", nvd.SENTENCE)
                self._task = asyncio.ensure_future(designer.design(description, sentence, nvd.engine_seed(key, seed)))
                wav = await self._watched(designer)
        except asyncio.CancelledError:
            if not self._abort:
                raise                                   # the loop itself was stopped
            return "cancelled"
        except cloud_voice.CloudTrouble as ex:
            self._cloud_trouble(ex.code)
            if ex.code == "busy" or step_in:          # (a voice the cloud was standing in for waits a moment, then tries the local place again)
                self._failed[uid] = self.clock()
            self.log(f"Automatic voices: Cloud voice trouble ({ex.code}).")
            return "failed"
        except Exception as ex:
            self.log(f"Automatic voices: a voice could not be designed ({why_failed(ex)}).")
            self._failed[uid] = self.clock()
            if self._nobody_could(where, ex):
                return "waiting"
            self._mark_failed(key, "timeout" if isinstance(ex, (TimeoutError, asyncio.TimeoutError)) else "engine", why=engine_why(ex), description=description, based_on=based_on,
                              traits=traits, where=where, **facts)
            return "failed"
        finally:
            self.designing, self._task, self._abort = None, None, False
        if not self.store.enabled or uid in self._cancelled or excluded(self.store.npc(key)):
            return "cancelled"
        if where == "cloud":
            self.trouble, self._net_fails = None, 0          # (it worked: whatever was wrong is over)
        made = {"wav": wav, "sentence": sentence, "description": description, "based_on": based_on, "traits": traits, "where": where, "seed": seed, "facts": facts}
        if self.quiet is not None:
            await asyncio.to_thread(self.look_for_combat)
            if self._noisy():
                self._held[key] = made
                return "held"
        return await self._give(uid, s, made)

    async def _give(self, uid: str, s: _Seen, made: dict) -> str:
        """Give a finished design to SkyrimNet (through the swapper, which checks everything again)."""
        npc, key = s.npc, s.key
        wav, sentence, description, based_on, traits, where, seed, facts = (made[k] for k in ("wav", "sentence", "description", "based_on", "traits", "where", "seed", "facts"))

        def wanted() -> bool:
            return self.store.enabled and uid not in self._cancelled and not excluded(self.store.npc(key))
        if not wanted():
            return "cancelled"
        dash = await asyncio.to_thread(self.dashboard_fn)
        self._giving = uid
        try:
            res = await self.swapper_fn(dash).swap(npc, seed, clip=(wav, sentence, description), note={"auto": True, "based_on": based_on, "where": where, "traits": traits, "homeland": facts["homeland"], "based_hold": facts["based_hold"]},
                                                   wanted=wanted)
        finally:
            self._giving = None
        if res.ok:
            late = self.store.npc(key).get("excluded")          # excluded while it was being written: put straight back, kept saved
            self.store.update_npc(key, seed=seed, op=res.op_id, voice=res.voice_id, based_on=based_on, traits=traits, description=description, where=where, source="auto",
                                  edited=False, failed=None, again=False, saved=True, removed=False, made_at=self.wall(), unmade=False, **facts)
            if late:
                await self.exclude(uid)
                return "cancelled"
            self._queue_warm(res.voice_id)
            return "designed"
        if res.state == "cancelled":
            return "cancelled"
        if res.state != "unreached" and not await asyncio.to_thread(self._answers, dash):          # SkyrimNet went away: no failure, the clip is kept for later
            self._keep(key, wav, {"auto": True, "sentence": sentence, "description": description, "seed": seed, "based_on": based_on, "traits": traits, "edited": False, "where": where,
                                  "homeland": facts["homeland"], "based_hold": facts["based_hold"]}, **facts)
            return "held"
        if res.state == "kept":
            self.store.update_npc(key, unmade=False)
            s.verdict, s.checked = nvs.Verdict(False, "voice", res.reason, key), self.clock()
            return "kept"
        self._failed[uid] = self.clock()
        if res.state == "unreached":          # (the device that speaks it couldn't take the clip: it is kept, and given when it can)
            self._held[key] = made
        elif res.state != "deferred":          # (a line was being spoken: simply tried again soon)
            self._mark_failed(key, "skyrimnet", why=NOT_GIVEN.get(res.reason, res.reason), description=description, based_on=based_on, traits=traits, where=where, **facts)
        self.log(f"Automatic voices: {npc.name}'s voice could not be given to SkyrimNet ({res.reason or res.state}).")
        return "failed"

    async def run(self) -> None:
        while True:
            try:
                await self.step()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.log(f"Automatic voices: a look failed ({e.__class__.__name__}); trying again.")
            await asyncio.sleep(1.0)

    def start(self) -> None:
        if self._runner is None or self._runner.done():
            self._runner = asyncio.ensure_future(self.run())

    # ---- what the screen shows ----
    def _status(self, uid: str, s: _Seen) -> Optional[str]:
        """The Automatic voices row's status, or None: not listed (made, failed, excluded, left alone, or not looked at yet)."""
        e = self.store.npc(s.key) if s.key else {}
        if e.get("op"):
            return ST_GETTING if e.get("voice") in self._getting else None
        if e.get("waiting"):
            return None
        if uid == self.designing:
            return ST_WAITING if self._noisy() else ST_DESIGNING          # (stopped for talk or a fight: it reads Waiting, not failed)
        if excluded(e) or (e.get("failed") and not e.get("again")) or s.key in self._remaking or s.verdict is None or not s.verdict.eligible:
            return None
        return ST_WAITING

    def _listed(self, key: str, e: dict) -> Optional[str]:
        """The Voices made status: "ready" | "getting" | "waiting" (made, not yet in SkyrimNet) | "not_made" | "failed" | "excluded", or None when there is nothing to list."""
        if key in self._remaking:
            return "getting"
        if excluded(e):
            return "excluded"
        if e.get("waiting"):
            return "waiting"
        if e.get("op"):
            return "getting" if e.get("voice") in self._getting else "ready"
        if (self.designing and e.get("uuid") == self.designing) or key in self._held:
            return "getting"
        if e.get("failed"):
            return "failed"
        return "not_made" if e.get("unmade") else None

    def clip_npcs(self) -> dict:
        """For the Voice clips list: {voice file name: {"name", "gameId", "type"}} for every character MultiProxy has a voice record for. The voice is filed as `npc_<key>` (npc_voice_swap),
        so the list's file name finds the character. `type` is the plain word saved when the voice was made ("" for a voice made before that, shown as a dash)."""
        self.sync()
        out = {}
        for key, e in list(self.store.data["npcs"].items()):
            if not e.get("name"):
                continue
            out["npc_" + nvd.safe_name(key)] = {"name": e["name"], "gameId": e.get("form_id") or "", "type": e.get("type") or self._op_types.get(e.get("op") or "") or ""}
        return out

    def made_view(self) -> dict:
        self.sync()
        rows = []
        for key, e in list(self.store.data["npcs"].items()):
            status = self._listed(key, e)
            if status is None or not e.get("uuid"):
                continue
            e = latest(e)
            t = e.get("traits") or {}
            made_from, based_on = shown(e)
            rows.append({"uuid": e["uuid"], "key": key, "name": e.get("name") or key, "form_id": e.get("form_id") or "", "race": e.get("race"), "gender": e.get("gender"),
                         "voice": e.get("game_voice") or "", "made_at": e.get("made_at"), "where": e.get("where"), "status": status, "locked": bool(e.get("locked")),
                         "saved": bool(e.get("saved")), "strength": clean_strength(e.get("strength")), "volume": clean_strength(e.get("volume")), "description": made_from,
                         "sound": [t[k] for k in ("pitch", "texture", "pace")] if t else None, "mood": [t["presence"], t["manner"]] if t else None,
                         "based_on": based_on, "based_hold": e.get("based_hold"), "homeland": e.get("homeland") if e.get("homeland") is not None else self._homes.get(key, ""),
                         "plugin": e.get("plugin"), "failed": e.get("failed") if status == "failed" else None, "not_added": e.get("not_added") if status == "ready" else None})
        rows.sort(key=lambda r: -(r["made_at"] or 0))
        text, at = self._notice
        b = self._batch
        batch = None
        if b is not None and not b["stop"] and b["at"] < len(b["keys"]):
            key = b["keys"][b["at"]]
            batch = {"n": b["at"] + 1, "of": len(b["keys"]), "name": self.store.npc(key).get("name") or key}
        stopped, when = self._batch_stopped
        return {"rows": rows, "notice": text if self.clock() - at < NOTICE_SECONDS else "", "batch": batch, "stopped": stopped if self.clock() - when < NOTICE_SECONDS else None}

    def state_of(self, uuid: str) -> dict:
        """For Custom voice and By game voice: {"excluded", "locked", "form_id"} of this NPC."""
        self.sync()
        key = self.store.by_uuid(uuid)
        e = self.store.npc(key) if key else {}
        return {"excluded": excluded(e), "locked": bool(e.get("locked")), "form_id": e.get("form_id") or ""}

    def view(self) -> dict:
        self.sync()
        self.settle_where()
        rows, checking, unanswered, ready = [], False, False, 0
        for uid in self.order:
            s = self.seen[uid]
            checking = checking or s.verdict is None
            unanswered = unanswered or bool(s.verdict is not None and s.verdict.code == "no-answer")
            e = self.store.npc(s.key) if s.key else {}
            ready += 1 if e.get("op") and e.get("voice") not in self._getting else 0
            status = self._status(uid, s) if s.key and (self.store.enabled or e.get("op")) else None          # (no character in SkyrimNet: not listed; Later and Off make nothing by themselves)
            if status is None:
                continue
            based_on, used = (e.get("based_on"), e.get("based_hold")) if e.get("op") else self._basis.get(uid, (None, None)) if status == ST_DESIGNING else (None, None)
            rows.append({"uuid": uid, "name": s.npc.name, "form_id": game_id(s.npc.form_id) or e.get("form_id") or "", "race": s.npc.race, "gender": s.npc.gender,
                         "based_on": based_on, "based_hold": used, "status": status,
                         "locked": bool(e.get("locked")), "strength": clean_strength(e.get("strength")), "volume": clean_strength(e.get("volume")), "game_voice": s.npc.voice})
        total = ready + len(rows)
        made = sum(1 for k, e in list(self.store.data["npcs"].items()) if e.get("uuid") and self._listed(k, e))
        return {"enabled": self.store.enabled, "mode": self.store.mode, "where": self.store.where, "paused": self.paused, "sight": self.sight if self.store.enabled else "off",
                "running": bool(self.designing or self.warming or self._remaking), "waiting": self.waiting_why if self.store.enabled else None,
                "holding": bool(self.store.enabled and not self.paused and self._noisy() and self._has_work()),
                "rows": rows, "ready": ready, "total": total, "counts": f"{ready} of {total}", "checking": checking, "unanswered": unanswered, "made": made,
                "keptGameVoices": self.store.kept_game_voices(), "trouble": self.trouble if self.store.enabled and self.store.where == "cloud" else None,
                "cloudIfNeeded": self.store.cloud_if_needed, "covered": bool(self.store.enabled and self.covered())}


def _no_character(s: _Seen) -> bool:
    """SkyrimNet had no character for them when last asked."""
    return s.verdict is not None and s.verdict.code == "no-character"


def shown(e: dict) -> tuple:
    """(Made from, Based on) as Voices made shows a voice. A voice of the player's words with no record of their source reads "custom", and its old cut at the limit is
    not shown mid-sentence. The saved words are not changed."""
    description, based_on = e.get("description") or "", e.get("based_on")
    if not based_on and (e.get("source") == "custom-voice" or e.get("edited")):
        return nvd.whole_sentences(description), "custom"
    return description, based_on


def default_profile(dash, npc, key, strict: bool = False) -> tuple:
    """(text, kind): the written profile (`Dashboard.profile`) and the biography (`Dashboard.bio_text`, else the nearby read's `background`) SkyrimNet has for this NPC, or (None, None).
    Nothing is read from anywhere else and nothing is invented. A bare "has a bio" flag without text is not a biography.
    `strict`: with no text AND a read that failed, raise that DashboardError ("couldn't ask" is not "there is none")."""
    written, bio, failed = None, None, None
    if strict and key:
        try:
            written = dash.profile(key, strict=True)
        except DashboardError as e:
            failed = e
        try:
            bio = dash.bio(key)
        except DashboardError as e:
            failed = failed or e
    else:
        written = dash.profile(key) if key and hasattr(dash, "profile") else None
        bio = dash.bio_text(key) if key and hasattr(dash, "bio_text") else None
    bio = bio or " ".join(str(npc.background or "").split())
    text = " ".join(t for t in (written, bio) if t)
    if failed and not text:
        raise failed
    return (text or None), ("profile_bio" if written and bio else "profile" if written else "bio" if bio else None)
