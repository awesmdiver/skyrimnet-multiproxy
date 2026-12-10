"""The second Breeze engine (Breeze-TTS-2.cpp), spike on one Windows PC: the adapter against a stand-in engine program (tests/fake_breeze_server.py), through the real `VoiceEngine`
(the real hooks), with the stand-in audio.cpp as the previous engine.

Covers: pins, a recoverable install (bad download, blocked program, unsafe zip), "ready" (child owns the port, health shape, card, test line), a port taken or a foreign service on it,
slots worked out from free memory, several lines at once (and Q8_0), guidance taking two slots, a 409 waited out, a hang-up, a kill in the middle of a line (never replayed), a kill
before any sound (the previous engine speaks), limited restarts, only our own process stopped, and no line text in MultiProxy's log.
"""
import asyncio
import hashlib
import io
import json
import os
import socket
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest
import pytest_asyncio

import voice_breezecpp as vb
import voice_engine as ve
from voice_downloads import FileSpec, FolderSource
from voice_engine import EngineBusy, VoiceEngineError
from voice_inworld import engine_pieces
from tests.test_voice_models import fake_models, install_voice
from tests.test_voice_service import wav
from tests.voice_helpers import make_engine

pytestmark = pytest.mark.asyncio
FAKE_B = Path(__file__).parent / "fake_breeze_server.py"
GIB = 1024 ** 3
SECRET_LINE = "Zanzibar ledger of the thirteenth moon."


def launcher(exe, args):
    return [sys.executable, str(FAKE_B)] + list(args)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def make_pins(src: Path) -> dict:
    src.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("breeze-fake/breeze-server.exe", b"not a real program")
    out = {}
    for key, name, data in (("zip", "fake-b.zip", buf.getvalue()), ("q4k", "fake-q4.gguf", b"q4 model " * 100), ("q8", "fake-q8.gguf", b"q8 model " * 200)):
        (src / name).write_bytes(data)
        out[key] = FileSpec(name, "http://unused.invalid/" + name, len(data), sha(data))
    return out


class Rig:
    pass


@pytest_asyncio.fixture
async def rig(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_B_LOG", str(tmp_path / "b.jsonl"))
    monkeypatch.setenv("FAKE_B_DELAY", "0.05")
    monkeypatch.setattr(vb, "LAUNCH_SECONDS", 20.0)
    monkeypatch.setattr(vb, "FIRST_LAUNCH_SECONDS", 20.0)
    engine, src, store = make_engine(tmp_path)
    fake_models(engine, src)
    await install_voice(engine, src, "breeze")
    logs = []
    engine.log = logs.append
    pins = make_pins(tmp_path / "bsrc")
    second = vb.SecondEngine(engine, pins=pins, launcher=launcher, free_vram_fn=lambda: 20 * GIB, owner_fn=lambda h, p: {second.proc.pid})
    engine.second = second
    assert await second.install(FolderSource(tmp_path / "bsrc"), "q4k"), second.detail
    second.choose(True, "q4k")
    engine.clips.enroll("v1", wav(seconds=0.5), "The words said in the clip.")
    r = Rig()
    r.engine, r.second, r.logs, r.tmp, r.pins, r.src = engine, second, logs, tmp_path, pins, tmp_path / "bsrc"
    yield r
    await engine.close()


def b_log(r) -> list:
    try:
        return [json.loads(x) for x in (r.tmp / "b.jsonl").read_text(encoding="utf-8").splitlines()]
    except OSError:
        return []


async def say(engine, text="Hello there.", voice="v1", **kw) -> tuple:
    """One line through the engine's own open_speech: (bytes of sound, seconds to the first sound, seconds in all)."""
    t0 = time.time()
    first, total = None, 0
    async with engine.open_speech(text, None, voice=voice, stream=True, **kw) as r:
        async for pcm, rate in engine_pieces(r):
            if first is None:
                first = time.time() - t0
            total += len(pcm)
    return total, first, time.time() - t0


# ---- the small pure parts --------------------------------------------------------------------------------------------------------------
def test_the_pins_are_the_ones_the_research_computed():
    assert vb.PINS["zip"].size == 72_930_161 and vb.PINS["zip"].sha256 == "63fb117e5c6b04e33ac513d6ca80c621d01bdbdebcf7a8486f872d181ae3c88f"
    assert vb.PINS["q4k"].sha256 == "483418fbbb438f5f1c08dbe2b017e42db0f1d126765cd3f772d8622a30a4915c" and vb.PINS["q8"].size == 3_568_844_480
    assert vb.PINS["zip"].url.startswith("https://github.com/HoppouAI/Breeze-TTS-2.cpp/releases/download/v0.1.7/")
    assert "e4fae6493ffb8bbeacc402d1b36f18dfa18fc8d5" in vb.PINS["q4k"].url and vb.DEFAULT_MODEL == "q4k" and vb.MODEL_KEYS == ("q4k", "q8")


@pytest.mark.parametrize("model,free,expected", [("q4k", None, 1), ("q4k", 3 * GIB, 1), ("q4k", 6 * GIB, 1), ("q4k", 8 * GIB, 2), ("q4k", 12 * GIB, 3), ("q4k", 30 * GIB, 3),
                                                 ("q8", 8 * GIB, 1), ("q8", 10.5 * GIB, 2), ("q8", 30 * GIB, 3), ("nope", 30 * GIB, 1)])
def test_the_number_of_lines_at_once_comes_from_free_memory_and_the_model(model, free, expected):
    assert vb.choose_slots(model, int(free) if free else None) == expected


LOG_OK = "ggml_vulkan: Found 2 Vulkan devices:\nggml_vulkan: 0 = NVIDIA GeForce RTX 5090 (NVIDIA) | uma: 0 | fp16: 1\nggml_vulkan: 1 = Intel(R) Graphics (Intel Corporation) | uma: 1 | fp16: 1\nbackend: Vulkan0, sample rate: 24000\n"


def test_the_card_the_engine_used_is_read_from_its_own_lines():
    ok, name, _ = vb.card_verdict(vb.parse_card(LOG_OK))
    assert ok and name == "NVIDIA GeForce RTX 5090"
    ok, name, why = vb.card_verdict(vb.parse_card(LOG_OK.replace("backend: Vulkan0", "backend: Vulkan1")))
    assert not ok and "integrated" in why
    assert not vb.card_verdict(vb.parse_card("loading ...\n"))[0]                      # it did not say: unsupported
    only_igpu = "ggml_vulkan: 0 = Intel(R) Graphics (Intel Corporation) | uma: 1 | fp16: 1\nbackend: Vulkan0\n"
    assert vb.card_verdict(vb.parse_card(only_igpu))[0]                                # the only card there is


async def test_the_gate_is_first_come_first_served_weighted_bounded_and_cancel_safe():
    g = vb.SlotGate(2)
    a = await g.acquire(2, 1)                                                          # a heavy line takes both slots
    order = []

    async def want(tag, w):
        h = await g.acquire(w, 5)
        order.append(tag)
        return h
    t1, t2 = asyncio.ensure_future(want("light-1", 1)), asyncio.ensure_future(want("light-2", 1))
    await asyncio.sleep(0.05)
    heavy = asyncio.ensure_future(want("heavy", 2))
    await asyncio.sleep(0.05)
    g.release(a)
    h1, h2 = await t1, await t2
    assert order == ["light-1", "light-2"] and g.used == 2 and not heavy.done()        # the heavy one waits its turn, nobody overtakes it
    g.release(h1), g.release(h2)
    h3 = await heavy
    assert order[-1] == "heavy" and g.used == 2
    with pytest.raises(EngineBusy):
        await g.acquire(1, 0.05)                                                       # a bounded wait
    c = asyncio.ensure_future(g.acquire(1, 5))
    await asyncio.sleep(0.02)
    c.cancel()
    with pytest.raises(asyncio.CancelledError):
        await c
    g.release(h3)
    assert g.used == 0 and g.waiting == 0                                              # a cancelled line leaves nothing behind


# ---- install: recoverable ---------------------------------------------------------------------------------------------------------------
async def test_a_bad_download_leaves_the_working_engine_alone_and_says_so(rig):
    before = rig.second.exe()
    assert before is not None and rig.second.installed("q4k")
    (rig.src / rig.pins["q8"].name).write_bytes(b"damaged" * 500)                       # the second model arrives damaged
    rig.engine.store.discard(rig.pins["q8"].name)
    ok = await rig.second.install(FolderSource(rig.src), "q8")
    assert not ok and rig.second.detail == vb.DOWNLOAD_FAILED and rig.second.state == "off"
    assert rig.second.exe() == before and rig.second.installed("q4k")                  # what worked still works
    assert not (rig.second.folder / "staging").exists()


async def test_a_program_that_cannot_run_is_not_installed_and_the_reason_is_plain(rig, tmp_path):
    other = vb.SecondEngine(rig.engine, pins=rig.pins, launcher=lambda exe, args: [str(tmp_path / "gone" / "breeze-server.exe")] + args)
    other.folder  # (same folder; a fresh engine object)
    rig.engine.store.discard(rig.pins["zip"].name)
    first_exe = rig.second.exe()
    ok = await other.install(FolderSource(rig.src), "q4k")
    assert not ok and other.detail == vb.NOT_BLOCKED
    assert rig.second.exe() == first_exe                                                # the earlier engine is still in place


async def test_an_unsafe_zip_is_refused(rig, tmp_path):
    evil = tmp_path / "evil"
    evil.mkdir()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../../outside.txt", b"x")
        z.writestr("breeze-server.exe", b"x")
    data = buf.getvalue()
    (evil / "fake-b.zip").write_bytes(data)
    (evil / "fake-q4.gguf").write_bytes(b"q4 model " * 100)
    pins = dict(rig.pins, zip=FileSpec("fake-b.zip", "http://x/y", len(data), sha(data)))
    other = vb.SecondEngine(rig.engine, pins=pins, launcher=launcher)
    rig.engine.store.discard("fake-b.zip")
    assert not await other.install(FolderSource(evil), "q4k")
    assert not (tmp_path / "outside.txt").exists()


# ---- ready means ready ------------------------------------------------------------------------------------------------------------------
async def test_ready_is_every_check_not_just_a_started_process(rig):
    await rig.engine.start()
    s = rig.second
    assert s.active() and rig.engine.status()["ready"] and rig.engine.status()["engine"] == "breeze-cpp"
    assert s.card == "NVIDIA GeForce RTX 5090" and s.slots_now == 3 and s.addr.startswith("127.") and s.addr != "127.0.0.1" or s.addr.startswith("127.")
    assert b_log(rig)[0]["chars"] == len("Ready.")                                       # the one-word test line was made
    args = " ".join(s.proc.args if isinstance(s.proc.args, list) else [str(s.proc.args)])
    for banned in ("--cors", "--webui", "--talk"):
        assert banned not in args
    assert "--ws-port -1" in args and f"--host {s.addr}" in args and "--parallel 3" in args
    assert rig.engine.proc is None                                                     # audio.cpp is not loaded beside it


async def test_the_wrong_card_means_not_ready_and_the_previous_engine_serves(rig, monkeypatch):
    monkeypatch.setenv("FAKE_B_CARD", "igpu")
    await rig.engine.start()
    assert not rig.second.active() and rig.second.detail == vb.NO_CARD and rig.second.proc is None
    assert rig.engine.proc is not None and rig.engine.proc.poll() is None and rig.engine.status()["ready"] and rig.engine.status()["engine"] == "audio.cpp"
    monkeypatch.setenv("FAKE_B_CARD", "silent")
    await rig.engine.stop()
    await rig.engine.start()
    assert not rig.second.active() and rig.second.detail == vb.NO_CARD                  # a card it cannot establish is unsupported


async def test_a_port_taken_between_the_check_and_the_bind_is_tried_again(rig, monkeypatch):
    holder = socket.socket()
    holder.bind(("127.0.0.1", 0))
    holder.listen()
    taken = holder.getsockname()[1]
    real, calls = vb.free_port, []

    def pick(host):
        calls.append(1)
        return taken if len(calls) == 1 else real(host)
    monkeypatch.setattr(vb, "free_port", pick)
    rig.second._address_fn = lambda: "127.0.0.1"
    try:
        await rig.engine.start()
        assert rig.second.active() and len(calls) == 2 and rig.second.port != taken
        assert any("could not take its port" in m for m in rig.logs)
    finally:
        holder.close()


async def test_another_service_on_the_port_is_not_taken_for_the_engine(rig, monkeypatch):
    monkeypatch.setenv("FAKE_B_HEALTH", "wrong")
    await rig.engine.start()
    assert not rig.second.active() and any("unexpected service" in m for m in rig.logs) and rig.second.proc is None


async def test_the_program_that_owns_the_port_must_be_the_child_we_started(rig):
    rig.second._owner_fn = lambda h, p: {4}                                              # somebody else owns it
    await rig.engine.start()
    assert not rig.second.active() and any("belongs to another program" in m for m in rig.logs)


async def test_a_program_that_exits_at_once_is_a_plain_failure(rig, monkeypatch):
    monkeypatch.setenv("FAKE_B_EXIT", "failed to start")
    await rig.engine.start()
    assert not rig.second.active() and rig.second.detail == vb.START_FAILED and rig.engine.proc is not None      # the previous engine took over


async def test_the_real_port_owner_lookup_finds_a_listener():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen()
    try:
        if os.name == "nt":
            assert vb.port_owners("127.0.0.1", s.getsockname()[1]) == {os.getpid()}
    finally:
        s.close()


# ---- several lines at once ----------------------------------------------------------------------------------------------------------------
async def test_three_lines_at_once_are_made_together_not_one_after_another(rig, monkeypatch):
    monkeypatch.setenv("FAKE_B_CHUNKS", "10")
    await rig.engine.start()
    one = await say(rig.engine)
    t0 = time.time()
    got = await asyncio.gather(*(say(rig.engine, f"Line {i}.") for i in range(3)))
    wall = time.time() - t0
    assert all(g[0] == 10 * 4800 for g in got)                                         # whole samples, every byte, in order (the odd cuts were carried)
    assert wall < one[2] * 2 and max(x["in_use"] for x in b_log(rig)) >= 1              # together, not 3 times as long
    assert rig.engine.line_slots() == 3


async def test_with_q8_and_less_free_memory_it_makes_one_line_at_a_time(rig, monkeypatch):
    monkeypatch.setenv("FAKE_B_CHUNKS", "6")
    rig.second.choose(True, "q8")
    assert await rig.second.install(FolderSource(rig.src), "q8")
    rig.second._free_vram_fn = lambda: int(9 * GIB)
    await rig.engine.start()
    assert rig.second.model() == "q8" and rig.second.slots_now == 1 and rig.engine.line_slots() == 1
    t0 = time.time()
    await asyncio.gather(*(say(rig.engine, f"Line {i}.") for i in range(3)))
    assert time.time() - t0 >= 3 * 6 * 0.05 * 0.8                                       # one after another, and none refused with a "busy"
    assert {x["n"] for x in b_log(rig)} >= {1, 2, 3, 4}


async def test_a_line_with_emotion_strength_takes_two_slots_and_waits_its_turn(rig, monkeypatch):
    monkeypatch.setenv("FAKE_B_CHUNKS", "8")
    rig.second._free_vram_fn = lambda: int(8 * GIB)                                     # two slots
    await rig.engine.start()
    assert rig.second.slots_now == 2
    rig.engine.set_emotion_strength(3)
    heavy = asyncio.ensure_future(say(rig.engine, "<|emotion:fear|>Run!"))
    await asyncio.sleep(0.15)
    light = await say(rig.engine, "A plain line.")
    h = await heavy
    assert light[1] >= h[2] - 0.2 - 0.15 and any(x["weight"] == 2 for x in b_log(rig))   # the plain line began only when the heavy one was nearly done


async def test_a_busy_answer_is_waited_out_for_a_bounded_time(rig, monkeypatch):
    monkeypatch.setenv("FAKE_B_BUSY_FIRST", "3")
    await rig.engine.start()                                                            # (the test line is request 1: the next two are refused, then it works)
    pieces = await say(rig.engine)
    assert pieces[0] > 0 and len([x for x in b_log(rig)]) >= 4


async def test_a_hang_up_frees_the_slots_for_the_next_line(rig, monkeypatch):
    monkeypatch.setenv("FAKE_B_CHUNKS", "40")
    rig.second._free_vram_fn = lambda: int(3 * GIB)
    await rig.engine.start()
    assert rig.second.slots_now == 1
    t = asyncio.ensure_future(say(rig.engine, "A very long line."))
    await asyncio.sleep(0.4)
    t.cancel()
    with pytest.raises(asyncio.CancelledError):
        await t
    await asyncio.sleep(0.2)
    assert rig.second.gate.used == 0
    monkeypatch.setenv("FAKE_B_CHUNKS", "40")
    quick = await asyncio.wait_for(say(rig.engine, "Next."), 20)
    assert quick[0] > 0


# ---- failures ---------------------------------------------------------------------------------------------------------------------------
async def test_a_kill_in_the_middle_of_a_line_ends_it_and_never_replays_it_then_the_engine_comes_back(rig, monkeypatch):
    monkeypatch.setenv("FAKE_B_DIE_AFTER", "2:3")                                       # request 1 is the test line; request 2 dies after 3 pieces
    await rig.engine.start()
    got = 0
    with pytest.raises(VoiceEngineError) as e:
        async with rig.engine.open_speech(SECRET_LINE, None, voice="v1", stream=True) as r:
            async for pcm, rate in engine_pieces(r):
                got += len(pcm)
    assert got > 0 and e.value.message == vb.STOPPED_LINE                                # what was said stays said; the line ends with a plain error
    monkeypatch.delenv("FAKE_B_DIE_AFTER")                                              # (the restarted program must not die the same way)
    assert len([x for x in b_log(rig) if x["chars"] == len(SECRET_LINE)]) == 1             # never sent again
    for _ in range(100):
        if rig.second.active():
            break
        await asyncio.sleep(0.2)
    assert rig.second.active() and rig.engine.status()["ready"]                         # limited automatic restart worked
    assert (await say(rig.engine, "After the restart."))[0] > 0


async def test_a_kill_before_any_sound_is_tried_once_on_the_previous_engine(rig, monkeypatch):
    await rig.engine.start(_previous=True)                                              # audio.cpp (the stand-in) running
    assert rig.engine.proc is not None
    monkeypatch.setenv("FAKE_B_DIE_AFTER", "2:0")
    assert await rig.second.start()
    assert rig.second.active() and rig.engine.proc.poll() is None                       # both are up for this test
    total = 0
    async with rig.engine.open_speech("Spoken by the old engine.", None, voice="v1", stream=True) as r:
        async for pcm, rate in engine_pieces(r):
            total += len(pcm)
    assert total > 0 and any("previous engine" in m for m in rig.logs)
    assert len([x for x in b_log(rig) if x["chars"] == len("Spoken by the old engine.")]) == 1


async def test_a_kill_before_any_sound_with_no_previous_engine_is_a_plain_error(rig, monkeypatch):
    monkeypatch.setenv("FAKE_B_DIE_AFTER", "2:0")
    await rig.engine.start()
    with pytest.raises(VoiceEngineError) as e:
        await say(rig.engine, "Nobody can speak this.")
    assert e.value.message in (vb.STOPPED_LINE, vb.NOT_RUNNING, vb.LINE_FAILED)


async def test_restarts_are_limited_and_then_the_choice_goes_back_to_the_previous_engine(rig, monkeypatch):
    monkeypatch.setattr(vb, "RESTARTS_ALLOWED", 1)
    await rig.engine.start()
    for round_ in range(2):
        for _ in range(100):
            if rig.second.active():
                break
            await asyncio.sleep(0.2)
        assert rig.second.active()
        ve.kill_tree_sync(rig.second.proc.pid)
        await asyncio.sleep(0.3)
    for _ in range(100):
        if not rig.second._choice().get("use") and rig.engine.proc is not None and rig.engine.proc.poll() is None:
            break
        await asyncio.sleep(0.2)
    assert not rig.second._choice().get("use") and any(vb.GAVE_UP in m for m in rig.logs)
    assert rig.engine.proc is not None and rig.engine.proc.poll() is None              # audio.cpp is serving again


# ---- only our own process; no text in the log -----------------------------------------------------------------------------------------------
async def test_only_the_recorded_process_is_ever_stopped(rig):
    decoy = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        rig.second.folder.mkdir(parents=True, exist_ok=True)
        (rig.second.folder / "engine2.pid").write_text(json.dumps({"pid": decoy.pid, "image": "breeze-server.exe"}), encoding="utf-8")      # an id that is now somebody else's
        await rig.second.stop()
        assert decoy.poll() is None                                                    # it is not ours: left alone
    finally:
        decoy.kill()


async def test_the_programs_log_never_holds_a_lines_text(rig):
    await rig.engine.start()
    await say(rig.engine, SECRET_LINE)
    assert not any(SECRET_LINE in m for m in rig.logs)
    assert SECRET_LINE not in rig.second._log_text()


async def test_the_old_complete_file_interface_works_through_it(rig):
    await rig.engine.start()
    res = await rig.engine.synthesize("A whole line.", None, voice="v1")
    assert res.wav[:4] == b"RIFF" and res.audio_ms and abs(res.audio_ms - 6 * 100) < 1


async def test_a_health_answer_that_says_the_model_is_not_loaded_is_not_ready(rig, monkeypatch):
    monkeypatch.setenv("FAKE_B_LOADED", "false")                                         # (a later release's health says so; v0.1.7's has no such field and is accepted)
    await rig.engine.start()
    assert not rig.second.active() and rig.second.detail == vb.START_FAILED
