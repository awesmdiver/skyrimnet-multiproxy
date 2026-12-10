"""Too many local models: every one is stopped, nothing loads by itself again, and the dashboard says so once. Stand-in engines, faked memory readings."""
import asyncio
import json
from types import SimpleNamespace

import pytest

import gpu_guard as gg
from test_local_models import _install_fake_engine, _install_fake_model, log, store, svc  # noqa: F401  (a real LocalModels with a fake engine)

GB = 1024


class Rig:
    """The watch over a fake LocalModels: `servers` as it reads them, faked card and system memory, a hand-moved clock."""

    def __init__(self, models=2, free=20 * GB, ram_free=40 * GB, size=8 * GB, game=False):
        self.t, self.free, self.ram_free, self.game, self.stopped, self.killed = 1000.0, free, ram_free, game, [], []
        self.servers = {f"m{i}": SimpleNamespace(state="running", loaded_at=999.0, proc=SimpleNamespace(pid=10 + i, returncode=None), stopping=False) for i in range(models)}
        local = SimpleNamespace(servers=self.servers, installed=lambda: [SimpleNamespace(id=i, name=i, size=size * 1024 * 1024) for i in self.servers],
                                _cfg=lambda: {}, overload_stop=self._stop, hold_now=False)
        self.local = local
        self.watch = gg.OverloadWatch(local, lambda: [(32 * GB - self.free, 32 * GB)], lambda: {"total_mb": 64 * GB, "used_mb": 64 * GB - self.ram_free}, log,
                                      game_running=lambda: self.game, kill=self.killed.append, clock=lambda: self.t)

    async def _stop(self):
        names = list(self.servers)
        for s in self.servers.values():
            s.state = "stopped"
        self.stopped.append(names)
        return names

    def look(self, seconds):
        first = self.watch.check()
        self.t += seconds
        return first or self.watch.check()


def test_a_full_card_with_two_models_still_loading_is_overload():
    r = Rig(free=500)
    assert r.look(3) == "", "not at the first low reading"
    assert "graphics memory" in r.look(3)


def test_one_model_filling_the_card_and_models_long_loaded_are_the_ordinary_case():
    assert Rig(models=1, free=500).look(10) == ""
    r = Rig(free=500, game=True)
    r.t += 600                                          # both loaded long ago: now it is the game that wants room (the guard's pause, with its restart)
    assert r.look(10) == "" and r.watch.too_many() is False


def test_without_the_game_the_engines_own_margin_is_not_overload():
    assert Rig(free=1000).look(10) == ""
    assert "graphics memory" in Rig(free=1000, game=True).look(10)


def test_system_memory_running_out_is_overload_with_one_model():
    r = Rig(models=1, ram_free=900)
    assert r.look(5) == "" and "system memory" in r.look(6)


def test_a_server_that_cannot_answer_ends_the_engines_and_then_stops_them_all():
    async def go():
        r = Rig()
        r.servers["m1"].state = "starting"
        assert r.watch.busy_check(5) is False
        assert r.watch.busy_check(20) is True and r.killed == [10, 11] and r.local.hold_now is True
        await r.watch.step()
        assert r.stopped == [["m0", "m1"]]
    asyncio.run(go())


def test_a_start_that_cannot_fit_counts_what_is_still_loading():
    async def go():
        r = Rig(free=20 * GB)
        assert await r.watch.cannot_fit("m0") is False
        r.servers["m1"].state = "starting"              # 8 GB + room still to be taken
        r.free = 15 * GB
        assert await r.watch.cannot_fit("m0") is True
        r.free = 2 * GB
        r.servers["m1"].state = "stopped"
        assert await r.watch.cannot_fit("m0") is True
    asyncio.run(go())


@pytest.mark.asyncio
async def test_overload_stops_everything_and_only_a_persons_start_loads_again(svc, tmp_path, store):
    _install_fake_engine(svc, tmp_path)
    _install_fake_model(svc)
    f = tmp_path / "second.gguf"
    f.write_bytes(b"x")
    svc.add_custom(str(f))
    try:
        for mid in ("tiny-model", "second"):
            s = await svc.start(mid, by_player=True)
            await asyncio.wait_for(s.ready.wait(), 20)
        names = await svc.overload_stop()
        assert sorted(names) == ["Tiny Model", "second"] and svc.overload_notice()["models"] == names
        assert {svc.state_of(i)[0] for i in ("tiny-model", "second")} == {"stopped"} and svc.started() == []
        svc.servers.clear()
        await svc.start_all()
        assert (await svc.start("second")).state == "stopped", "a request or the guard loads nothing"
        s = await svc.start("tiny-model", by_player=True)
        await asyncio.wait_for(s.ready.wait(), 20)
        assert s.state == "running" and not svc.held_after_overload() and svc.started() == ["tiny-model"]
        assert (await svc.start("second")).state == "stopped", "the other one stopped stays off"
    finally:
        await svc.stop_all()


@pytest.mark.asyncio
async def test_a_persons_start_that_cannot_fit_is_refused_before_loading(svc, tmp_path):
    _install_fake_engine(svc, tmp_path)
    _install_fake_model(svc)

    async def never(mid):
        return True
    svc.fit_gate = never
    s = await svc.start("tiny-model", by_player=True)
    assert s.state == "stopped" and s.proc is None and svc.started() == []
    assert svc.overload_notice()["models"] == ["Tiny Model"] and svc.overload_notice()["refused"] is True


def test_the_popup_comes_with_the_check_in_until_ok_is_pressed(proxy_module, test_client):
    proxy_module.local_svc._note_overload(["Gemma 4 12B"])
    shown = test_client.get("/alive").json()["overload"]
    assert shown["models"] == ["Gemma 4 12B"]
    assert test_client.post("/config/overload/seen", json={"marks": shown["marks"]}).status_code == 200
    assert "overload" not in test_client.get("/alive").json()


def test_a_refused_start_has_its_own_popup_and_a_stop_is_shown_first(proxy_module, test_client, monkeypatch):
    older = SimpleNamespace(id="old", label="OLD", report={"overload": {"id": "7", "models": ["Gemma"]}})          # a Courier from before "refused"
    msi = SimpleNamespace(id="msi", label="MSI", report={"overload": {"id": "8", "models": ["Orthia"], "refused": True}})
    monkeypatch.setattr(proxy_module.remote_svc, "all", lambda: [older, msi])
    proxy_module.local_svc._note_overload(["Gemma 4 12B"], refused=True)
    first = test_client.get("/alive").json()["overload"]
    assert first["models"] == ["Gemma (OLD)"] and "refused" not in first and list(first["marks"]) == ["old"]
    test_client.post("/config/overload/seen", json={"marks": first["marks"]})
    second = test_client.get("/alive").json()["overload"]
    assert second["refused"] is True and second["models"] == ["Gemma 4 12B", "Orthia (MSI)"]
    test_client.post("/config/overload/seen", json={"marks": second["marks"]})
    assert "overload" not in test_client.get("/alive").json()


def test_the_skyrim_guard_hands_over_instead_of_pausing_when_models_are_piling_up(tmp_path):
    async def go():
        r = Rig(free=500, game=True)
        guard = gg.GraphicsGuard(SimpleNamespace(guard_stops={}, guard_repeat=set()), None, game_running=lambda: True, enabled=lambda: True, events_path=str(tmp_path / "e"), log=log)
        guard.overload = r.watch
        assert await guard._trip(["m0"], 500, 32 * GB) == []
        assert r.stopped == [["m0", "m1"]] and guard.local.guard_stops == {}, "all of them, and no restart"
    asyncio.run(go())
