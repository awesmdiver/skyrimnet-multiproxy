"""A client for SkyrimNet's own dashboard routes (unique NPC voices, part 1, 2026-11-23). Its own code, written from the route list the design side read and from the
routes SkyrimNet's own dashboard page calls (read in its installed `assets/web-new/main.*.js`: the facts below are from there).

SkyrimNet's dashboard (default http://127.0.0.1:8080, no sign-in) has internal routes with no promise that they stay as they are, so this client:
  * talks to THIS PC only (a host other than loopback is refused when the client is made), with a short timeout, and never follows a redirect;
  * checks the shape of every answer and stops with `Incompatible` on anything it does not know, before MultiProxy changes anything;
  * keeps reads and writes apart: every write is one small named method, and nothing here ever sends a whole character, a key or a prompt anywhere else.

Routes used (all read from SkyrimNet's own page code):
  GET    /characters?api=nearby&radius=N                         -> {"actors": [{"uuid", "name", "hasExistingBio", "isPlayer"?, ...}]}
  GET    /game-data?api=nearby-actors&radius=N                   -> optional: more fields (race, gender, class, background); ignored when it does not answer as expected
  GET    /characters?api=find-by-uuid&uuid=U                     -> {"success": true, "characterName": K, ...}: K is the canonical character key (when SkyrimNet has no character yet, there is no key)
  GET    /config?api=list-overrides                              -> [{"type": "character" | "group", "overrideKey": K, "displayName": N, ...}] (older: "key"; or {"overrides": [...]})
  GET    /config?api=get-override&key=K&type=character           -> 404 = no override; 200 -> {"data": {...}} (type=group for a group's)
  POST   /config?api=create-override        {"key": K, "data": D}   writes the override (the WHOLE data: the caller merges one field into what was read)
  POST   /config?api=delete-override        {"key": K, "type": "character"}
  GET    /characters?api=check-custom-voice&characterName=K.prompt -> {"success": true, "results": [{"voiceType", "customFileName", "fileExists", "designer"?, ...}]}
  POST   /characters?api=upload-custom-voice&voiceType=T          multipart `audio_file` (WAV) and `reference_transcript`
  DELETE /characters?api=delete-custom-voice&voiceType=T
  GET    /characters?api=list                                    -> {"characters": [{"actorUUID", "name", "isPlayer"?, ...}]}: every character (Custom voice's search; the exact name field is read tolerantly)
  GET    /characters?api=check-dynamic-bio&characterName=K       -> {"hasDynamicBio"}; then GET ...api=get-dynamic-bio&characterName=K -> {"content"}: the biography (Write from bio)
  GET    /characters?api=actor&character=K                       -> the actor's data: its voice type (`femalenord`) and, if it carries one, the plugin it comes from (read tolerantly; see `actor_info`)
  GET    /characters?api=get&path=characters/K.prompt            -> {"content"}: the written profile, in `{% block ... %}` parts. NEVER asked for a character with no profile file: SkyrimNet answers 500
                                                                    AND logs an error the player sees on screen in the game (see `profile`)
"""
import http.client
import json
import os
import re
import time
import urllib.parse
import uuid as _uuid
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

DEFAULT_BASE = "http://127.0.0.1:8080"
LOOPBACK = ("127.0.0.1", "localhost", "::1")
TIMEOUT_S = 5.0
UPLOAD_TIMEOUT_S = 30.0
MAX_ANSWER_BYTES = 4 * 1024 * 1024
MAX_RECORDING_BYTES = 20 * 1024 * 1024
MAX_BIO_CHARS = 6000                 # a biography is kept up to this long (the answer itself is capped by MAX_ANSWER_BYTES)
CACHE_SECONDS = 300.0                # what SkyrimNet said about a character (its biography, its actor data) is remembered this long
_CACHE: dict = {}                    # (kind, base, key) -> (when, value): shared by every Dashboard (a new one is made for each look)
_clock = time.monotonic              # (tests move it)
voices_folders_fn = None             # () -> the voices folders of the SkyrimNet installs MultiProxy found (set by multiproxy.py); None or empty: no recording is copied
note_fn = lambda m: None             # one line for the log (no names)

# Plain error texts (quoted in the handoff for the design side's words pass).
WORDS = {
    "unreachable": "Can't reach SkyrimNet · Couldn't reach SkyrimNet's dashboard. Check that SkyrimNet is running.",
    "not_local": "Local SkyrimNet only · MultiProxy only connects to SkyrimNet on this PC.",
    "incompatible": "Unexpected SkyrimNet reply · SkyrimNet answered in a way this MultiProxy version doesn't recognize. Nothing changed.",
    "refused": "SkyrimNet refused change · SkyrimNet's dashboard said no",          # + " (SkyrimNet's own note)" when it sent one, then "."
    "redirect": "Unexpected SkyrimNet redirect · SkyrimNet's dashboard sent MultiProxy somewhere else. Nothing changed.",
    "no_character": "Character not in SkyrimNet · SkyrimNet doesn't have a character for this person yet.",
    "slot_unclear": "Recording can't be matched · MultiProxy can't tell which recording belongs to this person alone.",
}


class DashboardError(Exception):
    """Something the player can be told in one plain line (`message`)."""

    def __init__(self, message: str, code: str = "error"):
        super().__init__(message)
        self.message, self.code = message, code


class NotLocal(DashboardError):
    def __init__(self):
        super().__init__(WORDS["not_local"], "not-local")


class Unreachable(DashboardError):
    def __init__(self):
        super().__init__(WORDS["unreachable"], "unreachable")


class Incompatible(DashboardError):
    def __init__(self, what: str = ""):
        super().__init__(WORDS["incompatible"], "incompatible")
        self.what = what          # for the log and the handoff, never for the player: which part did not look right


class Refused(DashboardError):
    def __init__(self, status: int, note: str = ""):
        super().__init__(WORDS["refused"] + (f" ({note})" if note else "") + ".", "refused")
        self.status = status


@dataclass
class Response:
    status: int
    body: bytes = b""


class HttpTransport:
    """The real thing: one short-lived connection per call, no redirects, a size cap on the answer."""

    def __init__(self, host: str, port: int, timeout: float = TIMEOUT_S):
        self.host, self.port, self.timeout = host, port, timeout

    def request(self, method: str, path: str, body: Optional[bytes] = None, headers: Optional[dict] = None, timeout: Optional[float] = None) -> Response:
        conn = http.client.HTTPConnection(self.host, self.port, timeout=timeout or self.timeout)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            r = conn.getresponse()
            data = r.read(MAX_ANSWER_BYTES + 1)
            if len(data) > MAX_ANSWER_BYTES:
                raise Incompatible("answer too big")
            return Response(r.status, data)
        except DashboardError:
            raise
        except (OSError, http.client.HTTPException):
            raise Unreachable()
        finally:
            conn.close()


@dataclass(frozen=True)
class Npc:
    uuid: str
    name: str
    has_bio: Optional[bool] = None
    race: Optional[str] = None
    gender: Optional[str] = None
    klass: Optional[str] = None
    background: Optional[str] = None
    voice: Optional[str] = None             # the voice type, when SkyrimNet's answer names one (Ready voices; None when it does not)
    distance: Optional[float] = None        # game units from the player, when the answer gives it (None: the list's own order is used)
    key: Optional[str] = None               # the character key, when the list gives it (`/characters?api=list`: the `.prompt` file's name)
    form_id: Optional[str] = None           # the actor's form id as hex text, load-order byte first (`formId` in nearby, `actorFormId` in the list); None when not given
    found: Optional[bool] = None            # the list's `actorFound`: the character is in the game now


def game_id(form_id) -> str:
    """A form id as the game shows it (8 hex digits, upper case; the list drops the leading zeros), or "" when there is none."""
    t = str(form_id or "").strip()
    return t.upper().zfill(8) if 0 < len(t) <= 8 and all(c in "0123456789abcdefABCDEF" for c in t) else ""


def _voice(v) -> Optional[str]:
    t = _text(v)
    return t if t and len(t) <= 120 and all(c.isalnum() or c in "_-. " for c in t) else None


def _distance(v) -> Optional[float]:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v < 0:
        return None
    return float(v)


@dataclass
class Override:
    exists: bool
    data: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Slot:
    voice_type: str
    file_name: Optional[str]
    exists: bool
    designer: bool = False
    file_path: Optional[str] = None          # where SkyrimNet keeps the recording on this PC, when its answer says (Custom voice reads it to keep a copy before replacing it)
    transcript: Optional[str] = None         # the recording's words, when its answer says


def _text(v) -> Optional[str]:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (str, int)):
        s = str(v).strip()
        return s or None
    return None


_MISS = object()


def _cached(kind: str, base: str, key: str):
    hit = _CACHE.get((kind, base, key))
    return hit[1] if hit and _clock() - hit[0] < CACHE_SECONDS else _MISS


def _remember(kind: str, base: str, key: str, value):
    if len(_CACHE) > 2000:
        _CACHE.clear()
    _CACHE[(kind, base, key)] = (_clock(), value)
    return value


@dataclass(frozen=True)
class ActorInfo:
    voice_type: Optional[str] = None        # the game's voice type for the character (`femalenord`), from SkyrimNet's `voiceID`
    plugin: Optional[str] = None            # the plugin the character comes from, when SkyrimNet's answer carries it
    race: Optional[str] = None
    gender: Optional[str] = None            # "female" | "male" | None
    location: Optional[str] = None
    unique: Optional[bool] = None           # the game's "unique" flag: one of a kind, not a copy the game made
    factions: tuple = ()                    # the faction names, when given
    in_combat: Optional[bool] = None        # `isInCombat`, when given
    ranks: tuple = ()                       # ((faction name, rank), ...) for the factions that gave a rank (npc_type: a follower is rank 0 or more)


PROFILE_PARTS = (("speech_style", "How they speak"), ("personality", "Personality"), ("summary", "Who they are"), ("background", "Background"))          # what matters to a voice, first


def profile_text(content: str) -> Optional[str]:
    """The parts of a written profile that say something about a voice, as written (template marks removed), or None when it has none of them."""
    out = []
    for block, label in PROFILE_PARTS:
        m = re.search(r"\{%-?\s*block\s+" + block + r"\s*-?%\}(.*?)\{%-?\s*endblock", content, re.S)
        text = " ".join(re.sub(r"\{[%#{].*?[%#}]\}", " ", m.group(1), flags=re.S).split()) if m else ""
        if text:
            out.append(f"{label}: {text}")
    return " ".join(out)[:MAX_BIO_CHARS].rstrip() or None


def _plugin(v) -> Optional[str]:
    return v if v and len(v) <= 200 and "/" not in v and "\\" not in v else None


def _gender(v) -> Optional[str]:
    t = (_text(v) or "").lower()
    if t in ("0", "male", "m", "man"):
        return "male"
    if t in ("1", "female", "f", "woman"):
        return "female"
    return None


def voices_folder_list() -> list:
    try:
        return list(voices_folders_fn()) if voices_folders_fn else []
    except Exception:
        return []


class Dashboard:
    def __init__(self, base_url: str = DEFAULT_BASE, transport=None):
        u = urllib.parse.urlsplit(base_url)
        host = (u.hostname or "").lower()
        if u.scheme != "http" or host not in LOOPBACK or u.username or u.password:
            raise NotLocal()
        self.base = f"http://{host}:{u.port or 80}"
        self.transport = transport or HttpTransport(host, u.port or 80)

    # ---- plumbing ----
    def _call(self, method: str, path: str, json_body=None, raw: Optional[bytes] = None, headers: Optional[dict] = None, timeout: Optional[float] = None) -> Response:
        body, hdrs = raw, dict(headers or {})
        if json_body is not None:
            body = json.dumps(json_body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        r = self.transport.request(method, path, body, hdrs, timeout)
        if 300 <= r.status < 400:
            raise DashboardError(WORDS["redirect"], "redirect")
        return r

    @staticmethod
    def _obj(r: Response, what: str) -> dict:
        try:
            d = json.loads(r.body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise Incompatible(what + ": not JSON")
        if not isinstance(d, dict):
            raise Incompatible(what + ": not an object")
        return d

    @staticmethod
    def _ok(r: Response, what: str) -> None:
        if r.status == 404:
            raise Refused(404, "not found")
        if not 200 <= r.status < 300:
            note = ""
            try:
                d = json.loads(r.body.decode("utf-8"))
                note = str(d.get("message") or d.get("error") or "")[:120] if isinstance(d, dict) else ""
            except Exception:
                pass
            raise Refused(r.status, note)

    # ---- reads ----
    def nearby(self, radius: int = 2000) -> list:
        """The NPCs near the player (the player is left out). Race, sex, class and background come from the game-data route when it answers as expected; they stay None otherwise."""
        r = self._call("GET", f"/characters?api=nearby&radius={int(radius)}")
        self._ok(r, "nearby")
        actors = self._obj(r, "nearby").get("actors")
        if not isinstance(actors, list):
            raise Incompatible("nearby: no actors list")
        extra = self._game_data(radius)
        out = []
        for a in actors:
            if not isinstance(a, dict):
                raise Incompatible("nearby: an actor is not an object")
            uid, name = _text(a.get("uuid")), _text(a.get("name"))
            if not uid or not name:
                raise Incompatible("nearby: an actor has no uuid or name")
            if a.get("isPlayer") is True:
                continue
            more = {**extra.get(uid, {}), **a}
            bio = a.get("hasExistingBio")
            out.append(Npc(uid, name, bio if isinstance(bio, bool) else None, _text(more.get("race")), _gender(more.get("gender", more.get("sex"))),
                           _text(more.get("class", more.get("className"))), _text(more.get("background", more.get("bio"))),
                           _voice(more.get("voiceID", more.get("voiceType", more.get("voice")))), _distance(more.get("distance")),
                           None, _text(more.get("formId", more.get("formID"))) if not isinstance(more.get("formId", more.get("formID")), (int, float)) else format(int(more.get("formId", more.get("formID"))), "X")))
        return out

    def _game_data(self, radius: int) -> dict:
        try:
            r = self._call("GET", f"/game-data?api=nearby-actors&radius={int(radius)}")
            if not 200 <= r.status < 300:
                return {}
            d = json.loads(r.body.decode("utf-8"))
        except (DashboardError, ValueError, UnicodeDecodeError):
            return {}
        rows = d.get("actors") if isinstance(d, dict) else d
        out = {}
        if isinstance(rows, list):
            for a in rows:
                if isinstance(a, dict) and _text(a.get("uuid")):
                    out[_text(a.get("uuid"))] = a
        return out

    def canonical_key(self, npc: Npc) -> Optional[str]:
        """SkyrimNet's own character key for this NPC (what its overrides and recordings are filed under), or None when SkyrimNet has no character for the NPC yet.
        A key is never made up from the name: names are labels, two guards can share one."""
        r = self._call("GET", "/characters?api=find-by-uuid&uuid=" + urllib.parse.quote(npc.uuid, safe=""))
        if r.status == 404:
            return None
        self._ok(r, "find-by-uuid")
        d = self._obj(r, "find-by-uuid")
        if d.get("success") is not True:
            return None
        key = d.get("characterName")
        if key is None:
            return None
        if not isinstance(key, str) or not key.strip() or "/" in key or "\\" in key or ".." in key:
            raise Incompatible("find-by-uuid: odd character name")
        return key.strip()

    def list_overrides(self) -> list:
        """Every override SkyrimNet holds, as [{"type": "character" | "group", "key": K, "name": its displayName (else K)}] (its page reads the same route: an array, or
        {"overrides": [...]}). Today's SkyrimNet names the key `overrideKey` (`{"displayName": "malryn", "overrideKey": "malryn_902", "type": "character", ...}`); `key` is older."""
        r = self._call("GET", "/config?api=list-overrides")
        self._ok(r, "list-overrides")
        try:
            d = json.loads(r.body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise Incompatible("list-overrides: not JSON")
        items = d if isinstance(d, list) else (d.get("overrides") if isinstance(d, dict) else None)
        if not isinstance(items, list):
            raise Incompatible("list-overrides: no list")
        out = []
        for e in items:
            if not isinstance(e, dict) or e.get("type") not in ("character", "group"):
                continue
            key = next((e[f] for f in ("overrideKey", "key") if isinstance(e.get(f), str) and e[f].strip()), None)          # (today's SkyrimNet: overrideKey; older: key)
            if key is None:
                continue
            name = e.get("displayName")
            out.append({"type": e["type"], "key": key.strip(), "name": name.strip()[:200] if isinstance(name, str) and name.strip() else key.strip()})
        return out

    def get_override(self, key: str, kind: str = "character") -> Override:
        r = self._call("GET", f"/config?api=get-override&key={urllib.parse.quote(key, safe='')}&type={urllib.parse.quote(kind, safe='')}")
        if r.status == 404:
            return Override(False, {})
        self._ok(r, "get-override")
        d = self._obj(r, "get-override")
        data = d.get("data", {})
        if not isinstance(data, dict):
            raise Incompatible("get-override: data is not an object")
        return Override(True, data)

    def recording_slots(self, key: str) -> list:
        r = self._call("GET", "/characters?api=check-custom-voice&characterName=" + urllib.parse.quote(key + ".prompt", safe=""))
        self._ok(r, "check-custom-voice")
        d = self._obj(r, "check-custom-voice")
        rows = d.get("results")
        if d.get("success") is not True or not isinstance(rows, list):
            raise Incompatible("check-custom-voice: no results")
        out = []
        for x in rows:
            if not isinstance(x, dict) or not _text(x.get("voiceType")) or not isinstance(x.get("fileExists"), bool):
                raise Incompatible("check-custom-voice: a slot looks different")
            out.append(Slot(_text(x.get("voiceType")), _text(x.get("customFileName")), x["fileExists"], bool(x.get("designer")), _text(x.get("filePath")), _text(x.get("referenceTranscript"))))
        return out

    def characters(self) -> list:
        """Every character SkyrimNet knows, as Npc(uuid, name) (Custom voice's search). GET /characters?api=list -> {"characters": [{"actorUUID", "name"/"displayName", "isPlayer"?, ...}]}.
        Entries with no id or no name are left out (without an id there is no canonical key to ask for); the player is left out."""
        out = []
        for a in self._list_rows():
            if not isinstance(a, dict) or a.get("isPlayer") is True:
                continue
            uid = _text(a.get("actorUUID") or a.get("uuid"))
            name = next((t for t in (_text(a.get(f)) for f in ("actorName", "displayName", "name", "characterName")) if t), None)          # (SkyrimNet: `actorName` is the game's name; `displayName` is the file key)
            if uid and name:
                file = _text(a.get("name")) or ""
                key = file[:-len(".prompt")] if file.endswith(".prompt") else (_text(a.get("displayName")) or None)
                fid = _text(a.get("actorFormId")) if a.get("actorFound") is not False else None
                out.append(Npc(uid, name[:200], key=key if key and "/" not in key and "\\" not in key and ".." not in key else None,
                               form_id=fid if fid and all(c in "0123456789abcdefABCDEF" for c in fid) else None, found=a.get("actorFound") if isinstance(a.get("actorFound"), bool) else None))
        return out

    def bio(self, key: str) -> Optional[str]:
        """The character's biography from SkyrimNet's own bio route (check-dynamic-bio, then get-dynamic-bio), whitespace folded and cut at MAX_BIO_CHARS; None when SkyrimNet has none.
        Remembered for CACHE_SECONDS (a "none" too). Raises `Unreachable`/`Incompatible` (a DashboardError) when SkyrimNet doesn't answer or answers in a shape this client doesn't know:
        callers that run in a loop use `bio_text`, which turns those into None. Read only; never made up."""
        hit = _cached("bio", self.base, key)
        if hit is not _MISS:
            return hit
        q = urllib.parse.quote(key, safe="")
        r = self._call("GET", "/characters?api=check-dynamic-bio&characterName=" + q)
        if r.status == 404:
            return _remember("bio", self.base, key, None)
        self._ok(r, "check-dynamic-bio")
        has = self._obj(r, "check-dynamic-bio").get("hasDynamicBio")
        if not isinstance(has, bool):
            raise Incompatible("check-dynamic-bio: no hasDynamicBio")
        if not has:
            return _remember("bio", self.base, key, None)
        r = self._call("GET", "/characters?api=get-dynamic-bio&characterName=" + q)
        if r.status == 404:
            return _remember("bio", self.base, key, None)
        self._ok(r, "get-dynamic-bio")
        c = self._obj(r, "get-dynamic-bio").get("content")
        if c is not None and not isinstance(c, str):
            raise Incompatible("get-dynamic-bio: content is not text")
        text = " ".join((c or "").split())[:MAX_BIO_CHARS].rstrip()
        return _remember("bio", self.base, key, text or None)

    def forget(self, key: Optional[str] = None) -> None:
        """Read again next time, for something the player pressed: the list of profile files (and a list that couldn't be read), or with `key` that character's profile and
        biography. The loops don't call this, except Automatic voices once in a look where a character has just appeared."""
        for kind, k in (("profile", key), ("bio", key)) if key else (("keys", ""), ("no-list", "")):
            _CACHE.pop((kind, self.base, k), None)

    def profile(self, key: str, strict: bool = False) -> Optional[str]:
        """The character's written profile (what SkyrimNet's own Profile page shows under Base), through `profile_text`; None when there is none, when SkyrimNet answers with an
        error or when it can't be reached (`strict`: those last two raise the DashboardError instead, so they are not taken for "none"). Remembered for CACHE_SECONDS. Read only.
        Asked ONLY for a character in the list of profile files: for any other, SkyrimNet logs "Character file not found" as an error the player sees in the game. With no list,
        nothing is asked."""
        hit = _cached("profile", self.base, key)
        if hit is not _MISS:
            return hit
        if not self._has_profile_file(key, strict):
            return None          # (not remembered here: the list itself is, so a profile written later is seen with the next list)
        try:
            r = self._call("GET", "/characters?api=get&path=" + urllib.parse.quote(f"characters/{key}.prompt", safe=""))
            if r.status not in (200, 404, 500):
                self._ok(r, "get")
                return None
            content = self._obj(r, "get").get("content") if r.status == 200 else None
        except DashboardError:
            if strict:
                raise
            return None
        return _remember("profile", self.base, key, profile_text(content) if isinstance(content, str) else None)

    def player_in_combat(self, radius: int = 2000) -> Optional[bool]:
        """Whether the PLAYER is fighting, from the list SkyrimNet's Packages page reads (`/packages?api=nearby-actors`), whose rows that page badges "player" and "in combat".
        None when it can't say: no answer, another shape, or no player row with an `isInCombat`. Read only, never raises. (Not yet seen answering: the guide says so.)"""
        try:
            r = self._call("GET", f"/packages?api=nearby-actors&radius={int(radius)}")
            if r.status != 200:
                return None
            d = json.loads(r.body.decode("utf-8", "replace"))
        except (DashboardError, ValueError):
            return None
        rows = d if isinstance(d, list) else next((d[k] for k in ("actors", "data", "results") if isinstance(d, dict) and isinstance(d.get(k), list)), [])
        return next((a["isInCombat"] for a in rows if isinstance(a, dict) and a.get("isPlayer") is True and isinstance(a.get("isInCombat"), bool)), None)

    def character_keys(self) -> tuple:
        """The key of every character SkyrimNet has a profile file for (`/characters?api=list`), the ones not in the game included. Remembered for CACHE_SECONDS."""
        hit = _cached("keys", self.base, "")
        if hit is not _MISS:
            return hit
        self._list_rows()
        return _CACHE[("keys", self.base, "")][1]

    def _list_rows(self) -> list:
        """One read of `/characters?api=list`; the keys with a profile file are remembered from it, whoever asked."""
        r = self._call("GET", "/characters?api=list")
        self._ok(r, "characters")
        rows = self._obj(r, "characters").get("characters")
        if not isinstance(rows, list):
            raise Incompatible("characters: no characters list")
        files = (_text(a.get("name")) for a in rows if isinstance(a, dict))
        _remember("keys", self.base, "", tuple(f[:-len(".prompt")] for f in files if f and f.endswith(".prompt")))
        _CACHE.pop(("no-list", self.base, ""), None)          # (the list can be read again, whoever found out)
        return rows

    def _has_profile_file(self, key: str, strict: bool = False) -> bool:
        """Whether SkyrimNet lists a profile file for this key (letter case aside: they are Windows file names). A list that can't be read is "no", and is not asked for
        again for CACHE_SECONDS (one look at many NPCs is one request) unless someone else reads it first; `strict` raises instead and remembers nothing."""
        if _cached("no-list", self.base, "") is not _MISS:
            return False
        try:
            keys = self.character_keys()
        except DashboardError:
            if strict:
                raise
            _remember("no-list", self.base, "", True)
            return False
        return key.casefold() in {k.casefold() for k in keys}

    def bio_text(self, key: str) -> Optional[str]:
        """`bio`, but a SkyrimNet that doesn't answer (or answers oddly) gives None instead of an error: for the loops that must never stop on it."""
        try:
            return self.bio(key)
        except DashboardError:
            return None

    def actor_info(self, key: str, fresh: bool = False) -> "ActorInfo":
        """What SkyrimNet's actor route says about this character: the voice type the game gave them (`femalenord`) and the plugin they come from, each None when the answer doesn't carry it.
        GET /characters?api=actor&character=K. The answer is read tolerantly (the fields may sit at the top or inside `actor`/`data`/`character`; several spellings are tried), and an
        answer that is not an object raises `Incompatible`. Remembered for CACHE_SECONDS."""
        hit = _MISS if fresh else _cached("actor", self.base, key)
        if hit is not _MISS:
            return hit
        r = self._call("GET", "/characters?api=actor&character=" + urllib.parse.quote(key, safe=""))
        if r.status == 404:
            return _remember("actor", self.base, key, ActorInfo())
        self._ok(r, "actor")
        d = self._obj(r, "actor")
        layers = [d] + [d[k] for k in ("actor", "data", "character") if isinstance(d.get(k), dict)]
        def pick(*names):
            for layer in layers:
                for n in names:
                    t = _text(layer.get(n))
                    if t:
                        return t
            return None
        unique = next((layer["isUnique"] for layer in layers if isinstance(layer.get("isUnique"), bool)), None)
        factions = next((layer["factions"] for layer in layers if isinstance(layer.get("factions"), list)), [])
        info = ActorInfo(_voice(pick("voiceID", "voiceType", "voice_type", "voice")), _plugin(pick("plugin", "pluginName", "modName", "mod", "sourceMod", "esp")),
                         pick("race"), _gender(pick("sex", "gender")), pick("location"), unique,
                         tuple(t for t in (_text(f.get("name") if isinstance(f, dict) else f) for f in factions) if t),
                         next((layer["isInCombat"] for layer in layers if isinstance(layer.get("isInCombat"), bool)), None),
                         tuple((_text(f.get("name")), f["rank"]) for f in factions if isinstance(f, dict) and _text(f.get("name")) and isinstance(f.get("rank"), int) and not isinstance(f.get("rank"), bool)))
        return _remember("actor", self.base, key, info)

    def game_voice(self, key: str) -> Optional[str]:
        """The voice type the game gave this character (from `actor_info`), or None when it isn't said or SkyrimNet doesn't answer as expected."""
        try:
            return self.actor_info(key).voice_type
        except DashboardError:
            return None

    def read_recording(self, slot: Slot) -> Optional[bytes]:
        """The bytes of a recording SkyrimNet reports on this PC (a `.wav` file, 20 MB at most), or None when it can't be read. Only a file inside SkyrimNet's own `voices` folder (as
        MultiProxy found SkyrimNet) is ever read: with no such folder known, or a path outside it, nothing is read and the log says so (security review S1, 2026-12-05)."""
        try:
            p = Path(slot.file_path or "")
            if not p.is_absolute() or p.suffix.lower() != ".wav" or not p.is_file() or p.stat().st_size > MAX_RECORDING_BYTES:
                return None
            try:
                folders = [Path(f).resolve() for f in (voices_folder_list() or [])]
            except (OSError, ValueError):
                folders = []
            if not folders:
                note_fn("Custom voice: SkyrimNet's voices folder wasn't found, so the recording that is there was not copied.")
                return None
            real = p.resolve()
            if not any(real.is_relative_to(f) for f in folders):
                note_fn("Custom voice: SkyrimNet named a recording outside its voices folder, so it was not copied.")
                return None
            return p.read_bytes()
        except (OSError, ValueError):
            return None

    # ---- writes (each one named, each one small) ----
    def write_override(self, key: str, data: dict) -> None:
        r = self._call("POST", "/config?api=create-override", {"key": key, "data": data})
        self._ok(r, "create-override")

    def delete_override(self, key: str) -> None:
        r = self._call("POST", "/config?api=delete-override", {"key": key, "type": "character"})
        self._ok(r, "delete-override")

    def upload_recording(self, voice_type: str, wav: bytes, transcript: str) -> None:
        boundary = "mp" + _uuid.uuid4().hex
        parts = [(f'--{boundary}\r\nContent-Disposition: form-data; name="audio_file"; filename="voice.wav"\r\nContent-Type: audio/wav\r\n\r\n').encode("utf-8"), wav,
                 (f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="reference_transcript"\r\n\r\n').encode("utf-8"), transcript.encode("utf-8"),
                 (f"\r\n--{boundary}--\r\n").encode("utf-8")]
        r = self._call("POST", "/characters?api=upload-custom-voice&voiceType=" + urllib.parse.quote(voice_type, safe=""), raw=b"".join(parts),
                       headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}, timeout=UPLOAD_TIMEOUT_S)
        self._ok(r, "upload-custom-voice")

    def delete_recording(self, voice_type: str) -> None:
        r = self._call("DELETE", "/characters?api=delete-custom-voice&voiceType=" + urllib.parse.quote(voice_type, safe=""))
        self._ok(r, "delete-custom-voice")

    # ---- the check before any write ----
    def check_compatible(self) -> None:
        """Reads that must look right before MultiProxy writes anything: the nearby list (and so the answer shape of the dashboard as a whole). Raises Unreachable or Incompatible."""
        self.nearby(radius=200)
