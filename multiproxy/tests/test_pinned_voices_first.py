"""Pinned voices come before everyone else (2026-12-09). Stand-ins only: no real SkyrimNet, no real voice engine, a throwaway settings folder."""
import asyncio

import ready_voices as rv
from tests.test_ready_voices import BASE, Dash, Side, _card, crowd, make, needs_node, run


class Lru(Side):
    """The stand-in engine, keeping its places the way the real one does: speaking a voice again makes it the newest, and the oldest goes."""

    def __init__(self, slots=4, clips=None, fail=()):
        super().__init__(slots=slots, clips=clips)
        self.fail = set(fail)

    def speak(self, key):
        self.mem = ([k for k in self.mem if k != key] + [key])[-self.slots_n:]

    async def prepare(self, key):
        self.made.append(key)
        if key in self.fail:
            return False
        self.speak(key)
        return True


def scene(tmp_path, side, pins, around=3, gate=None):
    """`pins` pinned characters (voices p0, p1, ...) and `around` unpinned ones (v0, ...; the last is the nearest)."""
    r, store, _box, _dash = make(tmp_path, side, Dash(crowd(around)))
    if gate is not None:
        r.gate = gate
    for i in range(pins):
        store.pin(f"Friend{i}")
        store.note_voice(f"Friend{i}", f"p{i}")
    for i in range(around):
        store.note_voice(f"Npc{i}", f"v{i}")
    return r, store


def steps(r, n=12):
    for _ in range(n):
        run(r.step())


def test_pinned_may_take_every_place_before_anyone_is_held_back(tmp_path):
    side = Lru(slots=4)
    r, _store = scene(tmp_path, side, pins=4)
    steps(r)
    assert side.made == ["p0", "p1", "p2", "p3"], "no place kept free while a pinned voice waits, and nobody unpinned after"


def test_a_voice_pushed_out_by_a_line_comes_back_and_a_pinned_one_is_not_pushed_out_while_anyone_else_can_go(tmp_path):
    side = Lru(slots=4)
    r, _store = scene(tmp_path, side, pins=2)
    steps(r)
    assert set(side.mem) == {"p0", "p1", "v2"}
    side.speak("guard")          # fills the free place
    steps(r)
    side.speak("guard2")         # pushes the oldest out: not a pinned one
    assert {"p0", "p1"} <= set(side.mem)
    side.mem = ["v2", "guard", "guard2", "p1"]          # one was pushed out anyway
    steps(r)
    assert {"p0", "p1"} <= set(side.mem)


def test_nothing_unpinned_while_a_pinned_voice_is_waiting_to_be_tried_again(tmp_path):
    side = Lru(slots=4, fail={"p0"})
    now = [0.0]
    r, _store = scene(tmp_path, side, pins=2)
    r.clock = lambda: now[0]
    steps(r)
    assert side.made == ["p0", "p1"] and r.waiting() and r.turn_for("v2") == "wait"
    for _ in range(rv.GIVE_UP_AFTER):
        now[0] += rv.RETRY_SECONDS + 1
        steps(r)
    assert "v2" in side.mem and not r.waiting(), "one that keeps failing stops holding everyone back"


def test_what_others_may_prepare(tmp_path):
    side = Lru(slots=4)
    r, _store = scene(tmp_path, side, pins=2, around=0)
    assert r.turn_for("p0") == "go" and r.turn_for("other") == "wait"
    steps(r)
    assert r.turn_for("other") == "go"
    side.speak("a"), side.speak("b")          # full, a pinned voice is the oldest
    assert r.turn_for("other") == "wait"
    steps(r, 2)                              # spoken again
    assert r.turn_for("other") == "go" and side.mem[0] == "a"
    side.slots_n = 2
    assert r.turn_for("other") == "skip"


def test_pinned_voices_wait_for_a_line_to_pass_but_not_for_a_quiet_card(tmp_path):
    class Gate:
        after_line = None

        def wait_reason(self): return "busy"
        def pinned_wait_reason(self): return self.after_line
        def started(self): pass

    gate, side = Gate(), Lru(slots=4)
    r, _store = scene(tmp_path, side, pins=2, gate=gate)
    gate.after_line = "after a line"
    steps(r)
    assert side.made == []
    gate.after_line = None
    steps(r)
    assert side.made == ["p0", "p1"]


def test_more_pinned_than_the_voice_keeps(tmp_path):
    side = Lru(slots=4)
    r, _store = scene(tmp_path, side, pins=5)
    steps(r)
    assert side.made == ["p0", "p1", "p2", "p3"] and r.view()["tooMany"] is True
    side.slots_n = 5
    assert r.view()["tooMany"] is False


@needs_node
def test_the_card_says_so_on_a_line_that_always_keeps_its_place():
    state = {**BASE, "slots": 4, "pinned": [{"name": "Lydia", "why": "you", "voice": "femalenord", "lines": 1, "status": "ready"}]}
    quiet, loud = _card({**state, "tooMany": False}), _card({**state, "tooMany": True})
    assert "This voice keeps 4 ready. Unpin some so the rest fit." in loud and "Unpin some" not in quiet
    assert '</table><div class="rv-line"></div>' in quiet
