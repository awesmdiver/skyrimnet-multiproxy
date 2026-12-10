"""Timing notes (timing_notes.py, test builds only): the activity route refuses a bad caller, no words are ever recorded, the caps, nothing at all in a release version, and the log is
read only after a signal. Stand-ins only: no game, no SkyrimNet."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import local_channel
import local_guard
import timing_notes

AUTH = {"Authorization": "Bearer tok-timing"}
WORDS = "Meet me by the old mill at midnight, friend."


@pytest.fixture
def world(tmp_path, monkeypatch):
    info = tmp_path / "install-info.json"
    info.write_text(json.dumps({"token": "tok-timing", "port": 8000}), encoding="utf-8")
    monkeypatch.setenv("MULTIPROXY_INSTALL_INFO", str(info))
    monkeypatch.setattr(local_guard, "ENABLED", True)          # (the suite turns the Host and Origin checks off)
    path = tmp_path / "logs" / timing_notes.FILE_NAME
    triggers = []

    class Watch:
        def trigger(self, why):
            triggers.append(why)

    notes = timing_notes.TimingNotes(lambda: str(path), watch=Watch())

    def client(with_notes=True):
        app = FastAPI()
        app.add_middleware(local_guard.LocalGuard, log=lambda m: None)
        app.include_router(local_channel.build_router(local_channel.SkyrimState(), lambda: "9", lambda: 8000, lambda f, v: None, lambda: {}, notes=notes if with_notes else None))
        return TestClient(app, base_url="http://127.0.0.1:8000")

    def lines():
        notes.flush()
        return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    return type("W", (), {"notes": notes, "client": staticmethod(client), "lines": staticmethod(lines), "path": path, "triggers": triggers})


def test_the_route_refuses_a_bad_caller(world):          # (the probe's side of it; the game's state is in test_game_activity.py)
    c = world.client()
    body = {"kind": "combat", "on": True}
    assert c.post("/local/skyrim/activity", json=body).status_code == 401
    assert c.post("/local/skyrim/activity", json=body, headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert c.post("/local/skyrim/activity", json=body, headers={**AUTH, "Origin": "http://evil.example"}).status_code == 403
    assert c.post("/local/skyrim/activity", json=body, headers={**AUTH, "Host": "evil.example"}).status_code == 403
    assert c.get("/local/skyrim/activity", headers=AUTH).status_code == 405
    assert world.lines() == []
    assert c.post("/local/skyrim/activity", json=body, headers=AUTH).json() == {"ok": True}
    assert [(x["src"], x["kind"], x["on"]) for x in world.lines()] == [("probe", "combat", True)] and len(world.lines()[0]["t"]) == 23


def test_no_words_are_ever_recorded(world):
    c = world.client()
    c.post("/local/skyrim/activity", json={"kind": "modevent", "name": "SkyrimNet_SpeechStarted", "who": "Gisli", "id": "000139F1", "strArg": WORDS, "words": WORDS}, headers=AUTH)
    c.post("/local/skyrim/activity", json={"kind": "menu", "name": WORDS, "who": WORDS, "id": WORDS, "n": 3}, headers=AUTH)
    c.post("/local/skyrim/spoke", json={"speaker": "Dragonborn", "words": WORDS, "kind": "dialogue_player_text"}, headers=AUTH)
    c.post("/local/skyrim/place", json={"location": "Riverwood"}, headers=AUTH)
    got = world.lines()
    assert "midnight" not in world.path.read_text(encoding="utf-8")
    assert got[0]["who"] == "Gisli" and got[0]["name"] == "SkyrimNet_SpeechStarted" and got[1] == {"t": got[1]["t"], "src": "probe", "kind": "menu", "n": 3}
    assert (got[2]["src"], got[2]["kind"], got[2]["event"], got[2]["who"]) == ("mod", "spoke", "dialogue_player_text", "Dragonborn")
    assert (got[3]["src"], got[3]["kind"]) == ("mod", "place") and "Riverwood" not in json.dumps(got[3])
    assert world.triggers == ["player_line"]


def test_the_size_and_rate_caps_and_the_rolled_file(world):
    c = world.client()
    as_json = {**AUTH, "Content-Type": "application/json"}
    assert c.post("/local/skyrim/activity", content=b'{"kind":"menu","pad":"' + b"x" * 3000 + b'"}', headers=as_json).status_code == 413
    assert c.post("/local/skyrim/activity", content=b"not json", headers=as_json).status_code == 400
    assert c.post("/local/skyrim/activity", json={"on": True}, headers=AUTH).status_code == 400
    for i in range(local_channel.ACTIVITY_PER_SECOND + 30):
        assert c.post("/local/skyrim/activity", json={"kind": "queue", "n": i}, headers=AUTH).status_code == 200
    assert local_channel.ACTIVITY_PER_SECOND <= len(world.lines()) < local_channel.ACTIVITY_PER_SECOND + 30
    world.notes.max_bytes = 500
    for i in range(40):
        world.notes.note("probe", "queue", n=i)
    world.notes.flush()
    old = Path(str(world.path) + ".1")
    assert old.exists() and world.path.stat().st_size < 700 and old.stat().st_size < max(700, 100 * 90)
    assert sorted(p.name for p in world.path.parent.iterdir()) == ["timing-notes.log", "timing-notes.log.1"]


def test_a_release_version_takes_no_probe_signal_and_writes_nothing(proxy_module, test_client, world, monkeypatch):
    assert not timing_notes.enabled("5.1.0") and timing_notes.enabled("5.1.0-test16")
    c = world.client(with_notes=False)
    assert c.post("/local/skyrim/activity", json={"kind": "combat"}, headers=AUTH).status_code == 404
    assert c.post("/local/skyrim/spoke", json={"speaker": "Gisli", "words": "Hi.", "kind": "dialogue"}, headers=AUTH).status_code == 200
    assert world.lines() == []
    assert not timing_notes.enabled(proxy_module.PROXY_VERSION) and proxy_module._timing is None          # (the source is a release version)
    monkeypatch.setattr(local_guard, "ENABLED", False)          # (the shared app's test client is not on 127.0.0.1)
    assert test_client.post("/local/skyrim/activity", json={"kind": "combat"}, headers=AUTH).status_code == 400          # (the route is there for the game's state only)
    assert not any(m.cls is timing_notes.TimingMiddleware for m in proxy_module.app.user_middleware)


def test_requests_are_noted_without_their_words(world):
    app = FastAPI()
    app.add_middleware(timing_notes.TimingMiddleware, notes=world.notes, job_fn=lambda: {"job": "dialogue", "quickTest": None})

    from fastapi import Request

    @app.post("/v1/chat/completions")
    async def chat(request: Request):
        return {"reply": WORDS}

    @app.post("/v1/audio/transcriptions")
    async def stt(request: Request):
        await request.body()
        return {"text": WORDS}

    @app.get("/config/other")
    async def other():
        return {}

    import io
    import wave
    sound = io.BytesIO()
    with wave.open(sound, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * 24000)
    c = TestClient(app)
    c.post("/v1/chat/completions", json={"messages": [{"content": WORDS}]})
    c.post("/v1/audio/transcriptions", files={"file": ("a.wav", sound.getvalue(), "audio/wav")}, data={"prompt": WORDS, "is_partial": "true"})
    c.get("/config/other")
    got = world.lines()
    assert "midnight" not in world.path.read_text(encoding="utf-8")
    assert [(x["kind"], x["at"]) for x in got] == [("chat", "arrive"), ("chat", "answer"), ("stt", "arrive"), ("stt", "heard"), ("stt", "answer")]
    assert got[1]["job"] == "dialogue" and got[1]["status"] == 200 and "quickTest" not in got[1]
    assert got[3]["seconds"] == 1.5 and got[3]["partial"] == "yes" and got[3]["fields"] == ["file", "is_partial", "prompt"]


def test_the_log_is_read_only_after_a_signal_and_then_stops(tmp_path):
    log = tmp_path / "SkyrimNet.log"
    old = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 600))
    log.write_text(f"[{old}.000] [1] [info] [x.cpp:1] [TIMING] PromptAssembly: Starting for NPC Old One using template 't'\n", encoding="utf-8")
    seen = []
    watch = timing_notes.SpeakerWatch(lambda src, kind, **f: seen.append((kind, f)), path_fn=lambda: str(log), read_for=3.0, every=0.02)
    assert watch.thread is None and seen == []
    watch.trigger("recording")
    thread = watch.thread
    time.sleep(0.1)
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"[{now}.500] [1] [info] [x.cpp:1] [TIMING] PromptAssembly: Starting for NPC Hulda using template '{WORDS}'\n")
    thread.join(5)
    assert watch.thread is None and len(seen) == 1 and seen[0][0] == "speaker"
    assert seen[0][1] == {"who": "Hulda", "line": now + ".500", "trigger": "recording"}
    watch.read_for = 0.05
    log.write_text("", encoding="utf-8")
    watch.trigger("textentry")
    watch.thread.join(5)
    assert seen[1] == ("speaker_none", {"trigger": "textentry"})


def test_the_compare_script_reports_lines_and_fights_without_words(tmp_path):
    notes = tmp_path / "timing-notes.log"
    rows = [("00.000", {"src": "probe", "kind": "textentry", "on": True}), ("04.000", {"src": "probe", "kind": "textentry", "on": False}),
            ("04.100", {"src": "mod", "kind": "spoke", "event": "dialogue_player_text", "who": "Dragonborn"}),
            ("04.900", {"src": "request", "kind": "chat", "at": "arrive", "n": 1}), ("06.000", {"src": "request", "kind": "chat", "at": "answer", "n": 1, "job": "dialogue"}),
            ("40.000", {"src": "probe", "kind": "combat", "on": True})]
    notes.write_text("".join(json.dumps({"t": "2026-12-07 18:00:" + t, **r}) + "\n" for t, r in rows), encoding="utf-8")
    game = tmp_path / "SkyrimNet.log"
    game.write_text(f"[2026-12-07 18:00:04.200] [1] [info] [x] [TIMING] PromptAssembly: Starting for NPC Hulda using template '{WORDS}'\n"
                    f"[2026-12-07 18:00:04.300] [1] [debug] [x] TtsEnginePool::Generate for Hulda: {WORDS} (narrator: false)\n", encoding="utf-8")
    root = Path(__file__).resolve().parent.parent
    r = subprocess.run([sys.executable, str(root / "scripts" / "compare_timing.py"), str(notes), str(game)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert "typed line" in r.stdout and "fight at" in r.stdout and "first signal: probe textentry on" in r.stdout and "AI request: +4.90s (dialogue)" in r.stdout
    assert "prompt started for Hulda" in r.stdout and "midnight" not in r.stdout
