"""A chat engine can't see our other engines' graphics memory (Windows, NVIDIA), so "memory to keep free" adds what they hold.

No engine is started, no model is loaded and no card is read: the programs, the card and the memory counter are all stand-ins.
"""
import asyncio
import json
import logging
from pathlib import Path
from types import SimpleNamespace

import pytest

import decision_engine
import gpu_choice
import gpu_counters
import local_engine_settings as eset
import local_models as lm
import stt_local
import voice_engine

log = logging.getLogger("test")
CARD = lm.GpuInfo("RTX 5090", 32607, "nvidia", luid=7)
BASE = 20000 + 1024                                        # Skyrim's highest (below) plus the margin


def running(pid, state="running"):
    return lm.Server(f"m{pid}", state=state, proc=SimpleNamespace(pid=pid, returncode=None))


@pytest.fixture
def svc(tmp_path, monkeypatch):
    store = {"gpu_monitor": {"skyrimPeakMb": 20000}}
    monkeypatch.setattr(lm, "_platform", lambda: "win32")
    s = lm.LocalModels(lambda: json.loads(json.dumps(store)), lambda d: (store.clear(), store.update(d)), log, str(tmp_path / "pids.json"),
                       gpu_detector=lambda: CARD, cards_fn=lambda: [gpu_choice.Card("GPU-a", "RTX 5090", 32607, "nvidia")])
    s.store = store
    s.engine_settings.save("local", {"layers": "auto"}, None, lm.LLAMA_CPP_BUILD)
    s._spelling_known = lambda exe: True                   # the pinned build, so the command carries --fit-target
    s.held = {}                                            # pid -> MB, what the counter says
    s._engine_memory = lambda pids, luid: {p: s.held[p] for p in pids if p in s.held}
    return s


def neighbour(pid, estimate=3000, loading=False, card=None):
    return lambda: [{"name": "other", "pid": pid, "loading": loading, "card": card, "estimate": lambda: estimate}]


def target(s, model="new"):
    cmd = s.launch_plan(Path("e.exe"), lm.Installed(model, "New", False, Path("m.gguf"), None, 1), 1, True).cmd
    return int(cmd[cmd.index("--fit-target") + 1])


class TestTheAmount:
    def test_nothing_else_running(self, svc):
        assert svc.others_on_card("new") is None and target(svc) == BASE

    def test_one_other_engine_is_added_as_measured(self, svc):
        svc.servers["a"] = running(1)
        svc.held = {1: 3500}
        assert svc.others_on_card("new") == {"mb": 3500, "cardMb": 32607, "measuredMb": 3500, "estimatedMb": 0}
        assert target(svc) == BASE + 3500

    def test_two_engines_a_chat_model_and_another(self, svc):
        svc.servers["a"] = running(1)
        svc.neighbours.append(neighbour(2))
        svc.held = {1: 3500, 2: 2800}
        assert target(svc) == BASE + 3500 + 2800

    def test_one_program_is_never_counted_twice(self, svc):
        svc.servers["a"] = running(1)
        svc.neighbours += [neighbour(1), neighbour(2), neighbour(2)]
        svc.held = {1: 1000, 2: 500}
        assert svc.others_on_card("new")["mb"] == 1500

    def test_a_restart_never_counts_the_engine_being_restarted(self, svc):
        svc.servers["a"], svc.servers["b"] = running(1), running(2)
        svc.held = {1: 3500, 2: 2000}
        assert svc.others_on_card("a")["mb"] == 2000 and svc.others_on_card("b")["mb"] == 3500

    def test_a_stopped_engine_is_not_counted(self, svc):
        svc.servers["a"] = lm.Server("a", state="stopped", proc=SimpleNamespace(pid=1, returncode=0))
        svc.held = {1: 3500}
        assert svc.others_on_card("new") is None


class TestEstimates:
    def test_only_for_an_engine_that_cannot_be_read(self, svc):
        svc.neighbours += [neighbour(1, estimate=9000), neighbour(2, estimate=2400)]
        svc.held = {1: 1000}
        assert svc.others_on_card("new") == {"mb": 3400, "cardMb": 32607, "measuredMb": 1000, "estimatedMb": 2400}

    def test_no_counters_at_all(self, svc):
        svc.neighbours.append(neighbour(1, estimate=2400))
        svc._engine_memory = lambda pids, luid: None
        assert svc.others_on_card("new")["estimatedMb"] == 2400

    def test_an_engine_still_loading_takes_the_higher_figure(self, svc):
        svc.neighbours.append(neighbour(1, estimate=3000, loading=True))
        svc.held = {1: 200}
        assert svc.others_on_card("new")["estimatedMb"] == 3000
        svc.held = {1: 4000}
        assert svc.others_on_card("new")["measuredMb"] == 4000

    def test_a_chat_engine_estimate_with_nothing_on_the_card_is_nothing(self, svc, monkeypatch):
        monkeypatch.setattr(svc, "installed", lambda: [lm.Installed("a", "A", False, Path("a.gguf"), None, 1)])
        srv = running(1)
        srv.started = {"layers": {"onCard": 0}}
        assert svc._chat_estimate_mb("a", srv) == 0


class TestWhereNothingChanges:
    @pytest.fixture(autouse=True)
    def one_engine(self, svc):
        svc.neighbours.append(neighbour(1))
        svc.held = {1: 3000}

    @pytest.mark.parametrize("system", ["linux", "darwin"])
    def test_not_windows(self, svc, monkeypatch, system):
        monkeypatch.setattr(lm, "_platform", lambda: system)
        assert svc.others_on_card("new") is None and target(svc) == BASE

    @pytest.mark.parametrize("vendor", ["amd", "intel", "other"])
    def test_not_nvidia(self, svc, vendor):
        svc._gpu_detector = lambda: lm.GpuInfo("Card", 16000, vendor)
        assert svc.others_on_card("new") is None

    def test_the_processor_only_engine(self, svc):
        svc._update(engine={"kind": "cpu", "build": lm.LLAMA_CPP_BUILD})
        assert svc.others_on_card("new") is None

    @pytest.mark.parametrize("layers", ["all", "none", 20])
    def test_layers_that_are_not_automatic_read_nothing(self, svc, layers):
        svc._engine_memory = lambda *a: pytest.fail("the card was read")
        assert svc.others_on_card("new", {"layers": layers}) is None

    def test_two_nvidia_cards_with_no_choice(self, svc):
        svc._cards_fn = lambda: [gpu_choice.Card("GPU-a", "A", 24000, "nvidia"), gpu_choice.Card("GPU-b", "B", 12000, "nvidia")]
        assert svc.others_on_card("new") is None

    def test_a_failure_while_reading_leaves_today_s_number(self, svc):
        svc._engine_memory = lambda pids, luid: 1 / 0
        assert target(svc) == BASE


class TestTheCap:
    def test_adding_stops_at_the_card_less_the_room(self):
        others = {"mb": 20000, "cardMb": 32607}
        assert eset.add_our_engines(BASE, others) == 32607 - eset.ENGINE_ROOM_MB

    def test_a_number_already_above_it_is_never_lowered(self):
        assert eset.add_our_engines(7000, {"mb": 3000, "cardMb": 8192}) == 7000

    def test_a_number_the_player_set_gets_them_too_and_so_does_a_device_with_no_game(self):
        others = {"mb": 3000, "cardMb": 32607}
        assert eset.resolve_fit_target_mb({"fitTargetMb": 2500}, has_game=True, skyrim_peak_mb=9000, card_mb=32607, others=others) == (5500, "yours")
        assert eset.resolve_fit_target_mb({}, has_game=False, skyrim_peak_mb=None, card_mb=32607, others=others)[0] == 1024 + 3000


class TestAStart:
    def test_a_start_reads_once_puts_it_in_the_command_and_says_so(self, svc, tmp_path, monkeypatch, caplog):
        svc.set_folder(str(tmp_path / "models"))
        svc.servers["a"] = running(1)
        reads = []
        svc._engine_memory = lambda pids, luid: reads.append(pids) or {1: 3500}
        seen = {}

        async def no_launch(*cmd, **kw):
            seen["cmd"] = list(cmd)
            raise OSError("not started in a test")
        monkeypatch.setattr(lm.hidden_process, "create_subprocess_exec", no_launch)
        monkeypatch.setattr(svc, "_verify_catalog_files", lambda model: asyncio.sleep(0, ""))
        monkeypatch.setattr(svc, "_revalidate_settings", lambda exe: None)
        monkeypatch.setattr(svc, "engine_build_label", lambda exe=None: lm.LLAMA_CPP_BUILD)
        s = svc._server("new")
        s.state = "starting"
        with caplog.at_level(logging.INFO):
            asyncio.run(svc._launch(s, lm.Installed("new", "New", False, Path("m.gguf"), None, 1), tmp_path / "llama-server.exe"))
        assert seen["cmd"][seen["cmd"].index("--fit-target") + 1] == str(BASE + 3500) and len(reads) == 1
        assert (f"Local model local/new: MultiProxy's other engines hold 3,500 MB of graphics memory (measured). Memory to keep free for this start: {BASE + 3500:,} MB."
                in caplog.text)


class TestTheCounter:
    def snapshot(self, monkeypatch, procs):
        snap = gpu_counters.Snapshot(procs={luid: {pid: gpu_counters.ProcGpu(dedicated=mb * gpu_counters.MIB, every=mb * gpu_counters.MIB) for pid, mb in p.items()}
                                            for luid, p in procs.items()},
                                     adapters={luid: {"dedicated": 30000 * gpu_counters.MIB, "shared": None} for luid in procs})
        monkeypatch.setattr(gpu_counters, "read_snapshot", lambda: snap)

    def test_this_card_another_card_and_unlisted(self, monkeypatch):
        self.snapshot(monkeypatch, {7: {1: 3000}, 8: {2: 4000}})
        assert gpu_counters.engines_mb([1, 2, 3], 7) == {1: 3000, 2: 0}

    def test_unreadable(self, monkeypatch):
        monkeypatch.setattr(gpu_counters, "read_snapshot", lambda: None)
        assert gpu_counters.engines_mb([1], 7) is None


class TestWhatEachEngineReports:
    alive = SimpleNamespace(pid=5, poll=lambda: None)

    def test_the_decision_engine_only_on_the_card(self):
        e = SimpleNamespace(proc=self.alive, run_on="gpu", state="ready", loaded_model=None, models={}, _choice=lambda: None,
                            spec=lambda key: SimpleNamespace(graphics_bytes=3 * 1024 ** 3))
        got = decision_engine.DecisionEngine.on_card(e)
        assert got[0]["pid"] == 5 and got[0]["estimate"]() == 3072 and not got[0]["loading"]
        e.run_on = "cpu"
        assert decision_engine.DecisionEngine.on_card(e) == []

    def test_the_voice_on_the_card_and_not_on_the_processor(self):
        build = SimpleNamespace(backend="cuda")
        vm = SimpleNamespace(vram_bytes=5 * 1024 ** 3, vram_vulkan_bytes=6 * 1024 ** 3, take=lambda key: None)
        e = SimpleNamespace(proc=self.alive, state="ready", second=SimpleNamespace(), builds={"b": build}, _read_state=lambda: {"build": "b"},
                            catalog={"v": vm}, model_key="v", take_key=None, _choice=lambda: None)
        got = voice_engine.VoiceEngine.on_card(e)
        assert [g["pid"] for g in got] == [5] and got[0]["estimate"]() == 5120
        build.backend = "cpu"
        assert voice_engine.VoiceEngine.on_card(e) == []

    def test_speech_to_text(self):
        e = SimpleNamespace(proc=self.alive, running_key="moonshine", backend="cuda", state="ready")
        assert stt_local.LocalStt.on_card(e)[0]["estimate"]() == int(0.7 * 1024)
        e.backend = "cpu"
        assert stt_local.LocalStt.on_card(e) == []
