"""The voice and the decision model on another device can start by themselves when MultiProxy starts and that device is online (2026-10-23). Real Couriers on spare ports with a fake
engine behind them; "the device comes online" is the first report after it was seen offline."""
import asyncio

import pytest

from tests.test_voice_courier import rig as voice_rig, install as voice_install, PC as VPC, until  # noqa: F401
from tests.test_decision_courier import rig as dec_rig, installed_rig as dec_installed, move_to, PC as DPC  # noqa: F401

pytestmark = pytest.mark.asyncio


async def fresh_report(rg):
    for part in (getattr(rg.courier, "voice", None), getattr(rg.courier, "decisions", None)):
        if part is not None and hasattr(part, "invalidate"):
            part.invalidate()                                  # (the Courier remembers its own state for a moment; a device that was just switched on has none)
    return await rg.remote.client.fetch_report()


async def comes_online(rg):
    """The device is seen offline, then reports again: what happens when it is switched on after MultiProxy started."""
    rg.remotes.mark(rg.remote, False, "gone")
    assert rg.remote.announced is False
    rg.remotes._apply_report(rg.remote, await fresh_report(rg))
    await asyncio.sleep(0.05)


def count_starts(engine):
    real = engine.start
    calls = []

    async def counted(*a, **k):
        calls.append(1)
        return await real(*a, **k)
    engine.start = counted
    return calls


# ---- the hook itself ----
async def test_the_online_hook_runs_once_per_coming_online(voice_rig):
    seen = []
    voice_rig.remotes.online_hooks.append(lambda r: seen.append(r.id))
    r = voice_rig.remote
    voice_rig.remotes._apply_report(r, await r.client.fetch_report())
    voice_rig.remotes._apply_report(r, await r.client.fetch_report())
    n = len(seen)
    assert n <= 1, "report after report is not a coming-online"
    await comes_online(voice_rig)
    await comes_online(voice_rig)
    assert len(seen) == n + 2 and set(seen) == {VPC}


# ---- the voice ----
async def test_the_voice_starts_once_when_its_device_comes_online_and_not_on_every_report(voice_rig):
    j, _ = await voice_install(voice_rig)
    assert j["state"] == "done"
    await voice_rig.client.post("/config/voice/location", json={"pc": VPC})
    assert (await voice_rig.client.post("/config/voice/autostart", json={"on": True, "pc": VPC})).json() == {"autostart": True, "pc": VPC}
    assert any(p["id"] == VPC and p["autostart"] for p in (await voice_rig.client.get("/config/voice/overview")).json()["pcs"])
    await voice_rig.c_engine.stop()
    calls = count_starts(voice_rig.c_engine)
    await comes_online(voice_rig)
    assert await until(lambda: voice_rig.c_engine.state == "ready", 30) and len(calls) == 1
    await voice_rig.c_engine.stop()
    voice_rig.remotes._apply_report(voice_rig.remote, await fresh_report(voice_rig))      # a plain report: the device did not come online
    await asyncio.sleep(0.3)
    assert len(calls) == 1 and voice_rig.c_engine.state != "ready"


async def test_a_deliberate_stop_is_respected_and_a_start_by_hand_lifts_it(voice_rig):
    await voice_install(voice_rig)
    await voice_rig.client.post("/config/voice/location", json={"pc": VPC})
    await voice_rig.client.post("/config/voice/autostart", json={"on": True, "pc": VPC})
    assert (await voice_rig.client.post("/config/voice/pc/stop", json={"id": VPC})).status_code == 200
    calls = count_starts(voice_rig.c_engine)
    await comes_online(voice_rig)
    await asyncio.sleep(0.4)
    assert calls == [] and voice_rig.c_engine.state != "ready"
    assert (await voice_rig.client.post("/config/voice/pc/start", json={"id": VPC})).status_code == 200
    assert await until(lambda: voice_rig.c_engine.state == "ready", 30)
    await voice_rig.c_engine.stop()
    await comes_online(voice_rig)
    assert await until(lambda: voice_rig.c_engine.state == "ready", 30)


async def test_nothing_starts_that_is_not_installed_not_licensed_not_in_use_or_not_asked_for(voice_rig):
    calls = count_starts(voice_rig.c_engine)
    await voice_rig.client.post("/config/voice/location", json={"pc": VPC})
    await voice_rig.client.post("/config/voice/autostart", json={"on": True, "pc": VPC})
    await comes_online(voice_rig)
    await asyncio.sleep(0.3)
    assert calls == [], "not installed on that device"
    await voice_install(voice_rig)
    await voice_rig.c_engine.stop()
    calls.clear()                                           # (the install started it once; that is not what is being counted)
    rep = voice_rig.remote.report
    voice_rig.remote.report = {**rep, "voice": {**rep["voice"], "licenseAccepted": False}}
    voice_rig.remote.announced = False
    for hook in voice_rig.remotes.online_hooks:
        hook(voice_rig.remote)
    await asyncio.sleep(0.3)
    assert calls == [], "license not accepted"
    await voice_rig.client.post("/config/voice/location", json={"pc": "this"})              # the voice runs here now: that device's setting is not used
    await comes_online(voice_rig)
    await asyncio.sleep(0.3)
    assert calls == []
    await voice_rig.client.post("/config/voice/location", json={"pc": VPC})
    await voice_rig.client.post("/config/voice/autostart", json={"on": False, "pc": VPC})
    await comes_online(voice_rig)
    await asyncio.sleep(0.3)
    assert calls == [], "the player switched it off"


async def test_this_device_is_unchanged_and_each_device_has_its_own_choice(voice_rig):
    r = await voice_rig.client.post("/config/voice/autostart", json={"on": True})
    assert r.json() == {"autostart": True} and voice_rig.handles is not None
    cfg = voice_rig.handles and __import__("json").loads(__import__("json").dumps(voice_rig.remotes._load_cfg()))
    assert "voice_autostart_pcs" not in cfg and cfg.get("voice_autostart") is True
    await voice_rig.client.post("/config/voice/autostart", json={"on": False, "pc": VPC})
    cfg = voice_rig.remotes._load_cfg()
    assert cfg["voice_autostart_pcs"] == {VPC: False} and cfg["voice_autostart"] is True
    await voice_rig.client.post("/config/voice/autostart", json={"on": True, "pc": VPC})
    assert "voice_autostart_pcs" not in voice_rig.remotes._load_cfg(), "on is the default: nothing is written"


# ---- on by default (2026-10-24) ----
async def test_the_voice_on_another_device_starts_by_itself_with_no_setting_at_all(voice_rig):
    await voice_install(voice_rig)
    await voice_rig.client.post("/config/voice/location", json={"pc": VPC})          # moved; the player never touched the autostart choice
    assert "voice_autostart_pcs" not in voice_rig.remotes._load_cfg()
    assert any(p["id"] == VPC and p["autostart"] for p in (await voice_rig.client.get("/config/voice/overview")).json()["pcs"])
    await voice_rig.c_engine.stop()
    calls = count_starts(voice_rig.c_engine)
    await comes_online(voice_rig)
    assert await until(lambda: voice_rig.c_engine.state == "ready", 30) and len(calls) == 1


async def test_a_courier_that_restarted_between_two_looks_counts_as_coming_online(voice_rig):
    await voice_install(voice_rig)
    await voice_rig.client.post("/config/voice/location", json={"pc": VPC})
    r = voice_rig.remote
    rep = await fresh_report(voice_rig)
    voice_rig.remotes._apply_report(r, {**rep, "courier": {**rep["courier"], "running_seconds": 4000}, "generated_at": rep.get("generated_at", 0) + 1})
    await voice_rig.c_engine.stop()
    calls = count_starts(voice_rig.c_engine)
    rep2 = await fresh_report(voice_rig)
    voice_rig.remotes._apply_report(r, {**rep2, "courier": {**rep2["courier"], "running_seconds": 3}, "generated_at": rep.get("generated_at", 0) + 2})      # the clock went back: it restarted
    assert await until(lambda: voice_rig.c_engine.state == "ready", 30) and len(calls) == 1


async def test_the_decision_model_on_another_device_starts_by_itself_with_no_setting_at_all(dec_rig):
    await dec_installed(dec_rig)
    await move_to(dec_rig, DPC)
    assert "decision_autostart_pcs" not in dec_rig.remotes._load_cfg()
    assert any(p["id"] == DPC and p["autostart"] for p in (await dec_rig.client.get("/config/decisions/status")).json()["pcs"])
    await dec_rig.c_engine.stop()
    calls = count_starts(dec_rig.c_engine)
    await comes_online(dec_rig)
    assert await until(lambda: dec_rig.c_engine.state == "ready", 30) and len(calls) == 1
    await dec_rig.client.post("/config/decisions/settings", json={"autostartPc": {"pc": DPC, "on": False}})
    assert not any(p["id"] == DPC and p["autostart"] for p in (await dec_rig.client.get("/config/decisions/status")).json()["pcs"])


# ---- the decision model ----
async def test_the_decision_model_starts_when_its_device_comes_online_and_respects_a_stop(dec_rig):
    await dec_installed(dec_rig)
    await move_to(dec_rig, DPC)
    r = await dec_rig.client.post("/config/decisions/settings", json={"autostartPc": {"pc": DPC, "on": True}})
    assert r.status_code == 200, r.text
    assert any(p["id"] == DPC and p["autostart"] for p in (await dec_rig.client.get("/config/decisions/status")).json()["pcs"])
    await dec_rig.c_engine.stop()
    calls = count_starts(dec_rig.c_engine)
    await comes_online(dec_rig)
    assert await until(lambda: dec_rig.c_engine.state == "ready", 30) and len(calls) == 1
    assert (await dec_rig.client.post("/config/decisions/stop", json={"pc": DPC})).status_code == 200
    await comes_online(dec_rig)
    await asyncio.sleep(0.4)
    assert len(calls) == 1 and dec_rig.c_engine.state != "ready", "a deliberate Stop is respected"


async def test_the_decision_model_is_left_alone_when_not_installed_not_in_use_or_not_asked_for(dec_rig):
    calls = count_starts(dec_rig.c_engine)
    await dec_rig.client.post("/config/decisions/settings", json={"autostartPc": {"pc": DPC, "on": True}})
    await comes_online(dec_rig)
    await asyncio.sleep(0.3)
    assert calls == [], "not installed there"
    unknown = await dec_rig.client.post("/config/decisions/settings", json={"autostartPc": {"pc": "nobody", "on": True}})
    assert unknown.status_code == 404


# ---- "Start other devices' models myself": nothing starts by itself there; this PC's switch has no say ----
async def test_this_pcs_switch_does_not_stop_the_voice_starting_on_another_device(voice_rig):
    import manual_start
    await voice_install(voice_rig)
    await voice_rig.client.post("/config/voice/location", json={"pc": VPC})
    await voice_rig.c_engine.stop()
    voice_rig.store[manual_start.KEY] = True
    voice_rig.store[manual_start.OTHER_KEY] = False
    await comes_online(voice_rig)
    assert await until(lambda: voice_rig.c_engine.state == "ready", 30)


async def test_the_other_switch_stops_the_voice_starting_on_another_device(voice_rig, caplog):
    import manual_start
    await voice_install(voice_rig)
    await voice_rig.client.post("/config/voice/location", json={"pc": VPC})
    await voice_rig.c_engine.stop()
    calls = count_starts(voice_rig.c_engine)
    voice_rig.store[manual_start.OTHER_KEY] = True
    with caplog.at_level("INFO"):
        await comes_online(voice_rig)
        await comes_online(voice_rig)
    await asyncio.sleep(0.3)
    assert calls == [] and voice_rig.c_engine.state != "ready"
    voice_rig.remotes._apply_report(voice_rig.remote, await fresh_report(voice_rig))
    assert voice_rig.handles.held_by_switch() == manual_start.WORDS["heldOther"]          # Quick Test's hover
    await voice_rig.handles.tell_stt_start()                                              # the real route: the Courier keeps it for its next start
    assert voice_rig.courier.stt.stt.load_cfg().get(manual_start.OTHER_KEY) is True
    logged = [m for m in caplog.messages + [] if "Start other devices' models myself is on" in m]
    assert len(logged) <= 1, "one log line per device"
    assert (await voice_rig.client.post("/config/voice/pc/start", json={"id": VPC})).status_code == 200      # a start by hand always works
    assert await until(lambda: voice_rig.c_engine.state == "ready", 30)
    await voice_rig.c_engine.stop()
    voice_rig.store.pop(manual_start.OTHER_KEY)              # switch off: as before
    await comes_online(voice_rig)
    assert await until(lambda: voice_rig.c_engine.state == "ready", 30)


async def test_the_other_switch_stops_the_decision_model_starting_on_another_device(dec_rig):
    import manual_start
    await dec_installed(dec_rig)
    await move_to(dec_rig, DPC)
    await dec_rig.c_engine.stop()
    calls = count_starts(dec_rig.c_engine)
    dec_rig.cfg[manual_start.OTHER_KEY] = True
    await comes_online(dec_rig)
    await asyncio.sleep(0.3)
    assert calls == [] and dec_rig.c_engine.state != "ready"
    dec_rig.cfg.pop(manual_start.OTHER_KEY)
    await comes_online(dec_rig)
    assert await until(lambda: dec_rig.c_engine.state == "ready", 30) and len(calls) == 1


# ---- the screen ----
async def test_the_menus_offer_the_same_words_for_another_device_and_the_waiting_line_only_when_offline():
    import decision_ui
    import voice_ui
    v = open(voice_ui.__file__, encoding="utf-8").read()
    d = open(decision_ui.__file__, encoding="utf-8").read()
    assert "Start when MultiProxy starts" in v and "Start when MultiProxy starts" in d
    assert "if (k === 'this') h += '<button onclick=\"vcAuto(" not in v, "the voice item is no longer for this device only"
    # The waiting line is for ANOTHER device that is offline only (the Voice-tab waiting-line item, #454, moved it out of the start-by-itself branch; the behaviour itself is run under Node in
    # tests/test_voice_last_known.py: shown for an offline device, gone when it is online, never for this PC).
    assert "if (k !== 'this' && i.state === 'unreachable' && i.online === false) h += '<div class=\"vc-meta\">Waiting for ' + esc(vcShowPc(k)) + ' to come online</div>'" in v
    assert "i.online === false" in d and "to come online" in d
    for src in (v, d):
        assert "Starts by itself when MultiProxy starts" not in src, "the line is gone: nothing is said while it is on"
        assert "Won\\'t start on its own" in src and "Select <a onclick=" in src and ">Start when MultiProxy starts</a> to launch it automatically." in src
    assert "vcAuto(' + (i.autostart ? 'false' : 'true')" in v and "dcAuto(' + (on ? 'false' : 'true')" in d, "the setting itself stays in the menu"


# ---- moving the voice off this device stops the copy here (2026-10-26) ----
async def test_moving_the_voice_to_another_device_stops_the_engine_here(voice_rig):
    j, _ = await voice_install(voice_rig)
    assert j["state"] == "done"
    await voice_rig.client.post("/config/voice/location", json={"pc": "this"})          # (the install above put it on the other device)
    stops = []
    real = voice_rig.g_engine.stop

    async def counted(*a, **k):
        stops.append(1)
        return await real(*a, **k)
    voice_rig.g_engine.stop = counted
    d = (await voice_rig.client.post("/config/voice/location", json={"pc": VPC})).json()
    assert d["location"] == VPC and d["moveWarning"] == "" and stops, "the copy here was stopped"

    async def broken(*a, **k):
        raise RuntimeError("would not stop")
    await voice_rig.client.post("/config/voice/location", json={"pc": "this"})
    voice_rig.g_engine.stop = broken
    d = (await voice_rig.client.post("/config/voice/location", json={"pc": VPC})).json()
    assert d["moveWarning"] == "Couldn't stop old model · Stop the model manually on this PC."


# ---- a running voice keeps running when it moves (2026-11-23) ----
async def moved_start_calls(rig, state_here):
    """Move the voice from this device to the other one with this device's voice in `state_here`; returns the starts the other device got."""
    await voice_install(rig)
    await voice_rig_back_here(rig)
    await asyncio.sleep(0.5)                                  # (coming back starts it here; let that settle)
    await rig.c_engine.stop()
    rig.remotes._apply_report(rig.remote, await fresh_report(rig))
    rig.g_engine.state = state_here
    calls = count_starts(rig.c_engine)
    d = (await rig.client.post("/config/voice/location", json={"pc": VPC})).json()
    await asyncio.sleep(0.5)
    return d, calls


async def voice_rig_back_here(rig):
    await rig.client.post("/config/voice/location", json={"pc": "this"})


async def test_a_running_voice_moved_to_another_device_is_started_there_once(voice_rig):
    d, calls = await moved_start_calls(voice_rig, "ready")
    assert d["location"] == VPC and len(calls) == 1
    assert await until(lambda: voice_rig.c_engine.state == "ready", 30)


async def test_a_stopped_voice_moved_to_another_device_stays_stopped(voice_rig):
    d, calls = await moved_start_calls(voice_rig, "stopped")
    assert d["location"] == VPC and calls == [] and voice_rig.c_engine.state != "ready"


async def test_a_running_voice_moved_to_a_device_without_it_starts_nothing(voice_rig):
    calls = count_starts(voice_rig.c_engine)
    voice_rig.g_engine.state = "ready"
    d = (await voice_rig.client.post("/config/voice/location", json={"pc": VPC})).json()
    await asyncio.sleep(0.3)
    assert d["location"] == VPC and calls == [], "not installed there: the setup flow, no start"


async def test_a_start_that_fails_on_the_other_device_keeps_the_move(voice_rig):
    await voice_install(voice_rig)
    await voice_rig_back_here(voice_rig)
    voice_rig.g_engine.state = "ready"

    async def failing(*a, **k):
        raise RuntimeError("not enough graphics memory")
    voice_rig.c_engine.start = failing
    d = (await voice_rig.client.post("/config/voice/location", json={"pc": VPC})).json()
    await asyncio.sleep(0.3)
    assert d["location"] == VPC and (await voice_rig.client.get("/config/voice/location")).json()["location"] == VPC


# ---- moving the voice off another device stops it there, once the new one speaks (2026-12-08) ----
async def on_the_other_device(rig):
    """The voice is on the other device and running there; this device's voice is stopped."""
    await voice_install(rig)
    await rig.client.post("/config/voice/location", json={"pc": VPC})
    rig.remotes._apply_report(rig.remote, await fresh_report(rig))
    assert rig.c_engine.state == "ready"


async def look(rig):
    rig.remotes._apply_report(rig.remote, await fresh_report(rig))
    await rig.handles.backups.stop_left()
    await asyncio.sleep(0.5)


async def test_moving_off_another_device_stops_it_only_once_the_new_one_speaks(voice_rig):
    await on_the_other_device(voice_rig)
    await voice_rig.client.post("/config/voice/location", json={"pc": "this"})
    voice_rig.g_engine.state = "error"                    # the move failed here
    await look(voice_rig)
    assert voice_rig.c_engine.state == "ready", "the old one is left running"
    voice_rig.g_engine.state = "ready"
    await look(voice_rig)
    assert await until(lambda: voice_rig.c_engine.state == "stopped", 30)


@pytest.mark.parametrize("why", ["backup", "npc"])
async def test_the_device_left_keeps_running_as_a_backup_or_the_npc_voice_maker(voice_rig, why):
    await on_the_other_device(voice_rig)
    if why == "npc":
        voice_rig.handles.backups.npc_maker = lambda: VPC
    await voice_rig.client.post("/config/voice/location", json={"pc": "this"})
    if why == "backup":
        voice_rig.store["voice_backups"] = [VPC]
    voice_rig.g_engine.state = "ready"
    await look(voice_rig)
    assert voice_rig.c_engine.state == "ready" and not voice_rig.handles.backups.left
