"""MultiProxy keeps each playthrough apart and knows where you are (2026-12-04).

The Skyrim mod posts which save is loaded (`/local/skyrim/session`), where the player is (`/place`) and who they spend time with (`/companions`). Stand-in requests only:
no real mod, no real SkyrimNet, a throwaway settings folder."""
import json
import os

from fastapi import FastAPI
from fastapi.testclient import TestClient

import local_channel
import playthroughs as pt
from voice_service import VoiceService, voice_line_row

TOKEN = "test-token-123"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
ROUTES = {
    "/local/skyrim/session": ({"saveId": "save-abc-1", "vr": False}, ({}, {"saveId": ""}, {"saveId": 5}, {"saveId": "x", "vr": "yes"})),
    "/local/skyrim/place": ({"location": "Whiterun, The Bannered Mare"}, ({}, {"location": 5}, {"place": "Whiterun"})),
    "/local/skyrim/companions": ({"actors": [{"name": "Lydia", "uuid": "u-1", "score": 12.5}]}, ({}, {"actors": "Lydia"}, {"actors": ["Lydia"]})),
    "/local/skyrim/followers": ({"actors": [{"name": "Velariel", "uuid": "u-2"}], "source": "severactions"}, ({}, {"actors": "Velariel"}, {"actors": ["Velariel"]})),
}


def test_followers_route_keeps_the_real_followers_and_logs_once_without_a_name(tmp_path, monkeypatch):
    store = pt.Playthroughs(str(tmp_path / "playthroughs"))
    c, logs = channel(tmp_path, monkeypatch, store)
    assert store.followers() is None
    for _ in range(2):
        assert c.post("/local/skyrim/followers", json={"actors": [{"name": "Velariel", "uuid": "u-2"}, {"name": "Malryn"}], "source": "severactions"},
                      headers=AUTH).json() == {"ok": True}
    assert store.followers() == [{"name": "Velariel", "uuid": "u-2", "kind": "companion"}, {"name": "Malryn", "uuid": "", "kind": "companion"}]
    # The newer mod says who is only following you; an older MultiProxy-side shape (no kind) still reads as a companion.
    assert c.post("/local/skyrim/followers", json={"actors": [{"name": "Velariel", "uuid": "u-2", "kind": "companion"}, {"name": "Brelyna", "kind": "following"},
                                                              {"name": "Erik", "kind": "something new"}], "source": "severactions"}, headers=AUTH).json() == {"ok": True}
    assert [(f["name"], f["kind"]) for f in store.followers()] == [("Velariel", "companion"), ("Brelyna", "following"), ("Erik", "companion")]
    assert c.post("/local/skyrim/followers", json={"actors": []}, headers=AUTH).json() == {"ok": True}
    assert store.followers() == []
    assert logs.count(local_channel.FOLLOWERS_FIRST_LINE) == 1
    assert not any(w in m for m in logs for w in ("Velariel", "Malryn"))


def channel(tmp_path, monkeypatch, store):
    p = tmp_path / "install-info.json"
    p.write_text(json.dumps({"version": 1, "port": 8000, "token": TOKEN}), encoding="utf-8")
    monkeypatch.setenv("MULTIPROXY_INSTALL_INFO", str(p))
    logs = []
    app = FastAPI()
    app.include_router(local_channel.build_router(local_channel.SkyrimState(), lambda: "9.9.9", lambda: 8000, lambda f, v: None, lambda: {}, log=logs.append,
                                                  playthroughs=store))
    return TestClient(app), logs


def test_each_route_good_bad_no_token_and_off(tmp_path, monkeypatch):
    store = pt.Playthroughs(str(tmp_path / "playthroughs"))
    c, logs = channel(tmp_path, monkeypatch, store)
    for route, (good, bads) in ROUTES.items():
        assert c.post(route, json=good, headers=AUTH).json() == {"ok": True}, route
        for bad in bads:
            assert c.post(route, json=bad, headers=AUTH).status_code == 400, (route, bad)
        assert c.post(route, content=b"not json", headers=AUTH).status_code == 400, route
        assert c.post(route, json=good).status_code == 401, route
        assert c.post(route, json=good, headers={"Authorization": "Bearer wrong"}).status_code == 401, route
    assert store.save_id == "save-abc-1" and store.current_place() == "Whiterun, The Bannered Mare"
    assert [a["name"] for a in store.companions()] == ["Lydia"]
    monkeypatch.setenv("MULTIPROXY_INSTALL_INFO", str(tmp_path / "missing.json"))
    for route, (good, _) in ROUTES.items():
        assert c.post(route, json=good, headers=AUTH).status_code == 404, route


def test_log_lines_once_each_and_never_a_name_or_place(tmp_path, monkeypatch):
    store = pt.Playthroughs(str(tmp_path / "playthroughs"))
    c, logs = channel(tmp_path, monkeypatch, store)
    for _ in range(2):
        for route, (good, _) in ROUTES.items():
            c.post(route, json=good, headers=AUTH)
    assert logs.count(local_channel.SESSION_FIRST_LINE) == 1 and logs.count(local_channel.PLACE_FIRST_LINE) == 1
    assert logs.count(local_channel.COMPANIONS_FIRST_LINE) == 1
    assert logs.count(local_channel.PLAYTHROUGH_CHANGED_LINE) == 1, "unknown -> save-abc-1 once; the same save again is no change"
    c.post("/local/skyrim/session", json={"saveId": "save-other-2"}, headers=AUTH)
    assert logs.count(local_channel.PLAYTHROUGH_CHANGED_LINE) == 2
    assert not any(w in m for m in logs for w in ("Lydia", "Whiterun", "save-abc", "save-other"))


def test_the_playthrough_is_kept_across_a_restart(tmp_path):
    folder = str(tmp_path / "playthroughs")
    a = pt.Playthroughs(folder)
    assert a.current_id() == pt.UNKNOWN, "no mod yet: one unknown playthrough"
    a.set_session("save-abc-1", vr=True)
    a.set_companions([{"name": "Lydia", "uuid": "u-1", "score": 12.5}])
    b = pt.Playthroughs(folder)                       # MultiProxy started again
    assert b.save_id == "save-abc-1" and b.vr is True and b.current_id() == pt.file_key("save-abc-1")
    assert b.companions() == [{"name": "Lydia", "uuid": "u-1", "score": 12.5}]
    assert b.current_place() == "", "the place is memory only"
    assert not any("save-abc-1" in p.name for p in (tmp_path / "playthroughs").iterdir()), "the save id is never a file name"


def test_the_folder_follows_the_settings_folder_at_use(tmp_path):
    """multiproxy.py passes a function, so a redirected settings folder (a test's scratch one) is where playthroughs land, never the folder seen at import."""
    where = {"dir": str(tmp_path / "first")}
    s = pt.Playthroughs(lambda: where["dir"] + "/playthroughs")
    s.set_session("save-A")
    s.note_line("Lydia", "Whiterun")
    where["dir"] = str(tmp_path / "moved")
    assert s.current_id() == pt.UNKNOWN, "the moved folder has no current playthrough yet"
    assert s.characters() == {}
    s.note_line("Gisli", "Windhelm")
    assert json.loads((tmp_path / "moved" / "playthroughs" / "unknown.json").read_text(encoding="utf-8"))["characters"].keys() == {"Gisli"}
    first = json.loads((tmp_path / "first" / "playthroughs" / (pt.file_key("save-A") + ".json")).read_text(encoding="utf-8"))
    assert list(first["characters"]) == ["Lydia"], "nothing from after the move went to the old folder"
    where["dir"] = str(tmp_path / "first")
    assert s.save_id == "save-A" or s.current_id() == pt.file_key("save-A")


def test_multiproxy_follows_its_settings_folder():
    """The running copy builds its store with a function of the settings folder (not a path taken once at import)."""
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "multiproxy.py"), encoding="utf-8").read()
    assert 'playthroughs.Playthroughs(lambda: os.path.join(_settings_dir(), "playthroughs"))' in src


def test_data_is_kept_apart_per_playthrough(tmp_path):
    s = pt.Playthroughs(str(tmp_path / "playthroughs"))
    s.note_line("Gisli", "Windhelm")                  # before any session: the unknown playthrough
    s.set_session("save-A")
    s.set_companions([{"name": "Lydia", "score": 3}] + [{"name": f"N{i}"} for i in range(20)] + [{"uuid": "no name"}])
    s.set_pins(["Lydia", "Lydia", "Serana"])
    s.set_place("Whiterun")
    s.note_line("Lydia", s.current_place())
    s.note_line("Lydia", s.current_place())
    s.note_voice("Lydia", "lydia-made-1")
    s.set_session("save-B")
    assert s.current_place() == "", "a new playthrough forgets the old game's place"
    assert s.companions() == [] and s.pins() == [] and s.characters() == {} and s.voices() == {}
    s.note_line("Serana", "Riften")
    s.set_session("save-A")
    assert len(s.companions()) == pt.MAX_COMPANIONS and s.companions()[0] == {"name": "Lydia", "uuid": "", "score": 3.0}
    assert s.pins() == ["Lydia", "Serana"]
    assert s.characters() == {"Lydia": {"lines": 2, "places": {"Whiterun": 2}, "lastLine": s.characters()["Lydia"]["lastLine"]}}
    assert s.voices()["Lydia"]["voice"] == "lydia-made-1"
    unknown = json.loads((tmp_path / "playthroughs" / "unknown.json").read_text(encoding="utf-8"))
    assert list(unknown["characters"]) == ["Gisli"]


def test_a_voice_line_gets_its_place(tmp_path):
    store = pt.Playthroughs(str(tmp_path / "playthroughs"))
    store.set_place("Whiterun, The Bannered Mare")
    got = []
    svc = VoiceService.__new__(VoiceService)           # only record_line is used: no engine, no settings
    svc.on_voice_line, svc.place_fn = got.append, store.current_place
    row = voice_line_row(arrived=0.0, mode="standard", voice="v", words=3, waited=0.1, made=0.5, audio=1.0, chars=10, first_sound=None, error="", reason="",
                         skipped=False, new_voice=False, dry=None, who="Gisli")
    assert row["place"] is None
    svc.record_line(row)
    assert got[0]["place"] == "Whiterun, The Bannered Mare" and got[0]["who"] == "Gisli"
    store.set_place("")
    svc.record_line(row)
    assert got[1]["place"] is None, "no named place: nothing stamped"
