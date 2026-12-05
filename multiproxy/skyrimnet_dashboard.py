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
"""
import http.client
import json
import os
import urllib.parse
import uuid as _uuid
from dataclasses import dataclass, field
from typing import Optional

DEFAULT_BASE = "http://127.0.0.1:8080"
LOOPBACK = ("127.0.0.1", "localhost", "::1")
TIMEOUT_S = 5.0
UPLOAD_TIMEOUT_S = 30.0
MAX_ANSWER_BYTES = 4 * 1024 * 1024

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


def _text(v) -> Optional[str]:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (str, int)):
        s = str(v).strip()
        return s or None
    return None


def _gender(v) -> Optional[str]:
    t = (_text(v) or "").lower()
    if t in ("0", "male", "m", "man"):
        return "male"
    if t in ("1", "female", "f", "woman"):
        return "female"
    return None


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
                           _voice(more.get("voiceType", more.get("voice"))), _distance(more.get("distance"))))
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
            out.append(Slot(_text(x.get("voiceType")), _text(x.get("customFileName")), x["fileExists"], bool(x.get("designer"))))
        return out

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
