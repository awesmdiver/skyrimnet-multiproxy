"""Token counts the services report (2026-11-21, "Providers: check every one for token counts we are not reading").

Stand-in answers only (a throwaway local server, no real service, no key). For each path: a service that reports a side is read on that side; a service that does not
report a side leaves it empty (never zero, never an estimate).
"""
import json
from unittest.mock import MagicMock, patch

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

import request_facts


def _sse(*events):
    return "".join(f"data: {e if isinstance(e, str) else json.dumps(e)}\n\n" for e in events)


TEXT1 = {"choices": [{"index": 0, "delta": {"content": "Hel"}, "finish_reason": None}]}
TEXT2 = {"choices": [{"index": 0, "delta": {"content": "lo"}, "finish_reason": "stop"}]}


async def _server(seen, stream_body, plain_body=None, refuse_option=False):
    async def handler(request):
        body = await request.json()
        seen.append(body)
        if refuse_option and "stream_options" in body:
            return web.json_response({"error": {"message": "Unknown name \"stream_options\": Cannot find field."}}, status=400)
        if body.get("stream"):
            return web.Response(text=stream_body, content_type="text/event-stream")
        return web.json_response(plain_body)
    app = web.Application()
    app.router.add_post("/chat/completions", handler)
    srv = TestServer(app)
    await srv.start_server()
    return srv


async def _read_stream(gen):
    out = []
    async for chunk in gen:
        out.append(chunk)
    return out


@pytest.fixture
def rec():
    r = request_facts.begin("t1", "/v1/chat/completions")
    yield r
    request_facts.CURRENT.set(None)


# ---------------- the record's own reading ----------------

class TestNoteUsage:
    def test_openai_style_both_sides_and_extras(self, rec):
        rec.note_usage({"prompt_tokens": 120, "completion_tokens": 30, "prompt_tokens_details": {"cached_tokens": 100},
                        "completion_tokens_details": {"reasoning_tokens": 12}})
        assert (rec.tokens_in, rec.tokens_out) == (120, 30)
        assert rec.token_facts == {"cache_read": 100, "reasoning": 12}

    def test_anthropic_style_cache_counts_are_kept_apart(self, rec):
        rec.note_usage({"input_tokens": 3, "output_tokens": 40, "cache_read_input_tokens": 9000, "cache_creation_input_tokens": 50})
        assert (rec.tokens_in, rec.tokens_out) == (3, 40)
        assert rec.token_facts == {"cache_read": 9000, "cache_write": 50}

    def test_a_zero_is_a_service_saying_nothing(self, rec):
        rec.note_usage({"input_tokens": 0, "output_tokens": 0})
        assert rec.tokens_in is None and rec.tokens_out is None

    def test_a_side_that_is_missing_stays_empty(self, rec):
        rec.note_usage({"input_tokens": 77, "output_tokens": None})
        assert (rec.tokens_in, rec.tokens_out) == (77, None)

    def test_anthropic_stream_pieces_join(self, rec):
        rec.note_usage({"input_tokens": 25, "cache_read_input_tokens": 1000})            # message_start (output placeholder left out)
        rec.note_usage({"output_tokens": 61})                                              # message_delta
        assert (rec.tokens_in, rec.tokens_out) == (25, 61)

    def test_a_new_answerer_starts_clean(self, rec):
        rec.note_usage({"input_tokens": 500, "output_tokens": 20})
        rec.note_usage({"input_tokens": 90}, fresh=True)
        assert (rec.tokens_in, rec.tokens_out) == (90, None)

    def test_codex_turn_completed_usage(self, proxy_module, rec):
        out = ('{"type":"thread.started"}\nnot json\n'
               '{"type":"turn.completed","usage":{"input_tokens":50,"cached_input_tokens":40,"output_tokens":9,"reasoning_output_tokens":4}}\n')
        rec.note_usage(proxy_module._codex_usage_of(out.encode()))
        assert (rec.tokens_in, rec.tokens_out) == (50, 9)
        assert rec.token_facts == {"cache_read": 40, "reasoning": 4}
        assert proxy_module._codex_usage_of(b"nothing here") is None


# ---------------- streams: we ask, and SkyrimNet still gets the stream it always got ----------------

class TestStreamUsage:
    @pytest.mark.asyncio
    async def test_a_documented_service_is_asked_and_its_usage_chunk_is_not_passed_on(self, proxy_module, rec):
        seen = []
        usage_chunk = {"choices": [], "usage": {"prompt_tokens": 200, "completion_tokens": 15}}
        srv = await _server(seen, _sse(TEXT1, TEXT2, usage_chunk, "[DONE]"))
        try:
            with patch.object(proxy_module, "OPENAI_BASE_URL", str(srv.make_url("")).rstrip("/")), patch.object(proxy_module, "openai_api_key", "k"), \
                 patch.object(proxy_module, "auth", MagicMock(session=None)):
                events = await _read_stream(proxy_module.call_openai_streaming(None, [{"role": "user", "content": "hi"}], "gpt-x", 50))
        finally:
            await srv.close()
        assert seen[0]["stream_options"] == {"include_usage": True}
        assert not any('"usage"' in e for e in events) and events[-1].strip() == "data: [DONE]" and len(events) == 3
        assert (rec.tokens_in, rec.tokens_out) == (200, 15)

    @pytest.mark.asyncio
    async def test_usage_beside_the_text_is_moved_to_the_record(self, proxy_module, rec):
        seen = []
        last = {"choices": [{"index": 0, "delta": {"content": "lo"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 8, "completion_tokens": 2}}
        srv = await _server(seen, _sse(TEXT1, last, "[DONE]"))
        try:
            with patch.object(proxy_module, "DEEPSEEK_BASE_URL", str(srv.make_url("")).rstrip("/")), patch.object(proxy_module, "deepseek_api_key", "k"), \
                 patch.object(proxy_module, "auth", MagicMock(session=None)):
                events = await _read_stream(proxy_module.call_deepseek_streaming(None, [{"role": "user", "content": "hi"}], "deepseek-chat", 50))
        finally:
            await srv.close()
        assert not any('"usage"' in e for e in events) and '"lo"' in events[1]
        assert (rec.tokens_in, rec.tokens_out) == (8, 2)

    @pytest.mark.asyncio
    async def test_when_skyrimnet_asked_for_usage_it_gets_it(self, proxy_module, rec):
        seen = []
        usage_chunk = {"choices": [], "usage": {"prompt_tokens": 5, "completion_tokens": 6}}
        srv = await _server(seen, _sse(TEXT1, usage_chunk, "[DONE]"))
        try:
            with patch.object(proxy_module, "OPENAI_BASE_URL", str(srv.make_url("")).rstrip("/")), patch.object(proxy_module, "openai_api_key", "k"), \
                 patch.object(proxy_module, "auth", MagicMock(session=None)):
                events = await _read_stream(proxy_module.call_openai_streaming(
                    None, [{"role": "user", "content": "hi"}], "gpt-x", 50, stream_options={"include_usage": True}))
        finally:
            await srv.close()
        assert any('"usage"' in e for e in events)

    @pytest.mark.asyncio
    async def test_a_service_that_refuses_the_option_is_asked_again_without_it(self, proxy_module, rec):
        seen = []
        srv = await _server(seen, _sse(TEXT1, TEXT2, "[DONE]"), refuse_option=True)
        proxy_module._learned_drops.pop("OpenAI", None)
        try:
            with patch.object(proxy_module, "OPENAI_BASE_URL", str(srv.make_url("")).rstrip("/")), patch.object(proxy_module, "openai_api_key", "k"), \
                 patch.object(proxy_module, "auth", MagicMock(session=None)):
                events = await _read_stream(proxy_module.call_openai_streaming(None, [{"role": "user", "content": "hi"}], "gpt-x", 50))
        finally:
            await srv.close()
            proxy_module._learned_drops.pop("OpenAI", None)
        assert len(seen) == 2 and "stream_options" not in seen[1] and len(events) == 3
        assert (rec.tokens_in, rec.tokens_out) == (None, None)               # it reported nothing: empty, not zero

    @pytest.mark.asyncio
    async def test_a_service_not_documented_for_it_is_not_asked(self, proxy_module, rec):
        seen = []
        srv = await _server(seen, _sse(TEXT1, TEXT2, "[DONE]"))
        try:
            with patch.object(proxy_module, "XAI_BASE_URL", str(srv.make_url("")).rstrip("/")), patch.object(proxy_module, "xai_api_key", "k"), \
                 patch.object(proxy_module, "auth", MagicMock(session=None)):
                await _read_stream(proxy_module.call_xai_streaming(None, [{"role": "user", "content": "hi"}], "grok-4", 50))
        finally:
            await srv.close()
        assert "stream_options" not in seen[0]
        assert (rec.tokens_in, rec.tokens_out) == (None, None)

    @pytest.mark.asyncio
    async def test_nano_gpt_is_asked_too(self, proxy_module, rec):
        seen = []
        usage_chunk = {"choices": [], "usage": {"prompt_tokens": 11, "completion_tokens": 4}}
        srv = await _server(seen, _sse(TEXT1, TEXT2, usage_chunk, "[DONE]"))
        try:
            with patch.object(proxy_module, "NANO_BASE_URL", str(srv.make_url("")).rstrip("/")), patch.object(proxy_module, "nano_api_key", "k"), \
                 patch.object(proxy_module, "auth", MagicMock(session=None)):
                events = await _read_stream(proxy_module.call_nano_streaming(None, [{"role": "user", "content": "hi"}], "m", 50))
        finally:
            await srv.close()
        assert seen[0]["stream_options"] == {"include_usage": True}
        assert not any('"usage"' in e for e in events)
        assert (rec.tokens_in, rec.tokens_out) == (11, 4)


# ---------------- plain replies ----------------

class TestPlainUsage:
    @pytest.mark.asyncio
    async def test_a_plain_reply_is_read_on_both_sides(self, proxy_module, rec):
        seen = []
        plain = {"choices": [{"message": {"content": "Hi"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 31, "completion_tokens": 2}}
        srv = await _server(seen, "", plain)
        try:
            with patch.object(proxy_module, "OPENAI_BASE_URL", str(srv.make_url("")).rstrip("/")), patch.object(proxy_module, "openai_api_key", "k"), \
                 patch.object(proxy_module, "auth", MagicMock(session=None)):
                text, usage = await proxy_module.call_openai_direct(None, [{"role": "user", "content": "hi"}], "gpt-x", 50)
        finally:
            await srv.close()
        assert (usage["prompt_tokens"], usage["completion_tokens"]) == (31, 2)
        assert proxy_module._real_output_tokens(usage, True) == 2

    def test_zero_output_tokens_is_not_recorded(self, proxy_module):
        assert proxy_module._real_output_tokens({"completion_tokens": 0}, True) is None
        assert proxy_module._real_output_tokens({}, True) is None
        assert proxy_module._stream_event_facts('data: {"usage":{"completion_tokens":0}}')[1] is None


# ---------------- the Speeds row ----------------

class TestSpeedsRow:
    @pytest.mark.asyncio
    async def test_a_decision_row_gets_both_sides_from_the_record(self, proxy_module, rec):
        import sqlite3
        rec.note_usage({"input_tokens": 400, "output_tokens": 12}, fresh=True)
        await proxy_module._record_speed("typesafe/jev", 0.5, True, provider="TypeSafe", extra_roles=["Decisions"])
        proxy_module.speed_store.flush(5.0)
        row = sqlite3.connect(proxy_module.SPEED_HISTORY_DB).execute("SELECT tokens_in, out_tokens FROM speed_history").fetchall()[-1]
        assert row == (400, 12)

    @pytest.mark.asyncio
    async def test_a_service_that_reports_no_output_leaves_it_empty(self, proxy_module, rec):
        import sqlite3
        rec.note_usage({"input_tokens": 400, "output_tokens": 0}, fresh=True)           # (Google Decisions: "output token usage is always 0")
        await proxy_module._record_speed("google/decisions", 0.5, True, provider="Google Decisions", extra_roles=["Decisions"])
        proxy_module.speed_store.flush(5.0)
        row = sqlite3.connect(proxy_module.SPEED_HISTORY_DB).execute("SELECT tokens_in, out_tokens FROM speed_history").fetchall()[-1]
        assert row == (400, None)


class TestFactsColumn:
    @pytest.mark.asyncio
    async def test_cache_and_thinking_counts_are_saved_in_facts_json(self, proxy_module, rec):
        import sqlite3
        rec.note_usage({"input_tokens": 3, "output_tokens": 40, "cache_read_input_tokens": 9000}, fresh=True)
        await proxy_module._record_speed("claude-x", 1.0, True, provider="Claude")
        proxy_module.speed_store.flush(5.0)
        row = sqlite3.connect(proxy_module.SPEED_HISTORY_DB).execute("SELECT tokens_in, out_tokens, facts_json FROM speed_history").fetchall()[-1]
        assert row[:2] == (3, 40) and json.loads(row[2])["tokens"] == {"cache_read": 9000}
