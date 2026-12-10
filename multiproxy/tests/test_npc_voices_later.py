"""NPC voices made later (automatic_voices.py): the On | Later | Off switch, everyone saved first, Make N voices and Retry N failed."""
import asyncio

from fastapi import FastAPI
from fastapi.testclient import TestClient

import automatic_voices_wiring
import cloud_voice
from tests.test_automatic_voices import World, made, voice_of, w          # noqa: F401  (w is the fixture)
from voice_engine import VoiceEngineError


def later(w, *names):
    w.av.set_mode("later")
    keys = [w.add(f"00AB0{i + 1}", name, 100 * (i + 1)) for i, name in enumerate(names)]
    w.steps(2)
    return keys


def batch(w, kind, during=None):
    async def go():
        code = w.av.batch_start(kind)
        if code:
            return code
        task = w.av._batch["task"]
        if during:
            await during()
        await task
        return ""
    return w.run(go())


def statuses(w):
    return {n: r["status"] for n, r in made(w).items()}


def test_later_saves_everyone_and_makes_and_gives_nothing(w):
    (a, b) = later(w, "A", "B")
    assert w.store.mode == "later" and not w.designer.calls and not w.registered and not w.warmed
    assert statuses(w) == {"A": "not_made", "B": "not_made"} and w.av.view()["rows"] == [] and w.av.view()["made"] == 2
    e = w.store.npc(a)
    assert all(e.get(f) for f in ("name", "race", "gender", "game_voice", "description", "based_on", "unmade")) and e["homeland"] is not None
    assert made(w)["A"]["made_at"] is None
    asked = len(w.fake.calls)
    w.store.update_npc(a, description="Saved words.")
    w.av._poke = True
    w.steps(1)
    assert w.store.npc(a)["description"] == "Saved words." and len(w.fake.calls) - asked < 6          # (saved once, not asked about again)
    w.build(enabled=False)          # MultiProxy restarted: the switch and the people are kept
    assert w.store.mode == "later" and statuses(w) == {"A": "not_made", "B": "not_made"}


def test_nobody_is_lost_when_voices_cannot_be_made(w):
    w.av.blocked_fn = lambda where: "not_running"
    w.add("00AB01", "A", 100)
    w.add("00AB02", "B", 200)
    w.steps(3)
    assert not w.designer.calls and statuses(w) == {"A": "not_made", "B": "not_made"}


def test_make_voices_with_skyrim_closed_uses_what_was_saved_and_gives_them_later(w):
    (a, b) = later(w, "A", "B")
    words = {k: w.store.npc(k)["description"] for k in (a, b)}
    w.fake.down = True
    assert batch(w, "make") == ""
    assert statuses(w) == {"A": "waiting", "B": "waiting"} and sorted(c[0] for c in w.designer.calls) == sorted(words.values())
    assert w.designer.max_running == 1 and w.av.made_view()["batch"] is None
    w.av.set_mode("off")          # (asked for by hand: still given)
    w.fake.down = False
    w.av._deliver_at = -1e9
    w.steps(6)
    assert voice_of(w, a) and voice_of(w, b) and statuses(w) == {"A": "ready", "B": "ready"}


def test_make_voices_while_playing_gives_them_even_when_off(w):
    (a,) = later(w, "A")
    w.av.set_mode("off")
    assert batch(w, "make") == "" and voice_of(w, a) and not w.store.npc(a).get("unmade")


def test_retry_all_makes_every_failed_one_and_a_failure_is_never_retried_by_itself(w):
    good = w.designer.design

    async def bad(*a):
        raise VoiceEngineError(502, "Broke.")
    w.designer.design = bad
    a, b = w.add("00AB01", "A", 100), w.add("00AB02", "B", 200)
    w.steps(2)
    w.designer.design = good
    w.av._failed.clear()
    w.steps(3)
    assert statuses(w) == {"A": "failed", "B": "failed"} and not w.designer.calls
    w.av.set_mode("off")
    assert batch(w, "retry") == "" and voice_of(w, a) and voice_of(w, b)
    assert batch(w, "retry") == "unknown" and batch(w, "make") == "unknown"


def test_an_engine_that_stops_running_ends_the_batch_and_marks_nobody(w):
    later(w, "A", "B", "C")
    stopped = []
    w.av.blocked_fn = lambda where: "not_running" if stopped else ""

    async def stops(*a):
        stopped.append(1)
        raise VoiceEngineError(409, "Voice not running · Start it.")
    w.designer.design = stops
    assert batch(w, "make") == ""
    assert stopped == [1] and statuses(w) == {"A": "not_made", "B": "not_made", "C": "not_made"}
    assert w.av.made_view()["stopped"] == {"code": "no-voice", "detail": "Voice not running · Start it."}
    assert batch(w, "make") == "no-voice"


def test_out_of_credits_ends_the_batch_and_marks_nobody(w):
    later(w, "A", "B")
    calls = []

    class Cloud:
        async def design(self, *a):
            calls.append(1)
            raise cloud_voice.CloudTrouble("credits")
    w.av.designer_fn = lambda where: Cloud()
    w.av.set_where("cloud", picked=True)
    assert batch(w, "make") == ""
    assert calls == [1] and statuses(w) == {"A": "not_made", "B": "not_made"} and w.av.made_view()["stopped"]["code"] == "credits"


def test_stop_keeps_what_is_made(w):
    later(w, "A", "B", "C")
    good = w.designer.design
    seen = []

    async def slow_second(*a):
        if w.designer.calls:
            w.designer.hold = asyncio.Event()
        return await good(*a)
    w.designer.design = slow_second

    async def during():
        for _ in range(300):
            await asyncio.sleep(0.01)
            if w.designer.hold is not None and w.designer.running:
                break
        seen.append(w.av.made_view()["batch"])
        w.av.batch_stop()
        assert w.av.made_view()["batch"] is None
    assert batch(w, "make", during) == ""
    assert seen[0]["n"] == 2 and seen[0]["of"] == 3 and seen[0]["name"]
    assert sorted(statuses(w).values()) == ["not_made", "not_made", "ready"] or sorted(statuses(w).values()) == ["getting", "not_made", "not_made"]
    assert not w.av._remaking


def test_one_rows_retry_makes_a_not_made_voice_right_away(w):
    (a,) = later(w, "A")

    async def go():
        assert w.av.remake("00AB01") == ""
        await w.av._remaking[a]
    w.run(go())
    assert voice_of(w, a)


def test_excluding_a_locked_waiting_voice_keeps_the_clip_and_include_again_gives_it(w):
    (a,) = later(w, "A")
    w.fake.down = True
    assert batch(w, "make") == ""
    clip = w.av.kept_clip(a)
    w.av.set_locked("00AB01", True)
    assert w.run(w.av.exclude("00AB01")) == ""
    assert made(w)["A"]["status"] == "excluded" and made(w)["A"]["saved"] and w.av.kept_clip(a) == clip
    w.fake.down = False
    w.av._deliver_at = -1e9
    w.steps(2)
    assert voice_of(w, a) is None          # (excluded: not given)
    assert w.run(w.av.include("00AB01")) == ""
    w.steps(2)
    assert voice_of(w, a) and w.av.voices.load(a)[1] == clip and made(w)["A"]["locked"]


def test_the_routes(w):
    app = FastAPI()
    automatic_voices_wiring.setup(app, w.av)
    c = TestClient(app)
    assert c.post("/config/voice/automatic/mode", json={"mode": "later"}).json()["mode"] == "later"
    assert c.post("/config/voice/automatic/mode", json={"mode": "x"}).status_code == 400
    assert c.post("/config/voice/automatic/batch", json={"kind": "make"}).json()["code"] == "unknown"
    assert c.post("/config/voice/automatic/batch/stop").status_code == 200
