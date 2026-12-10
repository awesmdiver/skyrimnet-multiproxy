"""Each playthrough kept apart, and where the player is (2026-12-04, the 5.0 voice features).

The Skyrim mod passes on what SkyrimNet's API tells it (local_channel.py, `/local/skyrim/session`, `/place`, `/companions`):
  - which playthrough is loaded: SkyrimNet's save unique id (`saveId`), sent after a save loads or a new game starts;
  - where the player is (`location`), sent when it changes;
  - who the player spends the most time with (at most 10 actors with SkyrimNet's engagement score), every 2 minutes and after a load.

The current playthrough is the last `saveId` heard. It is kept (in `current.json`) until a new one arrives, across a MultiProxy restart. With no mod, or an older one
that never sends a session, everything goes to one "unknown" playthrough.

Kept per playthrough, one small JSON file each in `<settings folder>/playthroughs/` (the file name is a hash of the save id, never the id itself):
  - `companions`: the latest engagement list from the mod (kept, but nothing reads it for Pinned any more: talking is not travelling together), `followers`: the player's real followers when the mod can tell (`/local/skyrim/followers`, today from SeverActions:
    its companions, `kind` "companion", and anyone it has following you, "following"; absent = never told), `pins`: the player's own pins, and `unpinned`: ones the player unpinned, never pinned automatically again (Ready voices);
  - `characters`: who talked, how many lines, and where (the Characters page);
  - `voices`: which voice MultiProxy made for whom;
  - `around`: who was around the player at the last look that saw anyone (names and voice keys only; Ready voices readies them as the game next loads);
  - `player`: the player character's name, from SkyrimNet's own player lines (which voice is the player's).
The place is kept in memory only (it is stamped on each voice line by the voice service, `place` beside `who`).

Names and places are saved here because they are what these features show; the words of a line never are. Nothing here logs a name, a place or a word.
Other code reads and writes through `Playthroughs` only; every method is safe to call from any thread and never raises on a disk problem.
"""
import hashlib
import json
import os
import threading
import time
from typing import Callable, Optional

UNKNOWN = "unknown"                 # the playthrough used when no mod (or an older one) has said which save is loaded
FILE_VERSION = 1
MAX_COMPANIONS = 10                 # the contract: at most 10 actors
MAX_FOLLOWERS = 50                  # real followers kept (the mod asks about at most 50)
MAX_CHARACTERS = 2000               # who talked: more names than this in one playthrough and the ones heard least recently are dropped
MAX_PLACES_PER_CHARACTER = 50       # ... and the places each one talked in
MAX_PINS = 50
MAX_AROUND = 60                     # people remembered from the last look around, nearest first
MAX_NAME = 200
MAX_PLACE = 200
MAX_SAVE_ID = 200


def _clean(text, limit: int) -> str:
    return " ".join(str(text or "").split())[:limit]


def file_key(save_id: Optional[str]) -> str:
    """The file name for a playthrough: "unknown", or a short hash of the save id (an id is SkyrimNet's, so never used as a path)."""
    if not save_id:
        return UNKNOWN
    return "p-" + hashlib.sha256(save_id.encode("utf-8")).hexdigest()[:24]


def _empty(save_id: str, vr: bool, now: float) -> dict:
    return {"version": FILE_VERSION, "saveId": save_id, "vr": vr, "firstSeen": now, "lastSeen": now,
            "companions": {"at": None, "actors": []}, "pins": [], "unpinned": [], "characters": {}, "voices": {}}


class Playthroughs:
    def __init__(self, folder, clock: Callable[[], float] = time.time):
        """`folder` is a path, or a function giving one: multiproxy.py passes one that follows the settings folder at use (like characters.CharacterCounts), so a test
        that redirects the settings folder is followed too and nothing lands in the real one."""
        self._folder_src, self.clock = folder, clock
        self._lock = threading.RLock()
        self.place = ""                       # where the player is now ("" until the mod says; in memory only)
        self.on_place: Optional[Callable[[], None]] = None       # told when the place changes (ready_voices.ReadyVoices.place_changed)
        self.on_session: Optional[Callable[[], None]] = None     # told after a save loads, with that playthrough current (ReadyVoices.save_loaded)
        self._loaded_from: Optional[str] = None
        self.save_id: str = ""
        self.vr: bool = False
        self._data: Optional[dict] = None     # the current playthrough's file, loaded when first needed
        self.folder                           # (reads current.json from the folder as it is now)

    @property
    def folder(self) -> str:
        """The playthroughs folder as it is right now. When it differs from the one last used, the current playthrough is read again from there."""
        f = self._folder_src() if callable(self._folder_src) else self._folder_src
        f = str(f)
        if f != self._loaded_from:
            with self._lock:
                if f != self._loaded_from:
                    cur = self._read(os.path.join(f, "current.json"))
                    self.save_id = _clean(cur.get("saveId"), MAX_SAVE_ID)
                    self.vr = cur.get("vr") is True
                    self._data, self._known, self._loaded_from = None, None, f
        return f

    # ---- files ----
    @staticmethod
    def _read(path: str) -> dict:
        try:
            with open(path, "r", encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write(self, name: str, data: dict) -> None:
        try:
            folder = self.folder
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, name)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp, path)
        except OSError:
            pass

    def _path_key(self) -> str:
        self.folder                           # (follows a moved settings folder first)
        return file_key(self.save_id)

    def _current(self) -> dict:
        folder = self.folder
        if self._data is None:
            d = self._read(os.path.join(folder, self._path_key() + ".json"))
            if not d or d.get("version") != FILE_VERSION:
                d = _empty(self.save_id, self.vr, self.clock())
            for k, v in _empty(self.save_id, self.vr, self.clock()).items():
                d.setdefault(k, v)
            self._data = d
        return self._data

    def _save(self) -> None:
        d = self._current()
        d["lastSeen"] = self.clock()
        self._write(self._path_key() + ".json", d)

    # ---- which playthrough ----
    def current_id(self) -> str:
        """The current playthrough's key: "unknown" when no save id was ever heard, else the hash `file_key` gives."""
        with self._lock:
            return self._path_key()

    def set_session(self, save_id: str, vr: bool = False) -> bool:
        """The mod says this save is loaded. True when it is a different playthrough from the one before (the caller logs that)."""
        save_id = _clean(save_id, MAX_SAVE_ID)
        if not save_id:
            return False
        with self._lock:
            changed = save_id != self.save_id
            if changed:
                self.place = ""                # the place belonged to the other game; the mod sends the new one after a load
                self.save_id, self.vr, self._data = save_id, bool(vr), None
            else:
                self.vr = bool(vr)
            self._write("current.json", {"version": FILE_VERSION, "saveId": self.save_id, "vr": self.vr})
            d = self._current()
            d["saveId"], d["vr"] = self.save_id, self.vr
            self._save()
        if self.on_session is not None:
            try:
                self.on_session()
            except Exception:
                pass
        return changed

    # ---- where the player is ----
    def set_place(self, location: str) -> None:
        with self._lock:
            new = _clean(location, MAX_PLACE)
            changed, self.place = new != self.place, new
        if changed and self.on_place is not None:
            try:
                self.on_place()               # (Ready voices asks who is around right after a place change)
            except Exception:
                pass

    def current_place(self) -> str:
        return self.place

    # ---- companions and pins (Ready voices) ----
    def set_companions(self, actors: list) -> None:
        """The player's most engaged actors, as the mod sent them ([{"name", "uuid", "score"}]); the latest list replaces the one before."""
        kept = []
        for a in actors or []:
            if not isinstance(a, dict):
                continue
            name = _clean(a.get("name"), MAX_NAME)
            if not name:
                continue
            score = a.get("score")
            kept.append({"name": name, "uuid": _clean(a.get("uuid"), 80),
                         "score": float(score) if isinstance(score, (int, float)) and not isinstance(score, bool) else None})
            if len(kept) >= MAX_COMPANIONS:
                break
        with self._lock:
            self._current()["companions"] = {"at": self.clock(), "actors": kept}
            self._save()

    def companions(self) -> list:
        with self._lock:
            return [dict(a) for a in self._current()["companions"].get("actors") or []]

    def set_followers(self, actors: list, source: str = "") -> None:
        """The player's real followers right now, as the mod sent them ([{"name", "uuid", "kind"}]; today from SeverActions). `kind` is "companion" (on
        SeverActions' roster) or "following" (following the player without being a companion: a mod or SkyrimNet made them tag along); missing or unknown =
        "companion" (an older mod sent only companions). Someone listed as both is kept once, as "companion". The whole list each time: someone missing from it
        (dismissed, stopped following) is no longer one. An empty list is a real answer ("none"), not "unknown"."""
        kept, by_name = [], {}
        for a in actors or []:
            if not isinstance(a, dict):
                continue
            name = _clean(a.get("name"), MAX_NAME)
            if not name:
                continue
            kind = "following" if a.get("kind") == "following" else "companion"
            if name in by_name:
                if kind == "companion":
                    by_name[name]["kind"] = "companion"
                continue
            if len(kept) >= MAX_FOLLOWERS:
                continue
            by_name[name] = {"name": name, "uuid": _clean(a.get("uuid"), 80), "kind": kind}
            kept.append(by_name[name])
        with self._lock:
            self._current()["followers"] = {"at": self.clock(), "source": _clean(source, 40), "actors": kept}
            self._save()

    def followers(self) -> Optional[list]:
        """The latest real followers, or None when the mod has never said (no SeverActions, or an older mod)."""
        with self._lock:
            f = self._current().get("followers") or {}
            return None if f.get("at") is None else [dict(a) for a in f.get("actors") or []]

    def pins(self) -> list:
        with self._lock:
            return list(self._current().get("pins") or [])

    def set_pins(self, names: list) -> None:
        kept = []
        for n in names or []:
            n = _clean(n, MAX_NAME)
            if n and n not in kept:
                kept.append(n)
        with self._lock:
            self._current()["pins"] = kept[:MAX_PINS]
            self._save()

    def unpinned(self) -> list:
        """Companions the player unpinned: they are not pinned automatically again in this playthrough (until pinned by hand)."""
        with self._lock:
            return list(self._current().get("unpinned") or [])

    def pin(self, name: str) -> bool:
        """The player pins `name` (Ready voices). False for an empty name or when the pin list is full."""
        name = _clean(name, MAX_NAME)
        if not name:
            return False
        with self._lock:
            d = self._current()
            pins, off = list(d.get("pins") or []), list(d.get("unpinned") or [])
            if name not in pins:
                if len(pins) >= MAX_PINS:
                    return False
                pins.append(name)
            d["pins"], d["unpinned"] = pins, [n for n in off if n != name]
            self._save()
            return True

    def unpin(self, name: str) -> None:
        """The player unpins `name`. A companion stays unpinned: the next companions list does not pin them again."""
        name = _clean(name, MAX_NAME)
        if not name:
            return
        with self._lock:
            d = self._current()
            d["pins"] = [n for n in d.get("pins") or [] if n != name]
            off = list(d.get("unpinned") or [])
            if name not in off and any(a.get("name") == name for a in (d.get("followers") or {}).get("actors") or []):
                off.append(name)
                d["unpinned"] = off[-MAX_PINS * 2:]
            self._save()

    def pinned(self) -> list:
        """Who stays ready, in order: the player's real followers as the mod last reported them in this playthrough (`set_followers`), the companions first
        ("companion"), then anyone following the player without being a companion ("following"); then the player's own pins ("you"). Someone dismissed or no
        longer following is missing from the next list, so drops off (unless the player pinned them). Never one the player unpinned.
        SkyrimNet's engagement list (`set_companions`) pins nobody: it is everyone the player dealt with lately (a courier, a guard), which is talking, not
        travelling together (director, 2026-12-04). With no follower info yet, only the player's own pins."""
        with self._lock:
            d = self._current()
            off = set(d.get("unpinned") or [])
            out, seen = [], set()
            listed = (d.get("followers") or {}).get("actors") or []
            kinds = [(a, "companion") for a in listed if a.get("kind") != "following"] + [(a, "following") for a in listed if a.get("kind") == "following"]
            for a, why in kinds:
                n = a.get("name")
                if n and n not in off and n not in seen:
                    seen.add(n)
                    out.append({"name": n, "why": why})
            for n in d.get("pins") or []:
                if n not in seen:
                    seen.add(n)
                    out.append({"name": n, "why": "you"})
            return out

    # ---- who was around last, and who the player is (Ready voices at game start) ----
    def set_last_around(self, rows: list) -> None:
        """[{"name", "voice"}], nearest first. Written only when it changed."""
        kept = []
        for r in rows or []:
            name, voice = _clean(r.get("name"), MAX_NAME), _clean(r.get("voice"), MAX_NAME)
            if name and voice and len(kept) < MAX_AROUND:
                kept.append({"name": name, "voice": voice})
        with self._lock:
            if self._current().get("around") != kept:
                self._current()["around"] = kept
                self._save()

    def last_around(self) -> list:
        with self._lock:
            return [dict(r) for r in self._current().get("around") or [] if isinstance(r, dict)]

    def set_player(self, name: str) -> None:
        name = _clean(name, MAX_NAME)
        with self._lock:
            if name and self._current().get("player") != name:
                self._current()["player"] = name
                self._save()

    def player(self) -> str:
        with self._lock:
            return str(self._current().get("player") or "")

    # ---- who talked, and where (Characters) ----
    def note_line(self, who: Optional[str], place: Optional[str] = None) -> None:
        """One voice line spoken by `who` (in `place`, when known). A line with no name is not counted."""
        who = _clean(who, MAX_NAME)
        if not who:
            return
        place = _clean(place, MAX_PLACE)
        with self._lock:
            chars = self._current()["characters"]
            c = chars.setdefault(who, {"lines": 0, "places": {}, "lastLine": None})
            c["lines"] = int(c.get("lines") or 0) + 1
            c["lastLine"] = self.clock()
            if place:
                places = c.setdefault("places", {})
                places[place] = int(places.get(place) or 0) + 1
                if len(places) > MAX_PLACES_PER_CHARACTER:
                    del places[min(places, key=places.get)]
            if len(chars) > MAX_CHARACTERS:
                del chars[min(chars, key=lambda n: chars[n].get("lastLine") or 0)]
            self._save()

    def characters(self) -> dict:
        """{name: {"lines", "places": {place: lines}, "lastLine"}} for the current playthrough (a copy)."""
        with self._lock:
            return json.loads(json.dumps(self._current()["characters"]))

    # ---- which voice was made for whom ----
    def note_voice(self, who: str, voice: str) -> None:
        who, voice = _clean(who, MAX_NAME), _clean(voice, MAX_NAME)
        if not who or not voice:
            return
        with self._lock:
            self._current()["voices"][who] = {"voice": voice, "at": self.clock()}
            self._save()

    def voices(self) -> dict:
        """{name: {"voice", "at"}} for the current playthrough (a copy)."""
        with self._lock:
            return json.loads(json.dumps(self._current()["voices"]))

    def known_voices(self) -> dict:
        """{name: voice} heard in ANY playthrough (an NPC keeps their voice from save to save); the current playthrough wins, then the newest. Read from disk at most once a minute."""
        now = self.clock()
        with self._lock:
            cache = getattr(self, "_known", None)
            folder = self.folder
            if cache is None or now - cache[0] > 60 or cache[1] != (folder, self._path_key()):
                merged: dict = {}
                try:
                    names = [n for n in os.listdir(folder) if n.endswith(".json") and n != "current.json"]
                except OSError:
                    names = []
                for n in names:
                    for who, v in (self._read(os.path.join(folder, n)).get("voices") or {}).items():
                        if isinstance(v, dict) and isinstance(v.get("voice"), str) and v["voice"]:
                            at = v.get("at") if isinstance(v.get("at"), (int, float)) else 0
                            if who not in merged or at > merged[who][1]:
                                merged[who] = (v["voice"], at)
                cache = (now, (folder, self._path_key()), {k: v[0] for k, v in merged.items()})
                self._known = cache
            out = dict(cache[2])
            for who, v in self._current()["voices"].items():
                out[who] = v.get("voice")
            return out
