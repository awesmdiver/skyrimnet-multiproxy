"""Speech to text on this PC (2026-11-21): the choice Off / With xAI / On this PC, the two models, the install, the run, and the shared address.

Stand-ins only: a fake engine program (tests/fake_asr_server.py) started the way the real one is (`--config`), a fake download folder, a fake xAI. The real engine run is in the handoff."""
import asyncio
import json
import logging
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from aiohttp import web
from fastapi import FastAPI

import stt_capture
import stt_local
import stt_xai
import voice_engine as ve
import voice_ui
import voice_wiring
from tests.test_stt_capture import form
from tests.test_voice_service import wav
from tests.voice_helpers import make_engine, sha
from voice_downloads import FileSpec, FolderSource

pytestmark = pytest.mark.asyncio
FAKE = Path(__file__).resolve().parent / "fake_asr_server.py"
NODE = shutil.which("node")


def fake_models(folder: Path) -> dict:
    out = {}
    for key, name, family, body in (("qwen3asr", "Qwen3-ASR", "qwen3_asr", b"q" * 5000), ("moonshine", "Moonshine", "moonshine_asr", b"m" * 3000)):
        fn = f"{key}-test.gguf"
        (folder / fn).write_bytes(body)
        out[key] = stt_local.SttModel(key, name, stt_local.MODELS[key].line, family, FileSpec(fn, "http://unused.invalid/" + fn, len(body), sha(body)), "test", 1.0, takes_prompt=(key == "qwen3asr"))
    return out


def launcher(exe, cfg):
    return [sys.executable, str(FAKE), "--config", str(cfg)]


@pytest_asyncio.fixture
async def rig(tmp_path, monkeypatch):
    engine, src, store = make_engine(tmp_path / "g")
    monkeypatch.setattr(stt_local, "MODELS", fake_models(src))
    cfg, logs = {}, []
    here = stt_local.LocalStt(lambda: json.loads(json.dumps(cfg)), lambda d: (cfg.clear(), cfg.update(d)), engine, store, lambda: tmp_path / "voice", logs.append,
                              source_factory=lambda: FolderSource(src), launcher=launcher, port_range=(29100, 29149))
    # an engine program is "already there" (the voice engine's own copy), so nothing downloads an engine here
    (engine.engine_dir / "bin").mkdir(parents=True, exist_ok=True)
    (engine.engine_dir / "bin" / ve.ENGINE_EXE).write_bytes(b"x")
    xai_calls = []

    class Xai:
        def enabled(self):
            return cfg.get("stt_xai") is True

        async def transcribe(self, request):
            xai_calls.append(1)
            return stt_xai.JSONResponse({"text": "from xai"})
    app = FastAPI()
    app.include_router(stt_capture.build_router(logs.append, stt_local.SttSwitch(Xai(), here)))
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000", timeout=30)
    yield type("Rig", (), dict(here=here, cfg=cfg, logs=logs, client=client, xai=xai_calls, engine=engine, tmp=tmp_path, src=src))
    await here.stop()
    await client.aclose()
    await engine.close()


async def install(rig, key):
    job = rig.here.start_install(key)
    await job.task
    assert job.state == "done", job.error


def seen(rig):
    return json.loads(Path(str(rig.tmp / "voice" / "stt-server.json") + ".seen.json").read_text(encoding="utf-8"))


async def say(rig, language="en", sound=None, model="whisper-1"):
    parts = [("file", sound if sound is not None else wav(44100, 1, 2, seconds=2.5), "audio.wav", "audio/wav"), ("model", model, None, None), ("prompt", "names nearby", None, None)]
    if language:
        parts.insert(2, ("language", language, None, None))
    body, ctype = form(parts)
    return await rig.client.post("/v1/audio/transcriptions", content=body, headers={"content-type": ctype})


# ---- the catalog -----------------------------------------------------------------------------------------------------------------------------------
def test_the_two_models_are_pinned_by_size_and_checksum_at_the_commit_the_voices_use():
    q, m = stt_local.MODELS["qwen3asr"], stt_local.MODELS["moonshine"]
    assert (q.file.size, q.file.sha256) == (1_151_272_416, "6c44ec2fb4cee513892d7863c1fcc3ea6b699ffa4d899b0ef4ab19956d9544f7")
    assert (m.file.size, m.file.sha256) == (315_584_192, "3a2c57b0b16efb55fc30495d5f6d8350eddeabdb3c36fa3f7bbad89d2e7b5775")
    assert q.family == "qwen3_asr" and m.family == "moonshine_asr" and (q.licence, m.licence) == ("Apache-2.0", "MIT")
    commit = ve.ASR_FILE.url.split("/resolve/")[1].split("/")[0]
    assert commit in q.file.url and commit in m.file.url and q.file.url.startswith("https://huggingface.co/audio-cpp/audio.cpp-gguf/resolve/")
    assert (q.line, m.line) == ("Works in many languages.", "English only. The lightest.")


# ---- the saved choice ------------------------------------------------------------------------------------------------------------------------------
@pytest_asyncio.fixture
async def tab(tmp_path, monkeypatch):
    engine, src, _ = make_engine(tmp_path / "g")
    monkeypatch.setattr(stt_local, "MODELS", fake_models(src))
    cfg, key = {}, {"v": "k"}
    app = FastAPI()
    handles = voice_wiring.setup(app, lambda: json.loads(json.dumps(cfg)), lambda d: (cfg.clear(), cfg.update(d)), lambda: str(tmp_path / "settings"), lambda s: s, logging.getLogger("t"),
                                 this_pc=lambda: "gaming-pc", engine=engine, main_port=lambda: 8123, xai_key=lambda: key["v"], stt_source_factory=lambda: FolderSource(src))
    handles.stt_local._launcher = launcher
    handles.stt_local._port_range = (29150, 29199)
    (engine.engine_dir / "bin").mkdir(parents=True, exist_ok=True)
    (engine.engine_dir / "bin" / ve.ENGINE_EXE).write_bytes(b"x")
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8123", timeout=30)
    yield type("Tab", (), dict(client=client, cfg=cfg, key=key, here=handles.stt_local))
    await handles.stt_local.stop()
    await client.aclose()
    await engine.close()


async def card(tab):
    return (await tab.client.get("/config/voice/overview")).json()["stt"]


async def test_old_saved_settings_still_mean_the_same_thing(tab):
    assert (await card(tab))["choice"] == "off"                                   # nothing saved: off
    tab.cfg["stt_xai"] = True
    c = await card(tab)
    assert c["choice"] == "xai" and c["on"] is True                               # the old tick: With xAI
    r = await tab.client.post("/config/voice/stt", json={"on": False})            # the old request shape still works
    assert r.status_code == 200 and "stt_xai" not in tab.cfg and (await card(tab))["choice"] == "off"


async def test_only_one_of_the_two_is_ever_on(tab):
    await tab.client.post("/config/voice/stt", json={"choice": "local", "model": "moonshine"})
    assert tab.cfg == {"stt_local": "moonshine"}
    r = await tab.client.post("/config/voice/stt", json={"choice": "xai"})
    assert r.status_code == 200 and tab.cfg == {"stt_xai": True}
    await tab.client.post("/config/voice/stt", json={"choice": "local"})          # no model named: the default
    assert tab.cfg == {"stt_local": "qwen3asr"}
    await tab.client.post("/config/voice/stt", json={"choice": "off"})
    assert tab.cfg == {}
    assert (await tab.client.post("/config/voice/stt", json={"choice": "local", "model": "nope"})).status_code == 400
    tab.key["v"] = None
    assert (await tab.client.post("/config/voice/stt", json={"choice": "xai"})).status_code == 400


async def test_a_chosen_model_that_is_not_installed_gets_one_plain_warning(tab):
    await tab.client.post("/config/voice/stt", json={"choice": "local", "model": "moonshine"})
    here = (await card(tab))["here"]
    assert here["warning"] == "Model not installed · `Moonshine` is selected but not installed yet. Install it, or choose Off."
    assert here["local"] == "moonshine" and [r["key"] for r in here["rows"]] == ["qwen3asr", "moonshine"]


# ---- install, start, stop, one at a time -------------------------------------------------------------------------------------------------------------
async def test_installing_does_not_start_it_and_choosing_starts_only_that_one(rig):
    await install(rig, "qwen3asr")
    await install(rig, "moonshine")
    assert rig.here.state == "stopped" and rig.here.proc is None, "installing never starts a model"
    assert any(l.startswith("Download started: speech to text model Qwen3-ASR") for l in rig.logs) and "Download finished: speech to text model Moonshine" in rig.logs
    rig.cfg["stt_local"] = "qwen3asr"
    await rig.here.settle()
    assert rig.here.state == "ready" and rig.here.running_key == "qwen3asr"
    first = rig.here.proc
    rig.cfg["stt_local"] = "moonshine"                                           # one model at a time: the first is stopped, the second started
    await rig.here.settle()
    assert rig.here.running_key == "moonshine" and rig.here.state == "ready" and first.poll() is not None
    rig.cfg.pop("stt_local")                                                       # Off stops it
    await rig.here.settle()
    assert rig.here.state == "stopped" and rig.here.proc is None


async def test_the_engine_is_given_its_own_id_the_streaming_mode_and_loopback(rig):
    await install(rig, "qwen3asr")
    rig.cfg["stt_local"] = "qwen3asr"
    await rig.here.settle()
    c = json.loads((rig.tmp / "voice" / "stt-server.json").read_text(encoding="utf-8"))
    assert c["host"] == "127.0.0.1" and 29100 <= c["port"] <= 29149
    assert c["models"] == [{"id": "asr", "family": "qwen3_asr", "path": c["models"][0]["path"], "task": "asr", "mode": "streaming"}]
    assert c["models"][0]["path"].endswith("qwen3asr-test.gguf") and "\\" not in c["models"][0]["path"]
    assert seen(rig)["model"] == "asr", "the warm-up request went through the real route and used the engine's id"


async def test_a_chosen_model_that_is_not_installed_starts_nothing(rig):
    rig.cfg["stt_local"] = "moonshine"
    await rig.here.settle()
    assert rig.here.state == "stopped" and rig.here.proc is None
    with pytest.raises(Exception) as e:
        await rig.here.start("moonshine")
    assert "isn't installed" in str(getattr(e.value, "message", e.value))


async def test_uninstall_stops_it_removes_the_file_and_clears_the_choice(rig):
    await install(rig, "moonshine")
    rig.cfg["stt_local"] = "moonshine"
    await rig.here.settle()
    await rig.here.uninstall("moonshine")
    assert rig.here.state == "stopped" and not rig.here.installed("moonshine") and "stt_local" not in rig.cfg


async def test_a_failed_download_says_why_in_the_log(rig):
    (rig.src / stt_local.MODELS["moonshine"].file.name).unlink()
    job = rig.here.start_install("moonshine")
    await job.task
    assert job.state == "error" and "isn't in" in job.error
    assert any(l.startswith("Download failed: speech to text model Moonshine:") for l in rig.logs)


# ---- the shared address ----------------------------------------------------------------------------------------------------------------------------
async def test_with_it_off_the_address_answers_as_it_always_did(rig):
    r = await say(rig)
    assert r.status_code == 501 and r.json()["error"]["message"] == "Speech to text off · Turn it on in MultiProxy in the Voice tab."


async def test_on_this_pc_a_wav_goes_to_the_engine_with_the_engines_id_and_the_text_comes_back(rig):
    await install(rig, "qwen3asr")
    rig.cfg["stt_local"] = "qwen3asr"
    await rig.here.settle()
    sound = wav(44100, 1, 2, seconds=2.5)
    r = await say(rig, sound=sound)
    assert r.status_code == 200 and set(r.json()) == {"text"}, "exactly {text}: the engine's timing is dropped"
    s = seen(rig)
    assert s["model"] == "asr" and s["riff"] == "RIFF" and s["bytes"] == len(sound), "the WAV went through unchanged and the id was replaced (the engine refuses whisper-1)"
    assert s["language"] == "en" and s["prompt"] == "names nearby", "the language is passed on, and so is the list of names (Qwen3-ASR listens for them)"
    assert s["fields"] == ["file", "language", "model", "prompt"], "no other OpenAI field goes on"
    assert r.json()["text"] == f"heard {len(sound)} bytes in en"
    assert rig.xai == []
    assert any(l.startswith("Speech to text on this PC: 2.5 s of sound, answered in") for l in rig.logs)
    assert "heard" not in " ".join(rig.logs), "the words never reach the log"
    assert rig.here.status()["last"]["ok"] is True


async def test_the_names_list_goes_only_to_the_model_that_uses_it_and_is_cut(rig):
    await install(rig, "qwen3asr")
    await install(rig, "moonshine")
    rig.cfg["stt_local"] = "qwen3asr"
    await rig.here.settle()
    body, ctype = form([("file", wav(16000, 1, 2, seconds=1), "a.wav", "audio/wav"), ("model", "whisper-1", None, None), ("prompt", "Whiterun " * 200, None, None)])
    assert (await rig.client.post("/v1/audio/transcriptions", content=body, headers={"content-type": ctype})).status_code == 200
    assert len(seen(rig)["prompt"]) <= stt_local.PROMPT_MAX
    rig.cfg["stt_local"] = "moonshine"
    await rig.here.settle()
    assert (await say(rig)).status_code == 200 and seen(rig)["prompt"] is None, "Moonshine gets none"


async def test_a_long_language_name_or_none_is_left_out(rig):
    await install(rig, "moonshine")
    rig.cfg["stt_local"] = "moonshine"
    await rig.here.settle()
    await say(rig, language="English please")
    assert seen(rig)["language"] is None
    await say(rig, language=None)
    assert seen(rig)["language"] is None
    await say(rig, language="de-DE")
    assert seen(rig)["language"] == "de-DE"


async def test_an_ogg_or_other_non_wav_is_answered_plainly_not_sent_on(rig):
    await install(rig, "qwen3asr")
    rig.cfg["stt_local"] = "qwen3asr"
    await rig.here.settle()
    before = seen(rig)
    r = await say(rig, sound=b"OggS\x00\x02" + b"\x00" * 500)
    assert r.status_code == 415 and r.json()["error"]["message"] == "WAV format required · MultiProxy can only read `WAV` recordings here."
    assert seen(rig) == before, "nothing reached the engine"


async def test_the_size_length_rate_and_at_once_limits_are_the_xai_routes(rig, monkeypatch):
    await install(rig, "qwen3asr")
    rig.cfg["stt_local"] = "qwen3asr"
    await rig.here.settle()
    monkeypatch.setattr(stt_xai, "MAX_BYTES", 1000)
    assert (await say(rig)).status_code == 413
    monkeypatch.setattr(stt_xai, "MAX_BYTES", 12 * 1024 * 1024)
    monkeypatch.setattr(stt_xai, "MAX_SECONDS", 1)
    r = await say(rig)
    assert r.status_code == 413 and r.json()["error"]["message"] == stt_xai.TOO_LONG
    monkeypatch.setattr(stt_xai, "MAX_SECONDS", 60)
    monkeypatch.setattr(stt_xai, "PER_MINUTE", 2)
    rig.here._recent = []
    assert [(await say(rig)).status_code for _ in range(3)] == [200, 200, 429]


async def test_an_engine_that_is_not_ready_gives_the_plain_not_running_or_still_starting_line(rig):
    r = await say(rig)                                                              # chosen but never started
    rig.cfg["stt_local"] = "qwen3asr"
    r = await say(rig)
    assert r.status_code == 503 and r.json()["error"]["message"] == "Speech to text on this PC isn't running. Press Start in the Voice tab."
    rig.here.state = "starting"
    r = await say(rig)
    assert r.status_code == 503 and r.json()["error"]["message"] == "Speech to text on this PC is still starting. Try again in a moment."
    rig.here.state = "stopped"


async def test_with_xai_chosen_the_clip_goes_to_xai_and_the_local_model_is_never_asked(rig):
    await install(rig, "qwen3asr")
    rig.cfg["stt_local"] = "qwen3asr"
    await rig.here.settle()
    before = seen(rig)
    rig.cfg.pop("stt_local")
    rig.cfg["stt_xai"] = True
    r = await say(rig)
    assert r.json() == {"text": "from xai"} and rig.xai == [1] and seen(rig) == before


async def test_a_graphics_card_less_pc_without_the_engine_says_so_at_install(tmp_path, monkeypatch):
    engine, src, store = make_engine(tmp_path / "g", hardware=lambda _f=None: ve.Hardware(system="windows", gpu=None, driver=None, free_vram_bytes=None, free_ram_bytes=1, free_disk_bytes=10**12))
    monkeypatch.setattr(stt_local, "MODELS", fake_models(src))
    here = stt_local.LocalStt(lambda: {}, lambda d: None, engine, store, lambda: tmp_path / "voice", lambda m: None, source_factory=lambda: FolderSource(src))
    with pytest.raises(Exception) as e:
        here.start_install("moonshine")
    assert "graphics card" in str(getattr(e.value, "message", e.value))
    await engine.close()


# ---- the card draws --------------------------------------------------------------------------------------------------------------------------------
NODE_STUB = r"""
const esc = s => String(s), jsq = s => String(s), VC_COPY_SVG = '<svg/>', opDot = (c) => '<i class="dot ' + c + '"></i>';
const vcDot = (c) => opDot(c), vcCard = g => '', vcPcName = k => k, vcRender = () => {}, fetch = () => new Promise(() => {});
const mpCard = (items, o) => '<STEPS ' + o.title + '>', mpChip = (id, t) => t, keyIconButton = (id, l) => '<KEY ' + id + ' ' + l + '>', vcStepsCard = (key, title, items, auto, addr) => '<STEPS ' + title + ' ' + (addr ? addr.text : '') + ' ' + items.join(' ') + '>';
let vcOv = %(ov)s, vcSttErr = '';
%(js)s
console.log(JSON.stringify({ html: vcSttCard() }));
"""


def _card(stt):
    js = voice_ui.VOICE_JS
    a, b = js.index("// ---- Speech to text: Off"), js.index("function vcSttCopy(btn)")
    src = NODE_STUB % {"ov": json.dumps({"stt": stt}), "js": js[js.index("function vcRich(s)"):js.index("\n", js.index("function vcPlain(s)"))] + "\n" + js[a:b]}          # (with the voice tab's warning-line helpers: vcWarn, vcLead)
    f = Path(tempfile.mkdtemp(prefix="stt-card-")) / "run.js"
    f.write_text(src, encoding="utf-8")
    try:
        r = subprocess.run([NODE, str(f)], capture_output=True, text=True, timeout=30, encoding="utf-8")
    finally:
        shutil.rmtree(f.parent, ignore_errors=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])["html"]


needs_node = pytest.mark.skipif(NODE is None, reason="Node isn't installed")


def _rows(**over):
    base = {"key": "qwen3asr", "name": "Qwen3-ASR", "line": "Works in many languages.", "installed": False, "running": False, "state": "not_installed", "detail": "", "job": None,
            "graphicsBytes": 1610612736, "downloadBytes": 1151272416, "sizeBytes": 1151272416}
    return [{**base, **over}, {**base, "key": "moonshine", "name": "Moonshine", "line": "English only. The lightest.", "installed": False, "running": False, "job": None, "state": "not_installed"}]


@needs_node
async def test_the_card_offers_the_three_choices_and_the_two_models():
    h = _card({"on": False, "hasKey": True, "last": None, "address": "http://127.0.0.1:8000/v1/audio/transcriptions", "choice": "off", "here": {"local": None, "warning": "", "rows": _rows()}})
    assert "Turn my voice into text" in h and h.count('type="radio"') == 4
    assert ">Off<" in h and ">With xAI<" in h and ">On a device<" in h and ">On this PC<" not in h
    assert "This device" in h and ">Set it up<" in h and "Not installed" in h, "this device is one line until Set it up is pressed"
    assert "xAI can turn your voice into text" not in h and "http://127.0.0.1:8000/v1/audio/transcriptions" in h and "External Whisper" in h


@needs_node
async def test_the_card_shows_start_stop_the_progress_and_the_one_warning():
    h = _card({"on": False, "hasKey": False, "last": None, "address": "a", "choice": "local", "here": {"local": "qwen3asr", "warning": "", "state": "ready", "running": "qwen3asr",
                                                                                                    "rows": _rows(running=True, installed=True, state="ready")}})
    assert "Shut down" in h and "Running" in h and 'name="vcSttChoice" value="xai" disabled' in h and "Needs your xAI key." in h
    h = _card({"on": False, "hasKey": True, "last": None, "address": "a", "choice": "local", "here": {"local": "moonshine", "warning": "Moonshine is chosen but isn't installed yet. Install it, or choose Off.",
                                                                                                   "rows": _rows(), "state": "stopped", "running": None}})
    assert "is chosen but isn't installed yet" in h
    h = _card({"on": False, "hasKey": True, "last": None, "address": "a", "choice": "off", "here": {"local": None, "warning": "", "rows": _rows(installed=True, state="stopped")}})
    assert "Use it" in h
    h = _card({"on": False, "hasKey": True, "last": None, "address": "a", "choice": "off", "here": {"local": None, "warning": "", "rows": _rows(job={"state": "running", "percent": 42, "done": 1, "total": 2, "error": ""})}})
    assert "Installing Qwen3-ASR, 42%" in h and "width:42%" in h and ">Cancel<" in h


async def test_the_last_request_line_follows_whichever_kind_answered_last(tab):
    await tab.client.post("/config/voice/stt/install", json={"model": "moonshine"})
    await tab.here.jobs["moonshine"].task
    await tab.client.post("/config/voice/stt", json={"choice": "local", "model": "moonshine"})
    for _ in range(100):
        if tab.here.state == "ready":
            break
        await asyncio.sleep(0.1)
    body, ctype = form([("file", wav(16000, 1, 2, seconds=1), "a.wav", "audio/wav"), ("model", "whisper-1", None, None)])
    assert (await tab.client.post("/v1/audio/transcriptions", content=body, headers={"content-type": ctype})).status_code == 200
    last = (await card(tab))["last"]
    assert last and last["ok"] is True and last["took"] >= 0, "the local request shows on the card's last-request line"


async def test_on_this_pc_the_sound_in_another_part_or_the_body_itself_is_taken_and_none_says_what_was_missing(rig):
    await install(rig, "moonshine")
    rig.cfg["stt_local"] = "moonshine"
    await rig.here.settle()
    sound = wav(16000, 1, 2, seconds=1)
    body, ctype = form([("audio", sound, "x.wav", "audio/wav"), ("model", "whisper-1", None, None)])
    assert (await rig.client.post("/", content=body, headers={"content-type": ctype})).status_code == 200
    assert (await rig.client.post("/", content=sound, headers={"content-type": "audio/wav"})).status_code == 200
    body, ctype = form([("model", "whisper-1", None, None)])
    r = await rig.client.post("/v1/audio/transcriptions", content=body, headers={"content-type": ctype})
    assert r.status_code == 400
    assert rig.logs[-1].startswith("Speech to text on this PC failed: the request had no sound in it (POST /v1/audio/transcriptions, content type multipart/form-data, ")
    assert "parts: model (text/plain, 9 bytes)" in rig.logs[-1]
