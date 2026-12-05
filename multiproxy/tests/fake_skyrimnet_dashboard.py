"""A stand-in for SkyrimNet's dashboard routes (the shapes read from its own page code). No real SkyrimNet, no real saved data: everything lives in this object's dictionaries."""
import copy
import json
import re
import urllib.parse

from skyrimnet_dashboard import Response, Unreachable


class FakeSkyrimNet:
    def __init__(self):
        self.npcs = []                      # [{"uuid", "name", "hasExistingBio", "race", "gender", ...}]
        self.keys = {}                      # uuid -> canonical key (absent = SkyrimNet has no character)
        self.overrides = {}                 # key -> data
        self.recordings = {}                # (key, voiceType) -> {"wav", "transcript", "designer"}
        self.slots = {}                     # key -> list of voice types (default ["npcVoice"])
        self.shared_slot_name = None        # when set, every slot reports this one file name (a shared slot)
        self.calls = []                     # (method, api, extra)
        self.hook = None                    # callable(method, api) run before each call: raise to simulate a failure or a kill
        self.down = False
        self.shape = "v1"                   # "v2": a changed reply shape
        self.fail = set()                   # apis that answer 500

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
            return self._json({"actors": [{"uuid": n["uuid"], "name": n["name"], "hasExistingBio": n.get("hasExistingBio", True), "isPlayer": n.get("isPlayer", False)} for n in self.npcs]})
        if route == ("GET", "/game-data", "nearby-actors"):
            return self._json({"actors": [{k: v for k, v in n.items() if k not in ("hasExistingBio",)} for n in self.npcs]})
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
            self.last_key = key
            rows = []
            for vt in self.slots.get(key, ["npcVoice"]):
                rec = self.recordings.get((key, vt))
                rows.append({"voiceType": vt, "customFileName": self.shared_slot_name or f"{key}_{vt}.wav", "fileExists": rec is not None, "designer": bool(rec and rec.get("designer"))})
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
            key = self._key_for_type(vt)
            self.recordings[(key, vt)] = {"wav": wav, "transcript": transcript.decode("utf-8"), "designer": False}
            return self._json({"success": True})
        if route == ("DELETE", "/characters", "delete-custom-voice"):
            vt = q["voiceType"]
            for k in [k for k in self.recordings if k[1] == vt]:
                del self.recordings[k]
            return self._json({"success": True})
        return Response(404, b"{}")

    def _key_for_type(self, vt):
        """The upload route carries only the voice type; the fake files it under the last character whose slots were asked about (as SkyrimNet's page does for the open character)."""
        return self.last_key

    last_key = None

    @staticmethod
    def _json(d):
        return Response(200, json.dumps(d).encode("utf-8"))

    # ---- helpers for tests ----
    def add_npc(self, uuid, name, key="auto", race="Nord", gender="female", **more):
        self.npcs.append({"uuid": uuid, "name": name, "hasExistingBio": key is not None, "race": race, "gender": gender, **more})
        if key == "auto":
            key = re.sub(r"[^a-z0-9]", "_", name.lower()) + "_" + uuid[-4:]
        if key is not None:
            self.keys[uuid] = key
        return key
