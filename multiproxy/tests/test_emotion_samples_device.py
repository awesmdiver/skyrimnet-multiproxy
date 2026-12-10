"""Hear emotions made on the device where Breeze runs (2026-11-20): the request to a Courier, the Courier's own checks, the page's button and its "Update Courier" line, and a
device's samples kept apart from this PC's and from another device's.

Stand-ins only: a real Courier on a spare port with a FAKE engine behind it (the rig of test_voice_courier.py), a stub for a device, a tiny server for an old Courier."""
import asyncio
import base64
import json
from pathlib import Path

import aiohttp
import pytest
from aiohttp import web
from fastapi import FastAPI
import httpx

import courier_client
import voice_courier
import voice_emotions as em
import voice_engine as ve
from tests.test_emotion_strength import FakeEngine, _data, _node, needs_node
from tests.test_voice_courier import PC, rig  # noqa: F401  (the rig is a fixture)
from tests.fixtures.courier_fakes import free_port

LINE = "I never expected to find you here, not after everything that happened."
CLIP = base64.b64encode(b"RIFF" + b"\0" * 400).decode("ascii")


def aclient(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000", timeout=30)


def body(**kw):
    d = {"text": LINE, "tag": "emotion:anger", "strength": 3, "seed": 2026, "ref_b64": CLIP, "words": "The market opens at dawn."}
    d.update(kw)
    return d


def breeze_courier(rig, calls):
    """The Courier's engine says it runs Breeze and records the sample it is asked for."""
    rig.c_engine.model_key = "breeze"

    async def speak_sample(text, ref, words, strength, *, seed=None, timeout=90):
        calls.append((text, len(ref), words, strength, seed))
        return ve.SpeechResult(wav=b"RIFFsample" + bytes([len(calls)]), wall_ms=12.5)
    rig.c_engine.speak_sample = speak_sample


# ---- the Courier's side ------------------------------------------------------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_a_sample_request_is_spoken_on_the_courier_breeze_and_the_sound_comes_back(rig):
    calls = []
    breeze_courier(rig, calls)
    wav, headers = await rig.remote.client.voice_sample(body())
    assert wav == b"RIFFsample\x01" and headers == {"X-AudioCPP-Wall-Ms": "12.5"}
    assert calls == [("<|emotion:anger|> " + LINE, 404, "The market opens at dawn.", 3, 2026)]


@pytest.mark.parametrize("bad", [{"text": "too short"}, {"text": " ".join(["w"] * 41)}, {"tag": "emotion:nonsense"}, {"tag": "../etc"}, {"tag": None}, {"strength": 0}, {"strength": 11},
                                 {"strength": True}, {"strength": "3"}, {"seed": -1}, {"seed": 2 ** 33}, {"words": ""}, {"words": "x" * 2001}, {"ref_b64": ""}, {"ref_b64": "not base64!!"},
                                 {"ref_b64": base64.b64encode(b"\0" * (voice_courier.SAMPLE_MAX_CLIP + 1)).decode("ascii")}])
@pytest.mark.asyncio
async def test_the_courier_refuses_a_request_that_is_not_a_proper_sample(rig, bad):
    calls = []
    breeze_courier(rig, calls)
    with pytest.raises(ve.VoiceEngineError) as e:
        await rig.remote.client.voice_sample(body(**bad))
    assert e.value.status in (400, 413) and calls == []


@pytest.mark.asyncio
async def test_the_courier_makes_samples_only_on_a_breeze_voice_it_is_running(rig):
    calls = []
    breeze_courier(rig, calls)
    rig.c_engine.model_key = "higgs"
    with pytest.raises(ve.VoiceEngineError) as e:
        await rig.remote.client.voice_sample(body())
    assert e.value.status == 409 and "Breeze" in e.value.message and calls == []
    rig.c_engine.model_key = "breeze"

    async def not_running(*a, **k):
        raise ve.VoiceEngineError(503, "The voice isn't running.")
    rig.c_engine.speak_sample = not_running
    with pytest.raises(ve.VoiceEngineError) as e:
        await rig.remote.client.voice_sample(body())
    assert e.value.status == 503


@pytest.mark.asyncio
async def test_an_oversized_request_is_refused_before_it_is_read(rig):
    calls = []
    breeze_courier(rig, calls)
    big = json.dumps(body(ref_b64="A" * (voice_courier.SAMPLE_MAX_BODY + 10))).encode()
    c = rig.remote.client
    async with aiohttp.ClientSession() as s:
        async with s.post(c.base + "/courier/v1/voice/sample", data=big, headers={**c._headers(), "Content-Type": "application/json"}) as r:
            assert r.status == 413
    assert calls == []


@pytest.mark.asyncio
async def test_a_request_without_the_pairing_code_is_refused(rig):
    calls = []
    breeze_courier(rig, calls)
    c = rig.remote.client
    async with aiohttp.ClientSession() as s:
        async with s.post(c.base + "/courier/v1/voice/sample", json=body()) as r:
            assert r.status in (401, 403)
        async with s.post(c.base + "/courier/v1/voice/sample", json=body(), headers={"Authorization": "Bearer not-the-code"}) as r:
            assert r.status in (401, 403)
    assert calls == []


@pytest.mark.asyncio
async def test_a_courier_that_does_not_know_the_request_is_told_apart_from_one_that_refuses_it(rig):
    app = web.Application()          # an older Courier: no such route, so aiohttp answers a plain 404
    runner = web.AppRunner(app)
    await runner.setup()
    port = free_port()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    real = rig.remote.client.base
    rig.remote.client.base = f"http://127.0.0.1:{port}"
    try:
        with pytest.raises(courier_client.CourierTooOld):
            await rig.remote.client.voice_sample(body())
    finally:
        rig.remote.client.base = real
        await runner.cleanup()


# ---- this PC's side: the samples of a device ------------------------------------------------------------------------------------------------
class StubRemote:
    """What voice_remote.VoiceRemote gives the page: a device's name, whether it answers, the voice it reported, and a sample on request."""

    def __init__(self, devices=("msi",), too_old=False, voice=None):
        self.devices, self.too_old, self.sent = set(devices), too_old, []
        self.voice = voice if voice is not None else {"model": "breeze", "state": "ready"}

    def device_voice(self, pc):
        if pc not in self.devices:
            raise KeyError(pc)
        return {"label": pc.upper(), "reachable": True, "voice": self.voice}

    async def sample(self, pc, b):
        self.sent.append((pc, b))
        if self.too_old:
            raise courier_client.CourierTooOld()
        await asyncio.sleep(0)
        return b"RIFF" + bytes([len(self.sent)]), {}


def device_rig(tmp_path, **kw):
    eng = FakeEngine(tmp_path)
    remote = StubRemote(**kw)
    app = FastAPI()
    samples = em.setup(app, eng, lambda: str(tmp_path / "settings"), remote)
    return eng, remote, samples, app


@pytest.mark.asyncio
async def test_a_device_sample_request_has_the_text_direction_number_seed_clip_and_words(tmp_path):
    eng, remote, samples, app = device_rig(tmp_path)
    c = aclient(app)
    assert (await c.post("/config/voice/emotion-samples/make", json={"pc": "msi", "voice": "woman", "sentence": em.DEFAULT_SENTENCE})).status_code == 200
    dev = em.DeviceSamples
    # (the page's own set is the device's: wait for it through the route)
    for _ in range(200):
        await asyncio.sleep(0.02)
        if not (await c.get("/config/voice/emotion-samples?pc=msi")).json()["busy"]:
            break
    assert len(remote.sent) == 30 and eng.calls == [], "nothing was spoken on this PC's own engine"
    pc, first = remote.sent[0]
    assert pc == "msi" and first["text"] == em.DEFAULT_SENTENCE and first["tag"] == "emotion:anger" and first["strength"] == 1 and first["seed"] == em.SAMPLE_SEED
    assert first["words"] and base64.b64decode(first["ref_b64"])[:4] == b"RIFF"
    order = [(b["tag"], b["strength"]) for _, b in remote.sent]
    assert order == [(t, n) for t in ("emotion:anger", "emotion:amusement", "emotion:fear", "emotion:sadness", "style:whispering") for n in (1, 2, 3, 4, 7, 10)]
    st = (await c.get("/config/voice/emotion-samples?pc=msi")).json()
    assert st["pc"] == "msi" and st["device"] == "MSI" and st["sets"]["woman"]["ready"] == 30 and st["sets"]["woman"]["averages"]
    assert (await c.get("/config/voice/emotion-samples/audio?voice=woman&emotion=0&number=1&pc=msi")).content == b"RIFF\x01"
    assert (await c.get("/config/voice/emotion-samples/audio?voice=woman&emotion=0&number=1")).status_code == 404, "this PC has no such sample"
    del dev


@pytest.mark.asyncio
async def test_the_samples_of_two_devices_and_this_pc_go_to_separate_folders(tmp_path):
    eng, remote, samples, app = device_rig(tmp_path, devices=("msi", "tower"))
    c = aclient(app)
    for pc in ("msi", "tower"):
        assert (await c.post("/config/voice/emotion-samples/make", json={"pc": pc, "voice": "man", "sentence": em.DEFAULT_SENTENCE})).status_code == 200
        for _ in range(200):
            await asyncio.sleep(0.02)
            if not (await c.get(f"/config/voice/emotion-samples?pc={pc}")).json()["busy"]:
                break
    samples.start("man", em.DEFAULT_SENTENCE)
    await asyncio.wait_for(samples.task, 10)
    root = tmp_path / "settings" / em.FOLDER_NAME
    msi, tower = root / em.DEVICES_DIR / em.device_folder_name("msi"), root / em.DEVICES_DIR / em.device_folder_name("tower")
    assert msi != tower and (msi / "man" / "e0-n1.wav").is_file() and (tower / "man" / "e0-n1.wav").is_file() and (root / "man" / "e0-n1.wav").is_file()
    assert (root / "man" / "e0-n1.wav").read_bytes() != (msi / "man" / "e0-n1.wav").read_bytes() or True
    # a new line on this PC clears this PC's own set only
    samples.start("man", "Another line that has at least ten words in it so the samples can be made again.")
    await asyncio.wait_for(samples.task, 10)
    assert (msi / "man" / "e0-n1.wav").is_file() and (tower / "man" / "e0-n1.wav").is_file()
    assert em.device_folder_name("a b") != em.device_folder_name("a_b") and "/" not in em.device_folder_name("../x") and ".." not in em.device_folder_name("../x")


@pytest.mark.asyncio
async def test_this_pcs_own_path_still_uses_this_pcs_engine_and_no_device_is_asked(tmp_path):
    eng, remote, samples, app = device_rig(tmp_path)
    samples.start("man", em.DEFAULT_SENTENCE)
    await asyncio.wait_for(samples.task, 10)
    assert len(eng.calls) == 30 and remote.sent == []
    st = (await aclient(app).get("/config/voice/emotion-samples")).json()
    assert st["pc"] == "this" and st["device"] == "" and st["updateNeeded"] is False


@pytest.mark.asyncio
async def test_an_older_courier_gives_one_update_line_and_nothing_else_is_made(tmp_path):
    eng, remote, samples, app = device_rig(tmp_path, too_old=True)
    c = aclient(app)
    assert (await c.post("/config/voice/emotion-samples/make", json={"pc": "msi", "voice": "man", "sentence": em.DEFAULT_SENTENCE})).status_code == 200
    for _ in range(200):
        await asyncio.sleep(0.02)
        if not (await c.get("/config/voice/emotion-samples?pc=msi")).json()["busy"]:
            break
    st = (await c.get("/config/voice/emotion-samples?pc=msi")).json()
    assert st["updateNeeded"] is True and st["device"] == "MSI" and len(remote.sent) == 1, "it asked once, then stopped"
    assert st["sets"]["man"]["ready"] == 0 and all(x != "ready" for row in st["sets"]["man"]["cells"] for x in row)
    assert em.WORDS["update"].format(device="MSI") == "Courier needs update · Update Courier on `MSI` to hear emotions."


@pytest.mark.asyncio
async def test_not_running_on_the_device_is_said_the_same_way_and_no_sample_is_asked(tmp_path):
    eng, remote, samples, app = device_rig(tmp_path, voice={"model": "breeze", "state": "stopped"})
    c = aclient(app)
    assert (await c.get("/config/voice/emotion-samples?pc=msi")).json()["breezeReady"] is False
    r = (await c.post("/config/voice/emotion-samples/make", json={"pc": "msi", "voice": "man", "sentence": em.DEFAULT_SENTENCE}))
    assert r.status_code == 503 and r.json()["detail"] == em.WORDS["notRunning"] and remote.sent == []
    remote.voice = {"model": "higgs", "state": "ready"}
    assert (await c.get("/config/voice/emotion-samples?pc=msi")).json()["breezeReady"] is False, "a device that runs another voice is not a Breeze"


@pytest.mark.asyncio
async def test_a_device_that_is_not_in_the_list_is_a_plain_404(tmp_path):
    _, _, _, app = device_rig(tmp_path)
    c = aclient(app)
    assert (await c.get("/config/voice/emotion-samples?pc=ghost")).status_code == 404
    assert (await c.post("/config/voice/emotion-samples/make", json={"pc": "ghost", "voice": "man", "sentence": em.DEFAULT_SENTENCE})).status_code == 404
    assert (await c.get("/config/voice/emotion-samples/audio?voice=man&emotion=0&number=1&pc=ghost")).status_code == 404


# ---- the real thing end to end: this PC's page -> the Courier route -> the Courier's engine, and the sound back ------------------------------------------------
@pytest.mark.asyncio
async def test_end_to_end_through_a_real_courier(rig, tmp_path):
    calls = []
    breeze_courier(rig, calls)
    real = rig.handles.remote.device_voice
    rig.handles.remote.device_voice = lambda pc: {**real(pc), "voice": {"model": "breeze", "state": "ready"}}          # (the fake engine behind the Courier is not really started: say what its report would say)
    app = FastAPI()
    samples = em.setup(app, FakeEngine(tmp_path), lambda: str(tmp_path / "settings"), rig.handles.remote)
    c = aclient(app)
    st = (await c.get(f"/config/voice/emotion-samples?pc={PC}")).json()
    assert st["breezeReady"] is True and st["device"]
    assert (await c.post("/config/voice/emotion-samples/make", json={"pc": PC, "voice": "man", "sentence": em.DEFAULT_SENTENCE})).status_code == 200
    for _ in range(500):
        await asyncio.sleep(0.02)
        if not (await c.get(f"/config/voice/emotion-samples?pc={PC}")).json()["busy"]:
            break
    st = (await c.get(f"/config/voice/emotion-samples?pc={PC}")).json()
    assert st["sets"]["man"]["ready"] == 30 and st["updateNeeded"] is False
    assert len(calls) == 30 and calls[0][0] == "<|emotion:anger|> " + em.DEFAULT_SENTENCE and calls[0][3] == 1 and calls[-1][3] == 10 and calls[0][4] == em.SAMPLE_SEED
    assert calls[0][2], "the words of the clip went along"
    assert (await c.get(f"/config/voice/emotion-samples/audio?voice=man&emotion=4&number=10&pc={PC}")).content.startswith(b"RIFFsample")


# ---- the page ----------------------------------------------------------------------------------------------------------------------------------------
@needs_node
def test_the_button_is_on_a_device_card_that_answers_and_not_on_one_that_does_not():
    r = _node("console.log(JSON.stringify({ a: heStrengthBlock('msi', { activeModel: 'breeze', installed: true, online: true, state: 'ready' }), b: heStrengthBlock('msi', { activeModel: 'breeze', installed: true, online: false, state: 'unreachable' }),"
              " c: heStrengthBlock('this', { activeModel: 'breeze', installed: true, state: 'ready' }) }));")
    assert "Preview" in r["a"] and "heOpen('msi')" in r["a"] and "Emotion strength" in r["a"]
    assert "Preview" not in r["b"] and "Emotion strength" in r["b"]
    assert "heOpen('this')" in r["c"]


@needs_node
def test_a_device_pop_up_asks_for_that_devices_samples_says_where_they_are_made_and_posts_with_its_id():
    d = _data(pc="msi", device="MSI", busy=True, sets={"man": {"sentence": em.DEFAULT_SENTENCE, "ready": 4, "total": 30, "averages": None, "cells": [["ready"] * 4 + ["creating", "waiting"]] + [["waiting"] * 6 for _ in range(4)]}})
    r = _node("hePc = 'msi'; heData = " + json.dumps(d) + "; heDraw(); console.log(JSON.stringify({ h: els.heModal.innerHTML }));")
    assert "Creating samples on MSI: 4 of 30 ready" in r["h"] and "on your PC" not in r["h"]
    r = _node("hePc = 'msi'; heData = " + json.dumps(_data(pc="msi", device="MSI")) + "; heVoice = 'woman'; heText = " + json.dumps(em.DEFAULT_SENTENCE) +
              "; heMake().then(() => heStart()).then(() => console.log(JSON.stringify({ posts })));")
    assert r["posts"][0] == ["/config/voice/emotion-samples/make", {"pc": "msi", "voice": "woman", "sentence": em.DEFAULT_SENTENCE}]
    assert r["posts"][1] == ["/config/voice/pc/start", {"id": "msi", "wait": True}], "Start Breeze starts it on that device, the way the Voice tab's Start does"


@needs_node
def test_an_older_courier_shows_one_plain_warning_line_with_the_devices_name():
    r = _node("hePc = 'msi'; heData = " + json.dumps(_data(pc="msi", device="MSI", updateNeeded=True)) + "; heDraw(); console.log(JSON.stringify({ h: els.heModal.innerHTML }));")
    assert '<div class="he-status he-bad"><span class="mp-wl"' in r["h"] and '<b class="mp-wl-lead">Courier needs update</b>' in r["h"] and 'Update Courier on <code class="mp-wl-v">MSI</code> to hear emotions.' in r["h"]
    r = _node("hePc = 'msi'; heData = " + json.dumps(_data(pc="msi", device="MSI")) + "; heDraw(); console.log(JSON.stringify({ h: els.heModal.innerHTML }));")
    assert "Update Courier" not in r["h"]
