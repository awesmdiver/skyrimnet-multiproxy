"""Quick Test speaks the way the Voice tab is set (quicktest_voice.py): Standard voice asks for each piece whole, Streaming voice streams it where it can and otherwise says
why under Play again with the Voice tab's own words. And picking a choice really tells the device that runs Breeze (voice_streaming.StreamingChoice.sync), not only a game line
through the streaming door. Stand-in engines only: nothing real is started."""
import asyncio

import pytest

import quicktest_voice_ui as qvu
import voice_streaming as vsm
import voice_ui
from tests.test_quick_test_voice import app_here, install, options, streaming_on  # noqa: F401
from voice_engine import VoiceEngineError
from voice_service import quiet_wav


# ---- Quick Test follows the choice ----
@pytest.mark.asyncio
async def test_standard_voice_asks_for_each_piece_whole_and_streaming_says_why_when_it_cannot(app_here):  # noqa: F811
    await install(app_here)
    log = streaming_on(app_here)
    whole = []

    async def quick_line(text, voice, exact):                       # (the whole-line path, as SkyrimNet's OpenAI-Compatible engine gets a line)
        whole.append(text)
        return quiet_wav(), text, False
    app_here.handles.service.quick_line = quick_line

    async def say():
        return await app_here.client.post("/quicktest/voice/speak", json={"text": "Welcome.", "voice": ""})

    app_here.engine.set_inworld_door(False)                         # Standard voice: Breeze could stream, but the game would get each line whole
    assert (await options(app_here))["streamWhy"] == ""
    r = await say()
    assert r.headers["content-type"].startswith("application/json") and "wav" in r.json()
    assert whole == ["Welcome."] and not log["asked"]

    app_here.engine.set_inworld_door(True)                          # Streaming voice, but Breeze was not restarted as a streaming voice yet
    app_here.engine.streaming_entry = False
    assert (await options(app_here))["streamWhy"] == "restarting"
    assert "wav" in (await say()).json() and len(whole) == 2 and not log["asked"]
    assert app_here.engine.state == "ready" and app_here.engine.streaming_entry is False, "a Quick Test click never restarts or switches the voice"

    app_here.engine.streaming_entry = True                          # Streaming voice that can stream: it streams, and no reason line
    assert (await options(app_here))["streamWhy"] == ""
    r = await say()
    assert r.headers["content-type"].startswith("application/x-ndjson") and log["asked"][-1]["stream"] and len(whole) == 2


def test_the_reason_line_uses_the_voice_tabs_own_words():
    js = voice_ui.VOICE_JS
    why = js[js.index("function vcStrWhy"):js.index("const VC_SW_STANDARD")]
    assert "VC_STR_RESTARTING" in why and "const VC_STR_RESTARTING = 'Restarting voice · Restarting the voice service.';" in js
    card = js[js.index("function vcStrDot"):js.index("async function vcStrPick")]
    assert "VC_STR_RESTARTING" in card, "the Voice tab and Quick Test share the restarting words"
    page = qvu.JS
    assert "vcStrWhy(o.streamWhy" in page and "qtEl('div', 'qt-why'), v.streamWhy" in page


# ---- picking a choice tells the device that runs Breeze ----
class Rem:
    def __init__(self, door=False, entry=False, state="ready"):
        self.inworld_door, self.streaming_entry, self.state = door, entry, state
        self.told, self.fail, self.gate = [], None, None

    def status(self):
        return {"state": self.state, "ready": self.state == "ready", "model": "breeze"}

    def can_relay_stream(self):
        return True

    async def set_streaming(self, on):
        self.told.append(on)
        if self.gate is not None:
            await self.gate.wait()
        if self.fail:
            raise self.fail
        self.inworld_door = self.streaming_entry = bool(on)


class Local:
    model_key, state, streaming_entry = "breeze", "stopped", False

    def __init__(self, door):
        self.inworld_door = door
        self.second = type("S", (), {"active": staticmethod(lambda: False)})()

    def set_inworld_door(self, on):
        self.inworld_door = bool(on)
        return False

    def installed(self):
        return False


def choice_with(rem, door):
    logged = []
    svc = type("Svc", (), {"engine": type("E", (), {"remote": rem})(), "words_failed": {}, "log": staticmethod(logged.append)})()
    return vsm.StreamingChoice(Local(door), svc, lambda: "msi"), logged


@pytest.mark.asyncio
async def test_a_choice_the_device_never_got_is_told_and_the_card_says_restarting_until_it_is_done():
    rem = Rem()                                                     # the director's case: Streaming voice chosen, the device still reports inworldDoor false
    rem.gate = asyncio.Event()
    ch, logged = choice_with(rem, door=True)
    assert ch.card()["state"] == "starting" and ch.card()["restart"] is True          # (running, still to be told: the dot says Restarting)
    assert ch.sync() is True and ch.card()["state"] == "switching"
    rem.gate.set()
    await ch.task
    assert rem.told == [True] and ch.card()["state"] == "ready" and logged
    assert ch.sync() is False, "in step: nothing more is sent"


@pytest.mark.asyncio
async def test_picking_tells_straight_away_both_ways_a_re_tell_waits_a_minute_and_never_undoes_the_choice():
    rem = Rem(door=True, entry=True)
    ch, _ = choice_with(rem, door=True)
    await ch.choose(False)                                          # Standard voice back: told at once
    await ch.task
    assert rem.told == [False] and ch.card()["choice"] == "standard"
    rem.inworld_door = True                                         # (the device lost step again)
    rem.fail = VoiceEngineError(502, "msi didn't answer.")
    assert ch.sync() is False, "the pick told it under a minute ago"
    ch._last_sync -= vsm.SYNC_GAP_SECONDS                           # (a minute later)
    assert ch.sync() is True
    await ch.task
    assert ch.engine.inworld_door is False and ch.card()["error"] == "", "a failed re-tell never changes the player's choice"
    assert ch.sync() is False, "at most once a minute"
    rem.fail = None
    await ch.choose(True)                                           # a pick is never held back by the minute
    await ch.task
    assert rem.told[-1] is True and rem.streaming_entry
