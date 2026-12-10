"""Where NPC voices are made (the NPC voices card's **Make voices** switch): "pc" (**On local device**), "device" (**On other devices**) or "cloud" (**In cloud**). The device that makes a voice need not be the one that speaks: the clip comes back
here, and from here goes to the speaking device and the backups (fix_voice.register, voice_backups.Files).

The one place that answers, for Automatic voices, Custom voice, Fix this voice and the card: which maker a choice means, whether it can make a voice right now, and the one line that
says why not. Nothing here falls back from one place to another: the one fallback, **Use in cloud if needed**, is automatic_voices.py's (off until the player ticks it).
"""
from typing import Callable, Optional

import automatic_voices
import cloud_voice
from voice_backups import OFF, OFFLINE
from voice_engine import CANT_DESIGN, DESIGN_FILE_MISSING, VOICE_MODELS, design_way
from voice_remote import DESIGN_OLD

# On-screen words (the card and the dialogs).
NO_VOICE = "No voice running · Start a voice, or pick In cloud."
LOCAL_OFF = "Voice not running here · Start voice on the local device to make voices here."
NO_DEVICE = "No other device · No other device is running voice."
MADE_ON = "Voices are made on {device}."
AWAY = "Can't reach {device} · Voices will be made when it's back."
STOPPED_THERE = "Voice not running on {device} · Voices will be made when it runs again."


class VoicePlaces:
    """`location_fn()` -> "this" or the name of the device the voice runs on (the one that speaks). `local_fn()` -> this device's voice_engine.VoiceEngine.
    `remote_fn()` -> the voice_remote.RemoteVoiceEngine of the speaking device. `engine_fn(device)` -> the one for any other device. `devices_fn()` -> [(id, name)] of the other
    devices. `pick_fn()` -> the device the player picked to make voices ("" for none). `cloud_fn()` -> the cloud designer, or None when no cloud maker is set up and checked."""

    def __init__(self, location_fn: Callable[[], str], local_fn: Callable, remote_fn: Callable, cloud_fn: Callable = cloud_voice.auto_designer,
                 engine_fn: Optional[Callable] = None, devices_fn: Callable[[], list] = lambda: [], pick_fn: Callable[[], str] = lambda: ""):
        self.location_fn, self.local_fn, self.remote_fn, self.cloud_fn = location_fn, local_fn, remote_fn, cloud_fn
        self.engine_fn, self.devices_fn, self.pick_fn = engine_fn, devices_fn, pick_fn
        self._seen: set = set()          # devices that could make a voice since MultiProxy started: they stay in the list, so it never shrinks under the player

    def location(self) -> str:
        try:
            return str(self.location_fn() or "this")
        except Exception:
            return "this"

    def devices(self) -> list:
        try:
            return list(self.devices_fn())
        except Exception:
            return []

    def known(self, device: str) -> bool:
        return any(d == device for d, _name in self.devices())

    def _engine(self, device: str):
        return self.engine_fn(device) if self.engine_fn is not None else self.remote_fn()

    def _state_of(self, device: str) -> str:
        """Why that device can't make a voice: "" | "offline" | "off" | "too_old" | "cant" | "no_file"."""
        try:
            engine = self._engine(device)
            status = engine.status()
            if status.get("state") in ("unreachable", None, ""):
                return "offline"
            if not engine.can_design():
                return "too_old"
            if not status.get("ready"):
                return "off"
            return self._voice_there(status)
        except Exception:
            return "offline"

    def _voice_there(self, status: dict) -> str:
        """For a running voice on another device: "" | "cant" | "too_old" (its Courier only knows the Breeze way) | "no_file" (Qwen3-TTS without its design file)."""
        key = str(status.get("model") or "")
        model = VOICE_MODELS.get(key)
        if model is None:
            return ""
        way = design_way(model)
        if not way:
            return "cant"
        if way != "instruct" and key not in (status.get("designModels") or ()):
            return "too_old"
        if way == "second" and not (status.get("designFile") or {}).get("here"):
            return "no_file"
        return ""

    def able(self) -> list:
        """The other devices whose running voice can make a new one."""
        out = [d for d, _name in self.devices() if not self._state_of(d)]
        self._seen.update(out)
        return out

    def device(self) -> str:
        """The other device "On other devices" means: the player's pick (kept while it is off), else the speaking device, else the first that can ("" when there is none)."""
        picked = str(self.pick_fn() or "")
        if picked and self.known(picked):
            return picked
        location, able = self.location(), self.able()
        if location != "this" and (location in able or not able):
            return location
        return able[0] if able else ""

    def maker(self, where: str) -> str:
        """The place whose voice makes NPC voices for a choice: "this", a device's id, or "" (the cloud, or no device)."""
        return "" if where == "cloud" else "this" if where == "pc" else self.device()

    def name(self, device: str) -> str:
        return next((name for d, name in self.devices() if d == device), device)

    def here(self) -> str:
        """The choice that means "where the voice runs"."""
        return "pc" if self.location() == "this" else "device"

    def model_at(self, where: str) -> str:
        """The key of the voice model at that place ("" when it can't be told)."""
        try:
            if where == "device":
                return str(self._engine(self.device()).status().get("model") or "")
            return str(self.local_fn().model_key or "")
        except Exception:
            return ""

    def blocked(self, where: str) -> str:
        """Why no voice can be made there right now: "" (it can) | "not_running" | "no_device" | "too_old" | "cant" | "no_file". The cloud has its own troubles (automatic_voices.py)."""
        if where == "cloud":
            return ""
        try:
            if where == "device":
                device = self.device()
                if not device:
                    return "no_device"
                remote = self._engine(device)
                status = remote.status()
                if status.get("state") != "unreachable" and status.get("state") and not remote.can_design():
                    return "too_old"
                if not status.get("ready"):
                    return "no_device"
                return self._voice_there(status)
            else:
                engine = self.local_fn()          # (the same test design_clip makes; the full status also reads the graphics card, too much to ask every second)
                proc = getattr(engine, "proc", None)
                if engine.state != "ready" or proc is None or proc.poll() is not None:
                    return "not_running"
        except Exception:
            return "no_device" if where == "device" else "not_running"
        model = VOICE_MODELS.get(self.model_at(where))
        if model is None:
            return ""
        way = design_way(model)
        if not way:
            return "cant"
        return "no_file" if way == "second" and not self.local_fn().has_design_file() else ""

    def words(self, where: str) -> str:
        """The one line for why nothing can be made there ("" when it can)."""
        code = self.blocked(where)
        device = self.device() if where == "device" else ""
        if code == "too_old":
            return DESIGN_OLD.format(device=self.name(device))
        if code in ("cant", "no_file"):
            model = VOICE_MODELS.get(self.model_at(where))
            return (CANT_DESIGN if code == "cant" else DESIGN_FILE_MISSING).format(name=model.label if model else "This voice")
        if code == "no_device" and device:
            return (AWAY if self._state_of(device) == "offline" else STOPPED_THERE).format(device=self.name(device))
        return NO_VOICE if code else ""

    def design_file_at(self, where: str) -> Optional[dict]:
        """For the card: the extra file the voice at that place needs to make voices, while it isn't there: the engine's figures plus `pc` ("this" or a device id) and
        `name` (the voice). None when nothing is missing, the voice isn't running, or the cloud makes them."""
        if where == "cloud":
            return None
        try:
            if self.blocked(where) != "no_file":
                return None
            device = self.device() if where == "device" else "this"
            info = (self._engine(device).status().get("designFile") if where == "device" else self.local_fn().design_file_info()) or {}
            return {**info, "pc": device, "name": VOICE_MODELS[self.model_at(where)].label}
        except Exception:
            return None

    def designer(self, where: str):
        """The maker for a choice (`design(description, sentence, seed)`), or None for a cloud with no provider."""
        if where == "cloud":
            return self.cloud_fn()
        return automatic_voices.PcDesigner(self._engine(self.device()) if where == "device" else self.local_fn())

    def chosen(self, where: str) -> tuple:
        """(designer, why not, is cloud) for a take the player asks for. A cloud choice with no provider left means where the voice runs, as the card shows it."""
        if where == "cloud":
            cloud = self.cloud_fn()
            if cloud is not None:
                return cloud, "", True
        place = self.here() if where == "cloud" else where
        return self.designer(place), self.words(place), False

    def state(self) -> dict:
        """For the card: why each of the two local choices is switched off (the hover's words, "" when it is on), the device "On other devices" means, and the list to pick
        from (empty unless there is more than one)."""
        pc, blocked = self.blocked("pc"), self.blocked("device")
        able, device = self.able(), self.device()
        listed = [(d, name) for d, name in self.devices() if d in self._seen or d == device]
        rows = []
        if len(listed) > 1:
            for d, name in listed:
                why = self._state_of(d)
                model = VOICE_MODELS.get(str(self._engine(d).status().get("model") or "")) if not why else None
                rows.append({"id": d, "name": name, "ready": not why,
                             "note": (model.label if model else "") if not why else OFFLINE if why == "offline" else OFF if why == "off" else ""})
        off = ""
        if not able:
            off = DESIGN_OLD.format(device=self.name(device)) if blocked == "too_old" else NO_DEVICE if blocked == "no_device" else ""
        return {"location": self.location(),
                "pc": {"off": LOCAL_OFF if pc == "not_running" else ""},
                "device": {"off": off, "tip": MADE_ON.format(device=self.name(device)) if device else "", "id": device, "name": self.name(device), "list": rows}}
