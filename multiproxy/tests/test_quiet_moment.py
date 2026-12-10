"""What counts as talk and combat (quiet_moment.py): a Dialogue request, the player's speech, and a fight that is not renewed. Automatic voices' side is in test_automatic_voices.py."""
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

import multiproxy
import quiet_moment
import request_facts
import stt_capture


def test_quiet_after_twenty_seconds_and_a_fight_lapses():
    now = {"t": 0.0}
    q = quiet_moment.QuietMoment(clock=lambda: now["t"])
    assert q.reason() is None
    q.talk()
    now["t"] = 19.0
    assert q.reason() == "conversation"
    now["t"] = 20.0
    assert q.reason() is None
    q.combat("mod", True)
    q.combat("skyrimnet", False)          # one source saying no does not silence another
    assert q.reason() == "combat"
    now["t"] += quiet_moment.COMBAT_HOLD_SECONDS
    assert q.reason() is None


def test_a_dialogue_or_streamed_request_is_talk_and_a_memory_request_is_not(monkeypatch):
    q = quiet_moment.QuietMoment()
    monkeypatch.setattr(multiproxy, "_quiet_moment", q)
    request = SimpleNamespace(headers={})

    def send(job, stream=False, headers=None):
        q._talk_at = -1e9
        monkeypatch.setattr(request_facts, "current", lambda: SimpleNamespace(job_key=job, settings_job=None))
        multiproxy._note_talk(SimpleNamespace(stream=stream), SimpleNamespace(headers=headers or request.headers))
        return q.reason()
    assert send("dialogue") == "conversation" and send("combat") == "conversation" and send(None, stream=True) == "conversation"
    assert send("memory") is None and send(None) is None


def test_the_players_speech_is_talk_even_when_nothing_here_writes_it_down():
    heard = []
    app = FastAPI()
    app.include_router(stt_capture.build_router(lambda m: None, None, talk=lambda: heard.append(1)))
    client = TestClient(app)
    client.post("/v1/audio/transcriptions", files={"file": ("a.wav", b"RIFF", "audio/wav")})
    client.post("/", json={"not": "audio"})
    assert heard == [1]


def test_a_game_voice_line_tells_it():
    assert multiproxy.voice_handles.service.on_talk == multiproxy._quiet_moment.talk
    assert multiproxy._auto_voices.quiet is multiproxy._quiet_moment
