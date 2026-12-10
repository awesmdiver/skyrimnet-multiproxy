"""The game says it is typing, on the mic or fighting (game_activity.py): the route's checks, each signal's own hold and expiry, the log read only while the mic is on, and the
background voice work that waits. Stand-ins only: no game, no SkyrimNet."""
import asyncio
import json
import os
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import game_activity
import local_channel
import local_guard
import quiet_moment

AUTH = {"Authorization": "Bearer tok-activity"}
MARK = "Open Mic: Created new trace for utterance: 1"


def message(seq, typing=False, mic=False, combat=False, session="ab12"):
    return {"session": session, "seq": seq, "typing": typing, "mic": mic, "combat": combat}


def log_line(text, at=None):
    at = time.time() if at is None else at
    return "[%s.%03d] [1] [info] [PlayerInputManager.cpp:1] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(at)), int(at * 1000) % 1000, text)


class World:
    def __init__(self, tmp_path):
        self.now = 1000.0
        self.log_path = tmp_path / "SkyrimNet.log"
        self.log_path.write_text(log_line(MARK), encoding="utf-8")          # an old line: never replayed
        self.said, self.noted, self.opened = [], [], 0
        self.quiet = quiet_moment.QuietMoment(clock=lambda: self.now)
        self.activity = game_activity.GameActivity(self.quiet, log=self.said.append, note=lambda kind, **f: self.noted.append(kind), tail_fn=self.tail, clock=lambda: self.now)

    def tail(self):
        self.opened += 1
        return game_activity.LogTail(path_fn=lambda: str(self.log_path))

    def write(self, text):
        with open(self.log_path, "ab") as f:
            f.write(text.encode("utf-8"))

    def look(self):
        self.activity.tick(self.activity.tail.read() if self.activity.tail else 0)


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def test_typing_and_a_fight_hold_apart_and_quiet_is_counted_from_the_end(world):
    a, q = world.activity, world.quiet
    assert q.reason() is None and q.game_reason() is None
    a.apply(message(1, typing=True, combat=True))
    assert q.game_reason() == "combat" and q.reason() == "combat"
    a.apply(message(2, typing=True))                         # the fight is over; typing still holds
    assert q.game_reason() == "conversation"
    a.apply(message(3))
    world.now += quiet_moment.QUIET_SECONDS - 1
    assert q.game_reason() == "conversation"
    world.now += 1
    assert q.game_reason() is None and q.reason() is None
    assert world.noted.count("pause") >= 1 and world.said == [game_activity.FIRST_LINE]


def test_talk_alone_is_not_the_games_word(world):
    world.quiet.talk()          # without the plugin: Ready voices and the clips carry on as before
    assert world.quiet.reason() == "conversation" and world.quiet.game_reason() is None


def test_a_state_that_stops_coming_is_forgotten_and_said(world):
    a = world.activity
    a.apply(message(1, typing=True, mic=True))
    world.now += game_activity.EXPIRY_SECONDS - 1
    a.apply(message(2, typing=True, mic=True))                       # repeated: still held
    world.now += game_activity.EXPIRY_SECONDS - 1
    assert a.tick() and world.quiet.game_reason() == "conversation" and a.tail is not None
    world.now += 2
    assert a.tick() is False
    assert world.quiet.game_reason() is None and a.tail is None and "typing, mic" in world.said[-1] and "lost" in world.noted


def test_old_messages_are_ignored_and_a_new_run_of_the_game_starts_clean(world):
    a = world.activity
    assert a.apply(message(5, combat=True))
    assert not a.apply(message(4)) and world.quiet.game_reason() == "combat"
    assert a.apply(message(1, session="cd34"))                       # a new run counts from 1 again
    assert world.quiet.game_reason() is None
    a.apply(message(2, combat=True, session="cd34"))
    a.reset()                                                        # the game closed
    assert world.quiet.game_reason() is None and a.tail is None


def test_the_log_is_read_only_while_the_mic_is_on_and_each_sentence_clears_by_itself(world):
    a, q = world.activity, world.quiet
    a.apply(message(1))
    assert world.opened == 0 and a.tail is None
    a.apply(message(2, mic=True))
    world.look()
    assert q.game_reason() is None, "the mic alone pauses nothing, and the line already in the log is old"
    whole = log_line(MARK)
    world.write(whole[:40])
    world.look()
    assert q.game_reason() is None                                   # half a line
    world.write(whole[40:] + log_line("Enabling Open Mic mode"))
    world.look()
    assert q.game_reason() == "conversation"
    world.now += game_activity.UTTERANCE_SECONDS
    a.apply(message(3, mic=True))
    assert q.game_reason() is None                                   # noise: it clears itself with the mic still on
    a.apply(message(4))                                              # mic off
    world.write(log_line(MARK))
    world.look()
    assert a.tail is None and q.game_reason() is None


def test_a_replaced_shrunk_or_missing_log(tmp_path):
    path = tmp_path / "SkyrimNet.log"
    tail = game_activity.LogTail(path_fn=lambda: str(path))          # not there yet
    assert tail.read() == 0
    path.write_text(log_line(MARK, time.time() - 600) + log_line(MARK), encoding="utf-8")
    assert tail.read() == 1                                          # only the line written since the mic came on
    path.write_text(log_line("PTT with Open Mic: Created new trace: 2"), encoding="utf-8")          # shorter: a new log
    assert tail.read() == 1
    os.replace(path, tmp_path / "old.log")
    assert tail.read() == 0
    path.write_text(log_line("x" * 200) + log_line(MARK), encoding="utf-8")
    assert tail.read() == 1


def test_the_log_can_be_renamed_while_it_is_being_read(tmp_path):
    path = tmp_path / "SkyrimNet.log"
    path.write_bytes(b"x\n")
    with game_activity.open_shared(str(path)):
        os.replace(path, tmp_path / "gone.log")
    assert not path.exists()


def test_speech_with_no_matching_line_is_noted_once(world):
    a = world.activity
    a.speech()                                                       # mic off: nothing to say
    a.apply(message(1, mic=True))
    a.speech()
    a.speech()
    assert world.said.count(game_activity.NO_MATCH_LINE) == 1


def test_the_loop_reads_the_log_and_ends_when_quiet(world, monkeypatch):
    monkeypatch.setattr(game_activity, "READ_EVERY_S", 0.01)

    async def play():
        world.activity.apply(message(1, mic=True))
        world.write(log_line(MARK))
        for _ in range(100):
            await asyncio.sleep(0.01)
            if world.quiet.game_reason():
                break
        assert world.quiet.game_reason() == "conversation"
        world.activity.apply(message(2))
        world.now += game_activity.UTTERANCE_SECONDS + quiet_moment.QUIET_SECONDS
        await asyncio.wait_for(world.activity._task, 2)
    asyncio.run(play())


def test_the_route_checks_the_caller_the_size_the_shape_and_the_rate(world, tmp_path, monkeypatch):
    info = tmp_path / "install-info.json"
    info.write_text(json.dumps({"token": "tok-activity", "port": 8000}), encoding="utf-8")
    monkeypatch.setenv("MULTIPROXY_INSTALL_INFO", str(info))
    monkeypatch.setattr(local_guard, "ENABLED", True)
    app = FastAPI()
    app.add_middleware(local_guard.LocalGuard, log=lambda m: None)
    app.include_router(local_channel.build_router(local_channel.SkyrimState(), lambda: "9", lambda: 8000, lambda f, v: None, lambda: {}, activity=world.activity,
                                                  clock=lambda: world.now))
    c = TestClient(app, base_url="http://127.0.0.1:8000")
    url, body = "/local/skyrim/activity", message(1, typing=True)
    assert c.post(url, json=body).status_code == 401
    assert c.post(url, json=body, headers={**AUTH, "Origin": "http://evil.example"}).status_code == 403
    assert c.post(url, json=body, headers={**AUTH, "Host": "evil.example"}).status_code == 403
    assert c.get(url, headers=AUTH).status_code == 405
    assert c.post(url, content=json.dumps(body), headers={**AUTH, "Content-Type": "text/plain"}).status_code == 415
    as_json = {**AUTH, "Content-Type": "application/json"}
    assert c.post(url, content=b"[" * 3000, headers=as_json).status_code == 413
    for bad in (b"[" * 2000, b"nope", b"[1]", json.dumps({**body, "typing": "yes"}), json.dumps({**body, "session": "Lydia"}), json.dumps({**body, "seq": -1}),
                json.dumps({"kind": "combat"})):          # (the timing probe's signal is for test builds only)
        assert c.post(url, content=bad, headers=as_json).status_code == 400, bad[:40]
    assert world.quiet.game_reason() is None
    assert c.post(url, json={**body, "words": "never kept"}, headers=AUTH).json() == {"ok": True}
    assert world.quiet.game_reason() == "conversation"
    codes = [c.post(url, json=message(i + 2), headers=AUTH).status_code for i in range(local_channel.STATE_PER_SECOND + 3)]
    assert codes.count(429) == 4 and world.activity.seq == local_channel.STATE_PER_SECOND          # refused ones are not applied: the plugin sends again


def test_multiproxy_wires_every_kind_of_background_voice_work(proxy_module):
    wait = proxy_module._quiet_moment.game_reason
    service, engine = proxy_module.voice_handles.service, proxy_module.voice_handles.engine
    assert proxy_module._ready_voices.hold_fn == wait and service.prep.hold_fn == wait and getattr(engine, "local", engine).hold_fn == wait
    assert proxy_module._game_activity.quiet is proxy_module._quiet_moment and service.on_speech == proxy_module._game_activity.speech
