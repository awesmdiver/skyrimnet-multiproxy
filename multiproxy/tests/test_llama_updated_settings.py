"""The player's engine settings still apply after Update llama.cpp (2026-12-07).

An engine MultiProxy downloaded gets every setting however new it is; one that refuses a setting still starts, on the basic command, and says so; a llama-server the player
named keeps the careful behaviour. Stand-ins only: the "engine" is a small script that refuses a flag the way llama.cpp does.
"""
import asyncio
import sys

import pytest

import local_engine_settings as eset
import local_models as lm
from tests.test_local_models import FAKE_SERVER, _install_fake_engine, _install_fake_model, as_windows, store, svc    # noqa: F401  (fixtures)

NEWER = f"b{int(lm.LLAMA_CPP_BUILD.lstrip('b')) + 523}"
SETTINGS = {"layers": "none", "cacheType": "q8_0", "extraArgs": ["--threads", "8"], "preset": "custom"}


def _engine(svc, tmp_path, build=NEWER, settings=SETTINGS, kind="vulkan"):
    """A downloaded engine of `build` with saved settings. -> the engine file."""
    _install_fake_engine(svc, tmp_path, kind)
    _install_fake_model(svc)
    (svc.folder / "engine" / f"{lm.LLAMA_CPP_BUILD}-{kind}").rename(svc.folder / "engine" / f"{build}-{kind}")
    svc._update(engine={"kind": kind, "build": build})
    svc.engine_settings.save(svc.device_id, dict(settings), None, build)
    return svc.engine_exe()


def _refusing(svc, flag, says, code=1):
    """Use the real command, but the engine "refuses" it while `flag` is in it. -> the commands tried."""
    tried = []

    def builder(exe, model, port, gpu_engine):
        cmd = svc._default_command(exe, model, port, gpu_engine)
        tried.append(cmd)
        if flag in cmd:
            return [sys.executable, "-c", f"import sys; print({says!r}); sys.exit({code})", flag]
        return [sys.executable, FAKE_SERVER, "--port", str(port), "--mode", "ok"]
    svc._command_builder = builder
    return tried


async def _start(svc):
    s = await svc.start("tiny-model")
    await asyncio.wait_for(s.ready.wait(), 60)
    return s


async def _row(svc):
    return next(r for r in (await svc.snapshot())["installed"] if r["id"] == "tiny-model")


class TestWhichEngines:
    def test_a_newer_downloaded_build_gets_the_players_settings(self, svc, tmp_path, as_windows):
        exe = _engine(svc, tmp_path)
        model = svc.installed()[0]
        cmd = svc.launch_plan(exe, model, 5, True).cmd
        assert ["-ngl", "0"] == cmd[cmd.index("-ngl"):cmd.index("-ngl") + 2]
        assert "-ctk" in cmd and "-fa" in cmd and cmd[-2:] == ["--threads", "8"]
        assert svc.setup_of(model.id)[1].startswith("Custom ·") and svc.setup_facts_of(model, exe)["cacheType"] == "q8_0"
        before = eset.setup_fingerprint(*svc.engine_settings.effective(svc.device_id, model.id), NEWER)          # what the basic-command replies were saved under
        assert svc.setup_of(model.id)[0] != before

    def test_refused_flags_are_left_out_on_a_newer_build_too(self, svc, tmp_path, as_windows):
        bad = ["--api-key", "x", "--tools", "all", "--mcp_servers_json", "{}", "--host", "0.0.0.0", "-hf", "a/b", "--log-file", "c.log", "--threads", "8"]
        exe = _engine(svc, tmp_path, settings={"extraArgs": bad})
        assert svc._newer_download(exe)
        cmd = svc.launch_plan(exe, svc.installed()[0], 5, True).cmd
        assert not {"--api-key", "--tools", "--mcp_servers_json", "0.0.0.0", "-hf", "--log-file"} & set(cmd)
        assert cmd.count("--host") == 1 and cmd[cmd.index("--host") + 1] == "127.0.0.1" and cmd[-2:] == ["--threads", "8"]

    def test_a_newer_llama_server_the_player_named_keeps_the_careful_command(self, svc, tmp_path, as_windows):
        _engine(svc, tmp_path)
        own = tmp_path / "mine" / "llama-server.exe"
        own.parent.mkdir()
        own.write_bytes(b"x")
        svc._build_of[str(own)] = int(NEWER[1:])
        model = svc.installed()[0]
        assert not svc._spelling_known(own) and not svc._newer_download(own)
        cmd = svc.launch_plan(own, model, 5, True).cmd
        assert cmd[-2:] == ["-ngl", "999"] and "-ctk" not in cmd and "--threads" not in cmd
        # and what is written down says what runs, not what was saved
        assert svc.setup_of(model.id, own)[1].startswith("Basic settings ·")
        facts = svc.setup_facts_of(model, own)
        assert (facts["layers"], facts["cacheType"], facts["flashAttn"], facts["preset"]) == ("all", "f16", "auto", "basic")

    def test_a_second_device_counts_its_own_download_and_not_the_players_file(self, svc, tmp_path, store, as_windows, monkeypatch):
        import courier_adapters
        monkeypatch.setattr(courier_adapters.poll_cache, "cached_which", lambda name, *a, **k: None)
        _engine(svc, tmp_path)
        device = courier_adapters.CourierLocalModels(svc._load_cfg, svc._save_cfg, svc.log, str(tmp_path / "courier-pids.json"))
        assert device._spelling_known(device.engine_exe()) and device._newer_download(device.engine_exe())
        own = tmp_path / "llama-server.exe"
        own.write_bytes(b"x")
        cfg = svc._load_cfg()
        cfg["llama_server_path"] = str(own)
        svc._save_cfg(cfg)
        device._build_of[str(own)] = int(NEWER[1:])
        assert device.engine_exe() == own and not device._spelling_known(own)


@pytest.mark.asyncio
class TestRefusedSetting:
    async def test_the_model_still_starts_and_the_line_names_the_flag(self, svc, tmp_path, as_windows):
        _engine(svc, tmp_path)
        tried = _refusing(svc, "-ctk", "error: invalid argument: -ctk")
        s = await _start(svc)
        try:
            assert s.state == "running", s.message
            assert len(tried) == 2 and "-ctk" in tried[0] and "-ctk" not in tried[1] and tried[1][-2:] == ["-ngl", "999"]
            assert (await _row(svc))["engineNote"] == lm.LEFT_OUT_FLAG.format(flag="-ctk")
            assert s.setup_text.startswith("Basic settings ·") and s.setup_facts["cacheType"] == "f16" and not s.used_extras
            assert s.started["layers"]["mode"] == "all" and svc.current_setup("tiny-model")[0] == s.setup_fp
            assert svc.engine_settings.effective(svc.device_id, "tiny-model")[0]["cacheType"] == "q8_0", "the saved settings are kept"
        finally:
            await svc.stop("tiny-model")
        assert (await _row(svc))["engineNote"] == "", "a stopped model has nothing left out"

    async def test_with_no_flag_named_the_line_still_says_so(self, svc, tmp_path, as_windows):
        _engine(svc, tmp_path)
        _refusing(svc, "-ctk", "ggml_assert failed", code=3221226505)
        s = await _start(svc)
        try:
            assert s.state == "running" and s.basic_note == lm.LEFT_OUT
        finally:
            await svc.stop("tiny-model")

    async def test_out_of_graphics_memory_is_not_retried(self, svc, tmp_path, as_windows):
        _engine(svc, tmp_path)
        tried = _refusing(svc, "-ctk", "cudaMalloc failed: out of memory")
        s = await _start(svc)
        assert s.state == "failed" and len(tried) == 1 and "Out of graphics memory" in s.message

    async def test_the_pinned_build_is_not_retried(self, svc, tmp_path, as_windows):
        _install_fake_engine(svc, tmp_path, "vulkan")
        _install_fake_model(svc)
        svc.engine_settings.save(svc.device_id, dict(SETTINGS), None, lm.LLAMA_CPP_BUILD)
        tried = _refusing(svc, "-ctk", "error: invalid argument: -ctk")
        s = await _start(svc)
        assert s.state == "failed" and len(tried) == 1 and not s.basic_note

    async def test_a_second_refusal_ends_there_with_the_engines_reason(self, svc, tmp_path, as_windows):
        _engine(svc, tmp_path)
        tried = _refusing(svc, "--reasoning", "error: invalid argument: --reasoning")          # in the basic command too
        s = await _start(svc)
        assert s.state == "failed" and len(tried) == 2 and "--reasoning" in s.message and not s.basic_note
