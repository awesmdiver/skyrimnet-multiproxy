"""Every start of Antigravity (`agy`) asks it not to run its background updater, which flashes a console window (public issue #37). A stand-in for `agy`: nothing real is run."""
import ast
import inspect
import os
import subprocess
from types import SimpleNamespace

import pytest

import multiproxy

pytestmark = pytest.mark.asyncio


async def test_the_answering_start_and_the_model_list_carry_the_variable(monkeypatch, tmp_path):
    monkeypatch.delenv("AGY_CLI_DISABLE_AUTO_UPDATE", raising=False)
    monkeypatch.setattr(multiproxy, "_agy_path", lambda: "/fake/agy")
    started = {}

    async def answering(*args, **kwargs):
        started["answer"] = kwargs.get("env")
        raise OSError("stand-in: nothing is started")

    def listing(cmd, **kwargs):
        started["models"] = kwargs.get("env")
        return SimpleNamespace(returncode=0, stdout=b"slug\tName\n")

    monkeypatch.setattr(multiproxy.hidden_process, "create_subprocess_exec", answering)
    monkeypatch.setattr(multiproxy.hidden_process, "run", listing)
    monkeypatch.setattr(multiproxy, "_agy_models_cache", (0.0, None))
    with pytest.raises(OSError):
        async for _ in multiproxy._stream_agy_events("hi", "stand-in", "rid", str(tmp_path)):
            pass
    assert await multiproxy._look_agy_models() == [("slug", "Name")]
    for which in ("answer", "models"):
        assert started[which]["AGY_CLI_DISABLE_AUTO_UPDATE"] == "true", which
        assert started[which].get("PATH") == os.environ.get("PATH"), which          # (the rest of the environment goes along)
    assert "AGY_CLI_DISABLE_AUTO_UPDATE" not in os.environ          # (never set on MultiProxy itself, let alone in Windows)


async def test_no_start_of_agy_can_leave_it_out():
    starts = []
    for node in ast.walk(ast.parse(inspect.getsource(multiproxy))):
        if not isinstance(node, ast.Call):
            continue
        args = [a for arg in node.args for a in (arg.elts if isinstance(arg, ast.List) else [arg])]
        if any(isinstance(a, ast.Call) and getattr(a.func, "id", "") == "_agy_path" for a in args):
            starts.append({k.arg: ast.unparse(k.value) for k in node.keywords}.get("env"))
    assert starts == ["_agy_env()"] * len(starts) and len(starts) >= 2
