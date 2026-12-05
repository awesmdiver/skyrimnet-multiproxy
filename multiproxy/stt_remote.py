"""Speech to text on another device, seen from the main device (2026-12-03): the same engines (Qwen3-ASR, Moonshine) installed and run by that device's Courier
(stt_courier.py), the way Decisions and Voice already run on one. One device at a time.

  * `RemoteStt` is what `stt_local.LocalStt` hands a clip to when "On a device" names a Courier device: MultiProxy's own address (`/v1/audio/transcriptions`, the one
    SkyrimNet uses) checks the clip as always, then sends the sound, the language and the names to listen for through the paired connection (pairing code, home network
    only). **No new port is opened there**: the engine on that device listens to that device only. A device that is asleep, too old or has it stopped fails at once, in
    plain words that name it.
  * `SttRemote` installs, starts, stops and removes it on that device, and asks it whether a model fits next to what already runs there. That device downloads the
    pinned files itself (name, size and checksum checked there, like every voice file).
"""
import asyncio
import base64
from typing import Callable, Optional


import stt_local

OLD_COURIER = "{pc} has an older MultiProxy Courier that can't run speech to text. Press Update Courier."
GONE = "Speech to text is set to run on {pc}, but {pc} isn't in your list of devices anymore. Choose where it runs again."
ASLEEP = "Speech to text runs on {pc}, which isn't answering. It may be asleep or turned off."
NOT_INSTALLED = "Speech to text isn't installed on {pc}."
STOPPED = "Speech to text isn't running on {pc}."
STARTING = "Speech to text on {pc} is still starting. Try again in a moment."


def has_support(report: Optional[dict]) -> bool:
    """A Courier that reports a speech to text block can run it (one too old to know it says nothing about it)."""
    return "stt" in (report or {})


class RemoteStt:
    """The device "On a device" names, when it isn't this one: what `LocalStt` asks before and while sending a clip there."""

    def __init__(self, remotes, pc_fn: Callable[[], str], log=lambda m: None):
        self.remotes, self._pc_fn, self.log = remotes, pc_fn, log

    @property
    def pc(self) -> str:
        return self._pc_fn()

    def _remote(self):
        try:
            return self.remotes._courier(self.pc)
        except Exception:
            return None

    def label(self) -> str:
        r = self._remote()
        return r.label if r is not None else self.pc

    def block(self) -> dict:
        r = self._remote()
        return dict((r.report or {}).get("stt") or {}) if r else {}

    def model(self) -> Optional[str]:
        return self.block().get("running")

    def unreachable(self) -> str:
        return ASLEEP.format(pc=self.label())

    def not_ready(self) -> Optional[str]:
        """None when that device can take a clip now, else why not, naming it."""
        r = self._remote()
        if r is None:
            return GONE.format(pc=self.pc)
        if r.client is None or r.online is False:
            return self.unreachable()
        if not has_support(r.report):
            return OLD_COURIER.format(pc=r.label)
        b = self.block()
        if b.get("state") == "starting":
            return STARTING.format(pc=r.label)
        if b.get("state") != "ready":
            return STOPPED.format(pc=r.label) if any(x.get("installed") for x in b.get("rows") or []) else NOT_INSTALLED.format(pc=r.label)
        return None

    async def ask(self, sound: bytes, language: str, prompt: str, timeout: float) -> dict:
        r = self._remote()
        if r is None or r.client is None:
            raise stt_local.RemoteRefused(503, GONE.format(pc=self.pc))
        return await r.client.stt_transcribe(sound, language, prompt, timeout)


class SttRemote:
    """Speech to text on a Courier device, managed from here (the Voice tab's device blocks)."""

    def __init__(self, remotes, log=lambda m: None):
        self.remotes, self.log = remotes, log

    @staticmethod
    def _name_the_pc(text: str, pc: str) -> str:
        return text.replace("that drive", f"{pc}'s drive").replace("this device", pc)

    async def _refresh(self, r) -> None:
        try:
            self.remotes._apply_report(r, await r.client.fetch_report())
        except Exception:
            pass

    async def fit(self, pc: str, model: str) -> dict:
        r = self.remotes._courier(pc)
        out = await r.client.stt_get("fit?model=" + model)
        out["reasons"] = [self._name_the_pc(x, r.label) for x in out.get("reasons") or []]
        out["warnings"] = [self._name_the_pc(x, r.label) for x in out.get("warnings") or []]
        return out

    async def act(self, pc: str, action: str, model: str = "") -> dict:
        """install | cancel | uninstall (a model), use (run that model: it starts there), stop, restart."""
        if action not in ("install", "cancel", "uninstall", "use", "stop", "restart"):
            raise stt_local.LocalModelError(400, "Unknown action")
        r = self.remotes._courier(pc)
        out = await r.client.stt_post(action, {"model": model} if model else {}, timeout=300 if action in ("use", "restart") else 60)
        await self._refresh(r)
        return out

    async def status(self, pc: str) -> dict:
        r = self.remotes._courier(pc)
        return await r.client.stt_get("status")

    async def log_text(self, pc: str) -> str:
        r = self.remotes._courier(pc)
        return (await r.client.stt_get("log")).get("log", "")

    async def wait_installed(self, pc: str, model: str, every: float = 1.0) -> bool:
        """Follow an install on that device until it ends: True when the model is there."""
        while True:
            try:
                st = await self.status(pc)
            except Exception:
                return False
            row = next((x for x in st.get("rows") or [] if x.get("key") == model), {})
            job = row.get("job") or {}
            if row.get("installed") and job.get("state") != "running":
                return True
            if job.get("state") != "running":
                return False
            await asyncio.sleep(every)


def encode_clip(sound: bytes, language: str, prompt: str) -> dict:
    return {"soundB64": base64.b64encode(sound).decode("ascii"), "language": language or "", "prompt": prompt or ""}


def refusal(status: int, body) -> Exception:
    """A Courier's refusal of a relayed clip, as the errors `LocalStt` turns into SkyrimNet's answer."""
    err = ((body or {}).get("error") or {}) if isinstance(body, dict) else {}
    kind, msg = err.get("type"), err.get("message")
    if kind == "timeout":
        return asyncio.TimeoutError()
    if kind == "not_read":
        return stt_local._EngineRefused(int(err.get("engineStatus") or 502))
    return stt_local.RemoteRefused(status, msg or f"Courier returned error · Courier answered with error `{status}`.")
