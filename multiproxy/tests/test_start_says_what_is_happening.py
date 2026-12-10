"""A start on another device is answered as soon as it is starting (Courier 51), every step then reaches the main device by itself, and Quick Test says which step it is on.

Real Couriers on spare 127.0.0.1 ports with fake engines (the voice and decision rigs), held at a chosen step so "still loading" can be looked at; the page half runs in Node."""
import asyncio
import json
import subprocess
import tempfile

import pytest

import quicktest_voice_ui as qvu
from tests.test_decision_courier import installed_rig as installed_decisions, rig as decision_rig  # noqa: F401
from tests.test_quick_test_voice import NODE, SPEAK_PAGE
from tests.test_voice_courier import PC, installed_rig as installed_voice, rig as voice_rig, until  # noqa: F401


def hold(monkeypatch, engine, name, then=None):
    """The engine's `name` step waits until the gate opens, then does `then` (default: what it always does)."""
    gate, real = asyncio.Event(), getattr(engine, name)

    async def held(*args, **kwargs):
        await gate.wait()
        return await (then or real)(*args, **kwargs)
    monkeypatch.setattr(engine, name, held)
    return gate


def told(rig, thing):
    """The state the main device has been told about (nothing here asks the other device)."""
    return ((rig.remote.report or {}).get(thing) or {}).get("state")


@pytest.mark.asyncio
async def test_a_voice_start_is_answered_while_it_is_still_loading_and_each_step_is_told(voice_rig, monkeypatch):
    rig = voice_rig
    await installed_voice(rig)
    await rig.client.post("/config/voice/pc/stop", json={"id": PC})
    loading = hold(monkeypatch, rig.c_engine, "_wait_healthy")
    warming = hold(monkeypatch, rig.c_engine, "_speak")
    r = await asyncio.wait_for(rig.client.post("/config/voice/pc/start", json={"id": PC}), 10)
    assert r.status_code == 200 and r.json()["state"] == "starting", r.text
    assert told(rig, "voice") == "starting"
    loading.set()
    assert await until(lambda: told(rig, "voice") == "getting_ready", 4), "told by itself, over the live connection"
    warming.set()
    assert await until(lambda: told(rig, "voice") == "ready", 4)


@pytest.mark.asyncio
async def test_a_voice_start_that_breaks_after_the_answer_says_why_and_never_stays_starting(voice_rig, monkeypatch):
    rig = voice_rig
    await installed_voice(rig)
    await rig.client.post("/config/voice/pc/stop", json={"id": PC})

    async def breaks():
        raise RuntimeError("boom")
    loading = hold(monkeypatch, rig.c_engine, "_wait_healthy", breaks)
    assert (await asyncio.wait_for(rig.client.post("/config/voice/pc/start", json={"id": PC}), 10)).json()["state"] == "starting"
    loading.set()
    assert await until(lambda: told(rig, "voice") == "error", 4)
    assert (rig.remote.report["voice"]["detail"]).startswith("Voice couldn't start · ") and "RuntimeError" in rig.remote.report["voice"]["detail"]


@pytest.mark.asyncio
async def test_a_refused_voice_start_is_still_refused_with_its_reason(voice_rig):
    r = await voice_rig.client.post("/config/voice/pc/start", json={"id": PC})
    assert r.status_code == 409 and r.json()["detail"].startswith("Voice not installed · "), r.text


@pytest.mark.asyncio
async def test_a_start_without_answer_now_waits_for_the_end_as_before(voice_rig, monkeypatch):
    """An older main device, and the automatic starts (they act on how it ended)."""
    rig = voice_rig
    await installed_voice(rig)
    await rig.client.post("/config/voice/pc/stop", json={"id": PC})
    loading = hold(monkeypatch, rig.c_engine, "_wait_healthy")
    asked = asyncio.ensure_future(rig.handles.remote.act(PC, "start", {}))
    assert await until(lambda: told(rig, "voice") == "starting", 4), "the steps are told while it waits, too"
    assert not asked.done()
    loading.set()
    assert (await asyncio.wait_for(asked, 20))["state"] == "ready"


@pytest.mark.asyncio
async def test_a_decision_model_start_and_restart_are_answered_while_still_loading(decision_rig, monkeypatch):
    rig = decision_rig
    await installed_decisions(rig)
    await rig.client.post("/config/decisions/stop", json={"pc": PC})
    for action in ("start", "restart"):
        with monkeypatch.context() as m:
            loading = hold(m, rig.c_engine, "_wait_healthy")
            r = await asyncio.wait_for(rig.client.post(f"/config/decisions/{action}", json={"pc": PC}), 10)
            assert r.status_code == 200, r.text
            assert told(rig, "decisions") == "starting"
            loading.set()
            assert await until(lambda: told(rig, "decisions") == "ready", 8), action


# ---- the page: Start voice says what is really happening -----------------------------------------------------------------------------------
PAGE = SPEAK_PAGE.split("async function run(name, setup) {")[0] + r"""
const seen = () => [v.state, v.waitSaid ? v.waitSaid.textContent : '', v.waitCount ? v.waitCount.textContent : ''];
let v = null, answer = null;
global.fetch = (f => async (url, o) => url === '/start' ? answer() : f(url, o))(global.fetch);
const press = how => {
  qtSpeaking = null; speak = okSpeak; answer = how;
  qtVoiceOpts = { setUp: true, ready: false, state: 'stopped', canStart: true, start: { path: '/start', body: {} } };
  opts = qtVoiceOpts;
  v = { reply: 'Hello there.', who: '', fold: mk('div'), top: mk('div'), ask: { text: 'Hello there.' }, state: 'stopped' };
  qtSpoken.push(v);
  qtStartVoice(v);
};
const now = o => { opts = Object.assign({ setUp: true, ready: false, starting: false, canStart: false, voices: [{ id: 'a', label: 'A' }] }, o); };
const never = () => new Promise(() => {});
const fine = async () => ({ ok: true, json: async () => ({}) });
(async () => {
  const out = {};
  press(never);
  out.click = seen();                                   // before anything has answered
  v.waitFrom -= 42000;
  await sleep2(400);
  out.counted = seen();
  const spinner = v.waitSaid;
  now({ starting: true, state: 'getting_ready' });
  await sleep2(1200);
  out.getting = seen();
  out.inPlace = v.waitSaid === spinner;                 // the line is changed, not drawn again
  speak = () => never();
  now({ ready: true, state: 'ready' });
  await sleep2(1200);
  out.ready = seen();
  press(fine);
  now({ state: 'error', detail: 'Voice test failed · It broke.' });
  await sleep2(1300);
  out.failed = [v.state, v.warn, v.waitSaid];
  press(never);                                         // the device goes away and never answers the start
  now({ state: 'unreachable', detail: "Can't reach `msi` · It may be asleep." });
  await sleep2(3600);
  out.gone = [v.state, v.warn];
  press(async () => ({ ok: false, json: async () => ({ detail: 'Voice not installed · Not yet.' }) }));
  await sleep2(1300);
  out.refused = [v.state, v.warn];
  console.log(JSON.stringify(out));
  process.exit(0);
})();
"""


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_start_voice_says_starting_then_getting_ready_then_preparing_with_the_time_waited():
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(qvu.JS + PAGE)
    out = json.loads(subprocess.run([NODE, f.name], capture_output=True, text=True, encoding="utf-8", check=True, timeout=60).stdout)
    assert out["click"] == ["preparing", "Starting voice...", "0:00"]
    assert out["counted"] == ["preparing", "Starting voice...", "0:42"]
    assert out["getting"][:2] == ["preparing", "Getting the voice ready..."] and out["getting"][2] >= "0:43" and out["inPlace"] is True
    assert out["ready"] == ["preparing", "Preparing voice...", ""], "the voice is up and the line is being made: no count"
    assert out["failed"] == ["stopped", "Voice test failed · It broke.", None], "no spinner left behind"
    assert out["gone"] == ["stopped", "Can't reach `msi` · It may be asleep."]
    assert out["refused"] == ["stopped", "Voice not installed · Not yet."]
