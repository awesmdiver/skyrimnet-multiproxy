"""A stand-in for SkyrimNet's dashboard routes (the shapes read from its own page code and seen live, 2026-12-07). No real SkyrimNet, no real saved data: everything lives in this
object's dictionaries. As in the real one, a recording is a FILE named after the character without the key's last part, so characters of one name share it."""
import copy
import json
import re
import urllib.parse

import skyrimnet_dashboard
from skyrimnet_dashboard import Response, Unreachable

MISSING_ASKS = []          # keys whose profile was asked for though there is no file: the real SkyrimNet shows the player an error for each. conftest.py fails the test.


class FakeSkyrimNet:
    def __init__(self):
        skyrimnet_dashboard._CACHE.clear()          # a new stand-in is a new SkyrimNet: nothing remembered from the last one
        self.npcs = []                      # [{"uuid", "name", "hasExistingBio", "race", "gender", ...}]
        self.keys = {}                      # uuid -> canonical key (absent = SkyrimNet has no character)
        self.overrides = {}                 # key -> data
        self.recordings = {}                # file name (`file_of(key)`) -> {"wav", "transcript", "designer"}
        self.profiles = {}                  # key -> the written profile's text
        self.no_file = set()                # keys with no profile file (`add_npc(file=False)`): not in the list, and asking for one is a failure
        self.fighting = set()               # keys of NPCs the actor route says are in combat
        self.player_fighting = None         # None: the packages list has no player row (as far as MultiProxy can tell)
        self.listed_only = []               # keys of profiled characters that are not in the game
        self.slots = {}                     # key -> list of voice types (default ["npcVoice"])
        self.shared_slot_name = None        # when set, every slot reports this one file name (a shared slot)
        self.calls = []                     # (method, api, extra)
        self.hook = None                    # callable(method, api) run before each call: raise to simulate a failure or a kill
        self.down = False
        self.shape = "v1"                   # "v2": a changed reply shape
        self.fail = set()                   # apis that answer 500
        self.file_dir = None                # a folder: recordings are also written there as real files, and the slot rows say where (filePath, referenceTranscript)
        self.bios = {}                      # key -> dynamic bio text
        self.actors = {}                    # key -> the answer of /characters?api=actor (any JSON)
        self.bio_raw = None                 # an answer for check-dynamic-bio that replaces the normal one (odd shapes)

    # ---- the transport the client uses ----
    def request(self, method, path, body=None, headers=None, timeout=None):
        if self.down:
            raise Unreachable()
        u = urllib.parse.urlsplit(path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        api = q.get("api", "")
        self.calls.append((method, u.path, api))
        if self.hook:
            self.hook(method, api)
        if api in self.fail:
            return Response(500, b'{"message": "boom"}')
        if self.shape == "v2" and api == "nearby":
            return self._json({"people": []})
        route = (method, u.path, api)
        if route == ("GET", "/characters", "nearby"):
            return self._json({"actors": [self._nearby_row(n) for n in self.npcs]})          # (SkyrimNet's real shape, seen 2026-12-05: race, sex "Female", formId, voiceID; no distance)
        if route == ("GET", "/game-data", "nearby-actors"):
            return self._json({"actors": [{k: v for k, v in n.items() if k not in ("hasExistingBio", "voiceID", "formId", "race", "gender")} for n in self.npcs]})          # (the real one: uuid, name, distance, has_bio, isPlayer)
        if route == ("GET", "/characters", "find-by-uuid"):
            key = self.keys.get(q.get("uuid"))
            return self._json({"success": True, "characterName": key} if key else {"success": False})
        if route == ("GET", "/config", "get-override"):
            if q.get("type") != "character":
                return Response(400, b"{}")
            if q["key"] not in self.overrides:
                return Response(404, b'{"error": "none"}')
            return self._json({"data": copy.deepcopy(self.overrides[q["key"]])})
        if route == ("POST", "/config", "create-override"):
            d = json.loads(body.decode("utf-8"))
            self.overrides[d["key"]] = copy.deepcopy(d["data"])
            return self._json({"success": True})
        if route == ("POST", "/config", "delete-override"):
            d = json.loads(body.decode("utf-8"))
            self.overrides.pop(d["key"], None)
            return self._json({"success": True})
        if route == ("GET", "/characters", "check-custom-voice"):
            name = q["characterName"]
            key = name[:-len(".prompt")] if name.endswith(".prompt") else name
            rows = []
            for vt in self.slots.get(key, ["npcVoice"]):
                file = self.shared_slot_name or self.file_of(key)
                rec = self.recordings.get(file)
                row = {"voiceType": vt, "customFileName": file, "fileExists": rec is not None, "designer": bool(rec and rec.get("designer"))}
                if rec is not None and self.file_dir is not None:
                    row["filePath"] = str(self._file(file))
                    row["referenceTranscript"] = rec.get("transcript", "")
                rows.append(row)
            return self._json({"success": True, "results": rows})
        if route == ("POST", "/characters", "upload-custom-voice"):
            vt = q["voiceType"]
            ctype = (headers or {}).get("Content-Type", "")
            boundary = ctype.split("boundary=")[1].encode()
            parts = body.split(b"--" + boundary)
            wav = transcript = b""
            for p in parts:
                if b'name="audio_file"' in p:
                    wav = p.split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n", 1)[0]
                if b'name="reference_transcript"' in p:
                    transcript = p.split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n", 1)[0]
            file = self._named(vt)
            self.recordings[file] = {"wav": wav, "transcript": transcript.decode("utf-8"), "designer": False}
            self._write_file(file, wav)
            return self._json({"success": True})
        if route == ("GET", "/characters", "list"):
            rows = [self._list_row(n) for n in self.npcs if self.keys.get(n["uuid"]) is None or self.has_file(self.keys[n["uuid"]])] + [{"name": k + ".prompt", "displayName": k, "actorFound": False} for k in self.listed_only]
            return self._json({"characters": rows, "total_characters": len(rows)})          # (the real shape: `name` is the .prompt file, `displayName` the key, `actorName` the game's name)
        if route == ("GET", "/characters", "get"):
            asked = q.get("path", "")
            key = asked[len("characters/"):-len(".prompt")]
            if asked != f"characters/{key}.prompt" or not self.has_file(key):
                MISSING_ASKS.append(key)
                return Response(500, b"<html>Internal Server Error</html>")
            return self._json({"content": self.profiles.get(key, ""), "actorFound": True})
        if route == ("GET", "/characters", "check-dynamic-bio"):
            if self.bio_raw is not None:
                return self._json(self.bio_raw)
            return self._json({"success": True, "hasDynamicBio": q.get("characterName") in self.bios})
        if route == ("GET", "/characters", "get-dynamic-bio"):
            return self._json({"success": True, "content": self.bios.get(q.get("characterName"), "")})
        if route == ("GET", "/packages", "nearby-actors"):
            rows = [] if self.player_fighting is None else [{"uuid": "0", "name": "Player", "isPlayer": True, "isInCombat": self.player_fighting}]
            return self._json({"actors": rows})
        if route == ("GET", "/characters", "actor"):
            a = self.actors.get(q.get("character"))
            if a is None:
                a = self._actor_row(q.get("character"))
            return self._json(a) if a is not None else Response(404, b'{}')
        if route == ("DELETE", "/characters", "delete-custom-voice"):
            self.recordings.pop(self._named(q["voiceType"]), None)
            return self._json({"success": True})
        return Response(404, b"{}")

    @staticmethod
    def _named(name):
        """The file SkyrimNet writes for an upload under `name`."""
        return re.sub(r"[^a-z0-9]", "_", name.lower()) + ".wav"

    def file_of(self, key):
        return self._named(key.rsplit("_", 1)[0] if key.rfind("_") > 0 else key)

    def _file(self, file):
        from pathlib import Path
        return Path(self.file_dir) / file

    def _write_file(self, file, wav):
        if self.file_dir is not None:
            self._file(file).write_bytes(wav)

    def set_recording(self, key, wav, transcript="", designer=False):
        """A recording the player (or SkyrimNet's own designer) made earlier."""
        self.recordings[self.file_of(key)] = {"wav": wav, "transcript": transcript, "designer": designer}
        self._write_file(self.file_of(key), wav)

    @staticmethod
    def _json(d):
        return Response(200, json.dumps(d).encode("utf-8"))

    # ---- helpers for tests ----
    def _nearby_row(self, n):
        row = {"uuid": n["uuid"], "name": n["name"], "hasExistingBio": n.get("hasExistingBio", True), "isPlayer": n.get("isPlayer", False)}
        if n.get("race"):
            row["race"] = n["race"]
        if n.get("gender"):
            row["sex"] = "Female" if str(n["gender"]).lower() in ("female", "1") else "Male"
        for k in ("voiceID", "formId"):
            if n.get(k):
                row[k] = n[k]
        return row

    def _list_row(self, n):
        key = self.keys.get(n["uuid"])
        row = {"actorUUID": n["uuid"], "actorName": n["name"], "displayName": key or n["name"], "name": (key + ".prompt") if key else n["name"], "isPlayer": n.get("isPlayer", False),
               "actorFound": n.get("found", True)}
        if row["actorFound"] and n.get("formId"):
            row["actorFormId"] = str(n["formId"]).lstrip("0") or "0"
        return row

    def _actor_row(self, key):
        """What `actor` says for a character the stand-in knows (it answers for any NPC, nearby or not; 404 for one that is not in the game)."""
        for uid, k in self.keys.items():
            if k == key:
                n = next((x for x in self.npcs if x["uuid"] == uid), None)
                if n is None or n.get("found") is False:
                    return None
                return {"name": n["name"], "uuid": uid, "voiceID": n.get("voiceID"), "factions": [{"name": f, "rank": 0} for f in n.get("factions", [])], "race": n.get("race"), "sex": 1 if str(n.get("gender")).lower() in ("female", "1") else 0,
                        "formID": int(str(n.get("formId") or "0"), 16), "location": n.get("location", "Whiterun"), "isUnique": n.get("unique", True), "isInCombat": k in self.fighting}
        return None

    def has_file(self, key):
        if key in self.profiles or key in self.listed_only:
            return True
        return key in self.keys.values() and key not in self.no_file

    def add_npc(self, uuid, name, key="auto", race="Nord", gender="female", file=True, **more):
        if "voiceType" in more:
            more["voiceID"] = more.pop("voiceType")          # (tests still say voiceType; SkyrimNet's real field is voiceID)
        self.npcs.append({"uuid": uuid, "name": name, "hasExistingBio": key is not None, "race": race, "gender": gender, **more})
        if key == "auto":
            key = name.lower().replace(" ", "_") + "_" + uuid[-3:]          # (the real shape: hyphens and brackets stay, then three hex digits)
        if key is not None:
            self.keys[uuid] = key
            if not file:
                self.no_file.add(key)
        return key
