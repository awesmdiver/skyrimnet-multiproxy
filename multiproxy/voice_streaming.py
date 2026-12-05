"""The Voice tab's "How SkyrimNet talks to MultiProxy" choice (streaming voice, part 2; design/mockup-streaming-voice-choice.html).

Two choices: **Standard voice** (SkyrimNet's OpenAI-Compatible engine, the default, nothing changes) and **Streaming voice** (SkyrimNet's Inworld engine, answered by the door of
`voice_inworld.py`). The choice is the engine's own saved flag (`engine.inworld_door`, in its state file, so it survives a restart of MultiProxy and Breeze is started as a streaming
voice again); changing it restarts the voice by itself, in both directions, without asking. This module holds the data of the card (`card()`: one state at a time, as the mockup
draws them) and the one route that changes it. The words on the card are in `voice_ui.py`; only the sentence for a voice with no words (`voice_inworld.NO_WORDS`) comes from here.

States of `card()["state"]`: `standard` (chosen, nothing going on), `switching` (the voice is being restarted; the chosen row shows it), `ready` (streaming chosen and running: the
steps for SkyrimNet are shown), `failed` (streaming chosen and the voice died), `stopped` (streaming chosen and the voice is not running). `available` is false, with `why`
(`voice`, `old`, `offline` or `elsewhere`), when streaming cannot work on this setup (not Breeze, or Breeze on another PC); `visible` is false when there is no voice installed here to choose for.
"""
import asyncio
import time
from typing import Callable, Optional

from voice_engine import STREAMING_VOICES, VoiceEngineError
from voice_inworld import NO_WORDS

# What SkyrimNet itself uses, when it is not what the player chose here (2026-12-03: the director had Streaming voice chosen while SkyrimNet still sent every line to its
# OpenAI-Compatible engine). Keyed by the player's choice. The Voice tab's own line below it says where the steps are; the Overview shows the same line, linking to the Voice tab.
MISMATCH_WORDS = {
    "streaming": "SkyrimNet voice mismatch · SkyrimNet is still on Standard voice. Switch its voice engine to `Inworld`.",
    "standard": "SkyrimNet voice mismatch · SkyrimNet is still on Streaming voice. Switch its voice engine to `OpenAI-Compatible`.",
}          # (a warning line: "lead-in · details", `values` as chips; steps_ui.py mpWarn draws it, 2026-12-04)
SEEN_MODES = {"OpenAI-Compatible": "standard", "Inworld": "streaming"}          # the route a real line came in on (VoiceService.engine_seen) -> the way SkyrimNet uses

RUNNING = ("ready", "too_slow")                 # the voice answers lines
STARTING = ("starting", "getting_ready")
FAILED = ("died", "error")
MAX_WORDS_LINES = 3                             # voices named in "no words" lines at most (a long list is no use)
SYNC_GAP_SECONDS = 60.0                         # a device that did not take the choice is told again at most this often


class StreamingChoice:
    def __init__(self, engine, service, location: Callable[[], str], after_start: Optional[Callable[[], None]] = None):
        self.engine, self.service, self.location, self.after_start = engine, service, location, after_start
        self.switching = False                   # the restart this choice started is still going
        self.error = ""
        self.task: Optional[asyncio.Task] = None
        self._last_sync = 0.0
        self.skyrimnet: Optional[Callable[[], dict]] = None          # SkyrimNet's own settings: {"mode", "changedAt"} (skyrimnet_voice_use.read_voice_mode; set by multiproxy.py)

    # ---- what can be chosen ----
    def remote(self):
        """The engine on the other PC when Breeze runs there (None on this PC)."""
        return getattr(getattr(self.service, "engine", None), "remote", None) if self.location() != "this" else None

    def why_not(self) -> str:
        """"" when streaming can work on this setup, else `voice` (the voice is not Breeze), `old` (the Courier on the PC that runs Breeze is too old to pass a stream on), `offline` (that PC
        is not answering, so it cannot be checked) or `elsewhere` (the voice runs on another PC MultiProxy has no engine for)."""
        if self.location() != "this":                      # (first: the voice this PC has chosen says nothing about the one on another PC)
            rem = self.remote()
            if rem is None:
                return "elsewhere"
            st = rem.status()
            if st.get("state") == "unreachable":
                return "offline"
            if st.get("model") not in STREAMING_VOICES:
                return "voice"
            return "" if rem.can_relay_stream() else "old"
        if self.engine.model_key not in STREAMING_VOICES:
            return "voice"
        return ""

    def card(self) -> dict:
        eng = self.engine
        here = self.location() == "this"
        why = self.why_not()
        chosen = bool(eng.inworld_door) and not why
        rem = self.remote()
        if rem is not None:                                                          # Breeze on a Courier PC: what that PC reports
            vstate, applied = rem.status().get("state"), rem.streaming_entry
        else:
            vstate, applied = eng.state, bool(eng.streaming_entry) or bool(eng.second.active())          # the running voice really streams (the second Breeze engine streams by itself)
        if self.switching:
            state = "switching"
        elif not chosen:
            state = "standard"
        elif vstate in FAILED:
            state = "failed"
        elif vstate in STARTING:
            state = "starting"                                                       # (Breeze starting for another reason, e.g. Start: never the choice's own restart line)
        elif vstate in RUNNING:
            state = "ready" if (rem is None or rem.inworld_door) else "starting"          # (a Courier that was not told yet is being told)
        else:
            state = "stopped"
        words = []
        if chosen and state == "ready":
            words = [NO_WORDS.format(voice=k) for k in list(self.service.words_failed)[:MAX_WORDS_LINES]]
        out = {"visible": bool(eng.installed()) or not here, "choice": "streaming" if chosen else "standard", "state": state, "available": not why, "why": why,
               "voice": eng.model_key, "applied": applied, "words": words, "error": self.error}
        out["mismatch"] = self.mismatch(out)          # (a line, or "": the Voice tab keeps its space either way, so nothing moves when it comes and goes)
        out["mismatchWords"] = MISMATCH_WORDS[out["choice"]]          # (the words that space is kept for)
        return out

    def skyrimnet_mode(self) -> Optional[str]:
        """"standard" or "streaming": which way SkyrimNet really sends its lines, or None when that is not known. The real lines win (VoiceService.engine_seen), unless
        SkyrimNet's settings file changed after the last one came in (the player has just switched SkyrimNet over, and no line has come in since)."""
        try:
            got = (self.skyrimnet() if self.skyrimnet is not None else None) or {}
        except Exception:
            got = {}
        seen = getattr(self.service, "engine_seen", None)
        changed = got.get("changedAt")
        if seen and seen[0] in SEEN_MODES and (changed is None or seen[1] >= changed):
            return SEEN_MODES[seen[0]]
        return got.get("mode") if got.get("mode") in ("standard", "streaming") else None

    def mismatch(self, card: dict) -> str:
        """The one warning line when SkyrimNet does not use the way chosen here, else "". Only when it is really known, and only while the choice can be made (Breeze, reachable)."""
        if not card.get("visible") or not card.get("available"):          # (shown during the restart too: the choice already names the new way, as the steps do)
            return ""
        mode = self.skyrimnet_mode()
        return MISMATCH_WORDS[card["choice"]] if mode and mode != card["choice"] else ""

    # ---- changing it ----
    async def choose(self, on: bool) -> dict:
        """Streaming voice (on) or Standard voice (off). A running voice is restarted in the background (the card says so until it is done); a stopped one starts as chosen next time."""
        if on and self.why_not():
            raise VoiceEngineError(409, "Streaming unavailable · Streaming voice isn't available for this voice.")
        if self.switching:
            raise VoiceEngineError(409, "Voice still restarting · Wait a moment while the voice finishes restarting.")
        self.error = ""
        self._prev = bool(self.engine.inworld_door)
        rem = self.remote()
        if rem is not None:                              # Breeze on a Courier PC: the choice is kept here, and that PC is told to run Breeze as a streaming voice (it restarts it there if needed)
            self.engine.set_inworld_door(on)
            self.sync(picked=True)
            return self.card()
        if bool(self.engine.inworld_door) == bool(on):
            return self.card()
        needs = self.engine.set_inworld_door(on)
        if needs and not self.engine.second.active():
            self.switching = True
            self.task = asyncio.ensure_future(self._restart())
        return self.card()

    def out_of_step(self, rem) -> bool:
        """The device that runs Breeze does not run it the way the choice says: its Courier was not told (the choice was made while it was off, older or restarting), or
        it was told streaming but its running Breeze was not restarted as a streaming voice yet."""
        st = rem.status()
        if st.get("state") == "unreachable" or not rem.can_relay_stream():
            return False
        on = bool(self.engine.inworld_door)
        return rem.inworld_door != on or (on and bool(st.get("ready")) and not rem.streaming_entry)

    def sync(self, picked: bool = False) -> bool:
        """Tell the device that runs Breeze what the choice is, when it is out of step: straight away when the player picks (`picked`), else at most once a minute (the
        Voice tab's card asks each time it is drawn). Until now only a game line through the streaming door told it (`voice_inworld._sync_remote`), so a choice made while
        that device was off stayed "starting" until the game sent one. The card says "Restarting the voice service for streaming." until it is done. True when it was told."""
        rem = self.remote()
        if rem is None or self.switching or (self.engine.inworld_door and self.why_not()) or not self.out_of_step(rem):
            return False
        now = time.time()
        if not picked and now - self._last_sync < SYNC_GAP_SECONDS:
            return False
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return False
        self._last_sync = now
        self.switching = True
        if not picked:
            self._prev = None                            # (a re-tell never puts a choice back: only the player's own pick can fail back to the previous one)
            self.service.log("The voice on the other PC was not set up the way the Voice tab says; telling it now.")
        self.task = loop.create_task(self._remote_apply(rem, bool(self.engine.inworld_door), picked))
        return True

    async def _remote_apply(self, rem, on: bool, picked: bool = True) -> None:
        try:
            await rem.set_streaming(on)
            if self.after_start is not None:
                self.after_start()
        except VoiceEngineError as e:
            self._failed(e.message) if picked else self.service.log(f"Setting up streaming on the other PC failed: {e.message}")
        except Exception as e:
            self._failed(e.__class__.__name__) if picked else self.service.log(f"Setting up streaming on the other PC failed: {e.__class__.__name__}")
        finally:
            self.switching = False

    def _failed(self, why: str) -> None:
        """The restart did not work: the previous choice is put back and the card says what failed."""
        self.error = why
        prev = getattr(self, "_prev", None)
        if prev is not None:
            self.engine.set_inworld_door(prev)

    async def _restart(self) -> None:
        try:
            await self.engine.restart()
            if self.after_start is not None:
                self.after_start()
        except VoiceEngineError as e:
            self._failed(e.message)
        except Exception as e:                                                       # never leave the card on "restarting" for good
            self._failed(e.__class__.__name__)
        finally:
            self.switching = False
