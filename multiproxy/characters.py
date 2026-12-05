"""The Characters page under Speeds (2026-12-04, the 5.0 voice features; mockup design/mockup-skyrimnet-api-voice-features.html, Revision 4; final words
design/gemini-voice-features-words-rev4.md): who talked, the busiest moments and where the AI went, per playthrough.

Counted as things arrive, never by re-reading history:
  - `spoke(speaker, words, kind, narration)`: the Skyrim mod passed on one of SkyrimNet's dialogue events (local_channel `/local/skyrim/spoke`). One "line in game" for the
    speaker (You for the player's own kinds, Narrator for narration), one line in that minute, and the place the player is in (playthroughs.current_place).
  - `voiced(who)`: MultiProxy made the voice for a line it could name (the voice service's `who`). One "voiced by MultiProxy".
  - `ai_reply(text)`: MultiProxy sent a talking (Dialogue) reply. Its cleaned words are kept in memory for REPLY_KEEP_SECONDS; when a character then says those words (a
    `spoke` that matches, the same cleanup as skyrimnet_speakers), that character gets one "AI reply". Only characters: never You or Narrator.
  - `job(kind)`: one request through MultiProxy, by the kind of job the Overview already uses (quick_stats.KINDS, plus "Other" for a job it can't tell).

Kept per playthrough (`playthroughs.Playthroughs.current_id`), one small JSON file each in `<settings folder>/characters/`: the counts of every minute of the last
MINUTES_KEEP_HOURS (for Last hour and Today), running totals for This playthrough, and the busiest minute of each hour (for This playthrough's bars). Names, places, times and
counts only: **the words of a line are never stored** (the recent replies' cleaned words live in memory, for two minutes). Saved at most every SAVE_EVERY seconds.
Every method is safe from any thread and never raises on a disk problem.
"""
import json
import os
import threading
import time
from collections import deque
from typing import Callable, Optional

from skyrimnet_speakers import MIN_PART, NARRATOR, clean_words

YOU = "You"
OTHER_JOB = "Other"
FILE_VERSION = 1
MINUTES_KEEP_HOURS = 26                # minute counts older than this are dropped (Today needs at most 24 h; Last hour 1 h)
REPLY_KEEP_SECONDS = 120.0             # a talking reply matches a line said up to this long after it
REPLY_KEEP = 200
SAVE_EVERY = 5.0
MAX_NAME = 200
MAX_PLACE = 200
MAX_NAMES = 2000                       # more names than this in one playthrough's totals: the ones heard least are dropped
MAX_HOURS = 5000                       # This playthrough's bars: the busiest minute of each hour, at most this many hours
PERIODS = ("hour", "today", "playthrough")
TODAY_SLOT_MINUTES = 15                # Today's bars: one per quarter hour, its height the busiest minute in it
PLAYTHROUGH_BARS = 48                  # This playthrough's bars: the last this many hours that had lines


def with_pins(page: dict, pinned: list) -> dict:
    """The page with each person's Pin state (the Characters page's Pin column): `canPin` (never You or Narrator) and `pinned` (already kept ready by Ready voices,
    pinned by the player or a companion: playthroughs.Playthroughs.pinned)."""
    names = {p.get("name") for p in pinned or [] if isinstance(p, dict)}
    for row in page.get("people") or []:
        row["canPin"] = row.get("name") not in (YOU, NARRATOR)
        row["pinned"] = row["canPin"] and row.get("name") in names
    return page


def _clean(text, limit: int) -> str:
    return " ".join(str(text or "").split())[:limit]


def _is_player_kind(kind: str) -> bool:
    k = str(kind or "").lower()
    return k.startswith("dialogue_player") or k == "player_thoughts"


def _empty() -> dict:
    return {"version": FILE_VERSION, "minutes": {}, "who": {}, "places": {}, "jobs": {}, "hours": {}, "you": []}


def _add_who(table: dict, name: str, col: int) -> None:
    row = table.setdefault(name, [0, 0, 0])
    row[col] += 1


def _add(table: dict, key: str, n: int = 1) -> None:
    table[key] = int(table.get(key) or 0) + n


def _top(places: dict) -> str:
    return max(places, key=lambda p: (places[p], p)) if places else ""


class CharacterCounts:
    def __init__(self, folder, current_key: Callable[[], str], place_fn: Callable[[], str] = lambda: "", clock: Callable[[], float] = time.time,
                 save_every: float = SAVE_EVERY):
        self.folder, self.current_key, self.place_fn, self.clock, self.save_every = folder, current_key, place_fn, clock, save_every
        self._lock = threading.RLock()
        self._key: Optional[tuple] = None             # (folder, playthrough key) the counts in memory belong to
        self._data: Optional[dict] = None
        self._dirty = False
        self._timer: Optional[threading.Timer] = None
        self._replies: deque = deque(maxlen=REPLY_KEEP)          # (when, cleaned words): in memory only, never saved

    # ---- files ----
    def _folder(self) -> str:
        """`folder` may be a function (multiproxy.py passes one that follows the settings folder, so a test's scratch settings are followed too)."""
        return self.folder() if callable(self.folder) else self.folder

    @staticmethod
    def _path(key: tuple) -> str:
        return os.path.join(key[0], key[1] + ".json")

    def _current(self) -> dict:
        try:
            key = (self._folder(), str(self.current_key() or "unknown"))
        except Exception:
            key = (self._folder(), "unknown")
        if key != self._key or self._data is None:
            if self._data is not None and self._dirty:
                self._write()
            d = {}
            try:
                with open(self._path(key), "r", encoding="utf-8") as f:
                    d = json.load(f)
            except (OSError, ValueError):
                d = {}
            if not isinstance(d, dict) or d.get("version") != FILE_VERSION:
                d = _empty()
            for k, v in _empty().items():
                d.setdefault(k, v)
            self._key, self._data, self._dirty = key, d, False
        return self._data

    def _write(self) -> None:
        if self._data is None or self._key is None:
            return
        self._prune()
        try:
            os.makedirs(self._key[0], exist_ok=True)
            path = self._path(self._key)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp, path)
            self._dirty = False
        except OSError:
            pass

    def _changed(self) -> None:
        self._dirty = True
        if self.save_every <= 0:
            self._write()
            return
        if self._timer is None:
            self._timer = threading.Timer(self.save_every, self.flush)
            self._timer.daemon = True
            self._timer.start()

    def flush(self) -> None:
        """Write the current playthrough's counts now (also what the save timer calls)."""
        with self._lock:
            self._timer = None
            if self._dirty:
                self._write()

    def _prune(self) -> None:
        d = self._data
        oldest = int(self.clock() // 60) - MINUTES_KEEP_HOURS * 60
        for m in [m for m in d["minutes"] if int(m) < oldest]:
            del d["minutes"][m]
        if len(d["hours"]) > MAX_HOURS:
            for h in sorted(d["hours"], key=int)[:len(d["hours"]) - MAX_HOURS]:
                del d["hours"][h]
        if len(d["who"]) > MAX_NAMES:
            for n in sorted(d["who"], key=lambda n: sum(d["who"][n]))[:len(d["who"]) - MAX_NAMES]:
                d["who"].pop(n, None)
                d["places"].pop(n, None)

    def _minute(self, now: float) -> dict:
        return self._current()["minutes"].setdefault(str(int(now // 60)), {"n": 0, "p": {}, "w": {}, "wp": {}, "j": {}})

    # ---- what arrives ----
    def spoke(self, speaker: str, words: str, kind: str = "", narration: bool = False) -> None:
        """One line said in game (the Skyrim mod's word). Counts the line, its minute and its place; a character whose words match a recent talking reply gets an AI reply."""
        player = _is_player_kind(kind)
        given = _clean(speaker, MAX_NAME)
        name = NARRATOR if narration else (YOU if player else given)
        if not name:
            return
        now = self.clock()
        try:
            place = _clean(self.place_fn(), MAX_PLACE)
        except Exception:
            place = ""
        key = clean_words(words)
        with self._lock:
            d = self._current()
            if player and given and not narration and given not in d["you"]:
                d["you"] = (d["you"] + [given])[-20:]
            replied = name not in (YOU, NARRATOR) and self._take_reply(key, now)
            m = self._minute(now)
            m["n"] += 1
            _add_who(m["w"], name, 0)
            _add_who(d["who"], name, 0)
            if replied:
                _add_who(m["w"], name, 2)
                _add_who(d["who"], name, 2)
            if place:
                _add(m["p"], place)
                _add(m["wp"].setdefault(name, {}), place)
                _add(d["places"].setdefault(name, {}), place)
            hour = str(int(now // 3600))
            best = d["hours"].get(hour)
            if best is None or m["n"] > best[0]:
                d["hours"][hour] = [m["n"], int(now // 60) * 60, _top(m["p"])]
            self._changed()

    def voiced(self, who: Optional[str]) -> None:
        """MultiProxy made the voice for a line it could name."""
        name = _clean(who, MAX_NAME)
        if not name:
            return
        with self._lock:
            d = self._current()
            if name in d["you"]:
                name = YOU
            _add_who(self._minute(self.clock())["w"], name, 1)
            _add_who(d["who"], name, 1)
            self._changed()

    def ai_reply(self, text: str) -> None:
        """MultiProxy sent a talking reply: its cleaned words wait in memory (never saved) for the line a character then says."""
        key = clean_words(text)
        if not key:
            return
        with self._lock:
            self._replies.append((self.clock(), key))

    def job(self, kind: Optional[str]) -> None:
        """One request through MultiProxy, by its kind of job."""
        kind = _clean(kind, 40) or OTHER_JOB
        with self._lock:
            d = self._current()
            _add(self._minute(self.clock())["j"], kind)
            _add(d["jobs"], kind)
            self._changed()

    def _take_reply(self, key: str, now: float) -> bool:
        while self._replies and self._replies[0][0] < now - REPLY_KEEP_SECONDS:
            self._replies.popleft()
        if not key:
            return False
        for i, (at, said) in enumerate(self._replies):
            if said == key or (len(key) >= MIN_PART and key in said) or (len(said) >= MIN_PART and said in key):
                del self._replies[i]
                return True
        return False

    # ---- Clear ----
    def clear(self) -> None:
        """Clear this page's counts for the current playthrough only (other playthroughs' files are untouched)."""
        with self._lock:
            self._current()
            self._data = _empty()
            self._replies.clear()
            self._write()

    # ---- the page ----
    def page(self, period: str, now: Optional[float] = None) -> dict:
        """What the Characters page draws for `period` (hour, today, playthrough). Read from the counts in memory only."""
        if period not in PERIODS:
            period = "hour"
        now = self.clock() if now is None else now
        with self._lock:
            d = self._current()
            minutes = d["minutes"]
            now_min = int(now // 60)
            if period == "playthrough":
                who = {n: list(v) for n, v in d["who"].items()}
                places = {n: dict(v) for n, v in d["places"].items()}
                jobs = dict(d["jobs"])
                bars = [{"at": int(h) * 3600, "n": v[0], "minute": v[1], "place": v[2]} for h, v in sorted(d["hours"].items(), key=lambda x: int(x[0]))][-PLAYTHROUGH_BARS:]
                slot = 3600
            else:
                if period == "hour":
                    first = now_min - 59
                    slot_min = 1
                else:
                    lt = time.localtime(now)
                    first = int(time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1)) // 60)
                    slot_min = TODAY_SLOT_MINUTES
                who, places, jobs, bars = {}, {}, {}, []
                for start in range(first, now_min + 1, slot_min):
                    best = None
                    for mm in range(start, min(start + slot_min, now_min + 1)):
                        m = minutes.get(str(mm))
                        if not m:
                            continue
                        if best is None or m["n"] > best[0]:
                            best = (m["n"], mm * 60, _top(m["p"]))
                        for n, v in m["w"].items():
                            row = who.setdefault(n, [0, 0, 0])
                            for i in range(3):
                                row[i] += v[i]
                        for n, ps in m["wp"].items():
                            for p, c in ps.items():
                                _add(places.setdefault(n, {}), p, c)
                        for k, c in m["j"].items():
                            _add(jobs, k, c)
                    bars.append({"at": start * 60, "n": best[0] if best else 0, "minute": best[1] if best else None, "place": best[2] if best else ""})
                slot = slot_min * 60
            busiest = None
            for b in bars:
                if b["n"] and (busiest is None or b["n"] > busiest["n"]):
                    busiest = b
            people = [{"name": n, "game": v[0], "voiced": v[1], "replies": v[2] if n not in (YOU, NARRATOR) else None, "place": _top(places.get(n) or {})}
                      for n, v in who.items() if any(v)]
            people.sort(key=lambda r: (-(r["game"] or 0), -(r["voiced"] or 0), r["name"].lower()))
            return {"period": period, "now": now, "slot": slot, "bars": bars,
                    "busiest": ({"minute": busiest["minute"], "n": busiest["n"], "place": busiest["place"]} if busiest else None),
                    "people": people, "jobs": sorted(({"job": k, "n": c} for k, c in jobs.items() if c), key=lambda j: -j["n"])}
