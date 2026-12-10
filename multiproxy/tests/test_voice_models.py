"""Two more voices on the engine we already ship: Qwen3-TTS (Apache-2.0) and Chatterbox (MIT) beside Higgs.

Stand-ins only: the fake engine program, fake model files of a few kilobytes standing in for the pinned ones (the real ones are 2 to 5 GB), a real Courier on a spare
port for the other-PC path. What cannot be tried without a real graphics card, a second PC or SkyrimNet is listed in the handoff.
"""
import asyncio
import json
import re
from dataclasses import replace

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI

import voice_downloads
import voice_engine as ve
import voice_ui
import voice_wiring
from tests.test_voice_courier import PC, rig, until          # noqa: F401  (the Courier rig is a fixture)
from tests.voice_helpers import good_hardware, make_engine, sha
from voice_downloads import FileSpec, FolderSource

KEYS = ("higgs", "qwen3tts", "chatterbox", "breeze")


def fake_models(engine, src):
    """Give each voice a small fake file to stand in for its multi-gigabyte one (the real pinned specs are checked in the pin tests below)."""
    for key in KEYS:
        data = (f"fake {key} model " * 800).encode()
        (src / f"{key}.gguf").write_bytes(data)
        spec = FileSpec(f"{key}.gguf", f"http://unused.invalid/{key}.gguf", len(data), sha(data))
        comp = None
        if engine.catalog[key].companion is not None:                 # the model that comes with a voice (Qwen3-TTS: the one that works out a clip's words)
            adata = f"fake {key} companion ".encode() * 400
            (src / f"{key}-companion.gguf").write_bytes(adata)
            comp = FileSpec(f"{key}-companion.gguf", f"http://unused.invalid/{key}-companion.gguf", len(adata), sha(adata))
        lics = ()
        if engine.catalog[key].licence_files:                          # the license text and notice that sit beside a voice's model (Breeze)
            made = []
            for real in engine.catalog[key].licence_files:
                ldata = f"fake {real.name} ".encode() * 20
                (src / real.name).write_bytes(ldata)
                made.append(FileSpec(real.name, f"http://unused.invalid/{real.name}", len(ldata), sha(ldata)))
            lics = tuple(made)
        engine.catalog[key] = replace(engine.catalog[key], file=spec, companion=comp, licence_files=lics)
    engine._apply_model(engine.model_key)


async def wait_job(engine, secs=30):
    for _ in range(int(secs / 0.05)):
        if engine.job and engine.job.state != "running":
            return engine.job
        await asyncio.sleep(0.05)
    raise AssertionError("the install never finished")


async def install_voice(engine, src, key):
    await engine.select_model(key)
    engine.start_install(FolderSource(src))
    job = await wait_job(engine)
    assert job.state == "done", job.error


# ---- what is pinned -------------------------------------------------------------------------------------------------------------------------
class TestThePins:
    def test_the_two_new_voices_are_pinned_like_higgs(self):
        q, c, h = ve.VOICE_MODELS["qwen3tts"], ve.VOICE_MODELS["chatterbox"], ve.VOICE_MODELS["higgs"]
        assert (q.file.name, q.file.size, q.file.sha256) == ("qwen3-tts-12hz-1.7b-base-q8_0_v2.gguf", 2_695_175_104, "b55e06c7890d43c208d15aed8b4ed3f18215f295e47d5960e061b15bff338ab0")
        assert (c.file.name, c.file.size, c.file.sha256) == ("chatterbox-q8_0.gguf", 2_088_393_668, "d586dd1aa59613cab8046176fb7ca5ba191c02a9b10ffa5b0d892ed22b470656")
        for vm in (q, c):
            assert vm.file.url.startswith("https://huggingface.co/audio-cpp/audio.cpp-gguf/resolve/") and vm.file.url.endswith(vm.file.name)
            assert re.search(r"/resolve/[0-9a-f]{40}/", vm.file.url), "the address names a commit, so it can't move"
            assert len(vm.file.sha256) == 64
        assert h.file is ve.MODEL and h.license_version == ve.LICENSE_VERSION

    def test_each_voice_names_the_engines_own_family_and_task(self):
        """From the engine's server page: a cloned voice is a normal `tts` model, and the request's `voice_ref` is what copies the voice."""
        assert [(m.family, m.task) for m in (ve.VOICE_MODELS[k] for k in KEYS)] == [("higgs_audio_tts", "tts"), ("qwen3_tts", "tts"), ("chatterbox", "clon"), ("breeze_tts", "tts")]
        assert all(m.task in ve.TASKS for m in ve.VOICE_MODELS.values())
        assert [ve.VOICE_MODELS[k].needs_clip for k in KEYS] == [False, True, True, True]

    def test_licenses_and_where_to_read_them(self):
        assert {k: ve.VOICE_MODELS[k].license_who for k in KEYS} == {"higgs": "Boson AI", "qwen3tts": "Qwen team (Alibaba)", "chatterbox": "Resemble AI", "breeze": "BreezeBlue"}
        for vm in ve.VOICE_MODELS.values():
            assert vm.license_url.startswith("https://") and vm.license_version

    def test_the_higgs_note_says_what_the_license_is_and_nobody_says_free(self):
        note = ve.VOICE_MODELS["higgs"].license_note
        assert "non-commercial" in note and "downloads the voice model for you" in note
        text = " ".join(f"{m.name} {m.label} {m.one_line} {m.license_note}" for m in ve.VOICE_MODELS.values()) + voice_ui.VOICE_JS.replace("memory free for the game", "memory for the game").replace("keeps memory free", "keeps memory")
        assert not re.search(r"\bfree\b", text, re.I), re.search(r".{30}\bfree\b.{30}", text, re.I | re.S)


# ---- the fit report, per voice ----------------------------------------------------------------------------------------------------------------
class TestFitPerModel:
    def test_each_voice_asks_for_its_own_memory_and_names_itself(self):
        hw = ve.Hardware(system="windows", gpu=good_hardware().gpu, driver=617.14, free_vram_bytes=5 * 1024**3, free_ram_bytes=32 * 1024**3, free_disk_bytes=500 * 1024**3)
        higgs, qwen, chatter = (ve.assess(hw, ve.VOICE_MODELS[k]) for k in KEYS[:3])
        assert "vram" in higgs.flags and "vram" in qwen.flags and chatter.flags == [] and chatter.verdict == "ok"
        assert any("needs 6.4 GB" in w for w in qwen.warnings) and any("needs 5.5 GB" in w for w in higgs.warnings)

    def test_the_disk_need_follows_the_model_and_the_refusal_names_the_voice(self):
        hw = ve.Hardware(system="windows", gpu=good_hardware().gpu, driver=617.14, free_vram_bytes=20 * 1024**3, free_ram_bytes=32 * 1024**3, free_disk_bytes=1024**3)
        small, big = ve.assess(hw, ve.VOICE_MODELS["chatterbox"]), ve.assess(hw, ve.VOICE_MODELS["higgs"])
        assert small.verdict == big.verdict == "refuse" and big.need_disk_bytes - small.need_disk_bytes == ve.MODEL.size - ve.VOICE_MODELS["chatterbox"].file.size
        assert "`Chatterbox voice` needs about" in small.reasons[0] and "`Higgs voice` needs about" in big.reasons[0]

    @pytest.mark.asyncio

    async def test_the_route_reports_the_fit_for_the_asked_model(self, tmp_path):
        engine, src, _ = make_engine(tmp_path / "g")
        app, cfg = FastAPI(), {}
        voice_wiring.setup(app, lambda: dict(cfg), lambda d: (cfg.clear(), cfg.update(d)), lambda: str(tmp_path / "s"), lambda s: s, __import__("logging").getLogger("t"),
                           engine=engine, main_port=lambda: 8123)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8123") as c:
            q = (await c.get("/config/voice/fit?model=qwen3tts")).json()
            ch = (await c.get("/config/voice/fit?model=chatterbox")).json()
            bad = await c.get("/config/voice/fit?model=nope")
        assert q["needDiskBytes"] > ch["needDiskBytes"] and bad.status_code == 400
        await engine.close()


# ---- the engine: what it is told to run, what it is sent ----------------------------------------------------------------------------------------
class TestTheEngine:
    @pytest.mark.asyncio
    async def test_the_server_file_names_the_chosen_model_and_its_options(self, tmp_path):
        engine, src, _ = make_engine(tmp_path)
        fake_models(engine, src)
        try:
            for key in KEYS:
                await install_voice(engine, src, key)
                entry = json.loads((engine.folder / "server.json").read_text(encoding="utf-8"))["models"][0]
                vm = ve.VOICE_MODELS[key]
                assert (entry["id"], entry["family"], entry["task"]) == (vm.engine_id, vm.family, vm.task)
                assert entry["path"].endswith(f"{key}.gguf") and "load_options" not in entry and ("session_options" in entry) == (key != "higgs")      # every voice that copies a clip asks for a bigger clip cache (tests/test_voice_clip_slots.py); Higgs keeps none
                assert engine.status()["state"] == "ready" and engine.status()["modelName"] == vm.name
        finally:
            await engine.close()

    @pytest.mark.asyncio

    async def test_only_higgs_gets_the_tags_and_a_cloning_voice_needs_a_clip(self, tmp_path):
        engine, src, _ = make_engine(tmp_path)
        fake_models(engine, src)
        text = "Run <|emotion:fear|> now <|sfx:cough|>Ahem."
        assert "<|emotion:fear|>" in engine._speech_body(text, b"x", None, None, None, None)["input"]
        await engine.select_model("qwen3tts")
        body = engine._speech_body(text, b"x", None, None, None, None, "Some words.")
        assert body["model"] == "qwen3tts" and body["reference_text"] == "Some words." and "<|" not in body["input"] and body["input"].startswith("Run") and "voice_ref" in body
        with pytest.raises(ve.VoiceEngineError) as e:
            engine._speech_body("Hello.", None, None, None, None, None)
        assert e.value.status == 400 and "`Qwen3-TTS voice` needs a voice clip" in e.value.message
        await engine.close()

    @pytest.mark.asyncio

    async def test_a_wrong_hash_is_refused_for_the_new_voices(self, tmp_path):
        engine, src, store = make_engine(tmp_path)
        fake_models(engine, src)
        await engine.select_model("chatterbox")
        (src / "chatterbox.gguf").write_bytes(b"x" * engine.model.size)                  # the right size, the wrong bytes
        engine.start_install(FolderSource(src))
        job = await wait_job(engine)
        assert job.state == "error" and "safety check" in job.error and job.bad_file == "chatterbox.gguf"
        assert "chatterbox.gguf" not in {f["name"] for f in store.listing()["files"]} and not engine.installed()
        await engine.close()

    @pytest.mark.asyncio

    async def test_uninstalling_one_voice_removes_only_its_model(self, tmp_path):
        engine, src, store = make_engine(tmp_path)
        fake_models(engine, src)
        try:
            await install_voice(engine, src, "higgs")
            await install_voice(engine, src, "qwen3tts")
            assert engine.installed_models() == ["higgs", "qwen3tts"] and engine.model_key == "qwen3tts"
            (engine.clips_dir / "mine.wav").write_bytes(b"clip")
            freed = await engine.uninstall(model_key="qwen3tts")
            assert not (engine.models_dir / "qwen3tts.gguf").exists() and (engine.models_dir / "higgs.gguf").is_file() and freed >= 0
            assert engine.engine_dir.is_dir() and engine.installed_models() == ["higgs"] and engine.model_key == "higgs" and engine.installed()
            assert (engine.clips_dir / "mine.wav").read_bytes() == b"clip"
            await engine.start()
            assert engine.status()["state"] == "ready" and engine.status()["model"] == "higgs"
            await engine.uninstall(model_key="higgs")                                    # the last one: everything goes, like before
            assert not engine.engine_dir.exists() and not engine.models_dir.exists() and engine.installed_models() == []
            assert (engine.clips_dir / "mine.wav").exists() and store.listing()["files"]
            assert await engine.uninstall(model_key="chatterbox") == 0                   # not installed: nothing to remove
        finally:
            await engine.close()

    @pytest.mark.asyncio

    async def test_the_chosen_voice_is_remembered_across_a_restart_of_MultiProxy(self, tmp_path):
        engine, src, store = make_engine(tmp_path)
        fake_models(engine, src)
        await install_voice(engine, src, "chatterbox")
        await engine.close()
        again = ve.VoiceEngine(lambda: tmp_path / "voice", store, builds=engine.builds, model=engine.catalog["higgs"].file, hardware_fn=good_hardware, port_range=(28950, 28999))
        assert again.model_key == "chatterbox" and again.catalog["higgs"].file is engine.catalog["higgs"].file


# ---- the Voice tab's routes on this PC ------------------------------------------------------------------------------------------------------------
@pytest_asyncio.fixture
async def tab(tmp_path, monkeypatch):
    engine, src, _ = make_engine(tmp_path / "g")
    fake_models(engine, src)
    monkeypatch.setattr(ve, "InternetSource", lambda: voice_downloads.FolderSource(src))
    cfg: dict = {}
    app = FastAPI()
    voice_wiring.setup(app, lambda: json.loads(json.dumps(cfg)), lambda d: (cfg.clear(), cfg.update(d)), lambda: str(tmp_path / "settings"), lambda s: s,
                       __import__("logging").getLogger("t"), this_pc=lambda: "gaming-pc", engine=engine, main_port=lambda: 8123)
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8123", timeout=30)
    yield type("Tab", (), dict(client=client, engine=engine, src=src, tmp=tmp_path))
    await client.aclose()
    await engine.close()


class TestOnThisPc:
    @pytest.mark.asyncio
    async def test_the_license_is_asked_once_for_each_voice(self, tab):
        ov = (await tab.client.get("/config/voice/overview")).json()
        ALL = ("higgs", "qwen3tts", "voxcpm2", "mossnano", "chatterbox", "breeze", "fish")
        assert [m["key"] for m in ov["models"]] == list(ALL) and ov["thisPc"]["licenses"] == dict.fromkeys(ALL, False)
        assert (await tab.client.post("/config/voice/install", json={"model": "qwen3tts"})).status_code == 403          # no license for it yet
        assert (await tab.client.post("/config/voice/license", json={"model": "qwen3tts"})).json()["license"]["license_version"] == "qwen3-tts-apache-2026-10"
        ov = (await tab.client.get("/config/voice/overview")).json()
        assert ov["thisPc"]["licenses"] == {"higgs": False, "qwen3tts": True, "voxcpm2": False, "mossnano": False, "chatterbox": False, "breeze": False, "fish": False}
        assert ov["model"] == "qwen3tts" and ov["licenseUrl"] == ve.VOICE_MODELS["qwen3tts"].license_url
        assert (await tab.client.post("/config/voice/install", json={"model": "chatterbox"})).status_code == 403          # Qwen's yes is not Chatterbox's
        assert (tab.tmp / "settings" / "voice" / "voice-license-this-pc-qwen3tts.json").is_file() and not (tab.tmp / "settings" / "voice" / "voice-license-this-pc.json").exists()

    @pytest.mark.asyncio

    async def test_an_older_higgs_license_record_still_counts(self, tab):
        d = tab.tmp / "settings" / "voice"
        d.mkdir(parents=True, exist_ok=True)
        (d / "voice-license-this-pc.json").write_text(json.dumps({"pc": "gaming-pc", "accepted_at": 1, "license_version": ve.LICENSE_VERSION}), encoding="utf-8")
        ov = (await tab.client.get("/config/voice/overview")).json()
        assert ov["thisPc"]["licenses"]["higgs"] is True and ov["thisPc"]["licenses"]["qwen3tts"] is False

    @pytest.mark.asyncio

    async def test_install_choose_and_uninstall_through_the_routes(self, tab):
        for key in ("higgs", "chatterbox"):
            await tab.client.post("/config/voice/license", json={"model": key})
            assert (await tab.client.post("/config/voice/install", json={"model": key})).status_code == 200
            await wait_job(tab.engine)
            assert tab.engine.job.state == "done" and tab.engine.model_key == key
        st = (await tab.client.get("/config/voice/overview")).json()
        assert st["thisPc"]["installedModels"] == ["higgs", "chatterbox"] and st["status"]["model"] == "chatterbox"
        assert (await tab.client.post("/config/voice/model", json={"model": "higgs"})).json()["model"] == "higgs"
        assert (await tab.client.post("/config/voice/model", json={"model": "nope"})).status_code == 400
        d = (await tab.client.post("/config/voice/uninstall", json={"model": "chatterbox"})).json()
        assert d["freedBytes"] >= 0 and tab.engine.installed_models() == ["higgs"] and tab.engine.installed()

    @pytest.mark.asyncio

    async def test_a_download_failure_names_the_voice(self, tab):
        (tab.src / "qwen3tts.gguf").unlink()
        await tab.client.post("/config/voice/license", json={"model": "qwen3tts"})
        await tab.client.post("/config/voice/install", json={"model": "qwen3tts"})
        await wait_job(tab.engine)
        assert tab.engine.job.state == "error" and "qwen3tts.gguf" in tab.engine.job.error


# ---- another PC, through the real Courier door -------------------------------------------------------------------------------------------------
class TestThroughTheCourier:
    @pytest_asyncio.fixture(autouse=True)
    async def small_files(self, rig):                                   # noqa: F811
        fake_models(rig.c_engine, rig.src)
        fake_models(rig.g_engine, rig.src)

    @pytest.mark.asyncio

    async def test_each_voice_has_its_own_license_on_the_other_pc(self, rig):
        r = rig.remote
        for key in ("qwen3tts", "chatterbox"):
            assert (await r.client.voice_get(f"fit?model={key}"))["licenseOk"] is False
        await rig.client.post("/config/voice/license", json={"model": "qwen3tts"})
        assert (await rig.client.post("/config/voice/pc/license", json={"id": PC, "model": "qwen3tts"})).status_code == 200
        assert (await r.client.voice_get("fit?model=qwen3tts"))["licenseOk"] is True
        assert (await r.client.voice_get("fit?model=chatterbox"))["licenseOk"] is False and (await r.client.voice_get("fit"))["licenseOk"] is False
        st = await r.client.voice_get("status")
        assert st["licenses"] == {"higgs": False, "qwen3tts": True, "voxcpm2": False, "mossnano": False, "chatterbox": False, "breeze": False, "fish": False}

    @pytest.mark.asyncio

    async def test_the_file_of_a_voice_is_refused_until_that_voices_license(self, rig):
        import file_transfer
        spec = rig.c_engine.catalog["chatterbox"].file
        t = {"kind": "voice", "model": "higgs-voice", "file": spec.name, "sha256": spec.sha256, "size": spec.size}
        with pytest.raises(Exception) as e:
            await file_transfer.send_file(rig.remote.client, t, rig.src / spec.name, lambda *a: None, lambda: False)
        assert "hasn't received your license acceptance" in str(getattr(e.value, "message", e.value))
        await rig.client.post("/config/voice/license", json={"model": "chatterbox"})
        await rig.client.post("/config/voice/pc/license", json={"id": PC, "model": "chatterbox"})
        await file_transfer.send_file(rig.remote.client, t, rig.src / spec.name, lambda *a: None, lambda: False)

    @pytest.mark.asyncio

    async def test_install_a_voice_on_the_other_pc_and_use_it(self, rig):
        await rig.client.post("/config/voice/license", json={"model": "chatterbox"})
        r = await rig.client.post("/config/voice/pc/install", json={"id": PC, "source": "gaming-pc", "model": "chatterbox"})      # (accepts it for that PC too)
        assert r.status_code == 200 and r.json()["model"] == "chatterbox"
        for _ in range(600):
            j = (await rig.client.get(f"/config/voice/pc/job?id={PC}")).json()
            if j["state"] != "running":
                break
            await asyncio.sleep(0.05)
        assert j["state"] == "done", j
        assert rig.c_engine.model_key == "chatterbox" and rig.c_engine.installed_models() == ["chatterbox"] and rig.c_engine.state == "ready"
        assert await until(lambda: ((rig.remote.report or {}).get("voice") or {}).get("installedModels") == ["chatterbox"])
        v = rig.remote.report["voice"]
        assert v["modelName"] == "Chatterbox voice" and v["installedModels"] == ["chatterbox"]
        cfg = json.loads((rig.c_engine.folder / "server.json").read_text(encoding="utf-8"))["models"][0]
        assert (cfg["family"], cfg["task"]) == ("chatterbox", "clon")

    @pytest.mark.asyncio

    async def test_a_second_voice_beside_the_first_and_removing_just_one(self, rig):
        for key in ("higgs", "qwen3tts"):
            await rig.client.post("/config/voice/license", json={"model": key})
            await rig.client.post("/config/voice/pc/install", json={"id": PC, "source": "gaming-pc", "model": key})
            for _ in range(600):
                if (await rig.client.get(f"/config/voice/pc/job?id={PC}")).json()["state"] != "running":
                    break
                await asyncio.sleep(0.05)
        assert rig.c_engine.installed_models() == ["higgs", "qwen3tts"] and rig.c_engine.model_key == "qwen3tts"
        d = (await rig.client.post("/config/voice/pc/select", json={"id": PC, "model": "higgs"})).json()
        assert d["model"] == "higgs" and rig.c_engine.model_key == "higgs"
        d = (await rig.client.post("/config/voice/pc/uninstall", json={"id": PC, "model": "qwen3tts"})).json()
        assert rig.c_engine.installed_models() == ["higgs"] and (rig.c_engine.models_dir / "higgs.gguf").is_file() and not (rig.c_engine.models_dir / "qwen3tts.gguf").exists()
        assert (await rig.client.post("/config/voice/pc/select", json={"id": PC, "model": "nope"})).status_code == 400

    @pytest.mark.asyncio

    async def test_an_old_courier_style_call_without_a_model_still_means_higgs(self, rig):
        info = await rig.remote.client.voice_get("fit")
        assert info["model"] == "higgs" and info["files"][-1]["name"] == "higgs.gguf"


# ---- the Voice tab's script, run under Node with a stand-in page (the same harness as test_voice_steps.py) -------------------------------------------------
from tests.test_voice_steps import CARD, needs_node, overview as steps_overview, plain, run          # noqa: E402


# (an installed voice also draws the clips card, which asks for its own list: the stand-in page answers it with an empty one)
FETCH = "global.fetch = async url => ({ ok: true, json: async () => String(url).includes('clips') ? { pc: 'this', onThisPc: true, formats: '', clips: [] } : OV }); "


def with_models(**kw):
    ov = steps_overview(**kw)
    for m in ov["models"]:
        if m["key"] == "higgs":
            m["licenseNote"] = ve.VOICE_MODELS["higgs"].license_note
        if m["key"] == "qwen3tts":
            m["oneLine"], m["sizeBytes"] = ve.VOICE_MODELS["qwen3tts"].one_line, ve.VOICE_MODELS["qwen3tts"].file.size
    return ov


@needs_node
def test_setup_offers_the_voices_it_is_given_and_the_higgs_license_note():
    h = run(with_models(), "vcRender()")["html"]
    t = plain(h)
    assert 'id="vcSelModel-this"' in h and re.findall(r'<option value="(\w+)"', h.split('id="vcSelModel-this"')[1].split("</select>")[0]) == list(KEYS[:3])      # (this page test uses its own three-voice overview; the fourth row is checked in test_voice_breeze.py)
    assert "license" in t and "I have read and agree to the Boson AI" in t and ve.VOICE_MODELS["higgs"].license_note in t
    assert not re.search(r"\bfree\b", t.replace("memory free for the game", "").replace("keeps memory free", ""), re.I)


@needs_node
def test_choosing_a_voice_that_is_not_installed_shows_its_own_license_and_asks_before_installing():
    h = run(with_models(), "vcChooseModel('qwen3tts'); vcRender()")["html"]
    t = plain(h)
    assert "I have read and agree to the Qwen team (Alibaba) license" in t and "You only need to agree once per voice, and it covers every PC you install Qwen3-TTS on." in t
    assert ve.VOICE_MODELS["higgs"].license_note not in t and "About 2.5 GB to download." in t
    r = run(with_models(), "vcChooseModel('qwen3tts'); vcTick.qwen3tts = true; await vcNext('this')")
    assert r["posts"] == [["/config/voice/license", {"model": "qwen3tts"}], ["/config/voice/install", {"model": "qwen3tts"}]]
    r = run(with_models(), "vcChooseModel('chatterbox'); vcTick.chatterbox = true; await vcNext('this'); ")
    assert r["posts"][-1] == ["/config/voice/install", {"model": "chatterbox"}]


@needs_node
def test_a_license_already_accepted_for_one_voice_is_not_asked_again_for_it():
    ov = with_models(thisPc={"licenseOk": False, "gpu": CARD, "ramGb": 32, "licenses": {"higgs": False, "qwen3tts": True, "chatterbox": False}})
    r = run(ov, "vcChooseModel('qwen3tts'); await vcNext('this')")
    assert r["posts"] == [["/config/voice/install", {"model": "qwen3tts"}]]


@needs_node
def test_choosing_an_installed_voice_just_uses_it_and_a_pc_can_have_two():
    ov = with_models(thisEngine={"installed": True, "state": "ready", "label": "Running", "ready": True, "model": "higgs", "install": None},
                     thisPc={"licenseOk": True, "gpu": CARD, "ramGb": 32, "installedModels": ["higgs", "chatterbox"]})
    r = run(ov, FETCH + "vcChooseModel('chatterbox')")
    assert r["posts"] == [["/config/voice/model", {"model": "chatterbox"}]]
    pcs = ov["pcs"]
    pcs[0]["voice"] = {"installed": True, "state": "ready", "label": "Running", "ready": True, "model": "higgs", "installedModels": ["higgs", "qwen3tts"]}
    r = run(with_models(pcs=pcs, location="msi"), FETCH + "vcChooseModel('qwen3tts')")
    assert r["posts"] == [["/config/voice/pc/select", {"id": "msi", "model": "qwen3tts"}]]


@needs_node
def test_the_uninstall_question_names_the_voice_and_keeps_the_other_one():
    ov = with_models(thisEngine={"installed": True, "state": "ready", "label": "Running", "ready": True, "model": "qwen3tts", "install": None},
                     thisPc={"licenseOk": True, "gpu": CARD, "ramGb": 32, "installedModels": ["higgs", "qwen3tts"]}, model="qwen3tts")
    r = run(ov, "vcAskUninstall('this'); el('vcBody').innerHTML = el('vcModalBox').innerHTML")
    t = plain(r["html"])
    assert "Uninstall Qwen3-TTS voice?" in t and "This removes the Qwen3-TTS voice model from this device. Higgs voice stays." in t
    r = run(ov, FETCH + "vcAskUninstall('this'); await vcConfirmUninstall()")
    assert r["posts"] == [["/config/voice/uninstall", {"model": "qwen3tts"}]]
    only = with_models(thisEngine={"installed": True, "state": "ready", "label": "Running", "ready": True, "model": "higgs", "install": None},
                       thisPc={"licenseOk": True, "gpu": CARD, "ramGb": 32, "installedModels": ["higgs"]})
    t = plain(run(only, "vcAskUninstall('this'); el('vcBody').innerHTML = el('vcModalBox').innerHTML")["html"])
    assert "Uninstall Higgs voice?" in t and "This removes the voice engine and the voice model from this device." in t
