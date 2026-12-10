"""Voice volume (2026-12-09): an evened copy of a voice sample goes to the engine; the stored sample, the finished line and Inworld are never touched.

Stand-ins only: made-up samples of noise bursts, the fake engine program of tests/voice_helpers.py, the in-memory client."""
import array
import base64
import io
import math
import random
import wave

import pytest
from fastapi.testclient import TestClient

import local_guard
import voice_courier
import voice_engine as ve
import voice_volume as vv
from tests.test_voice_voxcpm2_moss import fake
from tests.voice_helpers import make_engine

RATE = 24000
OWN = "http://127.0.0.1:8000"
JSON = {"X-MultiProxy": "1", "Content-Type": "application/json"}


def sample(level_db: float = -30.0, seconds: float = 4.0, peak_spikes: bool = False, rate: int = RATE, channels: int = 1) -> bytes:
    """Bursts of noise (words) with gaps between, at about `level_db` speech level; `peak_spikes` adds a few loud clicks."""
    random.seed(7)
    amp = 32768 * 10 ** (level_db / 20)
    a = array.array("h")
    for i in range(int(rate * seconds) // 480):
        loud = (i // 8) % 2 == 0
        for _ in range(480 * channels):
            a.append(max(-32768, min(32767, int(random.gauss(0, amp) if loud else random.gauss(0, amp / 400)))))
    if peak_spikes:
        for at in (3000, 9000, 15000):
            a[at] = 32000
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(a.tobytes())
    return b.getvalue()


def level_of(data: bytes) -> float:
    a, ch, rate = vv._read_wav(data)
    return vv.speech_level_db(a, ch, rate)


def peak_of(data: bytes) -> float:
    a, _, _ = vv._read_wav(data)
    return 20 * math.log10(max(max(a), -min(a)) / 32768)


class TestTheEvenedCopy:
    def test_a_quiet_and_a_loud_sample_both_reach_the_step_five_level(self):
        quiet, loud = sample(-38), sample(-24)
        for src in (quiet, loud):
            assert level_of(vv.even_out(src, 5)) == pytest.approx(vv.target_db(5), abs=0.3)

    def test_each_step_below_five_moves_the_target_one_and_a_half_decibels_and_above_five_eight_tenths(self):
        src = sample(-30)
        levels = [level_of(vv.even_out(src, n)) for n in (1, 5, 10)]
        assert vv.target_db(5) == -21.0 and vv.target_db(1) == -27.0 and vv.target_db(10) == pytest.approx(-17.0)          # (above 5 the steps are smaller: the top is pulled in so a line does not clip)
        assert levels[1] - levels[0] == pytest.approx(6.0, abs=0.4) and levels[2] - levels[1] == pytest.approx(4.0, abs=0.5)

    def test_peaks_are_held_at_minus_one_by_a_limiter_and_the_level_is_not_lowered_to_fit_a_click(self):
        src = sample(-30, peak_spikes=True)
        out = vv.even_out(src, 10)
        assert peak_of(out) <= -0.9
        assert level_of(out) == pytest.approx(vv.target_db(10), abs=1.5)          # the clicks are pulled in; the speech still gets (about) its level

    def test_step_ten_does_not_clip(self):
        out = vv.even_out(sample(-34, peak_spikes=True), 10)
        a, _, _ = vv._read_wav(out)
        assert max(max(a), -min(a)) < 32767 and sum(1 for s in a if abs(s) >= 32700) == 0

    def test_the_boost_is_at_most_eighteen_and_the_cut_at_most_twelve(self):
        very_quiet = sample(-50)
        assert level_of(vv.even_out(very_quiet, 5)) == pytest.approx(level_of(very_quiet) + vv.MAX_BOOST_DB, abs=0.3)
        very_loud = sample(-3)
        assert level_of(vv.even_out(very_loud, 1)) == pytest.approx(level_of(very_loud) - vv.MAX_CUT_DB, abs=1.0)

    def test_a_clip_that_cannot_be_read_or_has_no_speech_goes_through_as_it_is(self):
        for junk in (b"", b"not a wav at all", b"RIFF" + b"\x00" * 40, sample(-90), sample(rate=4000)):
            assert vv.even_out(junk, 5) == junk
        a = array.array("h", [0] * 24000)
        silent = io.BytesIO()
        with wave.open(silent, "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(RATE), w.writeframes(a.tobytes())
        assert vv.even_out(silent.getvalue(), 5) == silent.getvalue()

    def test_a_clip_already_at_the_level_is_the_same_bytes(self):
        src = vv.even_out(sample(-35), 5)
        assert vv.even_out(src, 5) == src

    def test_stereo_keeps_its_shape_and_rate(self):
        out = vv.even_out(sample(-40, channels=2, rate=48000), 5)
        with wave.open(io.BytesIO(out)) as w:
            assert (w.getnchannels(), w.getframerate(), w.getsampwidth()) == (2, 48000, 2)

    def test_it_is_made_once_per_sample_and_step(self, monkeypatch):
        vv._CACHE.clear()
        calls = []
        real = vv.even_out
        monkeypatch.setattr(vv, "even_out", lambda d, s: calls.append(s) or real(d, s))
        src = sample(-36)
        a = vv.evened(src, 5)
        assert vv.evened(src, 5) is a and calls == [5]
        vv.evened(src, 6)
        assert calls == [5, 6]
        vv.evened(sample(-33), 5)
        assert calls == [5, 6, 5]

    def test_a_failure_inside_hands_back_the_sample_untouched(self, monkeypatch):
        vv._CACHE.clear()
        monkeypatch.setattr(vv, "even_out", lambda d, s: 1 / 0)
        src = sample(-36)
        assert vv.evened(src, 5) == src

    def test_steps_are_brought_into_one_to_ten(self):
        assert [vv.clean_step(x) for x in (0, 1, 5, 10, 99, "7", "x", None, True)] == [1, 1, 5, 10, 10, 7, 5, 5, 5]
        assert [vv.clean_step_or_none(x) for x in (0, 1, 10, 11, None, True, "4")] == [None, 1, 10, None, None, None, 4]


def ref_in(body: dict) -> bytes:
    return base64.b64decode(body["voice_ref"]["data"])


class TestWhatTheEngineIsGiven:
    @pytest.mark.asyncio
    async def test_on_the_engine_gets_an_evened_copy_and_the_stored_bytes_are_untouched(self, tmp_path):
        engine, src, _ = make_engine(tmp_path)
        fake(engine, src)
        await engine.select_model("mossnano")
        original = sample(-32)
        kept = bytes(original)
        body = engine._speech_body("Hello.", original, None, 1, None, None, "")
        assert level_of(ref_in(body)) == pytest.approx(-21.0, abs=0.3) and original == kept
        await engine.close()

    @pytest.mark.asyncio
    async def test_off_sends_exactly_the_bytes_it_always_did(self, tmp_path):
        engine, src, _ = make_engine(tmp_path)
        fake(engine, src)
        await engine.select_model("mossnano")
        engine.set_volume(on=False)
        original = sample(-32)
        assert ref_in(engine._speech_body("Hello.", original, None, 1, None, None, "")) == original
        await engine.close()

    @pytest.mark.asyncio
    async def test_the_slider_moves_the_level_and_it_is_kept_across_a_restart(self, tmp_path):
        engine, src, _ = make_engine(tmp_path)
        fake(engine, src)
        await engine.select_model("mossnano")
        assert engine.volume_setting() == {"on": True, "step": 5}
        engine.set_volume(step=9)
        assert level_of(ref_in(engine._speech_body("Hi.", sample(-32), None, 1, None, None, ""))) == pytest.approx(vv.target_db(9), abs=0.4)
        assert engine.set_volume(step=40) == {"on": True, "step": 10} and engine.set_volume(on=False, step="junk") == {"on": False, "step": 5}
        again, _, _ = make_engine(tmp_path)
        assert again.volume_setting() == {"on": False, "step": 5}
        await engine.close()
        await again.close()

    @pytest.mark.asyncio
    async def test_a_voice_with_custom_has_its_own_step_and_the_others_keep_the_general_one(self, tmp_path):
        engine, src, _ = make_engine(tmp_path)
        fake(engine, src)
        await engine.select_model("mossnano")
        engine.volume_for = lambda v: 8 if v == "gisli" else None
        original = sample(-32)
        with engine.volume_scope("gisli"):
            mine = level_of(ref_in(engine._speech_body("Hi.", original, None, 1, None, None, "")))
        with engine.volume_scope("other"):
            other = level_of(ref_in(engine._speech_body("Hi.", original, None, 1, None, None, "")))
        assert mine == pytest.approx(vv.target_db(8), abs=0.4) and other == pytest.approx(vv.target_db(5), abs=0.4)
        engine.set_volume(on=False)
        with engine.volume_scope("gisli"):          # Off: Custom is ignored too
            assert ref_in(engine._speech_body("Hi.", original, None, 1, None, None, "")) == original
        await engine.close()

    @pytest.mark.asyncio
    async def test_a_step_sent_with_the_line_wins_over_this_devices_own(self, tmp_path):
        engine, src, _ = make_engine(tmp_path)
        fake(engine, src)
        await engine.select_model("mossnano")
        token = voice_courier.set_line_volume({"volume": {"on": True, "step": 2}})
        try:
            with engine.volume_scope("anyone"):
                got = level_of(ref_in(engine._speech_body("Hi.", sample(-32), None, 1, None, None, "")))
        finally:
            vv.LINE_VOLUME.reset(token)
        assert got == pytest.approx(vv.target_db(2), abs=0.4)
        token = voice_courier.set_line_volume({"volume": {"on": False, "step": 2}})
        try:
            original = sample(-32)
            assert ref_in(engine._speech_body("Hi.", original, None, 1, None, None, "")) == original
        finally:
            vv.LINE_VOLUME.reset(token)
        await engine.close()

    @pytest.mark.asyncio
    async def test_a_line_with_no_sample_and_the_finished_line_are_not_touched(self, tmp_path):
        engine, src, _ = make_engine(tmp_path)
        fake(engine, src)
        await engine.select_model("mossnano")
        assert "voice_ref" not in engine._speech_body("Hi.", None, None, None, None, None, "")

    def test_the_remote_engine_sends_the_voices_step(self):
        from voice_remote import RemoteVoiceEngine
        r = RemoteVoiceEngine(None, lambda: "", lambda: None, volume_fn=lambda v: {"on": True, "step": 8 if v == "gisli" else 5})
        assert r._with_volume({}, "gisli")["volume"] == {"on": True, "step": 8} and r._with_volume({}, "x")["volume"]["step"] == 5
        assert "volume" not in RemoteVoiceEngine(None, lambda: "", lambda: None)._with_volume({}, "x")

    def test_inworld_is_never_given_an_evened_sample(self):
        import inspect
        import voice_inworld_cloud
        assert "voice_volume" not in inspect.getsource(voice_inworld_cloud)


@pytest.fixture()
def guarded(proxy_module):
    local_guard.ENABLED = True
    return TestClient(proxy_module.app, base_url=OWN)


class TestTheSavedSettingsAndRoutes:
    def test_the_general_setting_is_saved_and_clamped(self, guarded, proxy_module):
        eng = proxy_module.voice_handles.engine
        assert guarded.post("/config/voice/volume", json={"on": False, "step": 7}, headers=JSON).json() == {"on": False, "step": 7}
        assert eng.volume_setting() == {"on": False, "step": 7}
        assert guarded.post("/config/voice/volume", json={"step": 99}, headers=JSON).json() == {"on": False, "step": 10}          # what is left out stays
        assert guarded.post("/config/voice/volume", json={"on": "yes"}, headers=JSON).json()["on"] is False                       # not a true/false: ignored
        assert guarded.post("/config/voice/volume", json={"on": True, "step": 5}, headers=JSON).json() == {"on": True, "step": 5}

    def test_a_voices_own_step_is_saved_in_its_own_record_and_the_engine_finds_it_by_voice(self, guarded, proxy_module, tmp_path, monkeypatch):
        store = proxy_module._auto_voices.store
        monkeypatch.setattr(store, "path", tmp_path / "npc-voices" / "automatic-voices.json")          # (never the checkout's own file)
        monkeypatch.setitem(store.data, "npcs", {})
        store.update_npc("gisli-198b5", uuid="u-gisli", name="Gisli", voice="gisli-v", op="x")
        assert guarded.post("/config/voice/automatic/volume", json={"uuid": "u-gisli", "volume": 7}, headers=JSON).status_code == 200
        assert proxy_module.voice_handles.engine.line_volume_for("gisli-v") == {"on": True, "step": 7}
        assert proxy_module.voice_handles.engine.line_volume_for("someone-else")["step"] == proxy_module.voice_handles.engine.volume_step
        assert guarded.post("/config/voice/automatic/volume", json={"uuid": "u-gisli", "volume": None}, headers=JSON).status_code == 200
        assert proxy_module.voice_handles.engine.line_volume_for("gisli-v")["step"] == proxy_module.voice_handles.engine.volume_step

    def test_a_bad_step_or_an_unknown_voice_is_refused(self, guarded):
        for body in ({"uuid": "nobody", "volume": 5}, {"uuid": "u-gisli", "volume": 11}, {"uuid": "u-gisli", "volume": "x"}, {"volume": 5}):
            assert guarded.post("/config/voice/automatic/volume", json=body, headers=JSON).status_code == 400

    @pytest.mark.parametrize("path", ["/config/voice/volume", "/config/voice/automatic/volume"])
    def test_a_web_page_cannot_reach_either_route(self, guarded, path):
        assert guarded.post(path, json={}, headers={**JSON, "Origin": "https://evil.example"}).status_code == 403
        assert guarded.post(path, json={}, headers={**JSON, "Host": "evil.example:8000"}).status_code == 403
        assert guarded.post(path, json={}, headers={**JSON, "Sec-Fetch-Site": "cross-site"}).status_code == 403
        assert guarded.post(path, content=b"{}", headers={"Content-Type": "application/json"}).status_code == 403
        assert guarded.post(path, content=b"on=1", headers={"X-MultiProxy": "1", "Content-Type": "text/plain"}).status_code == 415

    def test_the_voice_tab_data_carries_the_setting_and_the_card_is_in_the_page(self, proxy_module):
        import voice_volume_ui
        assert "vvCard()" in proxy_module.voice_ui.VOICE_JS and "Even out voices" in voice_volume_ui.JS
        assert voice_volume_ui.WORDS["sub"] == "Turn on to bring voices to a steadier volume."
        assert proxy_module.voice_handles.engine.status()["volume"] == {"on": True, "step": 5}


# ---- the card and the pop-up row, drawn by the page's own script under Node (a tiny stand-in for the browser) ----
import json
import shutil
import subprocess

import voice_volume_ui
import npc_voices_ui
from tests.test_npc_voices_card import PRELUDE, text_of

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node isn't installed")


def run_js(snippet, tmp_path):
    f = tmp_path / "vv_test.js"
    f.write_text(PRELUDE + "let vcOv = null; function vcRender() {}\n" + voice_volume_ui.JS + npc_voices_ui.JS + "\nconst OUT = {};\n" + snippet + "\nconsole.log(JSON.stringify(OUT));\n", encoding="utf-8")
    r = subprocess.run([NODE, str(f)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


@needs_node
def test_the_card_says_what_the_mockup_says_and_greys_in_place_when_off(tmp_path):
    out = run_js("""
      vcOv = { volume: { on: true, step: 5 } }; OUT.on = vvCard();
      vcOv = { volume: { on: false, step: 7 } }; OUT.off = vvCard();
      vcOv = null; OUT.none = vvCard();
    """, tmp_path)
    on, off = out["on"], out["off"]
    assert text_of(on).replace("&#9654;", "▶") == ("Voice volume Turn on to bring voices to a steadier volume. Even out voices On Off "
                           "Volume of all voices ▶ Play a test line 5 1 · Quiet 5 · Normal 10 · Loud 5 is normal. Changes apply from the next line.")
    assert 'title="Brings voices to a steadier volume."' in on and 'title="Hear how loud voices are now."' in on and "disabled" not in on
    assert 'title="Plays voices as they were made."' in off and off.count('title="Turn on Even out voices to adjust volume or play a test line."') == 3          # button, slider and its scale
    assert off.count("disabled") == 2 and 'class="vv-slide vv-off"' in off and 'class="vv-scale vv-off"' in off and 'value="7"' in off          # greyed, not hidden; the number is kept
    assert 'style="--p:0.4444444444444444"><b id="vvStepN">5</b><input type="range"' in on and 'oninput="vvMove(this)"' in on          # the number sits over the dot, before the slider
    assert 'id="vvWarn"' in on and 'id="vvWarn"' in off and out["none"] == ""          # (the warning line's room is always there)


@needs_node
def test_the_voice_pop_up_row_follows_the_mockup_and_greys_when_off(tmp_path):
    out = run_js("""
      vcOv = { volume: { on: true, step: 5 } };
      OUT.same = nvVolumeRow({ row: { name: 'Gisli' }, volCustom: false, volStep: 5 });
      OUT.custom = nvVolumeRow({ row: { name: 'Gisli' }, volCustom: true, volStep: 7 });
      vcOv = { volume: { on: false, step: 5 } };
      OUT.off = nvVolumeRow({ row: { name: 'Gisli' }, volCustom: true, volStep: 7 });
    """, tmp_path)
    hint = "Custom sets a separate volume for Gisli (5 is normal). Click Save & remake to hear it."
    assert text_of(out["same"]).replace("&amp;", "&") == "Volume Same as the other voices Custom " + hint and "range" not in out["same"]
    assert text_of(out["custom"]).replace("&amp;", "&") == "Volume Same as the other voices Custom 7 1 · Quiet 5 · Normal 10 · Loud " + hint and 'id="nvVol"' in out["custom"] and 'value="7"' in out["custom"]
    assert out["off"].startswith('<span title="Turn on Even out voices to set a custom volume.">') and out["off"].count("disabled") == 2 and "range" not in out["off"]
