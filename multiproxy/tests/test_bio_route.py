"""NPC voices read the biography from SkyrimNet's own bio route (and the voice type from its actor route): against the stand-in dashboard only."""
import pytest

import skyrimnet_dashboard as sd
from tests.fake_skyrimnet_dashboard import FakeSkyrimNet
from tests.test_automatic_voices import World as AutoWorld
from tests.test_custom_voice import World as CustomWorld


@pytest.fixture(autouse=True)
def _forget():
    sd._CACHE.clear()
    yield
    sd._CACHE.clear()


def dash(fake=None):
    fake = fake or FakeSkyrimNet()
    return fake, sd.Dashboard("http://127.0.0.1:8080", fake)


def test_a_bio_is_found_folded_and_asked_check_first():
    fake, d = dash()
    fake.bios["k"] = "  Hulda runs\nthe inn.  "
    assert d.bio("k") == "Hulda runs the inn."
    assert [c[2] for c in fake.calls] == ["check-dynamic-bio", "get-dynamic-bio"]


def test_no_bio_is_none_and_the_text_is_never_asked_for():
    fake, d = dash()
    assert d.bio("k") is None and [c[2] for c in fake.calls] == ["check-dynamic-bio"]


def test_a_long_bio_is_cut():
    fake, d = dash()
    fake.bios["k"] = "word " * 5000
    assert len(d.bio("k")) <= sd.MAX_BIO_CHARS


def test_an_odd_shape_is_incompatible_and_the_loop_version_gives_none():
    fake, d = dash()
    fake.bio_raw = {"unexpected": True}
    with pytest.raises(sd.Incompatible):
        d.bio("k")
    assert d.bio_text("k") is None
    fake.bio_raw = ["not", "an", "object"]
    with pytest.raises(sd.Incompatible):
        d.bio("k2")
    fake.down = True
    assert d.bio_text("k3") is None


def test_the_answer_is_remembered_for_a_few_minutes(monkeypatch):
    fake, d = dash()
    now = [100.0]
    monkeypatch.setattr(sd, "_clock", lambda: now[0])
    fake.bios["k"] = "Text."
    assert d.bio("k") == "Text."
    n = len(fake.calls)
    fake.bios["k"] = "Changed."
    assert d.bio("k") == "Text." and len(fake.calls) == n                      # remembered (also by another Dashboard: a new one is made for each look)
    assert sd.Dashboard("http://127.0.0.1:8080", fake).bio("k") == "Text."
    now[0] += sd.CACHE_SECONDS + 1
    assert d.bio("k") == "Changed."


def test_the_actor_route_gives_the_voice_type_and_plugin():
    fake, d = dash()
    fake.actors["k"] = {"actor": {"voiceType": "femalenord", "pluginName": "Skyrim.esm"}}
    info = d.actor_info("k")
    assert (info.voice_type, info.plugin) == ("femalenord", "Skyrim.esm") and d.game_voice("k") == "femalenord"
    fake.actors["j"] = {"name": "x"}
    assert d.actor_info("j") == sd.ActorInfo() and d.game_voice("none") is None            # nothing carried / not found
    fake.actors["bad"] = ["x"]
    with pytest.raises(sd.Incompatible):
        d.actor_info("bad")
    assert d.game_voice("bad") is None


def test_automatic_voices_use_the_bio_route_first_then_background_then_race_and_sex(tmp_path):
    w = AutoWorld(tmp_path)
    k1 = w.add("00AB01", "Bio", 100, background="Background text.")
    w.add("00AB02", "Back", 200, background="Only background.")
    w.add("00AB03", "Plain", 300)
    w.fake.bios[k1] = "Real biography text."
    w.steps(6)
    based = {e["name"]: e["based_on"] for e in w.av.store.data["npcs"].values()}          # (a finished voice leaves the "being made" rows)
    assert based == {"Bio": "bio", "Back": "bio", "Plain": "race_sex"}
    descriptions = {c[0]: c for c in w.designer.calls}
    texts = " ".join(str(c[0]) for c in w.designer.calls)
    assert "Real biography text." in texts and "Only background." in texts and "Background text." not in texts


def test_automatic_voices_fill_the_game_voice_from_the_actor_route(tmp_path):
    w = AutoWorld(tmp_path)
    k = w.add("00AB01", "Hulda", 100, voiceType=None)          # (none in the nearby list: the actor route says it)
    w.fake.actors[k] = {"voiceType": "femalenord"}
    w.steps(3)
    assert [s.npc.voice for s in w.av.seen.values()] == ["femalenord"]
    assert w.av.set_keep_game_voice("00AB01", True) and w.av.view()["keptGameVoices"] == ["femalenord"]


def test_write_from_bio_uses_the_route_before_background(tmp_path):
    w = CustomWorld(tmp_path)
    w.fake.bios[w.key] = "Hulda has fed travellers for thirty years."
    out = w.cv.write_from_bio("00AB12")
    assert out["hasBio"] and "fed travellers" in out["description"]
