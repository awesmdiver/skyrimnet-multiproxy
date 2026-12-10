"""Security review before release, NPC voices (2026-12-05): every route the work added turns a web page away (foreign Host, foreign Origin, cross-site, no X-MultiProxy header, a body that is
not JSON), and the Breeze key never travels anywhere but api.breeze.blue. Stand-ins only: the in-memory client, no SkyrimNet, no Breeze."""
import pytest
from fastapi.testclient import TestClient

import breeze_cloud
import local_guard

OWN = "http://127.0.0.1:8000"
JSON = {"X-MultiProxy": "1", "Content-Type": "application/json"}
GETS = ["/config/voice/automatic", "/config/custom-voice/search?q=ab", "/config/custom-voice/near", "/config/custom-voice/npc?uuid=u", "/config/custom-voice/job?id=j",
        "/config/custom-voice/take?id=t1", "/config/npc-voices/state", "/config/game-voices"]
POSTS = ["/config/voice/automatic/enabled", "/config/voice/automatic/where", "/config/voice/automatic/redo", "/config/voice/automatic/remove", "/config/voice/automatic/locked",
         "/config/voice/automatic/keep-game-voice", "/config/voice/automatic/strength", "/config/voice/automatic/pause", "/config/voice/automatic/resume", "/config/voice/automatic/cancel",
         "/config/custom-voice/bio", "/config/custom-voice/takes", "/config/custom-voice/keep", "/config/custom-voice/remove", "/config/npc-voices/first", "/config/npc-voices/play", "/config/game-voices/read", "/config/game-voices/cancel"]


@pytest.fixture()
def guarded(proxy_module):
    local_guard.ENABLED = True
    return TestClient(proxy_module.app, base_url=OWN)


@pytest.mark.parametrize("path", GETS + POSTS)
def test_a_foreign_host_origin_or_site_is_turned_away(guarded, path):
    send = guarded.get if path in GETS else guarded.post
    extra = {} if path in GETS else JSON
    assert send(path, headers={**extra, "Host": "evil.example:8000"}).status_code == 403
    assert send(path, headers={**extra, "Origin": "https://evil.example"}).status_code == 403
    assert send(path, headers={**extra, "Sec-Fetch-Site": "cross-site"}).status_code == 403


@pytest.mark.parametrize("path", POSTS)
def test_a_change_without_the_page_header_or_without_json_is_turned_away(guarded, path):
    assert guarded.post(path, content=b"{}", headers={"Content-Type": "application/json"}).status_code == 403
    assert guarded.post(path, content=b"uuid=x", headers={"X-MultiProxy": "1", "Content-Type": "text/plain"}).status_code == 415


def test_the_key_is_only_ever_sent_to_breeze_itself():
    for bad in ("https://evil.example", "http://api.breeze.blue", "https://api.breeze.blue.evil.example", "https://user:pw@api.breeze.blue", "http://localhost:9", "https://api.breeze.blue:8443",
                "https://api.breeze.blue/v1", "http://192.168.1.5:9", "file:///C:/x"):
        assert not breeze_cloud.base_allowed(bad), bad
        with pytest.raises(ValueError):
            breeze_cloud.BreezeCloud("brz_stand-in-key-0123456789", bad)
    assert breeze_cloud.base_allowed("https://api.breeze.blue") and breeze_cloud.base_allowed("http://127.0.0.1:5555")


def test_the_key_is_masked_in_a_log_line_and_by_its_exact_value(proxy_module, monkeypatch):
    key = "brz_Qx7Zk2Lm9Rt4Vb8Nc3Wd6Yh1"
    monkeypatch.setattr(proxy_module, "breeze_api_key", key, raising=False)
    out = proxy_module._redact_text(f"x {key} y")
    assert key not in out and "REDACTED" in out
    assert key not in repr(breeze_cloud.BreezeCloud(key, "http://127.0.0.1:1"))
