"""Ready voices: pinned and around you (2026-12-04). Stand-ins only: no real SkyrimNet, no real voice engine, a throwaway settings folder."""
import asyncio
import json
import os
import shutil
import subprocess
import tempfile

import pytest

import playthroughs as pt
import ready_voices as rv
import ready_voices_ui
import skyrimnet_dashboard as sd
from skyrimnet_dashboard import Response

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node isn't installed")


class Side:
    """A stand-in voice engine: `slots` places, `busy_for` looks of "a line is being made", and the order voices were made ready."""

    def __init__(self, slots=16, busy_for=0, clips=None):
        self.slots_n, self.busy_for, self.mem, self.made, self.clips = slots, busy_for, [], [], clips

    def applies(self): return True
    def ready(self): return True
    def slots(self): return self.slots_n
    def in_memory(self): return list(self.mem)

    def busy(self):
        if self.busy_for > 0:
            self.busy_for -= 1
            return True
        return False

    def has_clip(self, key): return self.clips is None or key in self.clips

    async def prepare(self, key):
        self.made.append(key)
        self.mem.append(key)
        self.mem = self.mem[-self.slots_n:]
        return True


class Dash:
    """A stand-in for SkyrimNet's dashboard: answers `body` (or raises) to the nearby route and records the radius asked."""

    def __init__(self, body=None, status=200, raise_=None):
        self.body, self.status, self.raise_, self.radii = body, status, raise_, []

    def request(self, method, path, body=None, headers=None, timeout=None):
        if self.raise_:
            raise self.raise_
        if "api=nearby&" in path:
            self.radii.append(int(path.rsplit("=", 1)[1]))
            return Response(self.status, json.dumps(self.body).encode("utf-8"))
        return Response(404, b"{}")


def make(tmp_path, side=None, dash=None, cfg=None, game="unknown"):
    store = pt.Playthroughs(str(tmp_path / "playthroughs"))
    box = {"cfg": dict(cfg or {})}
    d = dash or Dash({"actors": []})
    r = rv.ReadyVoices(store, side or Side(), lambda: json.loads(json.dumps(box["cfg"])), lambda c: box.update(cfg=c), lambda: sd.Dashboard(transport=d),
                       game_fn=lambda: game)
    return r, store, box, d


def crowd(n, spoke=()):
    return {"actors": [{"uuid": f"u{i}", "name": f"Npc{i}", "hasExistingBio": False, "distance": float(n - i)} for i in range(n)] + [{"uuid": "p", "name": "Player", "isPlayer": True}]}


def run(coro):
    return asyncio.run(coro)


# ---- meters to game units, and the default ranges ----
def test_meters_to_game_units():
    assert rv.meters_to_units(1) == 70                      # 100 / 1.428
    assert rv.meters_to_units(30) == 2101                   # about SkyrimNet's own 2,000
    assert rv.meters_to_units(rv.DEFAULT_RANGES["area"]) == 8403          # about two cells (8,192 units)
    assert abs(rv.units_to_meters(rv.CELL_UNITS) - 58.49) < 0.01
    assert rv.DEFAULT_RANGES == {"close": 15, "nearby": 30, "area": 120} and rv.DEFAULT_MODE == "nearby"


# ---- the range order check ----
def test_ranges_are_saved_only_in_order(tmp_path):
    r, _s, box, _d = make(tmp_path)
    assert r.set_ranges({"close": 30, "nearby": 30, "area": 90}) == "close"
    assert r.set_ranges({"close": 10, "nearby": 90, "area": 90}) == "nearby"
    assert r.set_ranges({"close": 10, "nearby": "x", "area": 90}) == "number"
    assert r.set_ranges({"close": 0, "nearby": 20, "area": 90}) == "number"
    assert "ready_voices" not in box["cfg"]                  # nothing saved by a wrong order
    assert r.set_ranges({"close": "10", "nearby": 20, "area": 200}) == ""
    assert box["cfg"]["ready_voices"]["ranges"] == {"close": 10, "nearby": 20, "area": 200}
    assert rv.load_settings({"ready_voices": {"mode": "bad", "ranges": {"close": 50, "nearby": 20, "area": 90}}}) == {"mode": "nearby", "ranges": rv.DEFAULT_RANGES}


# ---- order and limit ----
def test_pinned_first_then_nearest_never_over_the_cap():
    around = [{"voice": "far", "distance": 900.0}, {"voice": "near", "distance": 10.0}, {"voice": "nodist", "distance": None}, {"voice": "mid", "distance": 300.0},
              {"voice": "pin2", "distance": 1.0}]
    assert rv.plan(["pin1", "pin2"], around, 10) == ["pin1", "pin2", "near", "mid", "far", "nodist"]
    assert rv.plan(["pin1", "pin2"], around, 3) == ["pin1", "pin2", "near"]
    assert rv.plan(["pin1"], around, 0) == []
    assert rv.keep_room(16) == 14 and rv.keep_room(4) == 3 and rv.keep_room(128) == 112 and rv.keep_room(0) == 0


def test_the_loop_readies_pinned_first_then_the_nearest_within_the_engine_room(tmp_path):
    side = Side(slots=4)
    r, store, _b, dash = make(tmp_path, side, Dash(crowd(6)))
    store.set_followers([{"name": "Lydia", "uuid": "l"}], "severactions")
    store.note_voice("Lydia", "femaleeventoned")
    for i in range(6):
        store.note_voice(f"Npc{i}", f"v{i}")
    for _ in range(6):
        run(r.step())
    assert side.made == ["femaleeventoned", "v5", "v4"]          # 4 places, 3 used (one kept for whoever talks); the nearest have the smallest distance
    assert dash.radii[0] == rv.meters_to_units(30)


def test_getting_ready_waits_while_a_line_is_made(tmp_path):
    side = Side(slots=16, busy_for=3)
    r, store, _b, _d = make(tmp_path, side)
    store.pin("Serana")
    store.note_voice("Serana", "dlc1seranavoice")
    for _ in range(3):
        assert run(r.step()) is None and side.made == []        # a line is being made: nothing is readied
    assert run(r.step()) == "dlc1seranavoice"


# ---- a stand-in dashboard: an unknown answer stops Around you safely ----
def test_a_changed_answer_stops_around_you_and_pinned_still_get_ready(tmp_path):
    side = Side()
    r, store, _b, _d = make(tmp_path, side, Dash({"people": []}))
    store.pin("Serana")
    store.note_voice("Serana", "dlc1seranavoice")
    run(r.step())
    assert r.sight == "cant_see" and r.around == [] and side.made == ["dlc1seranavoice"]
    for body, status in (({"actors": [{"name": "no uuid"}]}, 200), ("not json", 200), ({"actors": []}, 500)):
        r2, *_ = make(tmp_path, Side(), Dash(body, status))
        r2.poll()
        assert r2.sight == "cant_see" and r2.around == []


def test_no_dashboard_means_start_skyrim_unless_the_mod_says_it_runs(tmp_path):
    r, *_ = make(tmp_path, dash=Dash(raise_=sd.Unreachable()))
    r.poll()
    assert r.sight == "no_game"
    r, *_ = make(tmp_path, dash=Dash(raise_=sd.Unreachable()), game="running")
    r.poll()
    assert r.sight == "cant_see"


def test_a_stand_in_crowd_of_25_lists_all_25_with_18_not_heard_yet(tmp_path):
    """Around you shows everyone (Revision 5): the 7 whose voice MultiProxy heard come first (nearest first), then the 18 not heard yet (nearest first); only the 7 are readied."""
    r, store, _b, _d = make(tmp_path, dash=Dash(crowd(25)))
    for i in range(7):
        store.note_voice(f"Npc{i}", f"v{i}")
    r.poll()
    assert r.left_out == 18 and len([a for a in r.around if a["voice"]]) == 7
    around = r.view()["around"]
    assert len(around) == 25
    assert [a["status"] for a in around].count("unheard") == 18 and all(a["make"] for a in around if a["status"] == "unheard")
    assert [a["name"] for a in around[:7]] == [f"Npc{i}" for i in range(6, -1, -1)], "heard first, nearest first"
    assert [a["name"] for a in around[7:9]] == ["Npc24", "Npc23"], "then the rest, nearest first"
    assert set(r.wanted()) == {f"v{i}" for i in range(7)}, "only voices it knows are readied"
    # a voice SkyrimNet's answer names is used for someone who hasn't spoken
    body = crowd(2)
    body["actors"][0]["voiceID"] = "MaleNord"          # (SkyrimNet's real field name, 2026-12-05)
    r2, *_ = make(tmp_path / "other", dash=Dash(body))
    r2.poll()
    assert [a["voice"] for a in r2.around] == ["malenord", None]


def test_skyrimnet_voices_are_checked_once_and_never_offered_make_voice(tmp_path):
    """The custom-voice check (Fix this voice's, through owner_fn) is asked once per character and kept; "did not answer" is asked again; a voice MultiProxy made counts as known."""
    asked = []
    answers = {"u0": {"kind": "skyrimnet"}, "u1": {"kind": "none"}, "u2": {"kind": "ours", "voice": "npc_made_1"}, "u3": None, "u4": {"kind": "cant"}}

    def owner(dash, npc):
        asked.append(npc.uuid)
        return answers.get(npc.uuid)
    r, store, _b, _d = make(tmp_path, dash=Dash(crowd(5)))
    r.owner_fn = owner
    r.poll()
    rows = {a["name"]: a for a in r.view()["around"]}
    assert (rows["Npc0"]["status"], rows["Npc0"]["make"]) == ("skyrimnet", False)
    assert (rows["Npc1"]["status"], rows["Npc1"]["make"]) == ("unheard", True)
    assert rows["Npc2"]["voice"] == "npc_made_1" and rows["Npc2"]["status"] == "not_loaded" and "npc_made_1" in r.wanted()
    assert (rows["Npc3"]["status"], rows["Npc3"]["make"]) == ("unheard", True), "no answer yet: the window will say why if it can't"
    assert (rows["Npc4"]["status"], rows["Npc4"]["make"]) == ("unheard", False)
    assert sorted(asked) == ["u0", "u1", "u2", "u3", "u4"]
    asked.clear()
    r.poll()
    assert asked == ["u3"], "kept answers are not asked again; no answer is"
    r.forget_owner("u1")
    asked.clear()
    r.poll()
    assert sorted(asked) == ["u1", "u3"], "a voice given or put back: that character is checked again"


def test_a_pinned_character_whose_voice_is_unknown_is_readied_once_they_speak(tmp_path):
    r, store, _b, _d = make(tmp_path, dash=Dash(crowd(3)))
    store.pin("Npc1")
    r.poll()
    assert next(a for a in r.view()["around"] if a["name"] == "Npc1")["status"] == "unheard" and r.wanted() == []
    store.note_voice("Npc1", "v1")
    assert r.wanted() == ["v1"]


def test_off_asks_nobody_and_a_place_change_asks_at_once(tmp_path):
    side = Side()
    r, store, _b, dash = make(tmp_path, side, Dash(crowd(3)))
    r.set_mode("off")
    run(r.step())
    assert dash.radii == [] and r.view()["sight"] == "off"
    r.set_mode("close")
    run(r.step())
    assert dash.radii == [rv.meters_to_units(15)]
    run(r.step())
    assert len(dash.radii) == 1                              # not again within POLL_SECONDS ...
    store.on_place = r.place_changed
    store.set_place("Whiterun")
    run(r.step())
    assert len(dash.radii) == 2                              # ... except right after a place change


# ---- pins kept per playthrough ----
def test_pins_are_kept_per_playthrough_and_an_unpinned_companion_stays_unpinned(tmp_path):
    folder = str(tmp_path / "playthroughs")
    a = pt.Playthroughs(folder)
    a.set_session("save-1")
    a.set_followers([{"name": "Lydia"}, {"name": "Velariel"}], "severactions")
    a.pin("Serana")
    assert [(p["name"], p["why"]) for p in a.pinned()] == [("Lydia", "companion"), ("Velariel", "companion"), ("Serana", "you")]
    a.unpin("Lydia")
    a.set_followers([{"name": "Lydia"}, {"name": "Velariel"}], "severactions")     # the mod sends the list again: Lydia is not pinned again
    assert [p["name"] for p in a.pinned()] == ["Velariel", "Serana"]
    a.set_session("save-2")
    assert a.pinned() == [] and a.pins() == []
    b = pt.Playthroughs(folder)                                          # after a restart, back on save-1
    b.set_session("save-1")
    assert [p["name"] for p in b.pinned()] == ["Velariel", "Serana"]
    b.pin("Lydia")                                                       # pinned by hand: she is back
    assert [p["name"] for p in b.pinned()] == ["Lydia", "Velariel", "Serana"]
    assert "Lydia" not in b.unpinned()


def test_voices_heard_in_another_playthrough_are_known(tmp_path):
    folder = str(tmp_path / "playthroughs")
    a = pt.Playthroughs(folder)
    a.set_session("save-1")
    a.note_voice("Hulda", "femaleyoungeager")
    a.set_session("save-2")
    assert pt.Playthroughs(folder).known_voices().get("Hulda") == "femaleyoungeager"


# ---- prepared copies on disk ----
def test_prepared_copies_are_kept_on_disk_and_the_oldest_go_first(tmp_path):
    c = rv.PreparedCopies(lambda: str(tmp_path / "ready-voices"), keep=3)
    assert c.load("femalenord") is None
    assert c.save("femalenord", b"RIFF-clip-1", "Hello there.")
    assert c.load("femalenord") == (b"RIFF-clip-1", "Hello there.") and c.has("femalenord")
    (tmp_path / "ready-voices" / "femalenord.wav").write_bytes(b"changed")
    assert c.load("femalenord") is None                                   # a copy that isn't whole is not used
    c.keep = 10
    for i, k in enumerate(["a", "b", "c", "d"]):
        assert c.save(k, b"x" + bytes([i]))
    for i, k in enumerate(["femalenord", "a", "b", "c", "d"]):
        t = 1_000_000 + i
        os.utime(tmp_path / "ready-voices" / f"{k}.json", (t, t))
    c.keep = 3
    c._prune()
    assert c.count() == 3 and not c.has("femalenord") and not c.has("a") and c.has("d")
    assert not c.save("../evil", b"x") or not (tmp_path / "evil.wav").exists()


def test_the_engine_side_saves_a_copy_after_getting_a_voice_ready(tmp_path):
    import voice_service

    class Clips:
        def current_clip(self, key): return b"RIFFclip" if key == "femalenord" else None
        def words_for(self, key): return "Some words."

    class Prep:
        done = {}
        def applies(self): return True
        def _local(self): return type("L", (), {"clips": Clips()})()
        def _would_push_out_a_live_clip(self, key): return False
        def slots(self): return 128
        def _sync(self): pass
        async def _one(self, key, voice, ref): self.done[key] = "fp"

    class Eng:
        location = "this"

    svc = type("S", (), {"prep": Prep(), "engine": Eng(), "queue": type("Q", (), {"idle": True, "last_real_end": None})(), "replaced_listeners": []})()
    copies = rv.PreparedCopies(lambda: str(tmp_path / "ready-voices"))
    side = voice_service.ReadySide(svc, copies)
    assert run(side.prepare("femalenord")) is True
    assert copies.load("femalenord") == (b"RIFFclip", "Some words.")
    assert run(side.prepare("nobody")) is False and side.in_memory() == ["femalenord"] and side.slots() == 128


# ---- the card's empty states (the page's own script under Node) ----
def _card(state):
    stub = ("function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/\"/g,'&quot;');}"
            "function opDot(c){return '<span class=\"op-dot '+c+'\"></span>';} function mpJsq(s){return String(s);} "
            "const document={activeElement:null,getElementById:()=>null}; async function fetchWithin(){return {ok:false};} async function lmPost(){return {};}\n")
    src = stub + ready_voices_ui.JS + f"\nrvState = {json.dumps(state)};\nconsole.log(JSON.stringify(rvCardHtml()));"
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(src)
        path = f.name
    try:
        out = subprocess.run([NODE, path], capture_output=True, timeout=30)
    finally:
        os.unlink(path)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")
    return json.loads(out.stdout.decode("utf-8")).replace("&#39;", "'")


BASE = {"applies": True, "mode": "nearby", "slots": 16, "inMemory": 7, "covers": 25, "sight": "ok", "place": "Whiterun, The Bannered Mare", "names": ["Hulda"],
        "pinned": [{"name": "Lydia", "why": "companion", "voice": "femaleeventoned", "lines": 212}, {"name": "Serana", "why": "you", "voice": "dlc1seranavoice", "lines": 41}],
        "around": [{"name": f"N{i}", "voice": f"v{i}", "status": s} for i, s in enumerate(["ready", "ready", "getting", "not_loaded", "not_loaded", "ready"])], "leftOut": 0}


@needs_node
def test_the_card_and_its_empty_states():
    h = _card(BASE)
    for words in ("7 of 16 loaded · covers 25 characters", "Prepares voices ahead of time so lines start sooner. Pinned voices always stay ready.", "Characters around you:",
                  ">Off<", ">Close by<", ">Nearby<", ">Whole area<", "Ranges ⚙", "Pinned (2)", ">Companion<", ">Pinned by you<", "Lines spoken",
                  "Lydia won't be pinned automatically again", "Pin a character by name…", "Around you", "· Whiterun, The Bannered Mare · 6 characters",
                  "Show all 6 ▾", ">Getting ready", ">Not loaded", "rv-ring"):
        assert words in h, words
    assert 'aria-checked="true" class="on" onclick="rvSetMode(\'nearby\')"' in h
    lines = {"off": "Only pinned voices are kept ready.", "no_game": "Start Skyrim to ready nearby voices. Pinned voices stay ready.",
             "cant_see": '<b class="mp-wl-lead">Nearby list unavailable</b><span class="mp-wl-sep"> · </span>Can\'t see who\'s around right now. Pinned and speaking characters still get ready.',      # a lead-in, then the details
             "nobody": "No characters around you right now."}
    for case, line in lines.items():
        st = dict(BASE, mode="off") if case == "off" else dict(BASE, sight="ok", around=[]) if case == "nobody" else dict(BASE, sight=case, around=[])
        h = _card(st)
        assert line in h, case
        assert "Around you <span>" not in h, case                       # Around you is hidden
        assert h.index("rv-line") < h.index("Pinned (2)"), case        # the one reserved line sits above Pinned, so Pinned never moves
        assert ("rv-line rv-warn" in h) == (case == "cant_see"), case
    h = _card(dict(BASE, around=[{"name": "Hulda", "uuid": "u1", "voice": "femaleyoungeager", "status": "ready", "make": False},
                                  {"name": "Brenuin", "uuid": "u2", "voice": None, "status": "unheard", "make": True},
                                  {"name": "Ulfberth War-Bear", "uuid": "u3", "voice": None, "status": "skyrimnet", "make": False}]))
    rows = h.split("<tr>")[-3:]
    assert ">Voice not heard yet<" in rows[1] and 'lm-muted">—' in rows[1] and "op-dot idle" in rows[1]
    assert ">Make voice<" in rows[1] and 'data-uuid="u2"' in rows[1] and "fvOpen(this.dataset.who, '', this.dataset.uuid)" in rows[1] and ">Pin<" in rows[1]
    assert ">Your SkyrimNet voice<" in rows[2] and "Make voice" not in rows[2] and ">Pin<" in rows[2]
    assert "Make voice" not in rows[0] and ">Pin<" in rows[0]
    assert all('class="rv-act2"' in x for x in rows) and ".rv-t .rv-act2 { width:190px" in ready_voices_ui.CSS, "one fixed action column wide enough for both buttons"
    h = _card(dict(BASE, pinned=[]))
    assert "No pinned voices yet. Your companions show up here as you play, or pin someone below." in h and "Pinned (0)" in h and "rvPinBox" in h
    assert "Often with you" not in ready_voices_ui.JS and "often" not in ready_voices_ui.JS.split("why: {")[1].split("}")[0], "talking is not travelling: no Often with you"
    assert _card(dict(BASE, applies=False)) == '<div id="rvCard"></div>'          # a voice that keeps no prepared voices: no card


# ---- 2026-12-04 (test36): honest Why words, one voice per character, no Pin for someone already pinned ----
def test_the_engagement_list_alone_pins_nobody(tmp_path):
    """Director, 2026-12-04: a courier, a Solitude guard and a bandit champion were "Often with you". Talking to someone is not travelling with them."""
    folder = str(tmp_path / "pt")
    a = pt.Playthroughs(folder)
    a.set_session("save-1", False)
    a.set_companions([{"name": "Velariel"}, {"name": "Courier"}, {"name": "Solitude Guard"}])      # no follower info has come in
    a.pin("Serana")
    assert [(p["name"], p["why"]) for p in a.pinned()] == [("Serana", "you")]
    b = pt.Playthroughs(folder)                                                                       # a list saved by an earlier build is not shown either
    b.set_session("save-1", False)
    assert [(p["name"], p["why"]) for p in b.pinned()] == [("Serana", "you")]
    b.unpin("Courier")                                                                                # unpinning someone only on that list remembers nothing
    assert b.unpinned() == []


# ---- 2026-12-04: real followers (SeverActions' roster, through the Skyrim mod) ----
def test_real_followers_are_pinned_as_companions_and_the_engagement_list_pins_nobody(tmp_path):
    _r, store, _b, _d = make(tmp_path)
    store.set_companions([{"name": "Velariel"}, {"name": "Courier"}, {"name": "Solitude Guard"}, {"name": "Nelina"}])
    store.pin("Serana")
    store.set_followers([{"name": "Velariel", "uuid": "u1"}, {"name": "Malryn"}, {"name": "Nelina"}], "severactions")
    assert [(p["name"], p["why"]) for p in store.pinned()] == [("Velariel", "companion"), ("Malryn", "companion"), ("Nelina", "companion"), ("Serana", "you")]


def test_a_dismissed_follower_drops_off_unless_pinned_by_the_player(tmp_path):
    _r, store, _b, _d = make(tmp_path)
    store.set_followers([{"name": "Velariel"}, {"name": "Malryn"}, {"name": "Nelina"}], "severactions")
    store.pin("Malryn")
    store.set_followers([{"name": "Velariel"}], "severactions")           # Malryn and Nelina dismissed
    assert [(p["name"], p["why"]) for p in store.pinned()] == [("Velariel", "companion"), ("Malryn", "you")]
    store.set_followers([], "severactions")                               # nobody follows: a real answer, not "unknown"
    assert [(p["name"], p["why"]) for p in store.pinned()] == [("Malryn", "you")]
    store.set_companions([{"name": "Courier"}])                           # the engagement list still pins nobody
    assert [p["name"] for p in store.pinned()] == ["Malryn"]


def test_an_unpinned_follower_stays_unpinned_and_followers_are_kept_per_playthrough(tmp_path):
    a = pt.Playthroughs(str(tmp_path / "pt"))
    a.set_session("save-1", False)
    a.set_followers([{"name": "Velariel"}, {"name": "Nelina"}], "severactions")
    a.unpin("Nelina")
    a.set_followers([{"name": "Velariel"}, {"name": "Nelina"}], "severactions")
    assert [p["name"] for p in a.pinned()] == ["Velariel"]
    a.set_session("save-2", False)
    assert a.followers() is None and a.pinned() == []
    b = pt.Playthroughs(str(tmp_path / "pt"))                              # after a restart
    b.set_session("save-1", False)
    assert [f["name"] for f in b.followers()] == ["Velariel", "Nelina"] and [p["name"] for p in b.pinned()] == ["Velariel"]


@needs_node
def test_the_card_says_companion_for_a_real_follower():
    h = _card(dict(BASE, pinned=[{"name": "Velariel", "why": "companion", "voice": "vp_11_allison_en_us", "lines": 30}]))
    assert ">Companion<" in h and "Velariel won't be pinned automatically again" in h


def test_pinned_and_around_you_show_the_same_voice_for_one_character(tmp_path):
    r, store, _b, _d = make(tmp_path, Side(), Dash({"actors": [{"uuid": "n", "name": "Nelina", "voiceType": "femaleyoungeager", "distance": 5.0},
                                                               {"uuid": "h", "name": "Hulda", "voiceType": "femaleeventoned", "distance": 9.0}]}))
    store.set_followers([{"name": "Nelina"}], "severactions")
    store.note_voice("Nelina", "dlc1seranavoice")
    r.poll()                                               # Around you is asked for at this moment ...
    store.note_voice("Nelina", "femaleyoungeager")         # ... and her record changes before the card is drawn
    v = r.view()
    assert [p["voice"] for p in v["pinned"]] == ["femaleyoungeager"]
    assert {a["name"]: a["voice"] for a in v["around"]} == {"Nelina": "femaleyoungeager", "Hulda": "femaleeventoned"}, "no record: SkyrimNet's own answer"
    assert all("seen" not in a for a in v["around"])
    assert {a["name"]: a["pinned"] for a in v["around"]} == {"Nelina": True, "Hulda": False}
    assert "dlc1seranavoice" not in r.wanted()


@needs_node
def test_around_you_has_no_pin_for_someone_already_pinned():
    h = _card(dict(BASE, around=[{"name": "Lydia", "uuid": "u1", "voice": "femaleeventoned", "status": "ready", "make": False, "pinned": True},
                                  {"name": "Hulda", "uuid": "u2", "voice": "femaleyoungeager", "status": "ready", "make": False, "pinned": False}]))
    rows = h.split("<tr>")[-2:]
    assert "rv-gone" in rows[0] and "rvPinName" not in rows[0], "a hidden Pin keeps the row's space; it does nothing"
    assert "rv-gone" not in rows[1] and "rvPinName('Hulda')" in rows[1]
    assert ".rv-t .rv-gone { visibility:hidden }" in ready_voices_ui.CSS


# ---- 2026-12-04: anyone following you, not only companions (SeverActions, through the Skyrim mod) ----
def test_someone_following_you_is_pinned_as_following_you_after_the_companions(tmp_path):
    _r, store, _b, _d = make(tmp_path)
    store.pin("Serana")
    store.set_followers([{"name": "Brelyna", "kind": "following"}, {"name": "Velariel", "kind": "companion"}, {"name": "Malryn"}], "severactions")
    assert [(p["name"], p["why"]) for p in store.pinned()] == [("Velariel", "companion"), ("Malryn", "companion"), ("Brelyna", "following"), ("Serana", "you")]


def test_a_companion_who_is_also_following_shows_once_as_a_companion(tmp_path):
    _r, store, _b, _d = make(tmp_path)
    store.set_followers([{"name": "Velariel", "kind": "following"}, {"name": "Velariel", "kind": "companion"}, {"name": "Brelyna", "kind": "following"}], "severactions")
    assert [(p["name"], p["why"]) for p in store.pinned()] == [("Velariel", "companion"), ("Brelyna", "following")]


def test_someone_who_stops_following_drops_off_and_an_unpinned_one_stays_off(tmp_path):
    a = pt.Playthroughs(str(tmp_path / "pt"))
    a.set_session("save-1", False)
    a.set_followers([{"name": "Velariel", "kind": "companion"}, {"name": "Brelyna", "kind": "following"}, {"name": "Erik", "kind": "following"}], "severactions")
    a.pin("Erik")
    a.unpin("Brelyna")
    a.set_followers([{"name": "Velariel", "kind": "companion"}, {"name": "Brelyna", "kind": "following"}], "severactions")   # Erik stopped following
    assert [(p["name"], p["why"]) for p in a.pinned()] == [("Velariel", "companion"), ("Erik", "you")]
    a.set_followers([{"name": "Velariel", "kind": "companion"}], "severactions")                                              # Brelyna stopped too
    a.set_followers([{"name": "Velariel", "kind": "companion"}, {"name": "Brelyna", "kind": "following"}], "severactions")   # ... and follows again
    assert [p["name"] for p in a.pinned()] == ["Velariel", "Erik"]                                                            # still unpinned
    a.set_session("save-2", False)
    a.set_followers([{"name": "Brelyna", "kind": "following"}], "severactions")                                               # another playthrough
    assert [(p["name"], p["why"]) for p in a.pinned()] == [("Brelyna", "following")]


@needs_node
def test_the_card_says_following_you_for_someone_following_you():
    h = _card(dict(BASE, pinned=[{"name": "Brelyna", "why": "following", "voice": "vp_11_allison_en_us", "lines": 3}]))
    assert ">Following you<" in h and "Brelyna won't be pinned automatically again" in h


# ---- background only: voices are readied while the card is quiet (5.1) ----
import background_gate as bg


class _Clock:
    t = 1000.0

    def __call__(self):
        return self.t


def _gated(tmp_path, card, last_end=None, logs=None, pinned=True):
    clock = _Clock()
    gate = bg.BackgroundGate(lambda: card["v"], lambda: last_end["v"] if last_end else None, clock=clock, log=(logs.append if logs is not None else (lambda m: None)))
    side = Side()
    r, store, _b, _d = make(tmp_path, side, None if pinned else Dash(crowd(1)))
    r.gate = gate
    who = "Serana" if pinned else "Npc0"          # (only someone unpinned waits for a card that is busy or can't be measured: 2026-12-09)
    if pinned:
        store.pin(who)
    store.note_voice(who, "dlc1seranavoice")
    return r, side, clock, gate


def test_a_busy_card_waits_and_an_idle_card_goes(tmp_path):
    card = {"v": {"busy": 85, "free_mb": 8000}}
    logs = []
    r, side, clock, _g = _gated(tmp_path, card, logs=logs, pinned=False)
    assert run(r.step()) is None and side.made == []
    card["v"] = {"busy": 5, "free_mb": 8000}
    assert run(r.step()) is None                              # still inside the 5 s look-back: the busy moment counts
    clock.t += bg.LOG_EVERY + 1                         # (past the look-back, and past the once-a-minute log limit)
    assert run(r.step()) == "dlc1seranavoice"
    assert len(logs) == 2 and "waiting" in logs[0] and "carries on" in logs[1]


def test_little_free_memory_waits(tmp_path):
    r, side, _c, _g = _gated(tmp_path, {"v": {"busy": 1, "free_mb": 500}})
    assert run(r.step()) is None and side.made == []


def test_a_card_that_cannot_be_measured_goes_slow(tmp_path):
    r, side, clock, gate = _gated(tmp_path, {"v": None}, pinned=False)
    side.slots_n = 16
    r.dashboard_fn = lambda: sd.Dashboard(transport=Dash(crowd(2)))
    r.store.note_voice("Npc1", "femaleeventoned")
    assert run(r.step()) is not None                          # the first goes
    assert run(r.step()) is None                              # the next waits 15 s
    clock.t += bg.SLOW_SECONDS + 1
    assert run(r.step()) is not None and len(side.made) == 2


def test_a_short_gap_after_a_real_line(tmp_path):
    end = {"v": None}
    r, side, clock, _g = _gated(tmp_path, {"v": {"busy": 1, "free_mb": 8000}}, last_end=end)
    end["v"] = clock.t - 1
    assert run(r.step()) is None and side.made == []
    clock.t += bg.AFTER_LINE_SECONDS
    assert run(r.step()) == "dlc1seranavoice"


def test_a_courier_device_with_no_card_report_goes_slow_and_a_report_is_read():
    assert bg.card_from_report({}) is None and bg.card_from_report({"gpus": [{"name": "x"}]}) is None
    assert bg.card_from_report({"gpus": [{"busy_percent": 70, "memory_used_mb": 7000, "memory_total_mb": 8000}]}) == {"busy": 70, "free_mb": 1000}
    g = bg.BackgroundGate(lambda: bg.card_from_report({}), clock=_Clock())
    assert g.wait_reason() is None
    g.started()
    assert g.wait_reason() == "slow"


def test_the_local_card_reading():
    assert bg.read_local_card(lambda cmd: "1000, 8000, 40\n2000, 8000, 90\n") == {"busy": 90.0, "free_mb": 6000.0}
    assert bg.read_local_card(lambda cmd: None) is None
    assert bg.read_local_card(lambda cmd: "[N/A], [N/A], [N/A]\n") is None


# ---- 2026-12-07: Ranges opens a pop-up on the Voice tab, with the Settings section's own form ----
POPUP = r"""
const els = {}, saved = [], keys = [];
const mkEl = () => ({ style: {}, innerHTML: '', handlers: {}, addEventListener(t, f) { this.handlers[t] = f; }, focus() { document.activeElement = this; }, contains(x) { return x.owner === this.id; } });
global.document = { activeElement: null, getElementById: id => els[id] || null, createElement: () => mkEl(), addEventListener: (t, f) => keys.push(f),
  body: { appendChild(b) { els[b.id] = b; } } };
global.esc = s => String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
let ranges = { close: 15, nearby: 30, area: 120 };
global.fetchWithin = async () => ({ ok: true, json: async () => ({ ranges: ranges, defaults: { close: 15, nearby: 30, area: 120 } }) });
global.lmPost = async (path, body) => { saved.push(body.ranges); ranges = body.ranges; return { ranges: ranges, defaults: { close: 15, nearby: 30, area: 120 } }; };
"""
POPUP_RUN = r"""
(async () => {
  const out = {};
  rvState = { ranges: ranges, defaults: ranges };
  els.rvSet = Object.assign(mkEl(), { id: 'rvSet', innerHTML: rvSetInner() });          // the Settings page's copy
  const opening = rvOpenRanges();
  const box = els.rvModalBox;
  out.box = [box.className, box.style.display, box.innerHTML];
  els.rvSetPop = Object.assign(mkEl(), { id: 'rvSetPop', innerHTML: 'as opened' });
  await opening;
  await rvLoad();
  out.untouched = els.rvSetPop.innerHTML;                       // nothing changed: the refresh leaves the form alone
  const field = { id: 'rvRngPop_nearby', owner: 'rvSetPop', blur() { document.activeElement = null; this.changed(); }, changed() { rvSaveRanges(); } };
  document.activeElement = field;
  rvTypeRange('nearby', '45');
  await rvLoad();
  out.typing = els.rvSetPop.innerHTML;                          // being typed in: never drawn again
  out.otherSeesIt = els.rvSet.innerHTML.includes('value="45"');
  keys.forEach(f => f({ key: 'Escape' }));                      // Esc: the number is saved, then the pop-up closes
  await new Promise(r => setTimeout(r, 20));
  out.closed = [box.style.display, box.innerHTML, saved];
  rvOpenRanges();
  out.again = box.innerHTML.includes('value="45"');
  box.handlers.mousedown({ target: {} }); box.handlers.click({ target: box });
  out.dragOut = box.style.display;                              // a drag from inside that ends outside does not close it
  box.handlers.mousedown({ target: box }); box.handlers.click({ target: box });
  out.outside = box.style.display;
  console.log(JSON.stringify(out));
})();
"""


@needs_node
def test_ranges_opens_a_pop_up_with_the_settings_form():
    h = _card(BASE)
    assert 'id="rvRangesBtn" onclick="rvOpenRanges()">Ranges ⚙<' in h and "openSettings" not in ready_voices_ui.JS
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(POPUP + ready_voices_ui.JS + POPUP_RUN)
        path = f.name
    try:
        got = subprocess.run([NODE, path], capture_output=True, timeout=30)
    finally:
        os.unlink(path)
    assert got.returncode == 0, got.stderr.decode("utf-8", "replace")
    out = json.loads(got.stdout.decode("utf-8"))
    cls, shown, html = out["box"]
    assert cls == "op-modal" and shown == "flex" and 'class="vc-dialog rv-dialog" role="dialog"' in html
    for words in ('<div class="nv-kick">Ready voices</div>', ">Ranges</h3>", ">Close</button>", ">Reaches<", ">Default<", "15 m · about one room", "higher numbers act like Whole area.",
                  "Reset defaults", 'id="rvRngPop_close"', 'id="rvRngPop_nearby"', 'id="rvRngPop_area"', 'id="rvSetWarnPop"', 'id="rvResetPop"'):
        assert words in html, words
    assert 'id="rvRng_' not in html and 'id="rvSetWarn"' not in html and 'id="rvReset"' not in html, "no id is on the page twice"
    assert out["untouched"] == "as opened" and out["typing"] == "as opened" and out["otherSeesIt"] is True
    assert out["closed"] == ["none", "", [{"close": 15, "nearby": 45, "area": 120}]]
    assert out["again"] is True and out["dragOut"] == "flex" and out["outside"] == "none"
