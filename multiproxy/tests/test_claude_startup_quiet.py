"""The start-up Claude warm-up and its warnings only happen when Claude is actually in use (a saved route names it)."""
import logging

import pytest


class _FakeRunner:
    async def cleanup(self):
        pass


async def _run_start(proxy_module, monkeypatch, routes, caplog):
    calls = {"ready": 0, "models": 0}

    async def _fake_interceptor():
        return _FakeRunner()

    async def _fail(*a, **k):
        calls["ready"] += 1
        raise RuntimeError("Claude CLI is not installed (or not on PATH)")

    async def _fail_models(*a, **k):
        calls["models"] += 1
        raise RuntimeError("no list")

    monkeypatch.setattr(proxy_module, "start_interceptor", _fake_interceptor)
    monkeypatch.setattr(proxy_module.auth, "ensure_ready", _fail)
    monkeypatch.setattr(proxy_module, "_fetch_claude_models", _fail_models)
    monkeypatch.setattr(proxy_module, "_routing_settings", lambda: {"routes": routes})
    with caplog.at_level(logging.DEBUG):
        async with proxy_module.lifespan(proxy_module.app):
            pass
    return calls


@pytest.mark.asyncio
async def test_no_claude_anywhere_is_silent_and_skips_the_warm_up(proxy_module, monkeypatch, caplog):
    calls = await _run_start(proxy_module, monkeypatch, {"dialogue": {"ais": ["ollama/llama3"], "how": "order"}}, caplog)
    assert calls == {"ready": 0, "models": 0}
    text = caplog.text
    assert "Claude auth" not in text and "Claude is set up" not in text and "model list at startup" not in text


@pytest.mark.asyncio
async def test_claude_in_a_route_warns_in_one_plain_line(proxy_module, monkeypatch, caplog):
    calls = await _run_start(proxy_module, monkeypatch, {"dialogue": {"ais": ["claude-sonnet-5-5"], "how": "order"}}, caplog)
    assert calls["ready"] == 1
    assert ("Claude is set up but not ready: Claude CLI is not installed (or not on PATH). "
            "Requests that use Claude will fail until it is fixed.") in caplog.text
    assert "auth" not in caplog.text.split("Claude is set up")[1].split("\n")[0]
