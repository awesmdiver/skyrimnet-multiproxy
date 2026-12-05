"""The reserved model name `multiproxy` in SkyrimNet's Text-to-Speech: the voice chosen in Quick Switch answers; a hand-typed name still works as before; nothing chosen is a plain error."""
import pytest

import task_choices as tc
import voice_service as vs
from tests.test_voice_service import env, engine_requests  # noqa: F401  (the fixture and a helper)
from tests.test_task_choices import Rig


def say(env, model):
    return env.client.post("/v1/audio/speech", json={"model": model, "input": "Hello there."})


@pytest.mark.asyncio
async def test_multiproxy_is_answered_by_the_chosen_voice_and_the_row_says_managed_here(env):
    r = await say(env, "multiproxy")
    assert r.status_code == 200 and r.content[:4] == b"RIFF"
    assert tc.SEEN.get("voice")["model"] == "multiproxy" and env.service.asked_other is None, "no 'SkyrimNet's Model is not the running voice' note for the reserved name"
    assert not any("multiproxy" in str(x).lower() and "isn't" in str(x) for x in env.logs)


@pytest.mark.asyncio
async def test_with_no_voice_chosen_it_is_a_plain_error_not_a_crash_or_a_silent_pick(env, monkeypatch):
    monkeypatch.setattr(vs, "quick_switch_in_use", lambda: True)          # (a Quick Switch user; without Quick Switch the running voice answers)
    env.engine._write_state(active=None)
    before = len(engine_requests(env))
    r = await say(env, "MultiProxy")
    assert r.status_code == 400 and r.json()["error"]["message"] == "Voice needed · Choose a voice for this in Quick Switch." == vs.NO_VOICE_CHOSEN
    assert len(engine_requests(env)) == before, "nothing was sent to the engine"


@pytest.mark.asyncio
async def test_a_hand_typed_name_still_works_and_another_voices_name_is_still_refused(env):
    assert (await say(env, "higgs")).status_code == 200
    r = await say(env, "breeze")
    assert r.status_code == 400 and "isn't the running voice" in r.json()["error"]["message"]
    assert (await say(env, "some-unknown-name")).status_code == 200, "a name that is not one of ours is answered by the running voice, as before"


@pytest.mark.asyncio
async def test_other_tasks_are_not_touched_by_a_voice_request(env):
    before = tc.SEEN.get("dialogue")
    await say(env, "multiproxy")
    assert tc.SEEN.get("dialogue") == before


def test_the_voice_row_says_managed_here_only_after_multiproxy_was_sent(tmp_path):
    r = Rig(tmp_path)
    assert r.t.read()["voice"]["cardWords"] == ""
    r.seen.note(["voice"], "breeze")
    assert r.t.read()["voice"]["cardWords"] == ""
    r.seen.note(["voice"], "multiproxy")
    assert r.t.read()["voice"]["cardWords"] == "Managed here"
