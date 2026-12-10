"""The Voice tab shows the voice you chose, and says "waiting" while its device comes online (2026-11-18).

The director's laptop (MSI, a Courier PC) was still starting: the tab showed Higgs with an amber dot, then Breeze on MSI once it answered. Cause: the card's model came from the device's
live report (`p.voice.model`) and fell back to `'higgs'` when the device had no report (off, or MultiProxy started before it). Now MultiProxy keeps the last voice each device said it had
(`voice_last_known` in its own settings) and the card shows THAT, with "Not ready." and "Waiting for MSI to come online".
"""
import json
import re

import pytest

from tests.test_voice_courier import PC, rig                      # noqa: F401  (the Courier rig is a fixture)
from tests.test_voice_steps import needs_node, overview, plain, run

pytestmark = pytest.mark.asyncio
BREEZE_VOICE = {"model": "breeze", "modelName": "Breeze", "installedModels": ["breeze"], "installed": True, "state": "ready", "label": "Ready", "ready": True}


async def overview_of(rig):
    return (await rig.client.get("/config/voice/overview")).json()


# ---- the saved last known state -----------------------------------------------------------------------------------------------------
async def test_the_voice_a_device_said_it_had_is_saved_and_shown_while_it_is_off(rig):
    await rig.remotes.stop_polling()
    rig.remote.online, rig.remote.report = True, {"voice": dict(BREEZE_VOICE)}
    ov = await overview_of(rig)
    row = next(p for p in ov["pcs"] if p["id"] == PC)
    assert row["lastKnown"]["model"] == "breeze" and row["lastKnown"]["installedModels"] == ["breeze"] and row["lastKnown"]["installed"] is True
    assert rig.store["voice_last_known"][PC]["model"] == "breeze"                              # saved in MultiProxy's own settings
    assert set(rig.store["voice_last_known"][PC]) == {"model", "installedModels", "installed", "seen"}      # nothing else about the device (no keys, no clips)
    rig.remote.online, rig.remote.report = False, None                                          # the laptop goes away (or MultiProxy starts before it)
    row = next(p for p in (await overview_of(rig))["pcs"] if p["id"] == PC)
    assert row["online"] is False and row["voice"] is None and row["lastKnown"]["model"] == "breeze" and row["hasVoice"] is True
    rig.remote.online, rig.remote.report = True, {"voice": {**BREEZE_VOICE, "model": "higgs", "installedModels": ["higgs"]}}          # it answers again with another voice: the saved one follows
    assert next(p for p in (await overview_of(rig))["pcs"] if p["id"] == PC)["lastKnown"]["model"] == "higgs"


async def test_the_time_seen_only_moves_when_something_changed_or_an_hour_passed(rig, monkeypatch):
    await rig.remotes.stop_polling()
    rig.remote.online, rig.remote.report = True, {"voice": dict(BREEZE_VOICE)}
    await overview_of(rig)
    first = dict(rig.store["voice_last_known"][PC])
    await overview_of(rig)
    assert rig.store["voice_last_known"][PC] == first                                           # no write for an unchanged answer


async def test_a_first_run_with_nothing_saved_says_nothing_new(rig):
    await rig.remotes.stop_polling()
    rig.remote.online, rig.remote.report = False, None
    ov = await overview_of(rig)
    row = next(p for p in ov["pcs"] if p["id"] == PC)
    assert row["lastKnown"] is None and row["voice"] is None and "voice_last_known" not in rig.store
    assert row["hasVoice"] is True                                                              # a device that is off says nothing about its voice: never "older MultiProxy Courier"


async def test_a_removed_device_is_forgotten(rig):
    await rig.remotes.stop_polling()
    rig.remote.online, rig.remote.report = True, {"voice": dict(BREEZE_VOICE)}
    await overview_of(rig)
    assert PC in rig.store["voice_last_known"]
    rig.remotes.remove(PC)
    ov = await overview_of(rig)
    assert ov["pcs"] == [] and PC not in rig.store.get("voice_last_known", {})


# ---- the page, under Node -------------------------------------------------------------------------------------------------------------
LK = {"model": "breeze", "installedModels": ["breeze"], "installed": True, "seen": 1}
ALL = ["higgs", "qwen3tts", "chatterbox", "breeze"]


def with_msi(**kw):
    ov = overview()
    ov["location"] = "msi"
    ov["models"] = ov["models"] + [{"key": "breeze", "name": "Breeze", "label": "Breeze", "oneLine": "One line.", "sizeBytes": 1, "licenseWho": "BreezeBlue", "licenseUrl": "https://example.test/l",
                                    "licenseNote": "", "licenseVersion": "1", "needsWords": True}]
    for p in ov["pcs"]:
        if p["id"] == "msi":
            p.update(name="MSI", **kw)
    return ov


def dots(h):
    return re.findall(r"op-dot (\w+)", h)


@needs_node
async def test_while_the_device_is_off_the_card_shows_its_last_voice_not_a_default_and_says_it_is_waiting():
    off = with_msi(online=False, voice=None, hasVoice=True, lastKnown=LK, supportedModels=ALL, autostart=True)
    h = run(off, "vcRender()")["html"]
    t = plain(h)
    assert "<b>MSI</b>" in h and ">Breeze</span>" in h and "Not ready" in t and "Waiting for MSI to come online" in t
    assert ">Higgs</span>" not in h and dots(h)[0] == "off"          # red: a voice with no backup on a device that is off (the project's colour rule and DESIGN.md)
    assert "Stop" not in t and "Start</button>" not in h                                           # nothing to press while it is off
    again = with_msi(online=True, voice={**BREEZE_VOICE, "install": None}, hasVoice=True, lastKnown=LK, supportedModels=ALL, autostart=True)
    h2 = run(again, "vcRender()")["html"]
    assert "Waiting for" not in plain(h2) and "Not ready" not in plain(h2) and dots(h2)[0] == "on" and ">Breeze</span>" in h2          # the line goes away by itself, nothing is announced


@needs_node
async def test_the_waiting_line_does_not_depend_on_the_start_by_itself_setting_and_the_other_notice_stays():
    h = run(with_msi(online=False, voice=None, hasVoice=True, lastKnown=LK, supportedModels=ALL, autostart=False), "vcRender()")["html"]
    t = plain(h)
    assert "Waiting for MSI to come online" in t and "Won't start on its own" in t


@needs_node
async def test_with_nothing_known_the_card_is_as_before_and_never_invents_a_voice_card():
    h = run(with_msi(online=False, voice=None, hasVoice=True, lastKnown=None, supportedModels=[]), "vcRender()")["html"]
    t = plain(h)
    assert "Waiting for" not in t and "Not ready" not in t and "older MultiProxy Courier" not in t          # no new claim, and not the old wrong one
    assert "isn't answering" in t


@needs_node
async def test_a_device_that_stays_off_keeps_the_same_line_no_timer_turns_it_into_a_default():
    off = with_msi(online=False, voice=None, hasVoice=True, lastKnown={**LK, "seen": 1}, supportedModels=ALL, autostart=True)
    h = run(off, "vcRender(); vcRender(); vcRender()")["html"]
    assert ">Breeze</span>" in h and "Waiting for MSI to come online" in plain(h)
