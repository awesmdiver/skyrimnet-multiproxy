"""Ready voices: pinned voices, and the characters around the player, get their voice ready in the background (2026-12-04, the 5.0 voice features, mockup Revision 4;
words: design/gemini-voice-features-words-rev4.md). It replaces "warm on fight": a fight starts too late to help (both design reviews).

Director: "I'm at this place in Skyrim and these 25 NPCs are around me, so outside of the Ready Voices, I can warm up those 25 NPCs in the background."

  * Who is pinned: the player's real followers when the Skyrim mod reports them (today from SeverActions, `/local/skyrim/followers`): its companions ("Companion")
    and anyone it has following the player without being a companion ("Following you"). SkyrimNet's engagement list never pins anyone: it is everyone the player
    dealt with lately, which is talking, not travelling together (director, 2026-12-04). Never the ones the player unpinned; then the player's own pins, per playthrough (playthroughs.py, `pinned`).
  * Who is around: SkyrimNet's dashboard, `GET /characters?api=nearby&radius=N` (skyrimnet_dashboard.py; unofficial, so any answer it does not know stops "Around you" safely
    and pinned voices carry on). Asked only while Skyrim may be running, every POLL_SECONDS, and right after the place changes.
  * Which voice each one uses: MultiProxy's own record of who spoke with which voice (playthroughs.known_voices: any playthrough, the current one first); for someone who has
    not spoken yet, the voice SkyrimNet's answer names, when it names one, or the voice MultiProxy made for them (Make voice). Nobody else is guessed.
  * Around you lists EVERYONE the nearby answer gives (2026-12-04, mockup Revision 5): known voices first, nearest first, then the rest, nearest first. Someone whose voice is
    not known is "Voice not heard yet" with Make voice (the Fix this voice window, fix_voice.py) and Pin; someone with a voice or recording the player set in SkyrimNet is
    "Your SkyrimNet voice", never replaced and never offered Make voice. That is Fix this voice's own check (npc_voice_swap.check_eligibility, through `owner_fn`), asked
    once per character (by SkyrimNet's uuid) and kept (`_owners`), at most CHECKS_PER_POLL a look, nearest first; "SkyrimNet did not answer" is not kept, so it is asked again.
  * Getting ready: one voice at a time with the engine's own way (voice_service.ClipPreparer: one thrown-away word), never more than the engine keeps prepared (`slots`,
    read from the running voice), and never while a line is waiting or being made (speech always comes first).
  * Pinned voices come before everyone else (2026-12-09, director): the player's own voice, then every pinned voice, then the characters around. While a pinned voice that
    fits is not ready, nothing unpinned is prepared (here, by the clip preparer, by the engine after a start, or for a new NPC voice) and no place is held back. Pinned voices
    wait for talk, a fight, the line queue and a card short of memory, not for a card that is only busy. When every place is taken and a pinned voice is the engine's oldest (the next to go), it is
    spoken again (cheap: it is still prepared), so a line from someone unpinned pushes out someone unpinned. One that was pushed out anyway is prepared again at the next quiet moment.
  * As the game loads (`game_started`, `save_loaded`): the player's own voice first, then followers and pins, then the people who were around at the last look before the
    game closed (kept per playthrough), without waiting for SkyrimNet's dashboard. Once "Around you" sees anyone it takes over. The player's own voice does not wait for a
    quiet card or for the player to stop typing, talking or fighting; a real line still goes first. One log line says how long it took. Nothing of this with the switch Off.
  * On disk: each voice made ready has its clip, in the exact form the engine takes, and its words saved in `ready-voices/` (at most COPIES_KEEP; the oldest go first), so the
    next time it is made ready nothing is read, converted or worked out again. The engine's own prepared form cannot be saved (it has no call for that): that part, about a
    second, is done each time.

Distances: Skyrim's unit is 1.428 cm (70 units a metre); a cell is 4,096 units (58.5 m). The defaults: Close by 15 m (about 1,050 units: one room of an inn or a house),
Nearby 30 m (about 2,100 units: a hall or a market square; SkyrimNet's own dashboard asks for 2,000), Whole area 120 m (about 8,400 units: two cells, the nearest edge of what
the game keeps loaded outside with its default settings). Further than that the game has nobody loaded, so a higher number acts like Whole area.
"""
import asyncio
import hashlib
import json
import os
import re
import shutil
import threading
import time
from typing import Callable, Optional

UNIT_CM = 1.428                  # one Skyrim game unit in centimetres
CELL_UNITS = 4096                # one exterior cell, in game units
MODES = ("off", "close", "nearby", "area")
RANGE_KEYS = ("close", "nearby", "area")
DEFAULT_MODE = "nearby"
DEFAULT_RANGES = {"close": 15, "nearby": 30, "area": 120}
MIN_METERS, MAX_METERS = 1, 1000
POLL_SECONDS = 15.0              # how often "who is around" is asked while the game may be running
TICK_SECONDS = 1.0               # how often the next voice to get ready is looked for
RETRY_SECONDS = 60.0             # a voice that could not be made ready is tried again after this long
GIVE_UP_AFTER = 3                # a pinned voice that failed this many times in a row no longer holds everyone else back (it is still tried)
COPIES_KEEP = 500                # prepared copies kept on disk (hundreds are fine: each is one short clip)
CFG_KEY = "ready_voices"
START_GIVE_UP_SECONDS = 600.0    # the game-start readying is summed up after this long even if some voices still wait
PLAYER_VOICE = re.compile(r"^player(_[a-z]{2,3}([_-][a-z0-9]{2,8})?)?$")          # SkyrimNet's name for the player's own voice: player_en_us
NARRATOR = "Narrator"
SHOWN_FIRST = 4                  # rows of Around you before "Show all N"
CHECKS_PER_POLL = 8              # characters whose SkyrimNet voice is checked in one look (each check is three small reads; the answers are kept)
OWNER_KEEP = 2000                # checked characters remembered (the oldest are forgotten first)
# What the custom-voice check says about a character (`owner_fn` -> {"kind": ..., "voice": ...} or None when SkyrimNet did not answer):
OWNER_FREE = "none"              # no custom voice: Make voice may give them one
OWNER_SKYRIMNET = "skyrimnet"    # a voice or a recording the player set in SkyrimNet: never replaced
OWNER_OURS = "ours"              # the voice MultiProxy made for them (Make voice / Fix this voice): known, so it can be readied
OWNER_CANT = "cant"              # SkyrimNet has them in a way MultiProxy can't change (no own recording slot, an answer it doesn't know): no Make voice


def meters_to_units(meters) -> int:
    """Metres to Skyrim game units (1 unit = 1.428 cm)."""
    return max(1, int(round(float(meters) * 100.0 / UNIT_CM)))


def units_to_meters(units) -> float:
    return float(units) * UNIT_CM / 100.0


def clean_ranges(raw) -> Optional[dict]:
    """{"close", "nearby", "area"} as whole metres from MIN_METERS to MAX_METERS, or None when any is missing or not such a number."""
    if not isinstance(raw, dict):
        return None
    out = {}
    for k in RANGE_KEYS:
        v = raw.get(k)
        if isinstance(v, str) and v.strip().isdigit():
            v = int(v.strip())
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != int(v) or not MIN_METERS <= int(v) <= MAX_METERS:
            return None
        out[k] = int(v)
    return out


def range_order_problem(ranges: dict) -> str:
    """"" when Close by < Nearby < Whole area; else which pair is out of order: "close" (Close by is not shorter than Nearby) or "nearby" (Nearby is not shorter than Whole area)."""
    if ranges["close"] >= ranges["nearby"]:
        return "close"
    if ranges["nearby"] >= ranges["area"]:
        return "nearby"
    return ""


def load_settings(cfg: dict) -> dict:
    """The saved choice and ranges, with anything missing or broken replaced by its default."""
    raw = (cfg or {}).get(CFG_KEY) if isinstance(cfg, dict) else None
    raw = raw if isinstance(raw, dict) else {}
    mode = raw.get("mode") if raw.get("mode") in MODES else DEFAULT_MODE
    ranges = clean_ranges(raw.get("ranges"))
    if ranges is None or range_order_problem(ranges):
        ranges = dict(DEFAULT_RANGES)
    return {"mode": mode, "ranges": ranges}


def plan(pinned_voices: list, around: list, cap: int) -> list:
    """The voices to keep ready, in order: pinned first (in their order), then the nearest of `around` ([{"voice", "distance"}]; no distance: after those with one, in the
    list's own order). Each voice once (two characters can share one); never more than `cap`."""
    if cap <= 0:
        return []
    out, seen = [], set()

    def add(v):
        if v and v not in seen and len(out) < cap:
            seen.add(v)
            out.append(v)
    for v in pinned_voices:
        add(v)
    ranked = sorted(enumerate(around), key=lambda iv: (iv[1].get("distance") is None, iv[1].get("distance") or 0.0, iv[0]))
    for _, a in ranked:
        add(a.get("voice"))
    return out


def keep_room(slots: int) -> int:
    """How many of the engine's prepared places Ready voices fills: all but a few, so a character who talks without being on any list does not push a pinned voice out."""
    if slots <= 0:
        return 0
    return max(1, slots - max(1, slots // 8))


class PreparedCopies:
    """`ready-voices/<voice>.wav` (the clip as the engine takes it) and `<voice>.json` (its words, a checksum of the clip, when it was saved). At most COPIES_KEEP voices."""

    def __init__(self, folder_fn: Callable[[], str], keep: int = COPIES_KEEP):
        self.folder_fn, self.keep = folder_fn, keep
        self._lock = threading.Lock()

    def _paths(self, key: str) -> tuple:
        safe = "".join(c for c in key if c.isalnum() or c in "_-.")[:120].strip(".")
        if not safe:
            raise ValueError("no name")
        base = os.path.join(self.folder_fn(), safe)
        return base + ".wav", base + ".json"

    def save(self, key: str, clip: bytes, words: str = "") -> bool:
        if not clip:
            return False
        try:
            wav, meta = self._paths(key)
            with self._lock:
                os.makedirs(os.path.dirname(wav), exist_ok=True)
                for path, data in ((wav, clip), (meta, json.dumps({"version": 1, "words": words or "", "sha": hashlib.sha256(clip).hexdigest(), "at": time.time()}).encode("utf-8"))):
                    tmp = path + ".tmp"
                    with open(tmp, "wb") as f:
                        f.write(data)
                    os.replace(tmp, path)
                self._prune()
            return True
        except (OSError, ValueError):
            return False

    def delete(self, key: str) -> None:
        try:
            with self._lock:
                for path in self._paths(key):
                    if os.path.exists(path):
                        os.remove(path)
        except (OSError, ValueError):
            pass

    def set_aside(self, folder: str) -> int:
        """SkyrimNet's voice blocklist changed: every copy is moved to `folder` (where replaced clips go), so none can put an old clip back."""
        moved = 0
        stamp = time.strftime("%Y%m%d-%H%M%S")
        with self._lock:
            for key in self.keys():
                for path in self._paths(key):
                    if not os.path.isfile(path):
                        continue
                    os.makedirs(folder, exist_ok=True)
                    stem, suffix = os.path.splitext(os.path.basename(path))
                    dest, n = os.path.join(folder, f"{stem}.ready-{stamp}{suffix}"), 1
                    while os.path.exists(dest):
                        dest, n = os.path.join(folder, f"{stem}.ready-{stamp}-{n}{suffix}"), n + 1
                    shutil.move(path, dest)
                    moved += suffix == ".wav"
        return moved

    def load(self, key: str) -> Optional[tuple]:
        """(clip, words) when a copy is saved and whole; None otherwise."""
        try:
            wav, meta = self._paths(key)
            with open(meta, "r", encoding="utf-8") as f:
                m = json.load(f)
            with open(wav, "rb") as f:
                clip = f.read()
            if not isinstance(m, dict) or hashlib.sha256(clip).hexdigest() != m.get("sha"):
                return None
            return clip, str(m.get("words") or "")
        except (OSError, ValueError):
            return None

    def has(self, key: str) -> bool:
        try:
            wav, meta = self._paths(key)
            return os.path.isfile(wav) and os.path.isfile(meta)
        except ValueError:
            return False

    def keys(self) -> list:
        """The voices with a copy saved."""
        try:
            return [n[:-5] for n in os.listdir(self.folder_fn()) if n.endswith(".json")]
        except OSError:
            return []

    def count(self) -> int:
        try:
            return sum(1 for n in os.listdir(self.folder_fn()) if n.endswith(".json"))
        except OSError:
            return 0

    def _prune(self) -> None:
        folder = self.folder_fn()
        try:
            metas = [os.path.join(folder, n) for n in os.listdir(folder) if n.endswith(".json")]
        except OSError:
            return
        if len(metas) <= self.keep:
            return
        metas.sort(key=lambda p: os.path.getmtime(p))
        for p in metas[: len(metas) - self.keep]:
            for q in (p, p[:-5] + ".wav"):
                try:
                    os.remove(q)
                except OSError:
                    pass


class ReadyVoices:
    """The whole feature: settings, who is pinned and around, and the background loop that gets voices ready. `side` is the voice engine's face (voice_service.ReadySide or a
    stand-in): ready(), slots(), in_memory(), busy(), has_clip(key), async prepare(key) -> bool. `dashboard_fn` gives a skyrimnet_dashboard.Dashboard; `game_fn` says
    "running" when the Skyrim mod says the game is running, else "unknown" (then the dashboard answering is what tells)."""

    def __init__(self, store, side, load_cfg: Callable[[], dict], save_cfg: Callable[[dict], None], dashboard_fn: Callable[[], object],
                 game_fn: Callable[[], str] = lambda: "unknown", log: Callable[[str], None] = lambda m: None, clock: Callable[[], float] = time.monotonic,
                 owner_fn: Optional[Callable] = None, gate=None):
        """`gate` is background_gate.BackgroundGate (default: the voice side's own): voices are readied only while it says the card is quiet. `owner_fn(dash, npc)` is Fix this voice's custom-voice check (fix_voice.FixVoice.owner): {"kind": OWNER_*, "voice"} or None when it could not be told."""
        self.gate = gate if gate is not None else getattr(side, "gate", None)
        self.hold_fn: Callable[[], Optional[str]] = lambda: None          # the game says it is talking or fighting (quiet_moment.game_reason): rows just wait
        self.store, self.side, self.load_cfg, self.save_cfg = store, side, load_cfg, save_cfg
        self.dashboard_fn, self.game_fn, self.log, self.clock, self.owner_fn = dashboard_fn, game_fn, log, clock, owner_fn
        self.around: list = []            # [{"name", "uuid", "voice", "distance", "owner"}] from the last good answer: everyone
        self.sight = "waiting"            # "ok" | "no_game" | "cant_see" | "waiting" (not asked yet)
        self.left_out = 0                 # characters around with no known voice (listed as "Voice not heard yet"; not readied, not guessed)
        self._owners: dict = {}           # uuid -> what the custom-voice check said (kept: asked once per character)
        self.getting: Optional[str] = None
        self._failed: dict = {}           # voice -> when it last could not be made ready
        self._fails: dict = {}            # voice -> how many times in a row it could not
        self._last_poll = -1e9
        self._poke = False
        self._place = None
        self._task = None
        self._told: set = set()           # log lines said once (never names)
        self._start_of: Optional[str] = None      # the playthrough the game was started or loaded with (None: not heard since MultiProxy started, or the game closed)
        self._starting: Optional[dict] = None     # the game-start readying until it is summed up: {"at", "keys", "player_at"}
        self._seen_anyone = False                 # "Around you" has seen someone since that start: it takes over from the remembered list
        self._poll_task = None

    # ---- settings ----
    def settings(self) -> dict:
        return load_settings(self.load_cfg())

    def _save(self, s: dict) -> None:
        cfg = self.load_cfg()
        cfg[CFG_KEY] = {"mode": s["mode"], "ranges": dict(s["ranges"])}
        self.save_cfg(cfg)

    def set_mode(self, mode: str) -> bool:
        if mode not in MODES:
            return False
        s = self.settings()
        s["mode"] = mode
        self._save(s)
        self._poke = True
        if mode == "off":
            self.around, self._starting = [], None
        return True

    def set_ranges(self, raw) -> str:
        """"" when saved; "number" when a range is not a whole number from MIN_METERS to MAX_METERS; "close" / "nearby" when the order is wrong (nothing is saved)."""
        ranges = clean_ranges(raw)
        if ranges is None:
            return "number"
        bad = range_order_problem(ranges)
        if bad:
            return bad
        s = self.settings()
        s["ranges"] = ranges
        self._save(s)
        self._poke = True
        return ""

    # ---- what the game tells ----
    def place_changed(self) -> None:
        """The Skyrim mod sent a new place: ask who is around soon (the next tick)."""
        self._poke = True

    def game_started(self) -> None:
        """The Skyrim mod says the game started: get the player's voice, followers, pins and last session's company ready."""
        self._start_of, self._starting, self._seen_anyone = None, None, False
        if self.settings()["mode"] == "off":
            return
        try:
            self._start_of = self.store.current_id()
        except Exception:
            return
        self._starting = {"at": self.clock(), "keys": None, "player_at": None}
        self.around, self.sight = [], "waiting"
        self._failed.clear()
        self._fails.clear()
        forget = getattr(self.side, "forget_ready", None)
        if forget is not None:
            forget()
        self._poke = True

    def save_loaded(self) -> None:
        """A save loaded. Loading again in the same playthrough changes nothing; another playthrough (or a start never heard) is readied from the beginning."""
        try:
            now_in = self.store.current_id()
        except Exception:
            return
        if now_in != self._start_of:
            self.game_started()

    def game_closed(self) -> None:
        self._start_of, self._starting = None, None

    def radius_units(self) -> int:
        s = self.settings()
        return meters_to_units(s["ranges"].get(s["mode"], DEFAULT_RANGES["nearby"])) if s["mode"] != "off" else 0

    def poll(self) -> None:
        """Ask SkyrimNet who is around (blocking: run it off the event loop). Never raises."""
        import skyrimnet_dashboard as sd
        radius = self.radius_units()
        self._last_poll = self.clock()
        self._poke = False
        if radius <= 0:
            self.around, self.sight = [], "ok"
            return
        game = self.game_fn()
        try:
            npcs = self.dashboard_fn().nearby(radius=radius)
        except sd.Unreachable:
            self.around, self.sight = [], "cant_see" if game == "running" else "no_game"
            return
        except sd.DashboardError as e:
            self.around, self.sight = [], "cant_see"
            what = getattr(e, "what", "") or e.code
            if what not in self._told:
                self._told.add(what)
                self.log(f"Ready voices: SkyrimNet's dashboard answered in a way this version does not know ({what}), so Around you is paused. Pinned voices still get ready.")
            return
        except Exception as e:
            self.around, self.sight = [], "cant_see"
            self.log(f"Ready voices: couldn't ask who is around ({e.__class__.__name__}).")
            return
        known = self._known_voices()
        out, left, check = [], 0, []
        for n in npcs:
            if n.name == NARRATOR:
                continue
            uid = getattr(n, "uuid", None)
            seen = _voice_key(getattr(n, "voice", None))                 # what SkyrimNet's answer (or a voice MultiProxy made) says, for someone with no record
            owner = self._owners.get(uid) if uid else None
            if not seen and owner and owner.get("kind") == OWNER_OURS:
                seen = _voice_key(owner.get("voice"))
            voice = known.get(n.name) or seen
            if not voice:
                left += 1
                if uid and owner is None:
                    check.append(n)
            out.append({"name": n.name, "uuid": uid, "voice": voice or None, "seen": seen, "distance": getattr(n, "distance", None),
                        "owner": (owner or {}).get("kind")})
        self.around, self.left_out, self.sight = out, left, "ok"
        if check and self.owner_fn is not None:
            self._check_owners(check, out)
        if out:                                  # (nobody at all: the main menu or a load screen, so the last company is kept)
            self._seen_anyone = True
            try:
                self.store.set_last_around([a for a in order_around(out) if a.get("voice")])
            except Exception:
                pass

    def _check_owners(self, npcs: list, rows: list) -> None:
        """Fix this voice's custom-voice check for the nearest few not known yet; the answers are kept, so each character is asked once."""
        npcs = sorted(npcs, key=lambda n: (getattr(n, "distance", None) is None, getattr(n, "distance", None) or 0.0))[:CHECKS_PER_POLL]
        try:
            dash = self.dashboard_fn()
        except Exception:
            return
        by_uid = {r["uuid"]: r for r in rows if r.get("uuid")}
        for n in npcs:
            try:
                got = self.owner_fn(dash, n)
            except Exception:
                got = None
            if not isinstance(got, dict) or got.get("kind") not in (OWNER_FREE, OWNER_SKYRIMNET, OWNER_OURS, OWNER_CANT):
                continue                      # SkyrimNet did not answer: asked again next look
            self._owners[n.uuid] = got
            while len(self._owners) > OWNER_KEEP:
                self._owners.pop(next(iter(self._owners)))
            row = by_uid.get(n.uuid)
            if row is not None:
                row["owner"] = got["kind"]
                if got["kind"] == OWNER_OURS and _voice_key(got.get("voice")):
                    row["voice"] = row["seen"] = _voice_key(got.get("voice"))
                    self.left_out = max(0, self.left_out - 1)

    def forget_owner(self, uuid: Optional[str] = None) -> None:
        """A voice was given or put back (Fix this voice / Make voice): check that character again (None: everyone), and look again soon."""
        if uuid:
            self._owners.pop(uuid, None)
        else:
            self._owners.clear()
        self._poke = True

    def _known_voices(self) -> dict:
        try:
            return {k: _voice_key(v) for k, v in self.store.known_voices().items() if _voice_key(v)}
        except Exception:
            return {}

    def _around_now(self, known: Optional[dict] = None) -> list:
        """Around you as copies, each voice read again from MultiProxy's record NOW (2026-12-04): the list is asked for every POLL_SECONDS, so a voice taken from the record
        at that moment could differ from the one Pinned reads a few seconds later (director: Nelina showed two voices). The record wins; SkyrimNet's own answer (`seen`)
        is used only for someone with no record."""
        known = self._known_voices() if known is None else known
        out = []
        for a in self.around:
            row = dict(a)
            row["voice"] = known.get(row.get("name")) or row.get("seen") or None
            out.append(row)
        return out

    # ---- who ----
    def pinned_rows(self) -> list:
        known = self._known_voices()
        try:
            chars = self.store.characters()
            rows = self.store.pinned()
        except Exception:
            return []
        return [{"name": p["name"], "why": p["why"], "voice": known.get(p["name"]), "lines": int((chars.get(p["name"]) or {}).get("lines") or 0)} for p in rows]

    def player_voice(self) -> Optional[str]:
        """The voice the player's own lines are spoken with: the one heard for the player's character, else the one SkyrimNet registered as `player_...`."""
        try:
            heard = self._known_voices().get(self.store.player())
            if heard:
                return heard
            return next((k for k in self.side.registered() if PLAYER_VOICE.match(k)), None)
        except Exception:
            return None

    def _company(self) -> list:
        """Around you; between a game start and the first time it sees anyone, the people who were around last time."""
        if self._start_of is None or self._seen_anyone:
            return self._around_now()
        try:
            known = self._known_voices()
            return [{"voice": known.get(r.get("name")) or _voice_key(r.get("voice")), "distance": None} for r in self.store.last_around()]
        except Exception:
            return []

    def first_voices(self) -> list:
        """The voices that come before everyone else, in order: the player's own (not with the switch Off), then every pinned one. All of them, whether or not they fit."""
        pinned = [r["voice"] for r in self.pinned_rows() if r["voice"]]
        player = self.player_voice() if self.settings()["mode"] != "off" else None
        return list(dict.fromkeys(([player] if player else []) + pinned))

    def _slots(self) -> int:
        try:
            return int(self.side.slots())
        except Exception:
            return 0

    def kept(self) -> list:
        """Those of `first_voices` the engine has places for (the listed order)."""
        return plan(self.first_voices(), [], self._slots())

    def wanted(self) -> list:
        """The voices to keep ready right now, in order. The player's own and the pinned may take every place; the nearest fill what is left, short of the few kept free."""
        first = self.kept()
        if self.settings()["mode"] == "off":
            return first
        return plan(first, [a for a in self._company() if a.get("voice")], max(len(first), keep_room(self._slots())))

    def _owed(self, key: str, mem) -> bool:
        """A pinned voice that is not ready and can be made so."""
        if key in mem or self._fails.get(key, 0) >= GIVE_UP_AFTER:
            return False
        try:
            return bool(self.side.has_clip(key))
        except Exception:
            return False

    def waiting(self) -> bool:
        """True while a pinned voice that fits is not ready yet: other background voice work waits (Automatic voices)."""
        try:
            if not self.side.ready():
                return False
            mem = set(self.side.in_memory())
            return any(self._owed(k, mem) for k in self.kept())
        except Exception:
            return False

    def is_kept(self, key: str) -> bool:
        try:
            return key in self.kept()
        except Exception:
            return False

    def turn_for(self, key: str) -> str:
        """May something else (the clip preparer, the engine after a start) prepare `key` in the background now? "go"; "wait" (a pinned voice is owed first, or is next to be
        pushed out and is about to be spoken again); "skip" (the pinned voices take every place)."""
        try:
            if not self.side.ready():
                return "go"
            slots, first = self._slots(), self.kept()
            if not first or key in first:
                return "go"
            if len(first) >= slots:
                return "skip"
            mem = list(self.side.in_memory())
            if any(self._owed(k, mem) for k in first) or (len(mem) >= slots and mem[0] in first):
                return "wait"
        except Exception:
            pass
        return "go"

    # ---- the loop ----
    async def step(self) -> Optional[str]:
        """One look: ask who is around when it is time, then make the first wanted voice that isn't ready yet ready. Returns the voice made ready (None: nothing done)."""
        now = self.clock()
        side = self.side
        try:
            live = bool(side.applies())
        except Exception:
            live = False
        if not live:                         # (a voice that keeps no prepared voices, or none running: nothing to get ready, nobody asked)
            return None
        if self.settings()["mode"] == "off":
            self.around = []
        elif self._poke or now - self._last_poll >= POLL_SECONDS:
            if self._starting is None:
                await asyncio.to_thread(self.poll)
            elif self._poll_task is None or self._poll_task.done():          # (game start: readying does not wait for the dashboard to answer)
                self._poll_task = asyncio.ensure_future(asyncio.to_thread(self.poll))
        try:
            if not side.ready():
                return None
            order = list(side.in_memory())          # the engine's oldest first
            mem = set(order)
            self._sum_up_start(mem, now)
            if side.busy():
                return None
            held = self.hold_fn()
        except Exception:
            return None
        first = self.player_voice() if self._starting is not None else None
        pinned = set(self.kept())
        todo = [k for k in self.wanted() if k not in mem]
        if order and order[0] in pinned and len(order) >= self._slots() and any(k not in pinned for k in order):
            todo.insert(0, order[0])          # every place is taken and a pinned voice would be the next to go: speak it again, so someone unpinned goes instead
        owed = False                          # a pinned voice is waiting to be tried again: nobody unpinned meanwhile
        for key in todo:
            is_pinned = key in pinned
            if owed and not is_pinned:
                return None
            if now - self._failed.get(key, -1e9) < RETRY_SECONDS:
                owed = owed or (is_pinned and 0 < self._fails.get(key, 0) < GIVE_UP_AFTER)
                continue
            urgent = key == first            # the player's own voice at game start: not held back by typing, talking, fighting or a busy card
            if held and not urgent:
                return None
            try:
                if not side.has_clip(key):
                    self._failed[key] = now
                    continue
            except Exception:
                continue
            if side.busy():                  # (speech first: a line may have come in meanwhile)
                return None
            if not urgent and self.gate is not None:
                # (background only. Someone unpinned waits for a quiet graphics card: busy, or it can't be measured and one voice just went. A pinned voice lets a line pass and waits for memory)
                wait = getattr(self.gate, "pinned_wait_reason", self.gate.wait_reason) if is_pinned else self.gate.wait_reason
                if wait():
                    return None
            if self.gate is not None:
                self.gate.started()
            self.getting = key
            try:
                ok = await side.prepare(key)
            except Exception:
                ok = False
            finally:
                self.getting = None
            if not ok:
                self._failed[key] = self.clock()
                self._fails[key] = self._fails.get(key, 0) + 1
                return None
            self._fails.pop(key, None)
            return key
        return None

    def _sum_up_start(self, mem: set, now: float) -> None:
        """One log line once everything wanted at the game start is ready (or could not be)."""
        s = self._starting
        if s is None:
            return
        wanted = self.wanted()
        if s["keys"] is None:
            s["keys"] = wanted or None
        late = now - s["at"] >= START_GIVE_UP_SECONDS
        if s["keys"] is None:
            if late:
                self._starting = None
            return
        player = self.player_voice()
        if s["player_at"] is None and player in mem:
            s["player_at"] = now - s["at"]
        waiting = [k for k in s["keys"] if k in wanted and k not in mem and k not in self._failed]
        if waiting and not late:
            return
        ready = sum(1 for k in s["keys"] if k in mem)
        yours = f" (your own after {s['player_at']:.1f} s)" if s["player_at"] is not None else ""
        self.log(f"Ready voices: game start, {ready} of {len(s['keys'])} voices ready in {now - s['at']:.1f} s{yours}.")
        self._starting = None

    async def run(self) -> None:
        while True:
            try:
                await self.step()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.log(f"Ready voices: a look failed ({e.__class__.__name__}); trying again.")
            await asyncio.sleep(TICK_SECONDS)

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.ensure_future(self.run())

    # ---- what the card shows ----
    def view(self) -> dict:
        s = self.settings()
        side = self.side
        try:
            applies, slots = bool(side.applies()), int(side.slots())
            mem = list(side.in_memory()) if side.ready() else []
        except Exception:
            applies, slots, mem = False, 0, []
        memset = set(mem)

        def status(v):
            if not v:
                return "none"
            return "ready" if v in memset else "getting" if v == self.getting else "not_loaded"
        pinned = [{**r, "status": status(r["voice"])} for r in self.pinned_rows()]
        around = order_around(self._around_now()) if s["mode"] != "off" else []
        pinned_names = {r["name"] for r in pinned}
        for a in around:
            a["pinned"] = a["name"] in pinned_names       # already pinned: Around you shows no Pin for them (its space kept)
            a.pop("seen", None)
            if a.get("voice"):
                a["status"], a["make"] = status(a["voice"]), False
            elif a.get("owner") == OWNER_SKYRIMNET:
                a["status"], a["make"] = "skyrimnet", False          # the player's own SkyrimNet voice: never replaced
            else:
                a["status"], a["make"] = "unheard", a.get("owner") != OWNER_CANT
        covered = {r["name"] for r in pinned if r["voice"] in memset} | {a["name"] for a in around if a["voice"] in memset}
        try:
            place = self.store.current_place()
        except Exception:
            place = ""
        return {"applies": applies, "mode": s["mode"], "ranges": s["ranges"], "defaults": dict(DEFAULT_RANGES), "slots": slots, "inMemory": len(mem),
                "covers": len(covered), "sight": self.sight if s["mode"] != "off" else "off", "place": place, "pinned": pinned, "around": around,
                "leftOut": sum(1 for a in around if not a.get("voice")) if s["mode"] != "off" else 0, "names": self.names(),
                "tooMany": 0 < slots < len(self.first_voices())}          # more pinned (with the player's own) than this voice keeps

    def names(self) -> list:
        """Names for the pin box: who has talked in this playthrough and who is around now (SkyrimNet's list), not already pinned. Sorted, at most 300."""
        try:
            pinned = {p["name"] for p in self.store.pinned()}
            names = set(self.store.characters()) | {a["name"] for a in self.around}
        except Exception:
            return []
        return sorted(n for n in names if n and n not in pinned and n != NARRATOR)[:300]


def order_around(rows: list) -> list:
    """Everyone around, as copies: those whose voice is known first, nearest first; then the rest, nearest first (no distance: after those with one, in the answer's order)."""
    ranked = sorted(enumerate(rows), key=lambda iv: (not iv[1].get("voice"), iv[1].get("distance") is None, iv[1].get("distance") or 0.0, iv[0]))
    return [dict(a) for _, a in ranked]


def _voice_key(v) -> Optional[str]:
    try:
        from voice_clips import voice_key
        k = voice_key(str(v or ""))
        return k or None
    except Exception:
        return None
