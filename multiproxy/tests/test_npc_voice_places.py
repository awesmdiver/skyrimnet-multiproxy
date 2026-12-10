"""Where NPC voices are made (voice_places.py): which place can make one, the Courier's design request (a real Courier on a spare port, a stand-in engine), the clip reaching the device
that speaks, and Automatic voices waiting (never Failed) when nothing can make them."""
import asyncio
import types

import aiohttp
import pytest

import automatic_voices as av_mod
import cloud_voice
import fix_voice
import npc_voice_swap as nvs
import voice_places as vp
from tests.test_automatic_voices import FakeDesigner, World, made, voice_of, wav
from tests.test_voice_courier import PC, rig, until          # noqa: F401  (rig: a real Courier and the main device's voice side)
from voice_engine import VoiceEngineError


# ---- which place can make a voice ----
class Local:
    def __init__(self, state="ready", model="breeze"):
        self.state, self.model_key = state, model
        self.proc = types.SimpleNamespace(poll=lambda: None)


class Remote:
    def __init__(self, status, new=True):
        self.s, self.new = status, new

    def status(self):
        return self.s

    def can_design(self):
        return self.new


UP = {"state": "ready", "ready": True, "model": "breeze"}


def places(location="this", local=None, remote=None):
    return vp.VoicePlaces(lambda: location, lambda: local or Local(), lambda: remote or Remote(UP), cloud_fn=lambda: None)


def test_the_voice_on_another_device_leaves_both_local_choices_usable():
    p = places("MSI")
    assert p.blocked("pc") == "" and p.blocked("device") == "" and p.words("device") == ""
    assert p.state() == {"location": "MSI", "pc": {"off": ""}, "device": {"off": "", "tip": "Voices are made on MSI.", "id": "MSI", "name": "MSI", "list": []}}
    off = places("MSI", local=Local("stopped")).state()["pc"]["off"]
    assert off == "Voice not running here · Start voice on the local device to make voices here."


def several(location="this", **up):
    """Other devices by name: each one's status, and which the player picked."""
    pick = {"id": ""}
    engines = {name: Remote(dict(status)) for name, status in up.items()}
    p = vp.VoicePlaces(lambda: location, lambda: Local("stopped"), lambda: engines.get(location), cloud_fn=lambda: None, engine_fn=engines.get,
                       devices_fn=lambda: [(n, n) for n in engines], pick_fn=lambda: pick["id"])
    return p, engines, pick


def test_any_device_with_voice_can_make_them_and_the_picked_one_is_kept_while_off():
    p, engines, pick = several(MSI=UP, Den=UP, Attic={**UP, "model": "chatterbox"})
    s = p.state()["device"]
    assert s["id"] == "MSI" and [r["id"] for r in s["list"]] == ["MSI", "Den"]          # (Attic's voice can't make one)
    pick["id"] = "Den"
    assert p.device() == "Den" and p.designer("device").engine is engines["Den"]
    engines["Den"].s = {"state": "unreachable", "ready": False}
    s = p.state()["device"]
    assert p.device() == "Den" and p.blocked("device") == "no_device" and s["off"] == ""
    assert p.words("device") == "Can't reach Den · Voices will be made when it's back."
    assert [(r["id"], r["note"]) for r in s["list"]][1] == ("Den", "Device offline")
    engines["Den"].s = {"state": "stopped", "ready": False}
    assert p.words("device") == "Voice not running on Den · Voices will be made when it runs again."


def test_one_other_device_has_no_list_and_need_not_be_the_speaking_one():
    p, _engines, _pick = several("MSI", MSI={"state": "stopped", "ready": False}, Den=UP)
    s = p.state()["device"]
    assert s["id"] == "Den" and s["list"] == [] and p.blocked("device") == "" and p.chosen("device")[1] == ""


def test_a_picked_place_stays_where_the_player_put_it(tmp_path):
    w = Placed(tmp_path)
    w.av.set_where("device", "Den", picked=True)
    w.location = "this"
    assert w.av.view()["where"] == "device"
    saved = av_mod.AutoStore(w.folder)
    assert saved.data["device"] == "Den" and saved.data["picked"] is True


def test_the_voice_here_switches_other_devices_off():
    s = places().state()
    assert s["pc"]["off"] == "" and s["device"]["off"] == "No other device · No other device is running voice."


def test_an_old_courier_a_stopped_voice_and_another_voice():
    old = places("MSI", remote=Remote(UP, new=False))
    assert old.blocked("device") == "too_old" and old.state()["device"]["off"] == "Update needed · Update MSI on Other devices first."
    assert places("MSI", remote=Remote({"state": "unreachable", "ready": False}, new=False)).blocked("device") == "no_device"
    stopped = places(local=Local("stopped"))
    assert stopped.words("pc") == "No voice running · Start a voice, or pick In cloud."
    assert places(local=Local(model="chatterbox")).blocked("pc") == "cant"
    assert stopped.chosen("cloud")[1:] == (vp.NO_VOICE, False)          # (no cloud provider: where the voice runs, never another place)


# ---- the Courier's request ----
@pytest.mark.asyncio
async def test_the_courier_makes_the_clip_and_refuses_bad_or_unpaired_requests(rig, monkeypatch):
    asked = []

    async def design(description, sentence, seed, timeout=90):
        asked.append((description, sentence, seed))
        return wav(7)
    monkeypatch.setattr(rig.c_engine, "design_clip", design)
    remote = rig.handles.routed.remote
    rig.store["voice_location"] = PC
    monkeypatch.setattr(remote, "status", lambda: dict(UP))
    assert await until(lambda: remote.can_design())          # (its report says it can)
    assert await remote.design_clip("a gruff voice", "Hello.", 5) == wav(7) and asked == [("a gruff voice", "Hello.", 5)]
    client = rig.remote.client
    for bad in ({"description": "", "sentence": "Hi.", "seed": 1}, {"description": "x" * 1001, "sentence": "Hi.", "seed": 1},
                {"description": "x", "sentence": "", "seed": 1}, {"description": "x", "sentence": "Hi.", "seed": -1}):
        with pytest.raises(VoiceEngineError) as e:
            await client.voice_design(bad)
        assert e.value.status == 400
    with pytest.raises(VoiceEngineError) as e:
        await client.voice_design({"description": "x", "sentence": "y" * 70000, "seed": 1})
    assert e.value.status == 413
    async with aiohttp.ClientSession() as s:
        async with s.post(client.base + "/courier/v1/voice/design", json={"description": "x", "sentence": "Hi.", "seed": 1}) as r:
            assert r.status in (401, 403)
    assert len(asked) == 1


@pytest.mark.asyncio
async def test_hanging_up_ends_the_design_on_that_device(rig, monkeypatch):
    began, ended = asyncio.Event(), asyncio.Event()

    async def design(description, sentence, seed, timeout=90):
        began.set()
        try:
            await asyncio.sleep(30)
        finally:
            ended.set()
    monkeypatch.setattr(rig.c_engine, "design_clip", design)
    task = asyncio.ensure_future(rig.remote.client.voice_design({"description": "x", "sentence": "Hi.", "seed": 1}))
    await asyncio.wait_for(began.wait(), 5)
    task.cancel()
    await asyncio.wait_for(ended.wait(), 5)


@pytest.mark.asyncio
async def test_a_kept_clip_reaches_the_device_that_speaks_it(rig, tmp_path):
    from fastapi import FastAPI
    rig.store["voice_location"] = PC
    fv = fix_voice.setup(FastAPI(), rig.handles, lambda: str(tmp_path / "g"), str(tmp_path / "speed.db"), types.SimpleNamespace(info=print, warning=print),
                         location=lambda: PC)
    assert await fv.register("npc_gisli", wav(3), "What can I get you?") == "npc_gisli"
    assert rig.c_engine.clips.audio("npc_gisli", "yours") and rig.g_engine.clips.audio("npc_gisli", "yours")
    fv_gone = fix_voice.setup(FastAPI(), rig.handles, lambda: str(tmp_path / "g"), str(tmp_path / "speed.db"), types.SimpleNamespace(info=print, warning=print),
                              location=lambda: "nobody")
    with pytest.raises(nvs.NotKept):
        await fv_gone.register("npc_other", wav(3), "Words.")
    assert rig.g_engine.clips.audio("npc_other", "yours") is None          # (nothing changed anywhere)


# ---- Automatic voices: waiting, never Failed ----
class Placed(World):
    def __init__(self, tmp_path):
        self.location, self.why = "this", ""
        super().__init__(tmp_path)

    def build(self, enabled=True):
        super().build(enabled)
        self.av.location_fn, self.av.blocked_fn = lambda: self.location, lambda where: self.why
        self.av.designer_fn = lambda where: self.designer if where in ("pc", "device") else None


def test_a_saved_local_choice_follows_the_voice_and_never_goes_to_the_cloud(tmp_path):
    w = Placed(tmp_path)
    w.location = "MSI"
    assert w.av.view()["where"] == "device"
    w.location = "this"
    assert w.av.view()["where"] == "pc"
    w.av.set_where("cloud")
    w.location = "MSI"
    assert w.av.view()["where"] == "cloud"


def test_with_nothing_to_make_them_nobody_is_failed_and_they_are_made_later(tmp_path):
    w = Placed(tmp_path)
    key = w.add("00AB01", "Gisli", 100)
    w.why = "not_running"
    assert w.steps(3) == [None, None, None] and not w.designer.calls and made(w)["Gisli"]["status"] == "not_made"
    assert w.av.remake("00AB01") == "no-voice"
    w.why = ""
    w.steps(2)
    assert voice_of(w, key) and made(w)["Gisli"]["status"] == "ready"


def test_a_voice_that_stops_in_the_middle_marks_nobody(tmp_path):
    w = Placed(tmp_path)
    w.add("00AB01", "Gisli", 100)
    said = []
    w.av.log = said.append

    async def stopped(*a):
        raise VoiceEngineError(503, "Voice not running · The voice isn't running right now.")
    w.designer.design = stopped
    assert w.steps(1) == ["waiting"] and made(w)["Gisli"]["status"] == "not_made"
    assert any("The voice isn't running right now." in line for line in said)


# ---- Use in cloud if needed ----
class Backed(Placed):
    def build(self, enabled=True):
        super().build(enabled)
        self.cloud, self.now, self.said = FakeDesigner(), 1000.0, []
        self.av.designer_fn = lambda where: self.cloud if where == "cloud" else self.designer
        self.av.clock, self.av.log, self.av.warm_fn = lambda: self.now, self.said.append, None
        self.av.set_cloud_if_needed(True)


async def _broken(*a):
    raise VoiceEngineError(502, "The voice couldn't make that line.")


def test_off_until_ticked_and_saved(tmp_path):
    w = Placed(tmp_path)
    assert w.av.view()["cloudIfNeeded"] is False
    w.av.set_cloud_if_needed(True)
    assert av_mod.AutoStore(w.folder).cloud_if_needed is True


def test_the_cloud_steps_in_when_the_voice_is_not_running_and_the_choice_stays(tmp_path):
    w = Backed(tmp_path)
    key = w.add("00AB01", "Gisli", 100)
    w.why = "not_running"
    assert w.av.view()["covered"]
    w.steps(2)
    assert voice_of(w, key) and w.store.npc(key)["where"] == "cloud" and w.store.where == "pc" and not w.designer.calls
    assert any("the cloud is making Gisli's voice" in line for line in w.said)
    w.why = ""
    other = w.add("00AB02", "Hulda", 100)
    w.av._poke = True
    w.steps(2)
    assert w.store.npc(other)["where"] == "pc" and len(w.designer.calls) == 1          # (the next one tries the local place again)


def test_a_failed_make_is_made_in_the_cloud_and_a_troubled_cloud_leaves_it_as_before(tmp_path):
    w = Backed(tmp_path)
    key = w.add("00AB01", "Gisli", 100)
    w.designer.design = _broken
    w.steps(1)
    assert w.store.npc(key)["where"] == "cloud" and made(w)["Gisli"]["status"] != "failed"

    async def used_up(*a):
        raise cloud_voice.CloudTrouble("credits")
    w.cloud.design = used_up
    other = w.add("00AB02", "Hulda", 100)
    w.av._poke = True
    w.steps(2)
    assert not voice_of(w, other) and w.av.view()["trouble"] is None and not w.av.view()["covered"]
    w.now += av_mod.RETRY_SECONDS + 1          # (no cloud until its balance is back: the local failure is told as before)
    w.steps(1)
    assert made(w)["Hulda"]["status"] == "failed"


def test_a_busy_card_is_waited_two_minutes_before_the_cloud_makes_one(tmp_path):
    w = Backed(tmp_path)
    key = w.add("00AB01", "Gisli", 100)
    w.gate.reason = "busy"
    w.gate.line_wait_reason = lambda: None
    assert w.steps(2) == [None, None]
    w.now += 119
    assert w.steps(1) == [None] and not w.cloud.calls
    w.now += 2
    assert w.steps(1) == ["designed"] and w.store.npc(key)["where"] == "cloud" and not w.designer.calls
    w.add("00AB02", "Hulda", 100)
    w.av._poke = True
    assert w.steps(1) == [None] and len(w.cloud.calls) == 1          # (the next one has its own two minutes)


def test_a_take_asked_for_gets_the_cloud_too_and_the_local_reason_when_neither_can(tmp_path):
    w = Backed(tmp_path)
    maker, why = w.av.with_cloud(w.designer, "No voice running.")
    w.why = "not_running"
    assert why == "" and w.run(maker.design("words", "Hi.", 1)) and len(w.cloud.calls) == 1 and not w.designer.calls

    async def unreachable(*a):
        raise cloud_voice.CloudTrouble("net")
    w.cloud.design = unreachable
    with pytest.raises(VoiceEngineError) as e:
        w.run(maker.design("words", "Hi.", 1))
    assert e.value.message == "No voice running."
    w.av.set_cloud_if_needed(False)
    assert w.av.with_cloud(w.designer, "x") == (w.designer, "x")


def test_earlier_failures_are_made_again_near_or_not_and_a_real_one_stays_failed(tmp_path):
    w = Placed(tmp_path)
    key = w.add("00AB01", "Gisli", 100)
    summary, why = av_mod.FAILS["engine"]
    w.store.update_npc(key, uuid="00AB01", name="Gisli", where="pc", failed={"summary": summary, "why": why}, game_voice="femalecommoner")
    w.fake.npcs.clear()          # (they have walked away since)
    w.why = "not_running"
    w.steps(2)
    assert made(w)["Gisli"]["status"] == "failed" and not w.designer.calls
    assert w.av.remake("00AB01") == "no-voice"
    w.why = ""
    w.steps(3)
    assert voice_of(w, key) and made(w)["Gisli"]["status"] == "ready"
    other = w.add("00AB02", "Hulda", 100)

    async def broken(*a):
        raise VoiceEngineError(502, "The voice couldn't make that line.")
    w.designer.design = broken
    w.av._poke = True
    w.steps(3)
    assert made(w)["Hulda"]["status"] == "failed" and w.store.npc(other)["failed"]["final"]
