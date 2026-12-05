"""The Courier's build number and an older Courier (2026-10-06): the main device can tell which device's Courier is out of date, and says so plainly, for the Other devices
tab, the Overview, and any voice that device cannot run (a Courier built before Qwen3-TTS and Chatterbox knows Higgs only).
"""
import re

import pytest

import courier as cr
import other_pcs as op
import overview
import voice_courier
from tests.test_overview import base
from tests.test_voice_courier import PC, rig  # noqa: F401  (rig is a fixture)

pytestmark = pytest.mark.asyncio


class TestTheFacts:
    async def test_a_courier_with_no_number_or_a_lower_one_is_older(self):
        assert op.courier_is_older({"courier": {"version": "1.0.0"}}) is True
        assert op.courier_is_older({"courier": {"build": 0}}) is True
        assert op.courier_is_older({"courier": {"build": op.MIN_COURIER_BUILD}}) is False
        assert op.courier_is_older({"courier": {"build": op.MIN_COURIER_BUILD + 5}}) is False
        assert op.courier_is_older(None) is False and op.courier_is_older({}) is False, "nothing reported yet: not called old"

    async def test_this_courier_is_not_older_than_the_main_device_that_ships_with_it(self):
        assert cr.COURIER_BUILD >= op.MIN_COURIER_BUILD
        assert cr.COURIER_BUILD == 41 and op.MIN_COURIER_BUILD == 1, "build 41 carries a voice SkyrimNet registers again under the same name replacing the clip and words kept on the device (voice_courier.py, courier.py, voice_clips.py: clips/add with replace); build 40 carries the changes made after signed build 39 (decision_engine.py and other_pcs.py, from the 5.0.0 final-candidate full regression); build 39 carries the CPU figure and the AMD card temperature in the report, for the Overview's Machines card (courier.py, courier_system.py); build 38 carries the warning lines reworded in Gemini's words after signed build 37 (the 17 \"<Section> warnings use Gemini's words\" items, 41 Courier files); build 37 carries the change made after signed build 36 (voice_engine.py: after a restart, the voice gets the last-used voices ready again); build 36 carries the changes made after signed build 35 (decision_engine.py: every engine copy recorded and stopped by id, for Restart and Shut down on another device; courier.py, voice_engine.py, voice_service.py, hidden_process.py, stt_local.py: a stuck voice frees itself, the voice/free route, engines tied to the Courier and never two); build 35: the voice clips list is quick on a device with many voices (voice_clips.py listing, voice_courier.py and clips_cache.py, now a Courier file); build 34: Breeze keeps 128 voices ready (voice_engine.py, voice_service.py, voice_inworld.py); build 33 carries speech to text on a device of your choice (courier.py, courier_client.py and stt_courier.py: Qwen3-ASR and Moonshine installed and run on the Courier); build 32 carries the streaming voice speed fix (voice_courier.py, voice_engine.py); build 31 carries the voice engine move to audio.cpp v0.9.7 (voice_engine.py: the pinned engine files; a Courier on build 30 refuses the v0.9.7 files a MultiProxy sends); build 30 carries Quick Test show and speak (courier.py, voice_courier.py, voice_engine.py, voice_breezecpp.py: the preview route and the as-written and test line fields); build 29 carries the change to decision_engine.py made after signed build 28 (the extra local decision models d3-nano and d1-3B); build 28 carries the change to other_pcs.py made after signed build 27 (a signed file must match the repository); build 27 carries the Courier-side changes made after signed build 26 (courier.py and voice_courier.py: the streaming voice relay; voice_engine.py; courier_ui.py; decision_engine.py; gpu_guard.py; local_models.py; manual_start.py; installer_helper.py); build 26 carries the Courier-side changes made after signed build 25 (decision_engine.py, gpu_guard.py, local_engine_settings.py, local_models.py, voice_engine.py); build 25 carries the Courier-side changes made after signed build 24 (courier.py and voice_courier.py: Hear emotions on another device; voice_engine.py: the two new voices; decision_engine.py: the Restarting mark); build 24 carries the Breeze emotion strength (voice_courier.py and voice_engine.py run inside the Courier); build 23 carries the Courier-side changes made after signed build 22 (courier_adapters.py, local_models.py, gpu_guard.py and the others); build 22 carries the Breeze graphics memory warning fix (voice_engine.py no longer counts the memory the voice already holds); build 21 carries the 4.3.0 Courier-side changes (the four voice choices and the clip-slot settings in voice_engine.py, voice_courier.py and courier.py, plus claude_courier.py, copilot_courier.py, courier_system.py, local_models.py and other_pcs.py); build 20 carries the Breeze voice and the engine upgrade voice files (voice_engine.py, voice_courier.py, voice_remote.py, voice_wiring.py, voice_service.py and the others that changed); build 19 carries the 4.2.1 Courier-side changes (claude_thinking.py and the thinking switch in claude_courier.py, the parallel stop in local_models.py, the off-loop stop in voice_engine.py); build 18 carries the last 4.2.0 wording fix (the one pictures sentence in claude_courier.py); build 17 carries the Claude pictures, the card usage readings and the other 4.2.0 Courier-side changes (claude_courier.py, copilot_courier.py, benchmarks_cardusage.py and the benchmarks files); build 16 carries the voice clip fix (voice_clips.py cleaning and the retry in voice_engine.py run inside the Courier); build 15 carries the voice refusal fix (voice_engine.py explain_refusal and the refused_busy answer in voice_courier.py run inside the Courier); build 14 takes an exact engine update for any build (engine-exact-update.v2); build 13 took one still on the newest-30 list (v1); build 12 runs benchmarks for the main PC (protocol 1; benchmarks_courier.py and the runner joined the Courier files); build 11 is the final 4.1 Courier (the Courier start program, engine wording, Brotli); build 10 is the 1.10 test build (download_meter.py joined the Courier files); build 9 carries the moved-service start and the Linux process-group fix (1.9); build 8 the security round three fixes; build 7 was the first with one number (1.7); build 6 was the first with the updater; the oldest the main device supports is unchanged"

    async def test_the_voices_a_courier_can_run(self):
        assert op.courier_voice_models({"voice": {"supportedModels": ["higgs", "chatterbox"]}}) == ["higgs", "chatterbox"]
        assert op.courier_voice_models({"voice": {"licenses": {"higgs": True, "qwen3tts": False}}}) == ["higgs", "qwen3tts"]
        assert op.courier_voice_models({"voice": {"state": "stopped"}}) == ["higgs"], "an old Courier that says nothing runs Higgs only"
        assert op.courier_voice_models({"courier": {}}) == [], "no voice block: no voice"

    async def test_the_license_answer_points_at_the_device_that_is_older(self):
        assert voice_courier.license_mismatch_text("2", "1") == "Courier needs update · The Courier on this device needs an update."
        assert "MultiProxy needs update · MultiProxy on your main device needs to be updated." in voice_courier.license_mismatch_text("1", "2")
        assert voice_courier.license_mismatch_text("x", "1").endswith("The Courier on this device needs an update.")


class TestTheCourierReportsItsBuild:
    async def test_the_report_carries_the_build_and_the_voices(self, rig):
        rep = await rig.courier.report(fresh=True)
        assert rep["courier"]["build"] == cr.COURIER_BUILD and "built" in rep["courier"]
        assert rep["voice"]["supportedModels"] == ["higgs", "qwen3tts", "voxcpm2", "mossnano", "chatterbox", "breeze"]
        j = [s for s in rig.remotes.all() if s.id == PC][0].to_json()
        assert j["courierBuild"] == cr.COURIER_BUILD and j["courierOlder"] is False

    async def test_the_stamp_is_read_from_the_file_next_to_the_courier(self, tmp_path, monkeypatch):
        monkeypatch.setattr(cr, "__file__", str(tmp_path / "courier.py"))
        assert cr.read_built() == ""
        (tmp_path / "courier-build.txt").write_text("2026-10-06-abc1234\n", encoding="utf-8")
        assert cr.read_built() == "2026-10-06-abc1234"


def make_old(rig):
    """What a Courier built before the build number and the new voices reports: no build, and a voice block without the list of voices or the licenses by voice."""
    rep = rig.remote.report
    rep["courier"].pop("build", None)
    rep["courier"].pop("built", None)
    rep["voice"].pop("supportedModels", None)
    rep["voice"].pop("licenses", None)


class TestAnOldCourierAskedForAVoiceItCannotRun:
    async def test_chatterbox_and_qwen_are_refused_with_the_right_device_named(self, rig):
        make_old(rig)
        for key, name in (("chatterbox", "Chatterbox voice"), ("qwen3tts", "Qwen3-TTS voice")):
            r = await rig.client.post("/config/voice/pc/license", json={"id": PC, "model": key})
            assert r.status_code == 409, r.text
            assert r.json()["detail"] == f"Courier needs update · Courier on `{PC}` needs an update."
            r = await rig.client.post("/config/voice/pc/install", json={"id": PC, "source": "gaming-pc", "model": key})
            assert r.status_code == 409 and "needs an update" in r.json()["detail"] and "gaming" not in r.json()["detail"].lower()

    async def test_higgs_still_works_on_it(self, rig):
        make_old(rig)
        r = await rig.client.post("/config/voice/pc/license", json={"id": PC, "model": "higgs"})
        assert r.status_code == 200, r.text

    async def test_a_current_courier_takes_every_voice(self, rig):
        for key in ("higgs", "qwen3tts", "chatterbox"):
            assert (await rig.client.post("/config/voice/pc/license", json={"id": PC, "model": key})).status_code == 200

    async def test_the_old_couriers_own_answer_is_replaced_by_the_line_that_names_the_device(self, rig, monkeypatch):
        async def old_answer(*a, **k):
            e = Exception("old")
            e.status, e.message = 409, "That isn't the license version this PC knows. Check for a MultiProxy update on your gaming PC."
            raise e
        monkeypatch.setattr(rig.remote.client, "voice_post", old_answer)
        r = await rig.client.post("/config/voice/pc/license", json={"id": PC, "model": "chatterbox"})
        assert r.status_code == 409 and r.json()["detail"] == f"Courier needs update · Courier on `{PC}` needs an update."

    async def test_the_overview_tells_the_page_which_voices_each_device_can_run(self, rig):
        make_old(rig)
        d = (await rig.client.get("/config/voice/overview")).json()
        p = [x for x in d["pcs"] if x["id"] == PC][0]
        assert p["supportedModels"] == ["higgs"] and p["courierOlder"] is True and p["hasVoice"] is True


class TestTheOverviewRow:
    async def test_an_older_courier_gives_an_amber_row(self):
        pcs = [dict(base()["machines"][1] and {"id": "Laptop", "online": True, "gpu": "RTX 4060", "program": "LM Studio", "models": [], "problem": None, "coveredBy": None,
                                              "usedMb": None, "totalMb": None, "courierOlder": True})]
        d = base(pcs=pcs)
        row = [m for m in d["machines"] if m["name"] == "Laptop"][0]
        assert row["level"] == "warn" and row["word"] == "Courier needs update"
        pcs[0]["courierOlder"] = False
        assert [m for m in base(pcs=pcs)["machines"] if m["name"] == "Laptop"][0]["word"] == "Online"
