"""Drop stray foreign letters (5.1, off by default): a model that slips one Chinese, Japanese or Korean character into an English NPC line ("a convenient
sort of靶 for their suspicions", Qwen 4, SkyrimNet Discord 2026-12-05) gets it removed, in dialogue only, before the voice tries to say it.

Checked on the module, on a streamed reply through the real finishing stage (chunk by chunk, nothing held back), on the not-streamed step and its dialogue-only rule,
and on the setting's default. No model, no network: the streams are stand-ins.
"""
import asyncio
import json
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import stray_letters as sl

ROOT = Path(__file__).resolve().parent.parent
TARGET = "靶"          # the character from the Discord report
LINE_IN = f"Well, the Thalmor make a convenient sort of{TARGET} for their suspicions."
LINE_OUT = "Well, the Thalmor make a convenient sort of for their suspicions."
JAPANESE = "こんにちは、旅の人。Whiterunへようこそ。今日はどこへ行くの？"


def _event(content=None, finish=None):
    delta = {} if content is None else {"content": content}
    return "data: " + json.dumps({"id": "c", "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}) + "\n\n"


def _text(events):
    out = []
    for e in events:
        if e.startswith("data: {"):
            out.append(json.loads(e[6:])["choices"][0]["delta"].get("content") or "")
    return "".join(out)


def _stream(proxy_module, chunks):
    events = [_event(c) for c in chunks] + [_event(None, "stop")]

    async def source():
        for e in events:
            yield e
        yield "data: [DONE]\n\n"

    async def go():
        return [e async for e in proxy_module._finish_stream_impl(source(), "rid", "m", False, False, None, None, {})]
    return events, asyncio.run(go())


def test_the_setting_is_off_by_default_in_code_and_in_the_example_file(proxy_module):
    src = (ROOT / "multiproxy.py").read_text(encoding="utf-8")
    assert '"DropStrayLetters", fallback=False' in src
    assert re.search(r"^DropStrayLetters = false$", (ROOT / "multiproxy.ini.example").read_text(encoding="utf-8"), re.M)
    assert proxy_module.SETTINGS_OPTIONS["dropStrayLetters"] == ("DROP_STRAY_LETTERS", "DropStrayLetters")


def test_off_leaves_the_letter_in_a_streamed_and_a_not_streamed_reply(proxy_module, monkeypatch):
    monkeypatch.setattr(proxy_module, "DROP_STRAY_LETTERS", False)
    events, got = _stream(proxy_module, ["Well, the Thalmor make a convenient sort of", f"{TARGET} for their suspicions."])
    assert got[:len(events)] == events
    assert proxy_module._drop_stray_letters(LINE_IN, False, SimpleNamespace(job_key="dialogue", settings_job=None), "rid") == LINE_IN


def test_the_discord_line_and_a_doubled_space_are_tidied():
    assert sl.clean(LINE_IN) == (LINE_OUT, TARGET)
    assert sl.clean(f"Mind the {TARGET} bard.") == ("Mind the bard.", TARGET)
    assert sl.clean("Nothing to see here.") == ("Nothing to see here.", "")
    assert sl.clean("안녕 Hello there, traveller, and welcome.") == ("Hello there, traveller, and welcome.", "안녕")


def test_a_streamed_english_line_loses_the_letter_chunk_by_chunk_and_logs_it(proxy_module, monkeypatch):
    monkeypatch.setattr(proxy_module, "DROP_STRAY_LETTERS", True)
    log = MagicMock()
    monkeypatch.setattr(proxy_module, "logger", log)
    before = sl.CHANGED
    # the letter alone in a chunk, and a doubled space that straddles two chunks: "of " + "靶" + " for"
    events, got = _stream(proxy_module, ["Well, the Thalmor make a convenient sort of ", TARGET, " for their", " suspicions."])
    assert _text(got) == LINE_OUT
    assert len(got) == len(events) + 1, "one event out for each event in: nothing is held back or merged"
    assert sl.CHANGED == before + 1
    assert any(c.args[0] == f"[rid] dropped 1 stray foreign letter(s) from the reply: {TARGET}" for c in log.warning.call_args_list)


def test_a_streamed_reply_with_none_is_byte_identical_and_not_counted(proxy_module, monkeypatch):
    monkeypatch.setattr(proxy_module, "DROP_STRAY_LETTERS", True)
    before = sl.CHANGED
    events, got = _stream(proxy_module, ["Hello ", "there."])
    assert got[:len(events)] == events and sl.CHANGED == before


def test_a_not_streamed_dialogue_reply_loses_the_letter(proxy_module, monkeypatch):
    monkeypatch.setattr(proxy_module, "DROP_STRAY_LETTERS", True)
    for job in ("dialogue", "combat", "dialogue/combat"):
        assert proxy_module._drop_stray_letters(LINE_IN, False, SimpleNamespace(job_key=job, settings_job=None), "rid") == LINE_OUT


def test_a_mostly_japanese_reply_is_left_alone(proxy_module, monkeypatch):
    monkeypatch.setattr(proxy_module, "DROP_STRAY_LETTERS", True)
    assert sl.clean(JAPANESE) == (JAPANESE, "")
    events, got = _stream(proxy_module, [JAPANESE[:6], JAPANESE[6:20], JAPANESE[20:]])
    assert _text(got) == JAPANESE
    assert proxy_module._drop_stray_letters(JAPANESE, False, SimpleNamespace(job_key="dialogue", settings_job=None), "rid") == JAPANESE


def test_non_dialogue_requests_are_left_alone(proxy_module, monkeypatch):
    monkeypatch.setattr(proxy_module, "DROP_STRAY_LETTERS", True)
    drop = proxy_module._drop_stray_letters
    assert drop(LINE_IN, False, SimpleNamespace(job_key="memory", settings_job=None), "rid") == LINE_IN
    assert drop(LINE_IN, False, SimpleNamespace(job_key="dialogue/memory", settings_job=None), "rid") == LINE_IN          # might be a JSON job
    assert drop(LINE_IN, False, SimpleNamespace(job_key=None, settings_job=None), "rid") == LINE_IN          # not recognised: not known to be dialogue
    assert drop(LINE_IN, False, None, "rid") == LINE_IN
    assert drop('{"line": "' + LINE_IN + '"}', True, SimpleNamespace(job_key="dialogue", settings_job=None), "rid") == '{"line": "' + LINE_IN + '"}'
    src = (ROOT / "multiproxy.py").read_text(encoding="utf-8")
    assert "response = _drop_stray_letters(response, bool(wants_json), _rec_ft, request_id)" in src, "every not-streamed reply passes the step"


def test_tags_are_never_touched(proxy_module, monkeypatch):
    tagged = f"[emotion-{TARGET}] Coming right up, <internal_thought {TARGET}> friend{TARGET}, mind the bard."
    assert sl.clean(tagged) == (f"[emotion-{TARGET}] Coming right up, <internal_thought {TARGET}> friend, mind the bard.", TARGET)
    monkeypatch.setattr(proxy_module, "DROP_STRAY_LETTERS", True)
    # a tag that straddles two chunks is followed across them
    _, got = _stream(proxy_module, [f"Coming right up [emo", f"tion-{TARGET}] friend{TARGET}, mind the bard."])
    assert _text(got) == f"Coming right up [emotion-{TARGET}] friend, mind the bard."
