"""Automatic voices (automatic_voices.py): the engine on top of the spike, against a stand-in SkyrimNet dashboard and a stand-in designer (no real SkyrimNet, no voice engine)."""
import asyncio
import io
import wave

import pytest

import automatic_voices as av_mod
import npc_voice_swap as nvs
import skyrimnet_dashboard as sd
from tests.fake_skyrimnet_dashboard import FakeSkyrimNet


def wav(seed):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(bytes([seed % 251, 1]) * 2400)
    return b.getvalue()


class FakeDesigner(av_mod.Designer):
    def __init__(self):
        self.calls, self.running, self.max_running, self.hold = [], 0, 0, None

    async def design(self, description, sentence, seed):
        self.running += 1
        self.max_running = max(self.max_running, self.running)
        self.calls.append((description, seed))
        try:
            if self.hold:
                await self.hold.wait()
            return wav(seed)
        finally:
            self.running -= 1


class Gate:
    def __init__(self):
        self.reason, self.started_n = None, 0

    def wait_reason(self):
        return self.reason

    def started(self):
        self.started_n += 1


def made(w):
    return {r["name"]: r for r in w.av.made_view()["rows"]}


def voice_of(w, key):
    return w.fake.overrides.get(key, {}).get("Entity.yaml", {}).get("voice_id")


class World:
    def __init__(self, tmp_path, enabled=True):
        self.fake = FakeSkyrimNet()
        self.designer, self.gate, self.busy, self.registered, self.warmed = FakeDesigner(), Gate(), False, [], []
        self.forgot, self.stable = [], False          # stable: the same voice id for the same character every time, as the real voice engine gives
        self.folder = tmp_path / "npc-voices"
        self.dash = sd.Dashboard("http://127.0.0.1:8080", self.fake)
        self.build(enabled)

    def build(self, enabled=True):
        self.store = av_mod.AutoStore(self.folder)
        if enabled:
            self.store.set(enabled=True)
        self.av = av_mod.AutomaticVoices(self.store, lambda: self.dash, lambda dash: nvs.NpcVoiceSwapper(dash, self.folder, None, self.register, wait_idle_s=0.1),
                                         lambda where: self.designer if where == "pc" else None, warm_fn=self.warm, gate=self.gate, busy_fn=lambda: self.busy,
                                         forget_fn=lambda voice, name: self.forgot.append(voice))

    async def register(self, title, clip, words):
        self.registered.append(title)
        return "voice_" + title if self.stable else f"voice_{len(self.registered)}"

    async def warm(self, key):
        self.warmed.append(key)
        return True

    def add(self, uuid, name, distance, **more):
        more.setdefault("voiceType", "femalecommoner")          # (one of the game's own; a test says another, or None, for a mod's voice or none)
        return self.fake.add_npc(uuid, name, distance=distance, **more)

    def steps(self, n=1):
        async def go():
            return [await self.av.step() for _ in range(n)]
        return asyncio.run(go())

    def run(self, coro):
        return asyncio.run(coro)


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


def test_nearby_npcs_are_done_nearest_first_one_at_a_time_and_each_once(w):
    w.add("00AB01", "Far", 900)
    w.add("00AB02", "Near", 100)
    w.add("00AB03", "Middle", 400)
    got = w.steps(8)
    assert got[:6] == ["designed", "warmed", "designed", "warmed", "designed", "warmed"] and got[6:] == [None, None]
    assert [c[1] for c in w.designer.calls] == [av_mod.nvd.engine_seed(k, 0) for k in ("near_B02", "middle_B03", "far_B01")]
    assert w.designer.max_running == 1 and len(w.designer.calls) == 3 and len(w.registered) == 3
    assert w.av.view()["rows"] == [] and w.av.view()["counts"] == "3 of 3" and w.av.view()["made"] == 3          # (a finished voice leaves this list)
    assert [r["status"] for r in made(w).values()] == ["ready"] * 3


def test_only_eligible_npcs_and_only_characters_skyrimnet_has(w):
    k = w.add("00AB01", "Own", 100)
    w.fake.overrides[k] = {"Entity.yaml": {"voice_id": "player_choice"}}
    w.add("00AB02", "Nobody", 200, key=None)
    w.add("00AB03", "Free", 300)
    w.steps(3)
    rows = {r["name"]: r["status"] for r in w.av.view()["rows"]}
    assert rows == {} and list(made(w)) == ["Free"] and len(w.designer.calls) == 1          # (someone left alone is not listed)
    assert w.fake.overrides[k] == {"Entity.yaml": {"voice_id": "player_choice"}}


def test_based_on_a_profile_or_on_race_and_sex(w):
    w.add("00AB01", "Has Profile", 100, background="Raised on a farm near Rorikstead, she sings while she works.")
    w.add("00AB02", "No Profile", 200)
    w.steps(4)
    assert any("Rorikstead" in c[0] for c in w.designer.calls) and any("Rorikstead" not in c[0] for c in w.designer.calls)
    assert {n: r["based_on"] for n, r in made(w).items()} == {"Has Profile": "bio", "No Profile": "race_sex"}
    r = made(w)["No Profile"]
    assert r["sound"] and r["mood"] and all(x in r["description"].lower() for x in r["sound"] + [r["mood"][0]]) and r["voice"] == "femalecommoner" and r["where"] == "pc"


def test_a_busy_card_or_a_real_line_makes_it_wait(w):
    w.add("00AB01", "A", 100)
    w.add("00AB02", "B", 200)
    w.gate.reason = "busy"
    assert w.steps(2) == [None, None] and not w.designer.calls
    assert w.av.view()["waiting"] == "busy" and w.av.view()["rows"][0]["status"] == "Waiting"
    w.gate.reason = None
    assert w.steps(1) == ["designed"] and w.gate.started_n >= 1
    w.busy = True                                  # a real line arrives: the next one does not start
    assert w.steps(2) == [None, None] and len(w.designer.calls) == 1
    w.busy = False
    assert w.steps(2) == ["warmed", "designed"]


def test_a_kept_voice_is_warmed_at_once_behind_the_gate(w):
    w.add("00AB01", "A", 100)
    w.steps(1)
    assert w.av.view()["rows"][0]["status"] == "Getting ready"
    w.gate.reason = "slow"
    assert w.steps(1) == [None] and not w.warmed
    w.gate.reason = None
    assert w.steps(1) == ["warmed"] and w.warmed == ["voice_1"] and w.av.view()["rows"] == [] and made(w)["A"]["status"] == "ready"


def test_a_remake_uses_a_new_seed_stays_locked_and_a_failed_one_keeps_the_voice(w):
    w.stable = True
    k = w.add("00AB01", "A", 100)
    w.steps(2)
    w.av.set_locked("00AB01", True)
    mine = voice_of(w, k)
    first = w.av.voices.load(k)[1]
    recording = dict(w.fake.recordings)

    async def remake(words=None):
        assert w.av.remake("00AB01", words) == ""
        await w.av._remaking[k]
    w.run(remake())
    seeds = [c[1] for c in w.designer.calls]
    assert seeds == [av_mod.nvd.engine_seed(k, 0), av_mod.nvd.engine_seed(k, 1)] and voice_of(w, k) == mine and w.av.voices.load(k)[1] != first and w.fake.recordings != recording
    assert made(w)["A"]["locked"] and w.av.remake("00AB01") == "busy"          # (still getting ready)
    w.steps(1)
    second = w.av.voices.load(k)[1]
    w.run(remake("A very deep, slow voice."))
    assert w.designer.calls[-1][0] == "A very deep, slow voice." and made(w)["A"]["description"] == "A very deep, slow voice." and made(w)["A"]["sound"] is None
    w.steps(1)
    third = w.av.voices.load(k)[1]
    w.fake.fail.add("upload-custom-voice")
    w.run(remake())
    w.fake.fail.clear()
    assert voice_of(w, k) == mine and w.av.voices.load(k)[1] == third != second
    assert made(w)["A"]["status"] == "ready" and made(w)["A"]["locked"] and w.av.made_view()["notice"].startswith("Couldn't make a new voice")
    assert w.run(w.av.exclude("00AB01")) == "" and k not in w.fake.overrides and not w.fake.recordings          # (still goes back to the original)

def test_exclude_restores_exactly_keeps_ours_and_include_again_gives_the_same_one(w):
    w.stable = True
    k = w.add("00AB01", "A", 100)
    w.fake.overrides[k] = {"Entity.yaml": {"name": "kept"}}
    w.steps(1)
    w.av.set_locked("00AB01", True)
    ours, clip = voice_of(w, k), w.av.voices.load(k)[1]
    assert w.av.view()["rows"][0]["status"] == "Getting ready"
    assert w.run(w.av.exclude("00AB01")) == ""                                        # excluded while getting ready
    assert w.fake.overrides[k] == {"Entity.yaml": {"name": "kept"}} and not w.fake.recordings
    assert w.steps(3) == [None, None, None] and len(w.designer.calls) == 1 and not w.warmed
    w.build()
    r = made(w)["A"]
    assert r["status"] == "excluded" and r["saved"] and r["locked"]
    assert w.run(w.av.include("00AB01")) == ""
    assert voice_of(w, k) == ours and w.av.voices.load(k)[1] == clip and len(w.designer.calls) == 1
    w.steps(1)
    assert made(w)["A"]["status"] == "ready" and made(w)["A"]["locked"]


def test_excluding_one_still_waiting_or_being_designed_writes_nothing(w):
    a = w.add("00AB01", "A", 100)
    b = w.add("00AB02", "B", 200)
    w.gate.reason = "busy"
    w.steps(1)
    assert w.run(w.av.exclude("00AB02")) == ""
    w.gate.reason = None

    async def during():
        w.designer.hold = asyncio.Event()
        task = asyncio.ensure_future(w.av.step())
        for _ in range(100):
            await asyncio.sleep(0.01)
            if w.av.designing:
                break
        assert await w.av.exclude("00AB01") == ""
        return await task
    assert w.run(during()) == "cancelled"
    w.designer.hold = None
    assert w.steps(3) == [None, None, None] and a not in w.fake.overrides and b not in w.fake.overrides and not uploads(w)
    rows = made(w)
    assert {n: (r["status"], r["saved"]) for n, r in rows.items()} == {"A": ("excluded", False), "B": ("excluded", False)} and w.av.view()["rows"] == []
    assert w.run(w.av.include("00AB02")) == "" and {n: r["status"] for n, r in made(w).items()} == {"A": "excluded", "B": "not_made"}
    w.steps(2)
    assert voice_of(w, b) and not voice_of(w, a)


def test_turned_off_while_designing_writes_nothing(w):
    k = w.add("00AB01", "A", 100)

    async def during():
        w.designer.hold = asyncio.Event()
        task = asyncio.ensure_future(w.av.step())
        for _ in range(100):
            await asyncio.sleep(0.01)
            if w.av.designing:
                break
        w.av.set_enabled(False)
        return await task
    assert w.run(during()) == "cancelled" and k not in w.fake.overrides and not uploads(w) and made(w)["A"]["status"] == "not_made"


def test_delete_puts_back_first_and_only_then_throws_ours_away(w):
    k = w.add("00AB01", "A", 100)
    w.steps(2)
    w.fake.overrides[k]["Entity.yaml"]["voice_id"] = "changed_by_hand"
    assert w.run(w.av.delete("00AB01")) == "needs-answer"
    assert w.av.voices.load(k) and not w.forgot and made(w)["A"]["status"] == "ready"          # (nothing deleted)
    backups = sorted(p.name for p in (w.folder / "backups").iterdir())
    assert w.run(w.av.delete("00AB01", anyway=True)) == ""
    assert k not in w.fake.overrides and w.av.voices.load(k) is None and w.forgot == ["voice_1"] and made(w) == {}
    assert sorted(p.name for p in (w.folder / "backups").iterdir()) == backups                    # (the copies of the original stay)
    w.steps(2)
    assert w.designer.calls[-1][1] == av_mod.nvd.engine_seed(k, 1) and made(w)["A"]["status"] == "ready"          # (a new one may be made later)


def test_a_remake_never_writes_over_a_recording_made_since(w):
    w.stable = True
    k = w.add("00AB01", "A", 100)
    w.steps(2)
    next(iter(w.fake.recordings.values()))["designer"] = True

    async def remake():
        assert w.av.remake("00AB01") == ""
        await w.av._remaking[k]
    before, sent = dict(w.fake.recordings), len(uploads(w))
    w.run(remake())
    assert w.fake.recordings == before and len(uploads(w)) == sent and w.av.made_view()["notice"].startswith("Voice changed in SkyrimNet")


def test_a_custom_voice_on_top_goes_back_to_the_original_and_shows_on_voices_made(w, tmp_path, monkeypatch):
    w.stable = True
    w.fake.file_dir = tmp_path / "voices"
    w.fake.file_dir.mkdir()
    monkeypatch.setattr(sd, "voices_folder_list", lambda: [str(w.fake.file_dir)])
    k = w.add("00AB01", "A", 100)
    w.fake.overrides[k] = {"Entity.yaml": {"name": "kept"}}
    w.steps(2)
    npc = w.dash.nearby()[0]
    res = w.run(w.av.swapper_fn(w.dash).swap(npc, clip=(wav(99), "a line", "my own words"), note={"source": "custom-voice", "seed": 0}, replace=True))
    assert res.ok
    r = made(w)["A"]
    assert r["description"] == "my own words" and r["status"] == "ready" and r["sound"] is None and r["based_on"] == "custom"          # (saved with no record of its words)
    assert w.run(w.av.exclude("00AB01")) == "" and w.fake.overrides[k] == {"Entity.yaml": {"name": "kept"}} and not w.fake.recordings
    assert w.run(w.av.include("00AB01")) == "" and made(w)["A"]["description"] == "my own words" and w.av.voices.load(k)[1] == wav(99)


def test_based_on_follows_the_words_through_a_remake(w, tmp_path, monkeypatch):
    w.stable = True
    w.fake.file_dir = tmp_path / "voices"
    w.fake.file_dir.mkdir()
    monkeypatch.setattr(sd, "voices_folder_list", lambda: [str(w.fake.file_dir)])
    k = w.add("00AB01", "A", 100)
    w.steps(2)
    npc = w.dash.nearby()[0]
    half = ("A calm voice speaks here. " * 30)[:500]          # (a cut made before whole sentences)
    assert w.run(w.av.swapper_fn(w.dash).swap(npc, clip=(wav(99), "a line", half), note={"source": "custom-voice", "seed": 0}, replace=True)).ok
    seen = made(w)["A"]["description"]
    assert seen == ("A calm voice speaks here. " * 19).strip() and w.av.voices.load(k)[0].description == half

    async def remake(words=None):
        w.av._getting.clear()          # (the last one is ready)
        assert w.av.remake("00AB01", words) == ""
        await w.av._remaking[k]
    w.run(remake(seen))                                                   # (Save & remake with the box untouched is not an edit)
    assert made(w)["A"]["based_on"] == "custom"
    w.run(remake("A calm voice speaks here. Now with gravel."))
    assert made(w)["A"]["based_on"] == "edited"
    w.run(remake())                                                       # (the retry keeps what is known)
    assert made(w)["A"]["based_on"] == "edited"
    w.run(remake("Old, dry and slow."))
    assert made(w)["A"]["based_on"] == "typed"
    w.run(remake("Old, dry and slow. Very tired."))
    assert made(w)["A"]["based_on"] == "typed"


def test_a_voice_removed_with_the_old_bin_counts_as_excluded_with_none_saved(w):
    w.add("00AB01", "A", 100)
    w.add("00AB02", "B", 200)
    w.store.update_npc("a_B01", uuid="00AB01", name="A", removed=True, op=None, voice=None)
    w.store.update_npc("b_B02", uuid="00AB02", name="B", keep_game_voice=True)
    assert w.steps(2) == [None, None] and not w.designer.calls
    assert {n: (r["status"], r["saved"]) for n, r in made(w).items()} == {"A": ("excluded", False), "B": ("excluded", False)}
    assert w.av.view()["made"] == 2 and w.av.state_of("00AB01")["excluded"]

def test_locked_and_keep_game_voice_are_respected(w):
    w.add("00AB01", "Lydia", 100, voiceType="femalenord")
    w.add("00AB02", "Locked", 200)
    w.gate.reason = "busy"
    w.steps(1)                                     # a first look (nothing started), so the rows are known
    w.gate.reason = None
    assert w.av.set_keep_game_voice("00AB01", True) and w.av.set_locked("00AB02", True)
    w.steps(4)
    assert w.av.view()["rows"] == [] and made(w)["Lydia"]["status"] == "excluded"
    assert made(w)["Locked"]["locked"] is True and made(w)["Locked"]["status"] == "ready"
    assert w.av.view()["keptGameVoices"] == ["femalenord"]

def test_strength_by_name_and_by_voice(w):
    w.add("00AB01", "Lydia", 100)
    w.add("00AB02", "Twin", 200)
    w.add("00AB03", "Twin", 300)
    w.steps(6)
    assert w.av.set_strength("00AB01", 7) and not w.av.set_strength("00AB01", 11)
    assert w.store.strength_for_name("lydia") == 7 and w.store.strength_for_name("Nobody") is None
    voice = w.store.npc("lydia_B01")["voice"]
    assert w.store.strength_for_voice(voice) == 7
    w.av.set_strength("00AB02", 3)
    assert w.store.strength_for_name("Twin") is None          # a name two NPCs share is never matched
    assert w.av.set_strength("00AB01", None) and w.store.strength_for_name("Lydia") is None


def test_pause_carry_on_and_cancel(w):
    w.add("00AB01", "A", 100)
    w.add("00AB02", "B", 200)
    w.av.pause()
    assert w.steps(2) == [None, None] and not w.designer.calls
    w.av.carry_on()
    assert w.steps(2) == ["designed", "warmed"]

    async def cancel_during():
        w.designer.hold = asyncio.Event()
        task = asyncio.ensure_future(w.av.step())
        for _ in range(50):
            await asyncio.sleep(0.01)
            if w.av.designing:
                break
        assert [r["status"] for r in w.av.view()["rows"]] == ["Designing..."]
        w.av.cancel()
        return await task
    n = len(w.designer.calls)
    assert w.run(cancel_during()) == "cancelled"
    w.designer.hold = None
    assert w.steps(3).count("designed") == 0 and len(w.designer.calls) <= n + 1          # cancelled: nobody still waiting is started
    w.av.carry_on()
    assert "designed" in w.steps(3)


def test_off_does_nothing(tmp_path):
    w = World(tmp_path, enabled=False)
    w.add("00AB01", "A", 100)
    assert w.steps(3) == [None, None, None]
    assert w.fake.calls == [] and not w.designer.calls and w.av.view()["rows"] == [] and w.av.view()["enabled"] is False
    w.av.set_enabled(True)
    assert w.steps(1) == ["designed"]
    assert w.av.view()["rows"][0]["status"] == "Getting ready"
    w.av.set_enabled(False)
    assert w.steps(2) == ["warmed", None] and w.av.view()["rows"] == [] and made(w)["A"]["status"] == "ready"          # (given to SkyrimNet already: it finishes)


def test_a_restart_recovers_a_half_done_voice(w):
    k = w.add("00AB01", "A", 100)

    def kill(method, api):
        if api == "upload-custom-voice":
            raise KeyboardInterrupt()
    w.fake.hook = kill
    with pytest.raises(KeyboardInterrupt):
        w.steps(2)
    assert w.fake.overrides[k]["Entity.yaml"]["voice_id"] == "voice_1"          # half done: the override is in, the recording is not
    w.fake.hook = None
    w.build()                                                              # the program starts again
    w.steps(1)
    ops = nvs.Journal(w.folder).load()["ops"]
    assert [o["state"] for o in ops.values()][0] == "rolled-back"


def test_the_settings_survive_and_a_damaged_file_means_the_defaults(tmp_path):
    s = av_mod.AutoStore(tmp_path)
    assert s.enabled is False and s.where == "pc"
    s.set(enabled=True, where="cloud")
    s.update_npc("k", locked=True)
    again = av_mod.AutoStore(tmp_path)
    assert again.enabled and again.where == "cloud" and again.npc("k")["locked"] is True
    (tmp_path / av_mod.FILE).write_text("{ not json", encoding="utf-8")
    assert av_mod.AutoStore(tmp_path).enabled is False


def test_cloud_without_a_designer_designs_nothing(w):
    w.add("00AB01", "A", 100)
    w.store.set(where="cloud")
    assert w.steps(2) == ["failed", None] and not w.designer.calls and not w.fake.overrides


def test_skyrimnet_not_answering_stops_it_with_one_log_line(w):
    lines = []
    w.av.log = lines.append
    w.fake.down = True
    assert w.steps(2) == [None, None] and w.av.view()["sight"] == "cant_see"
    assert sum("stopped answering" in m for m in lines) == 1 and sum("started" in m for m in lines) == 1


def test_the_routes(w):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    import automatic_voices_wiring
    app = FastAPI()
    automatic_voices_wiring.setup(app, w.av)
    c = TestClient(app)
    w.add("00AB01", "A", 100)
    w.steps(2)
    assert c.get("/config/voice/automatic").json()["counts"] == "1 of 1"
    assert c.post("/config/voice/automatic/enabled", json={"enabled": "yes"}).status_code == 400
    assert c.post("/config/voice/automatic/where", json={"where": "mars"}).status_code == 400
    assert c.post("/config/voice/automatic/where", json={"where": "cloud"}).json()["where"] == "cloud"
    assert c.post("/config/voice/automatic/locked", json={"uuid": "00AB01", "locked": True}).status_code == 200
    assert c.get("/config/voice/automatic/made").json()["rows"][0]["locked"] is True
    assert c.post("/config/voice/automatic/strength", json={"uuid": "00AB01", "strength": 99}).status_code == 400
    assert c.post("/config/voice/automatic/strength", json={"uuid": "00AB01", "strength": 4}).status_code == 200
    assert c.get("/config/voice/automatic/made").json()["rows"][0]["strength"] == 4
    assert c.post("/config/voice/automatic/keep-game-voice", json={"uuid": "00AB01", "keep": False}).status_code == 200
    assert c.post("/config/voice/automatic/pause").json()["paused"] is True
    assert c.post("/config/voice/automatic/resume").json()["paused"] is False
    assert c.post("/config/voice/automatic/cancel").status_code == 200
    for what in ("remake", "exclude", "include", "delete"):
        assert c.post("/config/voice/automatic/" + what, json={"uuid": "nobody"}).status_code == 409
    assert c.post("/config/voice/automatic/exclude", json={"uuid": "00AB01"}).json()["made"] == 1
    assert c.post("/config/voice/automatic/include", json={"uuid": "00AB01"}).status_code == 200
    assert c.post("/config/voice/automatic/delete", json={"uuid": "00AB01"}).json()["made"] == 0
    assert c.post("/config/voice/automatic/enabled", json={"enabled": False}).json()["enabled"] is False


# ---- the real shapes (read from a running SkyrimNet, 2026-12-07) ----
def uploads(w):
    return [c for c in w.fake.calls if c[2] == "upload-custom-voice"]


def test_a_real_key_and_file_name_get_a_voice_and_the_upload_goes_under_the_characters_name(w):
    a = w.add("00AB01", "Dufbash gra-Khazor [Mage]", 100, key="dufbash_gra-khazor_[mage]_1F4", voiceType="femaleorc")
    b = w.add("00AB02", "Melina Cassel", 200, key="melina_cassel_9F1")
    sent = []
    real = w.dash.upload_recording
    w.dash.upload_recording = lambda name, clip, words: (sent.append(name), real(name, clip, words))[1]
    w.steps(5)
    assert sent == ["dufbash_gra-khazor_[mage]", "melina_cassel"]
    assert sorted(w.fake.recordings) == ["dufbash_gra_khazor__mage_.wav", "melina_cassel.wav"]
    assert w.fake.overrides[a] == {"Entity.yaml": {"voice_id": "voice_1"}} and w.fake.overrides[b] == {"Entity.yaml": {"voice_id": "voice_2"}}
    assert w.dash.recording_slots(a)[0].file_name == "dufbash_gra_khazor__mage_.wav"


def test_npcs_of_one_name_each_get_a_voice_and_the_shared_file_is_never_written(w):
    a = w.add("00AB01", "Poacher", 100, key="poacher_805")
    b = w.add("00AB02", "Poacher", 200, key="poacher_806")
    w.steps(5)
    assert w.fake.overrides[a]["Entity.yaml"]["voice_id"] != w.fake.overrides[b]["Entity.yaml"]["voice_id"]
    assert not uploads(w) and not w.fake.recordings
    assert w.run(w.av.exclude("00AB01")) == "" and a not in w.fake.overrides and b in w.fake.overrides
    rows = {r["uuid"]: r["status"] for r in w.av.made_view()["rows"]}
    assert rows == {"00AB01": "excluded", "00AB02": "ready"}
    assert w.run(w.av.delete("00AB02")) == "" and b not in w.fake.overrides
    assert [(r["uuid"], r["status"]) for r in w.av.made_view()["rows"]] == [("00AB01", "excluded")]          # (the other Poacher stayed as it was)


@pytest.mark.parametrize("how", ["not unique", "another profile", "unknown"])
def test_a_file_someone_else_may_use_is_not_written(w, how):
    if how == "not unique":
        k = w.add("00AB01", "Bandit", 100, unique=False)
    elif how == "unknown":
        k = w.add("00AB01", "Bandit", 100, unique=None)
    else:
        k = w.add("00AB01", "Bandit", 100)
        w.fake.listed_only.append("bandit_A11")
    w.steps(2)
    assert w.fake.overrides[k]["Entity.yaml"]["voice_id"] == "voice_1" and not uploads(w)


def test_only_the_games_own_voices_are_replaced(w):
    logged = []
    w.av.log = logged.append
    w.add("00AB01", "Malryn", 100, voiceType="silvmalrynvoice")
    w.add("00AB02", "Jess", 200, voiceType="vp_11_jessica")
    w.add("00AB03", "Quiet", 300, voiceType=None)
    w.add("00AB04", "Orc", 400, voiceType="FemaleOrc")
    w.steps(2)
    w.av._poke = True
    w.steps(2)
    assert list(made(w)) == ["Orc"] and len(w.designer.calls) == 1
    said = [m for m in logged if "left alone" in m]
    assert len(said) == 3 and any("silvmalrynvoice" in m for m in said) and any("no game voice type" in m for m in said)


def test_a_recording_that_is_there_is_left_alone(w):
    k = w.add("00AB01", "Velariel", 100)
    w.fake.set_recording(k, b"theirs", "hello")
    w.steps(3)
    assert not w.designer.calls and w.av.view()["rows"] == [] and w.av.view()["checking"] is False


def test_skyrimnet_not_answering_about_someone_is_said_once_and_lists_nobody(w):
    w.add("00AB01", "A", 100)
    w.fake.fail.add("check-custom-voice")
    w.steps(2)
    v = w.av.view()
    assert v["rows"] == [] and v["unanswered"] is True and not w.designer.calls


def test_the_written_profile_and_the_job_are_used(w):
    k = w.add("00AB01", "Faida", 100)
    w.fake.profiles[k] = "{% block summary %}Runs the inn.{% endblock %}{% block speech_style %}Speaks with a Nord lilt.{% endblock %}"
    w.add("00AB02", "Fayna [Merchant]", 200)
    w.add("00AB03", "Belethor", 300, factions=["JobMerchantFaction", "sla_x"])
    w.steps(6)
    first, second, third = (c[0] for c in w.designer.calls)
    assert "How they speak: Speaks with a Nord lilt." in first and "block" not in first
    assert "Their trade: merchant." in second and "Their trade: merchant." in third
    assert {n: r["based_on"] for n, r in made(w).items()} == {"Faida": "profile", "Fayna [Merchant]": "job", "Belethor": "job"}


def asked(w, api):
    return sum(1 for c in w.fake.calls if c == ("GET", "/characters", api))


def test_people_with_no_profile_file_are_never_asked_for_one(w):
    for i in range(25):
        w.add(f"00AB{i:02X}", f"Person {i}", 100 + i, file=False)
    w.steps(30)
    assert len(w.designer.calls) > 1 and made(w)["Person 0"]["status"] == "ready"
    assert asked(w, "get") == 0 and asked(w, "list") == 1          # (one list in five minutes, however many voices)


def test_with_no_list_of_profiles_nothing_is_asked_for_and_the_biography_is_still_used(w):
    k = w.add("00AB01", "Faida", 100)
    w.fake.profiles[k] = "{% block summary %}Runs the inn.{% endblock %}"
    w.fake.bios[k] = "Faida pours the mead."
    w.fake.fail.add("list")
    npc = w.dash.nearby()[0]
    for _ in range(3):
        assert av_mod.default_profile(w.dash, npc, k) == ("Faida pours the mead.", "bio")
    assert asked(w, "get") == 0 and asked(w, "list") == 1


def test_a_voice_made_in_an_earlier_run_is_made_ready_again(w):
    w.add("00AB01", "A", 100)
    w.steps(2)
    w.build()
    w.steps(2)
    assert len(w.warmed) == 2 and made(w)["A"]["status"] == "ready"


def test_a_failed_voice_moves_to_voices_made_and_is_tried_again_only_by_hand(w):
    k = w.add("00AB01", "A", 100)
    good = w.designer.design

    async def boom(description, sentence, seed):
        raise TimeoutError()
    w.designer.design = boom
    w.steps(2)
    assert w.av.view()["rows"] == [] and w.av.view()["made"] == 1
    r = made(w)["A"]
    assert r["status"] == "failed" and r["failed"]["why"] == "Voice engine did not answer."
    w.designer.design = good
    w.build()
    assert w.steps(3) == [None, None, None] and made(w)["A"]["status"] == "failed"          # (kept over a restart, not retried by itself)

    async def retry():
        assert w.av.remake("00AB01") == ""
        assert w.av.remake("00AB01") == "busy"
        await w.av._remaking[k]
    w.run(retry())
    assert voice_of(w, k) == "voice_1" and made(w)["A"]["status"] == "getting" and made(w)["A"]["failed"] is None


# ---- only in a quiet moment (quiet_moment.py) ----
import quiet_moment


def quiet_world(w):
    now = {"t": 1000.0}
    q = quiet_moment.QuietMoment(clock=lambda: now["t"])
    w.av.quiet = q
    return q, now


def writes(w):
    return [c for c in w.fake.calls if c[0] in ("POST", "DELETE")]


def during_design(w, what):
    real = w.designer.design

    async def design(description, sentence, seed):
        what()
        return await real(description, sentence, seed)
    w.designer.design = design


@pytest.mark.parametrize("noise", ["a line or a Dialogue request", "combat"])
def test_talk_or_a_fight_mid_design_holds_the_voice_until_quiet_and_is_no_failure(w, noise):
    q, now = quiet_world(w)
    k = w.add("00AB01", "A", 100)
    fight = lambda: w.fake.fighting.add(k)
    during_design(w, q.talk if noise != "combat" else fight)
    assert w.steps(1) == ["held"] and not writes(w)
    v = w.av.view()
    assert v["holding"] is True and [r["status"] for r in v["rows"]] == ["Waiting"] and made(w)["A"]["status"] == "getting"
    assert w.steps(2) == [None, None] and len(w.designer.calls) == 1
    w.fake.fighting.clear()
    now["t"] += quiet_moment.QUIET_SECONDS + 1
    w.av._combat_at = -1e9
    assert w.steps(2) == ["designed", "warmed"] and len(w.designer.calls) == 1          # (the one already made is given, not made again)
    assert w.fake.overrides[k]["Entity.yaml"]["voice_id"] == "voice_1" and w.av.view()["holding"] is False


def test_nothing_starts_until_twenty_quiet_seconds(w):
    q, now = quiet_world(w)
    w.add("00AB01", "A", 100)
    q.talk()
    assert w.steps(2) == [None, None] and not w.designer.calls
    now["t"] += quiet_moment.QUIET_SECONDS - 1
    assert w.steps(1) == [None]
    now["t"] += 2
    assert w.steps(1) == ["designed"]
    q.talk()                                          # ...and it is not made ready while there is talk
    assert w.steps(1) == [None] and not w.warmed


def test_the_players_own_fight_holds_it_when_skyrimnet_says(w):
    q, now = quiet_world(w)
    w.add("00AB01", "A", 100)
    w.fake.player_fighting = True
    assert w.steps(2) == [None, None] and not w.designer.calls and q.reason() == "combat"
    w.fake.player_fighting = False
    now["t"] += 100
    w.av._combat_at = -1e9
    assert w.steps(1) == ["designed"]


def test_a_voice_the_player_asked_for_is_not_held(w):
    q, now = quiet_world(w)
    w.add("00AB01", "A", 100)
    w.steps(2)
    q.talk()

    async def go():
        assert w.av.remake("00AB01") == ""
        await list(w.av._remaking.values())[0]
        return await w.av.step()
    assert w.run(go()) == "warmed" and len(w.designer.calls) == 2


def test_a_cloud_voice_already_asked_for_is_given_once_quiet(w):
    q, now = quiet_world(w)
    w.av.designer_fn = lambda where: w.designer
    w.store.set(where="cloud")
    w.add("00AB01", "A", 100)
    during_design(w, q.talk)
    assert w.steps(1) == ["held"] and not writes(w)
    now["t"] += quiet_moment.QUIET_SECONDS + 1
    assert w.steps(1) == ["designed"]


@pytest.mark.parametrize("noise", ["a line or a Dialogue request", "combat"])
def test_talk_or_a_fight_stops_a_design_that_can_be_stopped_and_it_is_made_again(w, noise, monkeypatch):
    monkeypatch.setattr(av_mod, "WATCH_SECONDS", 0.01)
    monkeypatch.setattr(av_mod, "WATCH_COMBAT_SECONDS", 0.0)
    q, now = quiet_world(w)
    k = w.add("00AB01", "A", 100)
    real, ended = w.designer.design, []
    w.designer.can_stop = True

    async def endless(description, sentence, seed):
        q.talk() if noise != "combat" else w.fake.fighting.add(k)
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            ended.append(seed)
            raise
    w.designer.design = endless
    assert w.steps(1) == ["cancelled"] and len(ended) == 1 and not writes(w)
    v = w.av.view()
    assert [r["status"] for r in v["rows"]] == ["Waiting"] and made(w)["A"]["status"] == "not_made"          # no failure, nothing held
    assert w.steps(1) == [None]
    w.designer.design = real
    w.fake.fighting.clear()
    now["t"] += quiet_moment.QUIET_SECONDS + 1
    w.av._combat_at = -1e9
    assert w.steps(1) == ["designed"]


def test_this_pc_can_stop_only_when_the_engine_says_so():
    engine = type("E", (), {"design_can_stop": True})()
    assert av_mod.PcDesigner(engine).can_stop and not av_mod.PcDesigner(object()).can_stop and not av_mod.Designer.can_stop


# ---- someone you have just met (no character in SkyrimNet yet) ----
def clocked(w, logged=None):
    now = {"t": 1000.0}
    w.av.clock = lambda: now["t"]
    if logged is not None:
        w.av.log = logged.append
    return now


def asks(w, api="find-by-uuid"):
    return sum(1 for c in w.fake.calls if c[2] == api)


def test_someone_with_no_character_is_asked_about_again_soon_and_said_once(w):
    logged = []
    now = clocked(w, logged)
    w.add("00AB01", "Hadvar", 100, key=None)
    w.steps(1)
    now["t"] += av_mod.NO_CHARACTER_SECONDS - 1
    w.steps(1)
    assert asks(w) == 1
    now["t"] += av_mod.POLL_SECONDS
    w.steps(1)
    assert asks(w) == 2 and len([m for m in logged if "left alone" in m]) == 1
    w.fake.keys["00AB01"] = "hadvar_B01"
    now["t"] += av_mod.NO_CHARACTER_SECONDS
    assert w.steps(1) == ["designed"] and len([m for m in logged if "left alone" in m]) == 1


def test_a_line_under_their_name_has_everyone_of_that_name_asked_about_at_once(w):
    now = clocked(w)
    w.add("00AB01", "Guard", 100, key=None)
    w.add("00AB02", "Guard", 200, key=None)
    w.add("00AB03", "Other", 300, key=None)
    w.steps(1)
    w.av.heard("guard")
    assert w.steps(1) == [None] and asks(w) == 3          # (asked a moment ago: it waits for the next look)
    now["t"] += av_mod.HEARD_LOOK_SECONDS
    w.av.heard("Guard")
    w.fake.keys["00AB02"] = "guard_B02"
    assert w.steps(1) == ["designed"]                      # (no POLL_SECONDS wait; the one with a character gets it, by their own id)
    assert asks(w) >= 5 and list(made(w)) == ["Guard"] and made(w)["Guard"]["uuid"] == "00AB02"
    before = len(w.fake.calls)
    w.av.heard("Nobody here")
    w.av.heard(None)
    assert not w.av._poke and len(w.fake.calls) == before


def test_many_unknown_people_cost_two_asks_a_look_and_never_hold_up_a_new_one(w):
    now = clocked(w)
    for i in range(12):
        w.add(f"00AC{i:02d}", f"Stranger {i}", 100 + i, key=None)
    w.steps(2)          # (8 in the first look, the other 4 in the next)
    now["t"] += av_mod.POLL_SECONDS
    w.steps(1)
    assert asks(w) == 12
    now["t"] += av_mod.NO_CHARACTER_SECONDS
    for i in range(av_mod.CHECKS_PER_STEP):
        w.add(f"00AD{i:02d}", f"Newcomer {i}", 900 + i, key=None)
    w.steps(1)
    assert asks(w) == 12 + 2 + av_mod.CHECKS_PER_STEP


def test_a_character_that_has_just_appeared_gets_the_profile_written_with_it(w):
    now = clocked(w)
    w.add("00AB01", "Old Friend", 100)
    w.add("00AB02", "Hadvar", 200, key=None)
    w.steps(4)          # (the list of profile files is remembered now, without Hadvar)
    w.fake.keys["00AB02"] = "hadvar_B02"
    w.fake.profiles["hadvar_B02"] = "{% block speech_style %}Speaks like a soldier from Riverwood.{% endblock %}"
    now["t"] += av_mod.NO_CHARACTER_SECONDS
    w.steps(1)
    assert made(w)["Hadvar"]["based_on"] == "profile" and "soldier from Riverwood" in w.designer.calls[-1][0]


def test_the_game_lines_tell_automatic_voices_who_spoke(proxy_module, monkeypatch):
    told = []
    monkeypatch.setattr(proxy_module._auto_voices, "heard", told.append)
    monkeypatch.setattr(proxy_module, "_record_voice_line", lambda **row: None)
    proxy_module._skyrim_spoke("Hadvar", "Come with me.", False)
    proxy_module._skyrim_spoke("Hadvar", "The soldier waves.", True)
    proxy_module._game_voice_line({"who": "Ralof"})
    proxy_module._game_voice_line({"who": "Narrator"})
    assert told == ["Hadvar", "Ralof"]
