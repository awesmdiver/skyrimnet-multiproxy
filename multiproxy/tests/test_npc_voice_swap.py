"""Unique NPC voices, part 1: the dashboard client, the eligibility rule, the designed voice, the one-NPC write path and the restore, against a stand-in dashboard (no real SkyrimNet)."""
import asyncio
import io
import json
import threading
import wave
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import npc_voice_design as nvd
import npc_voice_swap as nvs
import skyrimnet_dashboard as sd
from tests.fake_skyrimnet_dashboard import FakeSkyrimNet


def wav(seconds=1.0):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(b"\x00\x01" * int(24000 * seconds))
    return b.getvalue()


class FakeEngine:
    def __init__(self):
        self.calls = []

    async def design_clip(self, description, sentence, seed):
        self.calls.append((description, sentence, seed))
        return wav(0.5 + (seed % 7) / 100)


class World:
    def __init__(self, tmp_path, idle=None):
        self.fake = FakeSkyrimNet()
        self.key = self.fake.add_npc("00AB12", "Lydia", race="Nord", gender="female")
        self.fake.add_npc("00AB99", "Player", key=None, isPlayer=True)
        self.dash = sd.Dashboard("http://127.0.0.1:8080", self.fake)
        self.engine = FakeEngine()
        self.registered = []
        self.swapper = nvs.NpcVoiceSwapper(self.dash, tmp_path / "npc", self.engine, self.register, idle=idle, wait_idle_s=0.3)
        self.npc = self.dash.nearby()[0]

    async def register(self, title, clip, words):
        self.registered.append((title, len(clip), words))
        return f"voice_{len(self.registered)}"

    def run(self, coro):
        return asyncio.new_event_loop().run_until_complete(coro)

    def writes(self):
        return [c for c in self.fake.calls if c[0] in ("POST", "DELETE")]


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


# ---- the client ----
def test_only_this_pc_is_talked_to():
    for bad in ("http://example.com:8080", "http://192.168.1.5:8080", "https://127.0.0.1:8080", "http://user@127.0.0.1:8080", "ftp://127.0.0.1"):
        with pytest.raises(sd.NotLocal):
            sd.Dashboard(bad)
    for good in ("http://127.0.0.1:8080", "http://localhost:8080"):
        assert sd.Dashboard(good, FakeSkyrimNet()).base.startswith("http://")


def test_nearby_leaves_the_player_out_and_takes_race_and_sex_from_game_data(w):
    npcs = w.dash.nearby()
    assert [n.name for n in npcs] == ["Lydia"] and npcs[0].race == "Nord" and npcs[0].gender == "female" and npcs[0].uuid == "00AB12"


def test_a_changed_shape_or_a_missing_field_stops_everything(w):
    w.fake.shape = "v2"
    with pytest.raises(sd.Incompatible):
        w.dash.nearby()
    w.fake.shape = "v1"
    w.fake.npcs.append({"uuid": "", "name": "No id"})
    with pytest.raises(sd.Incompatible):
        w.dash.nearby()
    w.fake.npcs.pop()
    w.fake.down = True
    with pytest.raises(sd.Unreachable):
        w.dash.check_compatible()


def test_no_override_is_a_clean_none_and_a_canonical_key_is_never_made_up(w):
    assert w.dash.get_override(w.key).exists is False
    w.fake.add_npc("00CC01", "Guard", key=None)
    guard = [n for n in w.dash.nearby() if n.name == "Guard"][0]
    assert w.dash.canonical_key(guard) is None


def test_a_redirect_is_never_followed():
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", "http://example.com/")
            self.end_headers()

        def log_message(self, *a):
            pass
    srv = HTTPServer(("127.0.0.1", 0), H)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        d = sd.Dashboard(f"http://127.0.0.1:{srv.server_port}")
        with pytest.raises(sd.DashboardError) as e:
            d.nearby()
        assert e.value.code == "redirect"
    finally:
        srv.shutdown()


# ---- who may be changed: doubt means keep ----
def verdict(w):
    return nvs.check_eligibility(w.dash, w.npc)


def test_a_plain_npc_is_eligible_and_its_slot_is_its_own(w):
    v = verdict(w)
    assert v.eligible and v.key == w.key and v.slot.voice_type == "npcVoice"


def test_every_kind_of_doubt_means_keep(w):
    f = w.fake
    f.recordings[w.fake.file_of(w.key)] = {"wav": b"x", "transcript": "", "designer": False}
    assert (verdict(w).code, verdict(w).reason) == ("recording", "has a custom recording")
    f.recordings[w.fake.file_of(w.key)]["designer"] = True
    assert verdict(w).code == "recording", "a voice made by SkyrimNet's own designer is a recording too"
    del f.recordings[w.fake.file_of(w.key)]
    f.overrides[w.key] = {"Entity.yaml": {"voice_id": "femalenord"}}
    assert (verdict(w).code, verdict(w).reason) == ("voice", "has a voice chosen")
    f.overrides[w.key] = {"Entity.yaml": {"voice_id": 7}}
    assert verdict(w).code == "odd"
    f.overrides[w.key] = {"Entity.yaml": "text"}
    assert verdict(w).code == "odd"
    f.overrides[w.key] = {"Entity.yaml": {"voice_id": ""}, "Other": 1}
    assert verdict(w).eligible, "an empty voice id is not a choice"
    del f.overrides[w.key]
    for api in ("find-by-uuid", "get-override", "check-custom-voice"):
        f.fail = {api}
        v = verdict(w)
        assert not v.eligible and v.code == "no-answer" and v.reason == "Can't reach SkyrimNet · SkyrimNet didn't answer.", api
    f.fail = set()
    f.slots[w.key] = ["femalenord", "malenord"]
    assert verdict(w).code == "slot", "two slots and none of them the character's own"
    f.slots[w.key] = ["npcVoice"]
    f.shared_slot_name = "shared_voice.wav"
    assert verdict(w).code == "slot" and "alone" in verdict(w).reason, "a slot whose file does not carry this character's key might be shared"
    f.shared_slot_name = None
    del f.keys["00AB12"]
    assert verdict(w).code == "no-character"


# ---- the designed voice ----
def test_the_description_is_stable_never_invented_and_follows_the_seed():
    a = nvd.describe("lydia_ab12", "Nord", "female", None, None, 0)
    assert a == nvd.describe("lydia_ab12", "Nord", "female", None, None, 0) and a != nvd.describe("lydia_ab12", "Nord", "female", None, None, 1)
    assert "Nord" in a and "woman" in a and "About them" not in a and "trade" not in a, "no class or background is made up"
    b = nvd.describe("x", "Mystery race", None, "Smith", "Born in Whiterun.\nLikes iron.", 0)
    assert "everyday way of speaking" in b and "Smith" in b and "About them, as written: Born in Whiterun. Likes iron." in b and b.startswith("A voice:")
    long = nvd.describe("x", "nord", "male", None, "word " * 200, 0)
    assert len(long) < 600 and long.endswith("word.") and "..." not in long, "a long background is cut at a whole word with a full stop, never mid-word and never with dots (#1123)"
    assert nvd.engine_seed("a", 0) == nvd.engine_seed("a", 0) != nvd.engine_seed("b", 0)


def test_a_designed_voice_is_kept_on_disk_and_reused_never_silently_regenerated(w, tmp_path):
    store = nvd.VoiceStore(tmp_path / "s")
    v1, wav1 = w.run(nvd.design(store, w.engine, w.npc, w.key, 0))
    assert len(w.engine.calls) == 1 and w.engine.calls[0][1] == nvd.SENTENCE
    v2, wav2 = w.run(nvd.design(store, w.engine, w.npc, w.key, 5))
    assert len(w.engine.calls) == 1 and wav2 == wav1 and v2.seed == 0, "a voice on disk is reused, whatever seed is asked"
    v3, wav3 = w.run(nvd.design(store, w.engine, w.npc, w.key, 5, redo=True))
    assert len(w.engine.calls) == 2 and v3.seed == 5
    assert store.load(w.key)[0].description == v3.description and store.load("nobody") is None


# ---- the write path ----
def full_state(f):
    return json.dumps({"o": f.overrides, "r": {k: v["transcript"] for k, v in f.recordings.items()}}, sort_keys=True)


def test_one_npc_gets_the_voice_and_only_one_field_changes(w):
    w.fake.overrides[w.key] = {"Entity.yaml": {"name": "Lydia", "mood": "stern"}, "Prompt": {"extra": [1, 2]}}
    before = json.loads(json.dumps(w.fake.overrides[w.key]))
    r = w.run(w.swapper.swap(w.npc))
    assert r.ok and r.state == "done" and r.voice_id == "voice_1"
    now = w.fake.overrides[w.key]
    assert now["Entity.yaml"]["voice_id"] == "voice_1" and {k: v for k, v in now["Entity.yaml"].items() if k != "voice_id"} == before["Entity.yaml"] and now["Prompt"] == before["Prompt"]
    rec = w.fake.recordings[w.fake.file_of(w.key)]
    assert rec["transcript"] == nvd.SENTENCE and rec["wav"].startswith(b"RIFF")
    op = w.swapper.journal.get(r.op_id)
    assert op["state"] == "done" and op["done"] == ["register", "override", "upload"] and op["intent"] is None
    backup = w.swapper.journal.read_backup(r.op_id)
    assert backup["overrideExisted"] is True and backup["priorOverride"] == before and backup["priorVoiceId"] is None and backup["priorSlots"][0]["exists"] is False
    assert w.registered[0][0].startswith("npc_lydia") and w.swapper.store.load(w.key)[0].registered_id == "voice_1"
    assert w.swapper.journal.ours_for(w.key) == "voice_1"


def test_restore_puts_an_existing_override_back_exactly_and_removes_the_recording(w):
    w.fake.overrides[w.key] = {"Entity.yaml": {"name": "Lydia"}, "Prompt": {"a": 1}}
    before = full_state(w.fake)
    r = w.run(w.swapper.swap(w.npc))
    assert full_state(w.fake) != before
    res = w.run(w.swapper.restore(r.op_id))
    assert res.state == "restored" and full_state(w.fake) == before and w.swapper.journal.get(r.op_id)["state"] == "restored"
    assert w.run(w.swapper.restore(r.op_id)).state == "nothing", "twice does nothing"


def test_restore_with_no_prior_override_leaves_no_override_at_all(w):
    before = full_state(w.fake)
    r = w.run(w.swapper.swap(w.npc))
    assert w.fake.overrides[w.key] == {"Entity.yaml": {"voice_id": "voice_1"}}
    assert w.run(w.swapper.restore(r.op_id)).state == "restored" and full_state(w.fake) == before and w.key not in w.fake.overrides


def test_a_later_player_edit_is_not_overwritten_without_asking(w):
    r = w.run(w.swapper.swap(w.npc))
    w.fake.overrides[w.key]["Entity.yaml"]["voice_id"] = "the_players_choice"
    res = w.run(w.swapper.restore(r.op_id))
    assert res.state == "needs-answer" and w.fake.overrides[w.key]["Entity.yaml"]["voice_id"] == "the_players_choice" and w.swapper.journal.get(r.op_id)["state"] == "restore-pending"
    asked = []
    res = w.run(w.swapper.restore(r.op_id, ask=lambda m: asked.append(m) or True))
    assert res.state == "restored" and len(asked) == 1 and w.key not in w.fake.overrides


def test_a_failure_in_the_middle_rolls_everything_back(w):
    w.fake.overrides[w.key] = {"Entity.yaml": {"name": "Lydia"}}
    before = full_state(w.fake)

    def boom(method, api):
        if api == "upload-custom-voice":
            raise sd.Refused(500, "disk full")
    w.fake.hook = boom
    r = w.run(w.swapper.swap(w.npc))
    assert not r.ok and r.state == "rolled-back" and "put back" in r.reason and full_state(w.fake) == before
    assert w.swapper.journal.get(r.op_id)["state"] == "rolled-back"
    w.fake.hook = None
    w.fake.fail = {"create-override"}
    r = w.run(w.swapper.swap(w.npc))
    assert r.state == "rolled-back" and full_state(w.fake) == before


def test_a_kill_in_the_middle_is_recovered_from_the_journal(w, tmp_path):
    before = full_state(w.fake)

    def kill(method, api):
        if api == "upload-custom-voice":
            raise KeyboardInterrupt()
    w.fake.hook = kill
    with pytest.raises(KeyboardInterrupt):
        w.run(w.swapper.swap(w.npc))
    assert full_state(w.fake) != before, "the override was written before the kill"
    op = list(w.swapper.journal.load()["ops"].values())[0]
    assert op["state"] == "running" and op["intent"]["step"] == "upload" and op["done"] == ["register", "override"]
    w.fake.hook = None
    again = nvs.NpcVoiceSwapper(w.dash, tmp_path / "npc", w.engine, w.register)          # a new run after the kill reads the same folder
    assert w.run(again.recover()) == [(op["id"], "rolled-back")]
    assert full_state(w.fake) == before and again.journal.get(op["id"])["state"] == "rolled-back"
    assert w.run(again.recover()) == []


def test_a_prior_recording_means_the_npc_is_never_touched(w):
    w.fake.recordings[w.fake.file_of(w.key)] = {"wav": b"theirs", "transcript": "mine", "designer": False}
    before = full_state(w.fake)
    r = w.run(w.swapper.swap(w.npc))
    assert r.state == "kept" and r.reason == "has a custom recording" and full_state(w.fake) == before and w.writes() == []


def test_nothing_is_written_when_the_dashboard_looks_different_or_is_down(w):
    w.fake.shape = "v2"
    r = w.run(w.swapper.swap(w.npc))
    assert r.state == "failed" and "doesn't recognize" in r.reason and w.writes() == []
    w.fake.shape = "v1"
    w.fake.down = True
    r = w.run(w.swapper.swap(w.npc))
    assert r.state == "failed" and "Check that SkyrimNet is running" in r.reason and w.writes() == []


def test_an_npc_who_changes_during_the_work_is_checked_again_before_the_first_write(w):
    async def register_then_the_player_chooses(title, clip, words):
        w.fake.overrides[w.key] = {"Entity.yaml": {"voice_id": "chosen_meanwhile"}}
        return "voice_x"
    w.swapper.register = register_then_the_player_chooses
    r = w.run(w.swapper.swap(w.npc))
    assert r.state == "kept" and r.reason == "has a voice chosen" and w.writes() == [] and w.fake.overrides[w.key] == {"Entity.yaml": {"voice_id": "chosen_meanwhile"}}


def test_a_swap_waits_for_an_idle_voice_service_and_says_what_that_does_not_prove(tmp_path):
    busy = World(tmp_path, idle=lambda: False)
    r = busy.run(busy.swapper.swap(busy.npc))
    assert r.state == "deferred" and r.reason.startswith("Voice still speaking · ") and busy.writes() == []
    free = World(tmp_path / "b", idle=lambda: True)
    r = free.run(free.swapper.swap(free.npc))
    assert r.ok and r.notes == ["MultiProxy had no line waiting. That does not show that SkyrimNet is not speaking."]


def test_a_second_swap_of_the_same_npc_is_reported_as_ours_not_the_players(w):
    w.run(w.swapper.swap(w.npc))
    r = w.run(w.swapper.swap(w.npc))
    assert r.state == "kept" and r.reason.startswith("has a voice MultiProxy made")
    v = nvs.check_eligibility(w.dash, w.npc)
    assert v.code == "voice", "without the journal, any chosen voice is the player's: doubt means keep"


# ---- security leftovers (2026-12-05) ------------------------------------------------------------------------------------------------------------------------
def test_a_damaged_journal_is_kept_aside_never_deleted_and_a_fresh_one_started(tmp_path, caplog):
    import logging
    j = nvs.Journal(tmp_path)
    j.update("op1", state="done")
    (tmp_path / "journal.json").write_text("{ not json", encoding="utf-8")
    with caplog.at_level(logging.WARNING, logger="proxy"):
        assert nvs.Journal(tmp_path).load() == {"ops": {}}
    aside = list(tmp_path.glob("journal.damaged-*.json"))
    assert len(aside) == 1 and aside[0].read_text(encoding="utf-8") == "{ not json" and not (tmp_path / "journal.json").exists()
    assert any("kept aside" in r.getMessage() for r in caplog.records) and all("op1" not in r.getMessage() for r in caplog.records)
    j.update("op2", state="done")                                   # the fresh one starts after the damaged file is safe
    assert list(nvs.Journal(tmp_path).load()["ops"]) == ["op2"]
    assert nvs.Journal(tmp_path).load() == nvs.Journal(tmp_path).load() and len(list(tmp_path.glob("journal.damaged-*.json"))) == 1


def test_a_missing_journal_is_simply_empty(tmp_path):
    assert nvs.Journal(tmp_path).load() == {"ops": {}} and not list(tmp_path.glob("journal.damaged-*.json"))


def test_custom_voice_never_replaces_a_recording_others_of_the_name_use(w):
    w.fake.set_recording(w.key, b"theirs", "mine")
    assert nvs.check_replaceable(w.dash, w.npc).code != "slot"          # her own: Custom voice may replace it
    w.fake.listed_only.append("lydia_A11")
    sd._CACHE.clear()          # (the list of profiles is remembered for a few minutes)
    assert nvs.check_replaceable(w.dash, w.npc).code == "slot"
