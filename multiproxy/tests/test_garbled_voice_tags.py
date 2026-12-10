"""Gemma 4 E4B garbles the voice tags in Quick Test (2026-12-05, a player's report after 5.0.0).

  * A garbled voice tag never reaches the voice or the screen: anything shaped like a voice tag (lowercase words joined by hyphens in square brackets, maybe with a stray "!") that
    is not an allowed tag is mapped when a real tag can be read from it, else removed. Real words in brackets stay.
    The voice: voice_service.convert_tags (Quick Test and game lines). Game text: the reply fixer (FixHiggsVoiceTags), streamed or not.
  * Quick Test talks like the game: its request gets what a real Dialogue request to the same model gets (SkyrimNet's last Dialogue settings, the player's Dialogue settings).
"""
import json

import pytest

import fine_tune
import voice_service

# The player's own reply, word for word (Discord, after 5.0.0).
PLAYER_REPLY = ("[makeup-excitement]Ismaster, I hope you'll hear it! [emotion-emotion-ad-aspect]All [emotion-emotion-affection!emotion-awe]s-speaking tell "
                "[spawonder-awe]the [style-a-a-a-a-a-a-a-a-a-a-a-a-a-a-a-shock]peace ...")
PLAYER_WORDS = ("Ismaster", "I hope you'll hear it!", "All", "s-speaking tell", "the", "peace")


def test_the_players_reply_keeps_its_words_and_loses_every_broken_tag():
    out, dropped = voice_service.convert_tags(PLAYER_REPLY, sounds=True)
    for words in PLAYER_WORDS:
        assert words in out
    assert "[" not in out and "]" not in out
    assert len(dropped) == 5


def test_a_garbled_tag_a_real_tag_can_be_read_from_is_kept_as_that_tag():
    out, dropped = voice_service.convert_tags("[prosody-speed-slow]Stay close.", sounds=True)
    assert out == "<|prosody:speed_slow|>Stay close."
    assert dropped == []


def test_words_in_brackets_and_real_tags_stay():
    out, _ = voice_service.convert_tags("[Lydia smiles] [sighs] [emotion-awe]Dragons. [well] ok", sounds=True)
    assert out == "[Lydia smiles] [sighs] <|emotion:awe|>Dragons. [well] ok"


def test_a_reply_that_is_only_broken_tags_is_one_piece_with_no_words():
    import quicktest_voice
    assert quicktest_voice.reply_pieces("[makeup-excitement] Hm. Yes, my Thane, I will go there with you now.") == \
        ["[makeup-excitement] Hm. Yes, my Thane, I will go there with you now."]


# --- the game's reply fixer (FixHiggsVoiceTags) ---

@pytest.fixture()
def voice_on(monkeypatch, proxy_module):
    monkeypatch.setattr(proxy_module, "FIX_HIGGS_VOICE_TAGS", True)
    monkeypatch.setattr(proxy_module, "_voice_takes_custom_tags", lambda: False)          # (a voice that takes no directions, whatever this PC's saved voice is)


def test_the_reply_fixer_removes_the_players_broken_tags(proxy_module, voice_on):
    out, repairs = proxy_module.sanitize_response(PLAYER_REPLY, "rid", "m")
    for words in PLAYER_WORDS:
        assert words in out
    assert "[" not in out
    assert repairs


def test_the_reply_fixer_maps_before_it_removes(proxy_module, voice_on):
    out, _ = proxy_module.sanitize_response("[prosody-speed-slow]Stay close. [laughs] Ha.", "rid", "m")
    assert out == "[prosody-speed_slow]Stay close. [sfx-laughter] Ha."


def test_the_reply_fixer_leaves_tags_alone_when_voice_cues_are_off(proxy_module):
    assert proxy_module.sanitize_response(PLAYER_REPLY, "rid", "m")[0] == PLAYER_REPLY


def _sse(content):
    obj = {"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "m", "choices": [{"index": 0, "delta": {"content": content}, "finish_reason": None}]}
    return f"data: {json.dumps(obj)}\n\n"


async def _agen(events):
    for e in events:
        yield e


@pytest.mark.asyncio
async def test_a_long_broken_tag_split_across_stream_pieces_is_removed(proxy_module, voice_on):
    events = [_sse(PLAYER_REPLY[i:i + 7]) for i in range(0, len(PLAYER_REPLY), 7)] + ["data: [DONE]\n\n"]
    out = [e async for e in proxy_module.sanitize_sse_stream(_agen(events), "rid", "m")]
    text = "".join((ch.get("delta") or {}).get("content") or "" for e in out if e.startswith("data: {") for ch in json.loads(e.strip()[6:])["choices"])
    for words in PLAYER_WORDS:
        assert words in text
    assert "[" not in text


# --- Quick Test talks like the game ---

def test_request_fields_turn_the_saved_settings_back_into_a_request():
    assert fine_tune.request_fields({"temperature": 1.0, "max_tokens": 4096, "thinking": "off", "top_k": 40}) == \
        {"temperature": 1.0, "max_tokens": 4096, "reasoning": {"enabled": False}, "top_k": 40}


def _quick_test_post(test_client, proxy_module, monkeypatch, seen):
    async def direct(system_prompt, messages, model, max_tokens, **extra):
        seen.update(extra, max_tokens=max_tokens)
        return "Hm.", {"prompt_tokens": 1, "completion_tokens": 1, "finish_reason": "stop"}

    monkeypatch.setattr(proxy_module, "call_glm_direct", direct)
    return test_client.post("/v1/chat/completions", headers={"X-MultiProxy-Quick-Test": "1"},
                            json={"model": proxy_module.GLM_PREFIX + "glm-4.6", "messages": [{"role": "user", "content": "What do you think of dragons?"}]})


def test_quick_test_is_sent_with_skyrimnets_dialogue_settings(test_client, proxy_module, monkeypatch):
    last = fine_tune.LastSent(None)
    last.note(["dialogue"], {"temperature": 0.9, "max_tokens": 300, "top_p": 0.8})
    monkeypatch.setattr(proxy_module, "_last_sent", last)
    seen: dict = {}
    assert _quick_test_post(test_client, proxy_module, monkeypatch, seen).status_code == 200
    assert seen["max_tokens"] == 300
    assert seen.get("top_p") == 0.8                  # (SkyrimNet's own temperature is not passed on for a game request either: only the player's Dialogue setting is)


def test_quick_test_gets_the_players_dialogue_settings_over_skyrimnets(test_client, proxy_module, monkeypatch):
    last = fine_tune.LastSent(None)
    last.note(["dialogue"], {"temperature": 0.9})
    monkeypatch.setattr(proxy_module, "_last_sent", last)
    real = proxy_module._routing_settings

    def with_override():
        s = dict(real())
        s["overrides"] = {"dialogue": {"temperature": 0.4}}
        return s

    monkeypatch.setattr(proxy_module, "_routing_settings", with_override)
    seen: dict = {}
    assert _quick_test_post(test_client, proxy_module, monkeypatch, seen).status_code == 200
    assert seen.get("temperature") == 0.4


def test_quick_test_keeps_its_own_job_unknown_and_its_own_settings(proxy_module, monkeypatch):
    import request_facts
    last = fine_tune.LastSent(None)
    last.note(["dialogue"], {"temperature": 0.9, "thinking": "off"})
    monkeypatch.setattr(proxy_module, "_last_sent", last)
    rec = request_facts.RequestRecord(request_id="t")
    req = proxy_module.ChatRequest(model="x", messages=[], temperature=0.2)
    proxy_module._quick_test_like_dialogue(req, rec)
    assert rec.settings_job == "dialogue"
    assert rec.job_key is None                       # (so no Dialogue count moves)
    assert req.temperature == 0.2                    # what the test sent itself wins
    assert req.model_extra["reasoning"] == {"enabled": False}
