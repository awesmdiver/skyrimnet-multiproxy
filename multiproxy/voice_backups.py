"""Voice backups: an ordered list of places that can speak a line (design/mockup-voice-backup.html).

A **place** is "this" (the main PC), a Courier device's id, or "inworld" (the cloud voice). The first place is the one the player already had (`voice_location` / `voice_cloud`);
`voice_backups` in config.json holds the others, in order. With no backups nothing here changes how a line is made.

Rules:
- MultiProxy holds the waiting lines (voice_service.LineQueue): one line is made at a time, by the first usable place. A place that is only busy is never passed over.
- A line has ONE deadline (LINE_DEADLINE, inside SkyrimNet's 30 s) over its waiting, every attempt and the transfer. One result: a given-up attempt is cancelled and its answer dropped.
- A place that failed is left until it has looked ready for STEADY_SECONDS in a row and its hold has passed (the hold doubles each time it fails again).
- Voice files: the main PC's clip store is the master copy; every device in the list is brought into step with it (Files). Nothing is ever made again to fill a backup.
- A deleted voice is written down for each device and dropped there when it can be reached (Files.drop), so a device that is off catches up.
"""
import asyncio
import json
import os
import time
from pathlib import Path
from typing import Callable, Optional

import readable_json
import voice_inworld_cloud
from voice_clips import voice_key
from voice_engine import VOICE_MODELS, EngineBusy, EngineRefusedBusy, VoiceEngineError

KEY = "voice_backups"                 # config.json: [place, ...] after the first
THIS, CLOUD = "this", "inworld"
AHEAD_KEY = "voice_inworld_ahead_ok"          # config.json: yes to the words that say samples may be sent before a line needs them (2026-12-08): copying ahead needs it
AHEAD_ASKED_KEY = "voice_inworld_ahead_asked"          # config.json: those words were shown to someone who already had Inworld as a backup and said no (not shown by itself again)

LINE_DEADLINE = 28.0                  # SkyrimNet waits 30 s for a line; the last 2 are for the answer to travel
RESERVE_SECONDS = 10.0                # kept back for the next place while there is one
MIN_ATTEMPT = 4.0                     # less than this left: no point asking anyone
STEADY_SECONDS = 15.0                 # a place that was down speaks again after looking ready this long
HOLD_SECONDS = 30.0                   # after a line it could not make; doubles, up to HOLD_MAX
HOLD_MAX = 240.0
CHECK_EVERY = 3.0
RECONCILE_EVERY = 300.0               # the voice files are looked over this often even when nothing said they changed
KEEP_DAYS = 8

OFFLINE, OFF, SETUP, COPYING = "Device offline", "Voice off", "Setup not finished", "Copying voices"
TOO_LATE = "Voice is busy · Couldn't try another voice for this line."


def place_failure(e: VoiceEngineError) -> bool:
    """True when the PLACE could not do it (try the next one). False for a bad request, a line that can't be finished and a place that is only busy."""
    if isinstance(e, (EngineBusy, EngineRefusedBusy)):
        return False
    m = str(getattr(e, "message", "") or "")
    if m.startswith("Voice is busy") or m == getattr(voice_inworld_cloud, "BUSY", None):
        return False
    from voice_service import COULD_NOT_FINISH          # (imported late: voice_service imports this module)
    if m == COULD_NOT_FINISH:
        return False
    status = getattr(e, "status", 500)
    return not (isinstance(status, int) and 400 <= status < 500)


def chain_of(cfg: dict, known: Callable[[str], bool]) -> list:
    """[first, backup 1, ...] from the saved settings. A device that was removed is left out of the backups."""
    first = CLOUD if cfg.get("voice_cloud") == CLOUD else str(cfg.get("voice_location") or THIS)
    out = [first]
    for p in cfg.get(KEY) or []:
        p = str(p)
        if p and p not in out and (p in (THIS, CLOUD) or known(p)):
            out.append(p)
    return out


def save_chain(cfg: dict, places: list) -> None:
    """Write [first, backup 1, ...] back. A cloud voice in first place leaves `voice_location` as it was (turning the cloud voice off goes back there)."""
    first, rest = places[0], list(places[1:])
    if first == CLOUD:
        cfg["voice_cloud"] = CLOUD
    else:
        cfg.pop("voice_cloud", None)
        if first == THIS:
            cfg.pop("voice_location", None)
        else:
            cfg["voice_location"] = first
    if rest:
        cfg[KEY] = rest
    else:
        cfg.pop(KEY, None)


class Backups:
    """Which places are usable, who speaks now, and what has been said about it."""

    def __init__(self, load_cfg: Callable[[], dict], engine_of: Callable[[str], object], device_of: Callable[[str], Optional[object]], label_of: Callable[[str], str],
                 cloud_ready: Callable[[], bool], log: Callable[[str], None] = lambda m: None, files: Optional["Files"] = None, counts_path: Optional[Callable[[], Path]] = None,
                 clock: Callable[[], float] = time.monotonic):
        self.load_cfg, self.engine_of, self.device_of, self.label_of, self.cloud_ready, self.log, self.files, self.clock = load_cfg, engine_of, device_of, label_of, cloud_ready, log, files, clock
        self._counts_path = counts_path
        self._state: dict = {}            # place -> {"down": bool, "since": ready since, "hold": until, "fails": n}
        self._speaking: Optional[str] = None

    # ---- the list ----
    def chain(self) -> list:
        return chain_of(self.load_cfg(), lambda p: self.device_of(p) is not None)

    def has(self) -> bool:
        return len(self.chain()) > 1

    # ---- how each place is ----
    def why_not(self, place: str) -> str:
        """"" when `place` can speak a line now, else the few words its card says."""
        if place == CLOUD:
            return "" if self.cloud_ready() else SETUP
        if place == THIS:
            engine = self.engine_of(THIS)
            st = engine.status()
            if st.get("ready"):
                return ""
            return OFF if st.get("installed") else SETUP
        r = self.device_of(place)
        if r is None or r.client is None or r.online is False:
            return OFFLINE
        v = (r.report or {}).get("voice") or {}
        if not v.get("installed") or v.get("licenseAccepted") is False:
            return SETUP
        if not (v.get("ready") or v.get("state") == "ready"):
            return OFF
        if self.files is not None and place != self.chain()[0] and not self.files.complete(place):
            return COPYING
        return ""

    def _of(self, place: str) -> dict:
        return self._state.setdefault(place, {"down": False, "since": None, "hold": 0.0, "fails": 0})

    def look(self, place: str) -> str:
        """Check `place` and remember it. Returns `why_not`."""
        why, s, now = self.why_not(place), self._of(place), self.clock()
        if why:
            s["down"], s["since"], s["why"] = True, None, why
        elif s["down"]:
            if s["since"] is None:
                s["since"] = now
            if now - s["since"] >= STEADY_SECONDS and now >= s["hold"]:
                s["down"] = False
        return why

    def pick(self, tried: tuple = ()) -> Optional[str]:
        """The place that should take a line: the first that is ready and steady; failing that, any that is ready (better than no voice)."""
        ready = [p for p in self.chain() if p not in tried and not self.look(p)]
        steady = [p for p in ready if not self._of(p)["down"]]
        return (steady or ready or [None])[0]

    def failed(self, place: str, why: str) -> None:
        s = self._of(place)
        s["down"], s["since"], s["why"] = True, None, why
        s["hold"] = self.clock() + min(HOLD_MAX, HOLD_SECONDS * 2 ** s["fails"])
        s["fails"] += 1
        self.log(f"Voice: {self.name(place)} couldn't make a line ({why}).")

    def worked(self, place: str) -> None:
        s = self._of(place)
        s["fails"], s["down"], s["hold"] = 0, False, 0.0
        self.note_speaking(place)

    def note_speaking(self, place: Optional[str], why: str = "") -> None:
        """One log line each time the lines move to another place."""
        if place is None or place == self._speaking:
            return
        before, self._speaking = self._speaking, place
        chain = self.chain()
        if place != chain[0]:
            self.log(f"Voice: lines now go to {self.name(place)} ({self.name(chain[0])}: {why or self.why_not(chain[0]) or 'a line failed there'}).")
        elif before is not None:
            self.log(f"Voice: {self.name(place)} speaks the lines again.")

    def check(self) -> None:
        """The background look, so a sleeping device is known before a line needs it."""
        if not self.has():
            self._speaking = None
            return
        self.note_speaking(self.pick())

    # ---- names ----
    def model_key(self, place: str) -> str:
        if place == CLOUD:
            return CLOUD
        if place == THIS:
            return str(getattr(self.engine_of(THIS), "model_key", "") or "")
        r = self.device_of(place)
        return str((((r.report or {}) if r else {}).get("voice") or {}).get("model") or "")

    def model_name(self, place: str) -> str:
        if place == CLOUD:
            return "Inworld"
        vm = VOICE_MODELS.get(self.model_key(place))
        return vm.label if vm else "Voice"

    def where_name(self, place: str) -> str:
        return "cloud" if place == CLOUD else self.label_of(place)

    def name(self, place: str) -> str:
        return f"{self.model_name(place)} · {self.where_name(place)}"

    # ---- one line, one deadline ----
    def passed_over(self, place: str) -> str:
        """Why a line did not go to `place`: what stops it now, else what went wrong there last."""
        return self.why_not(place) or self._of(place).get("why") or "a line failed there"

    async def speak(self, deadline: float, voice: Optional[str], attempt: Callable, asking: Callable = lambda place, why: None, tried: tuple = ()) -> tuple:
        """`attempt(place, engine, seconds)` makes the line there. Returns (result, place, why the first place did not: "" when it did). Raises the last place's error.
        `asking(place, why)` is told each place before it is asked, so a line that fails can say who was really asked; (None, why) when nobody could be."""
        last: Optional[VoiceEngineError] = None          # (`tried`: places not to ask, e.g. Inworld after it already failed this line)
        first_why = ""
        chain = self.chain()
        while True:
            place = self.pick(tried)
            if place is None:
                if not tried:
                    asking(None, self.passed_over(chain[0]))
                raise last or VoiceEngineError(503, "Voice not running · No voice in your list can speak.")
            remaining = deadline - time.time()
            if remaining < MIN_ATTEMPT:
                raise last or VoiceEngineError(503, TOO_LATE)
            another = any(p != place and p not in tried and not self.why_not(p) for p in chain)
            limit = remaining - RESERVE_SECONDS if another and remaining - RESERVE_SECONDS >= MIN_ATTEMPT else remaining
            if place != chain[0] and not first_why:
                first_why = self.passed_over(chain[0])
            asking(place, "" if place == chain[0] else first_why)
            engine = self.engine_of(place)
            try:
                result = await asyncio.wait_for(attempt(place, engine, limit), limit)
            except asyncio.TimeoutError:
                free = getattr(engine, "free_after_timeout", None)
                if free is not None:
                    free(voice)                      # that device lets the stuck line go
                why, last = "took too long", VoiceEngineError(503, "Voice is too slow · The voice didn't finish this line.")
            except VoiceEngineError as e:
                if not place_failure(e):
                    raise
                why, last = str(e.message).split(" · ")[0].replace("`", "").lower(), e
            else:
                self.worked(place) if place == chain[0] else self.note_speaking(place, first_why)
                if place != chain[0]:
                    self._of(place)["fails"] = 0
                return result, place, "" if place == chain[0] else first_why
            self.failed(place, why)
            if place == chain[0]:
                first_why = why
            tried += (place,)

    # ---- how many lines each place said (for the Routing cards) ----
    def _counts(self) -> dict:
        try:
            d = json.loads(self._counts_path().read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError, TypeError):
            return {}

    def count(self, place: str) -> None:
        if self._counts_path is None:
            return
        d = self._counts()
        day = d.setdefault(time.strftime("%Y-%m-%d"), {})
        day[place] = int(day.get(place) or 0) + 1
        for old in sorted(d)[:-KEEP_DAYS]:
            d.pop(old, None)
        try:
            p = self._counts_path()
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_name(p.name + ".part")
            tmp.write_text(readable_json.text(d), encoding="utf-8")
            os.replace(tmp, p)
        except OSError:
            pass

    def counts(self) -> dict:
        """{"today": {place: n}, "week": {place: n}}"""
        d = self._counts()
        days = [time.strftime("%Y-%m-%d", time.localtime(time.time() - i * 86400)) for i in range(7)]
        week: dict = {}
        for day in days:
            for p, n in (d.get(day) or {}).items():
                week[p] = week.get(p, 0) + int(n)
        return {"today": dict(d.get(days[0]) or {}), "week": week}


class Files:
    """The voice clips kept in step: the main PC's store is the master, every device in the list gets what it has. The ledger remembers what each device was sent."""

    def __init__(self, clips: Callable[[], object], remote, path: Callable[[], Path], log: Callable[[str], None] = lambda m: None,
                 deleted_path: Optional[Callable[[], Path]] = None, registered: Callable[[str], bool] = lambda voice: False):
        self.clips, self.remote, self.path, self.log = clips, remote, path, log
        self.deleted_path = deleted_path or (lambda: self.path().with_name("voice_deleted.json"))
        self.registered = registered          # SkyrimNet has that voice registered here
        self.words = None                     # voice_service.VoiceService, for the words remembered by sound (set by voice_backups_wiring)
        self._deleted: Optional[dict] = None
        self._forget_locks: dict = {}          # (apart from the copying's lock: a voice being registered never waits for a long copy)
        self._behind: set = set()          # devices in the middle of copying more than one clip
        self._locks: dict = {}
        self._ledger: Optional[dict] = None

    def ledger(self) -> dict:
        if self._ledger is None:
            try:
                d = json.loads(self.path().read_text(encoding="utf-8"))
                self._ledger = d if isinstance(d, dict) else {}
            except (OSError, ValueError):
                self._ledger = {}
        return self._ledger

    def _save(self) -> None:
        self._write(self.path(), self.ledger())

    @staticmethod
    def _write(p: Path, data: dict) -> None:
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_name(p.name + ".part")
            tmp.write_text(readable_json.text(data), encoding="utf-8")
            os.replace(tmp, p)
        except OSError:
            pass

    # ---- deleted voices ----
    def deleted(self) -> dict:
        """{device: {voice: "skyrimnet" | "all"}}: what each device still has to drop."""
        if self._deleted is None:
            try:
                d = json.loads(self.deleted_path().read_text(encoding="utf-8"))
                self._deleted = d if isinstance(d, dict) else {}
            except (OSError, ValueError):
                self._deleted = {}
        return self._deleted

    def drop(self, pcs: list, voice: str, everything: bool) -> None:
        """`voice` was deleted: SkyrimNet's clip of it, or (`everything`, a voice MultiProxy made) all its files."""
        key = voice_key(voice)
        if not key or not pcs:
            return
        for pc in pcs:
            row = self.deleted().setdefault(pc, {})
            row[key] = "all" if everything or row.get(key) == "all" else "skyrimnet"
        self._write(self.deleted_path(), self.deleted())

    def _dropped(self, pc: str, key: str) -> None:
        row = self.deleted().get(pc) or {}
        row.pop(key, None)
        if not row:
            self.deleted().pop(pc, None)
        self._write(self.deleted_path(), self.deleted())

    def _back(self, key: str, scope: str) -> bool:
        """The voice exists again since it was deleted: nothing to drop."""
        clips = self.clips()
        return self.registered(key) or key in clips._kept() or (scope == "all" and key in clips._yours())

    async def registering(self, pc: str, voice: str) -> None:
        """`voice` is about to be sent to `pc` again: an older delete must not land after it."""
        key = voice_key(voice)
        async with self._forget_locks.setdefault(pc, asyncio.Lock()):
            if key in (self.deleted().get(pc) or {}):
                self._dropped(pc, key)

    async def forget_deleted(self, pc: str) -> None:
        async with self._forget_locks.setdefault(pc, asyncio.Lock()):
            for key, scope in list((self.deleted().get(pc) or {}).items()):
                if not self._back(key, scope):
                    await self.remote.clips_forget(pc, key, scope == "all")
                    sent = (self.ledger().get(pc) or {}).get("sent")
                    if sent:
                        for kind in ("yours", "skyrimnet"):
                            sent.pop(f"{key}|{kind}", None)
                        self._save()
                    self.log(f"Voice files: the deleted voice {key} was removed from {pc}.")
                self._dropped(pc, key)

    def complete(self, pc: str) -> bool:
        return bool((self.ledger().get(pc) or {}).get("complete")) and pc not in self._behind

    def forget(self, pc: str) -> None:
        """`pc` left the list: if it comes back it is looked over from the start."""
        if self.ledger().pop(pc, None) is not None:
            self._save()

    def mine(self) -> dict:
        """{(voice, "yours"|"skyrimnet"): (mark, typed words)} for every clip here. The mark changes when the sound or the words do."""
        clips = self.clips()
        out: dict = {}
        yours, kept = clips._yours(), clips._kept()
        words_of = {r["voice"]: (r["words"] if r["wordsFrom"] == "typed" else "") for r in clips.listing()}
        for kind, paths in (("yours", yours), ("skyrimnet", kept)):
            for voice, path in paths.items():
                try:
                    st = path.stat()
                except OSError:
                    continue
                words = words_of.get(voice, "") if kind == "yours" or voice not in yours else ""
                out[(voice, kind)] = (f"{st.st_size}:{st.st_mtime_ns}:{words}", words)
        return out

    def pushed(self, pc: str, voice: str) -> None:
        """A change that was already sent to `pc` the direct way (not sent a second time)."""
        row = self.ledger().get(pc)
        if row is None:
            return
        key, sent = voice_key(voice), row.setdefault("sent", {})
        mine = self.mine()
        for kind in ("yours", "skyrimnet"):
            if (key, kind) in mine:
                sent[f"{key}|{kind}"] = mine[(key, kind)][0]
            else:
                sent.pop(f"{key}|{kind}", None)
        self._save()

    async def sync(self, pc: str, primary: bool = False) -> None:
        """Bring one device into step. The first time with the device that has been speaking, its clips win and are copied here; after that the main PC's do."""
        async with self._locks.setdefault(pc, asyncio.Lock()):
            try:
                await self.forget_deleted(pc)
            except Exception:
                pass          # (a Courier too old to delete: tried again later; the rest is still copied)
            row = self.ledger().get(pc) or {}
            first = not row.get("complete")
            there = {r["voice"]: r for r in await self.remote.clips_list(pc, fresh=True) if r["voice"] not in (self.deleted().get(pc) or {})}          # (never brought back here)
            await self._take(pc, there, row.get("sent") or {}, device_wins=first and primary)
            mine = await asyncio.to_thread(self.mine)
            row = self.ledger().setdefault(pc, row)
            sent = row.setdefault("sent", {})

            def has(voice: str, kind: str) -> bool:
                t = there.get(voice) or {}
                return t.get("source") == "yours" if kind == "yours" else bool(t.get("hasSkyrimNet"))
            todo = [(v, k) for (v, k), (mark, _w) in mine.items() if sent.get(f"{v}|{k}") != mark or not has(v, k)]
            gone = [tuple(x.split("|", 1)) for x in sent if tuple(x.split("|", 1)) not in mine]
            if first and primary:                    # what was just taken from it is not sent back
                for v, k in [t for t in todo if has(*t)]:
                    sent[f"{v}|{k}"] = mine[(v, k)][0]
                    todo.remove((v, k))
            if len(todo) + len(gone) > 1:
                self._behind.add(pc)
            try:
                clips = self.clips()
                for voice, kind in sorted(todo, key=lambda t: t[1]):          # SkyrimNet's first, so the player's own words are written last
                    mark, words = mine[(voice, kind)]
                    data = await asyncio.to_thread(clips.audio, voice, kind)
                    if data:
                        if kind == "yours":
                            await self.remote.clips_add(pc, voice, data, "yours", words or None)
                        else:
                            await self.remote.clips_add(pc, voice, data, "skyrimnet", words, replace=True)
                            if not words and self.words is not None:          # (words worked out earlier for this very sound go too)
                                await self.words.restore_remote_words(self.remote, pc, voice, data)
                    sent[f"{voice}|{kind}"] = mark
                    self._save()
                for voice, kind in gone:
                    if kind == "yours":
                        await self.remote.clips_remove(pc, voice)
                    sent.pop(f"{voice}|{kind}", None)
                row["complete"] = True
                self._save()
                if todo or gone:
                    self.log(f"Voice files: {len(todo)} copied to and {len(gone)} removed from {pc}.")
            finally:
                self._behind.discard(pc)

    async def _take(self, pc: str, there: dict, sent: dict, device_wins: bool) -> None:
        """Copy here what only the device has (and, the first time with the device that was speaking, what it has a different version of)."""
        clips = self.clips()
        mine = await asyncio.to_thread(self.mine)
        for voice, row in there.items():
            for kind, present in (("yours", row.get("source") == "yours" and row.get("supported", True)), ("skyrimnet", bool(row.get("hasSkyrimNet")))):
                if not present or f"{voice}|{kind}" in sent:          # (sent before and gone here now: deleted by the player, never brought back)
                    continue
                have = (voice, kind) in mine
                if have and not device_wins:
                    continue
                data = await self.remote.clips_audio(pc, voice, kind)
                if not data or (have and data == clips.audio(voice, kind)):
                    continue
                words = row.get("words") if row.get("wordsFrom") == "typed" else None
                try:
                    if kind == "yours":
                        clips.add(voice, data, words)
                    else:
                        clips.enroll(voice, data, words or "")
                except VoiceEngineError:
                    continue
