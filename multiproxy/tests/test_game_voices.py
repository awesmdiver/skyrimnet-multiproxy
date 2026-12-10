"""Game voices (game_voices.py): the voice is read from SkyrimNet's real field `voiceID`, and the "By game voice" list of standard Skyrim NPCs per voice.
Against the stand-in dashboard (tests/fake_skyrimnet_dashboard.py, in SkyrimNet's real shape): no real SkyrimNet, and every request is a GET."""
import asyncio
import json

import pytest

import game_voices as gv_mod
import skyrimnet_dashboard as sd
from tests.fake_skyrimnet_dashboard import FakeSkyrimNet


class World:
    def __init__(self, ours=()):
        self.fake = FakeSkyrimNet()
        self.dash = sd.Dashboard("http://127.0.0.1:8080", self.fake)
        self.gv = gv_mod.GameVoices(lambda: self.dash, lambda: set(ours), pace=0.0)

    def npc(self, uuid, name, voice, form, race="Nord", gender="female", **more):
        return self.fake.add_npc(uuid, name, race=race, gender=gender, voiceID=voice, formId=form, **more)

    def read(self):
        async def go():
            self.gv.start()
            await self.gv._task
            return self.gv.view()
        return asyncio.run(go())


def test_the_voice_is_read_from_voiceID_in_nearby_and_in_actor():
    w = World()
    key = w.npc("00AB01", "Lydia", "femalenord", "00A2C94")
    near = w.dash.nearby()
    assert near[0].voice == "femalenord" and near[0].form_id == "00A2C94" and near[0].race == "Nord" and near[0].gender == "female"
    assert w.dash.game_voice(key) == "femalenord"
    w.fake.actors["old"] = {"voiceType": "malenord"}            # (an older SkyrimNet's name still works)
    assert w.dash.game_voice("old") == "malenord"


def test_only_standard_skyrim_npcs_on_the_five_official_files_are_listed():
    w = World()
    w.npc("A1", "Abelone", "femalecommoner", "00087750")
    w.npc("A2", "Dawnguard Guy", "malenord", "02001234")
    w.npc("A3", "Hearth Mum", "femalenord", "03001234")
    w.npc("A4", "Adril", "dlc2maleuniqueadril", "04018281")
    w.npc("B1", "Malryn", "silvmalrynvoice", "98005902")                          # a mod
    w.npc("B2", "Nelina", "femalecommoner", "FE388A80")                           # a light plugin
    w.npc("B3", "Adius", "cyrmalestandard", "05070121")                           # Creation Club
    w.npc("B4", "Not Here", "femalecommoner", "00099999", found=False)            # a profile for someone not in this save
    w.npc("B5", "No Voice", None, "00011111")                                     # SkyrimNet gives no voice
    v = w.read()
    names = sorted(n["name"] for x in v["voices"] for n in x["npcs"])
    assert v["state"] == "done" and names == ["Abelone", "Adril", "Dawnguard Guy", "Hearth Mum"]
    assert gv_mod.is_standard("87750") and gv_mod.is_standard("04018281") and not gv_mod.is_standard("FE388A80") and not gv_mod.is_standard("05000001") and not gv_mod.is_standard(None)


def test_voices_come_biggest_first_with_npcs_by_name_and_same_names_told_apart_by_uuid():
    w = World()
    for i, n in enumerate(["Zed", "Ann", "Bob"]):
        w.npc(f"C{i}", n, "femalecommoner", f"0001{i}000")
    w.npc("D1", "Twin", "malenord", "00020001", gender="male")
    w.npc("D2", "Twin", "malenord", "00020002", gender="male")
    w.npc("E1", "Solo", "crfoxvoice", "00030001")
    v = w.read()
    assert [(x["voice"], x["count"], x["group"]) for x in v["voices"]] == [("femalecommoner", 3, "Female"), ("malenord", 2, "Male"), ("crfoxvoice", 1, "Other")]
    assert [n["name"] for n in v["voices"][0]["npcs"]] == ["Ann", "Bob", "Zed"]
    twins = v["voices"][1]["npcs"]
    assert [n["name"] for n in twins] == ["Twin", "Twin"] and len({n["uuid"] for n in twins}) == 2


def test_npcs_MultiProxy_designed_a_voice_for_are_marked_from_the_journal():
    w = World(ours={"lydia_F1"})
    w.npc("F1", "Lydia", "femalenord", "00040001")
    w.npc("F2", "Hod", "femalenord", "00040002")
    st = {n["name"]: n["status"] for n in w.read()["voices"][0]["npcs"]}
    assert st == {"Lydia": "ours", "Hod": "game"}


def test_reading_is_only_ever_get_requests_one_at_a_time_and_a_second_start_changes_nothing():
    w = World()
    for i in range(5):
        w.npc(f"G{i}", f"Npc{i}", "malenord", f"0005{i}000")
    async def go():
        w.gv.start()
        again = w.gv.start()                       # while reading: nothing new starts
        await w.gv._task
        return again
    again = asyncio.run(go())
    assert again["state"] == "reading" and w.gv.view()["state"] == "done"
    assert {c[0] for c in w.fake.calls} == {"GET"} and [c[2] for c in w.fake.calls].count("actor") == 5 and [c[2] for c in w.fake.calls].count("list") == 1


def test_cancel_keeps_what_was_read_and_read_again_starts_over():
    w = World()
    for i in range(6):
        w.npc(f"H{i}", f"Npc{i}", "malenord", f"0006{i}000")
    count = {"n": 0}

    def hook(method, api):
        if api == "actor":
            count["n"] += 1
            if count["n"] == 3:
                w.gv.cancel()
    w.fake.hook = hook
    v = w.read()
    assert v["state"] == "stopped" and 0 < sum(x["count"] for x in v["voices"]) < 6 and v["done"] < v["total"] == 6
    w.fake.hook = None
    v = w.read()
    assert v["state"] == "done" and sum(x["count"] for x in v["voices"]) == 6


def test_an_npc_that_is_not_in_the_game_is_skipped_and_skyrimnet_down_ends_with_a_plain_line():
    w = World()
    w.npc("I1", "Here", "malenord", "00070001")
    w.npc("I2", "Gone", "malenord", "00070002")
    w.fake.fail = set()
    key = w.fake.keys["I2"]
    orig = w.fake._actor_row
    w.fake._actor_row = lambda k: None if k == key else orig(k)          # SkyrimNet answers 404 for this one
    v = w.read()
    assert v["state"] == "done" and v["skipped"] == 1 and v["voices"][0]["count"] == 1
    w2 = World()
    w2.npc("J1", "X", "malenord", "00080001")
    w2.fake.down = True
    v2 = w2.read()
    assert v2["state"] == "failed" and v2["error"].startswith("Can't reach SkyrimNet") and v2["code"] == "unreachable"


def test_the_routes_and_the_page_turn_a_web_page_away(proxy_module):
    import local_guard
    from fastapi.testclient import TestClient
    local_guard.ENABLED = True
    c = TestClient(proxy_module.app, base_url="http://127.0.0.1:8000")
    assert c.get("/config/game-voices", headers={"Origin": "https://evil.example"}).status_code == 403
    for p in ("/config/game-voices/read", "/config/game-voices/cancel"):
        assert c.post(p, headers={"Content-Type": "application/json"}, content=b"{}").status_code == 403
        assert c.post(p, headers={"X-MultiProxy": "1", "Content-Type": "application/json", "Host": "evil.example"}, content=b"{}").status_code == 403
