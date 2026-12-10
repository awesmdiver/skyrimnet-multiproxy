"""NPC voices with SkyrimNet closed: Try again still makes the voice, the clip waits on disk and is given the next time SkyrimNet answers (automatic_voices.py)."""
import asyncio

from fastapi import FastAPI
from fastapi.testclient import TestClient

import npc_voices_card
from tests.test_automatic_voices import World, made, voice_of, w, wav          # noqa: F401  (w is the fixture)
from voice_engine import VoiceEngineError

REASON = "Voice ran out · The voice ran out of memory before finishing."


def remake(w, key, uuid="00AB01", words=None):
    async def go():
        assert w.av.remake(uuid, words) == ""
        await w.av._remaking[key]
    w.run(go())


def failed_row(w):
    """One NPC whose voice the engine could not make."""
    key = w.add("00AB01", "A", 100)
    good = w.designer.design

    async def bad(*a):
        raise VoiceEngineError(502, REASON)
    w.designer.design = bad
    w.steps(1)
    w.designer.design = good
    return key


def come_back(w):
    w.fake.down = False
    w.av._deliver_at = -1e9
    return w.steps(1)


def test_the_row_says_the_engines_own_reason(w):
    failed_row(w)
    assert made(w)["A"]["failed"]["why"] == REASON


def test_try_again_with_skyrim_closed_keeps_the_clip_and_gives_it_later_even_after_a_restart(w):
    k = failed_row(w)
    w.fake.down = True
    remake(w, k)
    row = made(w)["A"]
    assert row["status"] == "waiting" and row["failed"] is None and row["description"] and voice_of(w, k) is None and not w.registered
    clip = w.av.kept_clip(k)
    assert clip and w.designer.calls[-1][0] == row["description"]
    w.build()          # MultiProxy restarted
    w.steps(2)
    assert made(w)["A"]["status"] == "waiting" and w.av.kept_clip(k) == clip
    app = FastAPI()
    npc_voices_card.setup(app, npc_voices_card.NpcVoicesCard(w.folder), w.av, None)
    assert TestClient(app).post("/config/npc-voices/play", json={"uuid": "00AB01"}).content == clip
    assert come_back(w) == ["added"]
    assert voice_of(w, k) and w.av.voices.load(k)[1] == clip and w.av.kept_clip(k) is None and not list((w.folder / "waiting").iterdir())
    w.steps(1)
    assert made(w)["A"]["status"] == "ready"


def test_a_working_voice_stays_until_the_new_one_is_given(w):
    w.stable = True
    k = w.add("00AB01", "A", 100)
    w.steps(2)
    mine, first, recordings = voice_of(w, k), w.av.voices.load(k)[1], dict(w.fake.recordings)
    w.fake.down = True
    remake(w, k, words="A very deep, slow voice.")
    assert made(w)["A"]["status"] == "waiting" and made(w)["A"]["description"] == "A very deep, slow voice."
    assert voice_of(w, k) == mine and w.av.voices.load(k)[1] == first and w.fake.recordings == recordings
    assert come_back(w) == ["added"]
    assert w.av.voices.load(k)[1] != first and w.fake.recordings != recordings and voice_of(w, k) == mine


def test_nothing_is_overwritten_when_skyrimnet_changed_meanwhile_and_the_row_says_why(w):
    w.stable = True
    k = w.add("00AB01", "A", 100)
    w.steps(2)
    w.fake.down = True
    remake(w, k)
    w.fake.overrides[k] = {"Entity.yaml": {"voice_id": "player_choice"}}
    assert come_back(w) == ["not added"]
    row = made(w)["A"]
    assert voice_of(w, k) == "player_choice" and row["status"] == "ready" and row["not_added"].startswith("Voice changed in SkyrimNet") and w.av.kept_clip(k) is None


def test_a_voice_chosen_meanwhile_for_one_without_ours_fails_the_row_with_the_reason(w):
    k = failed_row(w)
    w.fake.down = True
    remake(w, k)
    w.fake.overrides[k] = {"Entity.yaml": {"voice_id": "player_choice"}}
    assert come_back(w) == ["not added"]
    assert voice_of(w, k) == "player_choice" and made(w)["A"]["failed"]["why"] == "SkyrimNet now has a voice chosen for them."


def test_delete_drops_the_kept_clip(w):
    k = failed_row(w)
    w.fake.down = True
    remake(w, k)
    assert w.av.kept_clip(k)
    assert w.run(w.av.delete("00AB01")) == ""
    assert w.av.kept_clip(k) is None and not list((w.folder / "waiting").iterdir()) and not w.store.npc(k).get("waiting")
    assert come_back(w) != ["added"] and voice_of(w, k) is None


def test_one_asked_for_by_hand_is_given_with_automatic_voices_off(w):
    k = failed_row(w)
    w.av.set_enabled(False)
    w.fake.down = True
    remake(w, k)
    assert come_back(w) == ["added"] and voice_of(w, k)


def test_skyrimnet_closing_while_the_loop_designs_is_no_failure(w):
    k = w.add("00AB01", "A", 100)
    good = w.designer.design

    async def closes(*a):
        w.fake.down = True
        return await good(*a)
    w.designer.design = closes
    assert w.steps(1) == ["held"]
    assert made(w)["A"]["status"] == "waiting" and made(w)["A"]["failed"] is None
    w.designer.design = good
    assert come_back(w) == ["added"] and voice_of(w, k) and len(w.designer.calls) == 1


def test_turning_it_off_drops_the_loops_own_kept_clip(w):
    k = w.add("00AB01", "A", 100)
    good = w.designer.design

    async def closes(*a):
        w.fake.down = True
        return await good(*a)
    w.designer.design = closes
    w.steps(1)
    w.av.set_enabled(False)
    assert w.av.kept_clip(k) is None and made(w)["A"]["status"] == "not_made"


def test_without_a_saved_description_one_is_written_from_the_facts_or_the_row_says_there_are_none(w):
    k = failed_row(w)
    w.fake.down = True
    w.store.update_npc(k, description=None, race=None, gender=None)
    remake(w, k)
    assert made(w)["A"]["failed"]["why"].startswith("Not enough saved to make a voice")
    w.store.update_npc(k, race="Nord", gender="female")
    remake(w, k)
    assert made(w)["A"]["status"] == "waiting" and made(w)["A"]["description"].startswith("A woman's voice")
