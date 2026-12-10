"""Why is it quiet, and voice goes first (5.0, 2026-12-04).

The quiet line (quiet_line.py, quiet_line_ui.py): each state from stand-in states, the one-second rule, and the line keeping its height when empty. Voice goes first
(multiproxy._RequestLine, routing.is_talking): talking jobs go ahead of background ones even when the saved order says otherwise; a background job still runs within its
limit; nothing is dropped; one log line for a long hold; this PC's models get a line with as many places as they work on at once."""
import asyncio
import json
import logging
import shutil
import subprocess
import types

import pytest

import quiet_line
import quiet_line_ui
import routing

NODE = shutil.which("node")


# ---- the quiet line: states from stand-ins ------------------------------------------------------------------------------------------------------------------

class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def rec(keys):
    return types.SimpleNamespace(queue_keys=keys, job_key=None)


def test_talking_is_dialogue_and_combat_by_task_key_only():
    assert routing.is_talking(("dialogue",)) and routing.is_talking(("combat",)) and routing.is_talking("dialogue/combat")
    assert not routing.is_talking(("memory",)) and not routing.is_talking(("DiaryGeneration",)) and not routing.is_talking(("decisions",))
    assert not routing.is_talking(None) and not routing.is_talking(()) and not routing.is_talking((routing.OTHER,))


def test_each_quiet_state_from_stand_ins_and_the_one_second_rule():
    c = Clock()
    w = quiet_line.QuietWatch(clock=c)
    assert w.state((), None) == {"state": None, "who": None}, "all quiet: nothing"

    # Waiting on the AI: a talking request in flight (a background one alone says nothing)
    w.started("bg", rec(("memory",)))
    assert w.raw((), None)[0] is None
    w.started("talk", rec(("dialogue",)))
    assert w.state((), None)["state"] is None, "not yet a second: nothing shows (no flicker)"
    c.t += 1.2
    assert w.state((), None) == {"state": "ai", "who": None}

    # Making voice for Gisli: a game line in progress beats everything; the change shows at once while busy
    assert w.state(((c.t - 0.1, "Gisli"),), None) == {"state": "making", "who": "Gisli"}
    assert w.state(((c.t - 0.1, None),), None) == {"state": "making", "who": None}, "no name known: just Making voice"

    # Waiting on SkyrimNet: the talking reply finished, no voice line since
    w.left("talk")
    w.left("bg")
    c.t += 0.5
    assert w.state((), c.t - 5.0) == {"state": "skyrimnet", "who": None}, "the last line came before the reply ended"
    assert w.state((), c.t)["state"] is None, "a voice line came after the reply: not waiting on SkyrimNet"
    c.t += quiet_line.SKYRIMNET_WINDOW_S + 1
    assert w.state((), None)["state"] is None, "long after: quiet again"


def test_a_quick_line_never_shows_but_a_line_that_began_a_while_ago_shows_at_once():
    c = Clock()
    w = quiet_line.QuietWatch(clock=c)
    assert w.state(((c.t - 0.3, "Lydia"),), None)["state"] is None
    c.t += 0.4
    assert w.state((), None)["state"] is None, "it ended within the second: nothing was ever shown"
    assert w.state(((c.t - 2.0, "Lydia"),), None) == {"state": "making", "who": "Lydia"}, "counted from when it really began, not from when the page asked"


def test_voice_lines_reads_the_service_and_names_the_speaker():
    svc = types.SimpleNamespace(game_lines={"a": (5.0, "Hello there"), "b": (6.0, "")}, last_line_at=6.0, speaker_of=lambda words, at: "Gisli" if words else None)
    lines, last = quiet_line.voice_lines(svc)
    assert sorted(lines) == [(5.0, "Gisli"), (6.0, None)] and last == 6.0
    assert quiet_line.voice_lines(None) == ((), None)


def test_the_voice_service_marks_game_lines_in_progress():
    import voice_service
    svc = voice_service.VoiceService.__new__(voice_service.VoiceService)
    svc.game_lines, svc.last_line_at = {}, None
    svc.line_began("x", 10.0, "Hi")
    assert svc.game_lines == {"x": (10.0, "Hi")} and svc.last_line_at == 10.0
    svc.line_ended("x")
    assert svc.game_lines == {} and svc.last_line_at == 10.0


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_the_line_keeps_its_height_when_empty_and_says_each_state(tmp_path):
    assert "height:1.5rem" in quiet_line_ui.CSS.replace(" ", "") and "white-space:nowrap" in quiet_line_ui.CSS, "one fixed-height line"
    script = tmp_path / "ql.js"
    script.write_text("const document = { hidden: false, querySelectorAll: () => [] };\nfunction setInterval() { return 1; }\nfunction setTimeout() {}\n" + quiet_line_ui.JS + """
const out = {};
out.empty = qlLine();
for (const [k, s] of Object.entries({ making: { state: 'making', who: 'Gisli' }, makingNoName: { state: 'making', who: null }, ai: { state: 'ai' }, skyrimnet: { state: 'skyrimnet' } })) { qlState = s; out[k] = qlLine(); }
console.log(JSON.stringify(out));
""", encoding="utf-8")
    out = json.loads(subprocess.run([NODE, str(script)], capture_output=True, text=True, timeout=30, check=True).stdout)
    assert out["empty"].startswith('<div class="ql-line" data-ql') and out["empty"].endswith('"></div>'), "the empty line is still there, so it keeps its space"
    assert 'ql-ring' in out["making"] and out["making"].endswith("Making voice for Gisli</div>")
    assert out["makingNoName"].endswith("Making voice</div>")
    assert 'ql-ring' in out["ai"] and out["ai"].endswith("Waiting on the AI</div>")
    assert 'ql-ring' not in out["skyrimnet"] and out["skyrimnet"].endswith("Waiting on SkyrimNet</div>")



def test_on_the_voice_tab_the_words_sit_at_the_end_of_the_voice_row(tmp_path):
    # 2026-12-05 (design/mockup-voice-quiet-line-placement.html): no line of its own under the row on the Voice tab; the words go after "Most natural voice"
    import voice_ui
    assert "qlInline()" in voice_ui.VOICE_JS and "h += qlLine()" not in voice_ui.VOICE_JS
    assert ".ql-in:not(:empty)::before" in quiet_line_ui.CSS, "the dot before the words shows only when there are words"
    script = tmp_path / "qli.js"
    script.write_text("const document = { hidden: false, querySelectorAll: () => [] };\nfunction setInterval() { return 1; }\nfunction setTimeout() {}\n" + quiet_line_ui.JS + """
const out = { empty: qlInline() };
qlState = { state: 'making', who: 'Lydia' }; out.making = qlInline();
console.log(JSON.stringify(out));
""", encoding="utf-8")
    out = json.loads(subprocess.run([NODE, str(script)], capture_output=True, text=True, timeout=30, check=True).stdout)
    assert out["empty"] == '<span class="ql-in" data-ql role="status" aria-live="polite"></span>', "empty: nothing between the tags, so no dot"
    assert out["making"].startswith('<span class="ql-in" data-ql') and out["making"].endswith("Making voice for Lydia</span>")

# ---- voice goes first -----------------------------------------------------------------------------------------------------------------------------------------

async def _queue(line, jobs, log, timeout=10):
    tasks = []
    for name, keys, rank in jobs:
        async def go(name=name, keys=keys, rank=rank):
            await line.acquire(timeout, rank, name, 5.0, keys)
            log.append(name)
        tasks.append(asyncio.create_task(go()))
        await asyncio.sleep(0.01)
    return tasks


@pytest.mark.asyncio
async def test_talking_goes_before_background_even_when_the_saved_order_says_otherwise(proxy_module):
    line = proxy_module._RequestLine(1)
    await line.acquire(1)
    log: list = []
    # ranks as a saved order that puts Memory and Diary FIRST: talking still goes ahead; the order still decides within each group
    tasks = await _queue(line, [("memory", ("memory",), 0), ("diary", ("DiaryGeneration",), 1), ("combat", ("combat",), 5), ("dialogue", ("dialogue",), 4)], log)
    for _ in range(4):
        line.release()
        await asyncio.sleep(0.02)
    await asyncio.gather(*tasks)
    assert log == ["dialogue", "combat", "memory", "diary"]


@pytest.mark.asyncio
async def test_a_background_job_still_runs_within_its_limit_and_nothing_is_dropped(proxy_module, monkeypatch, caplog):
    monkeypatch.setattr(routing, "VOICE_FIRST_LIMIT_S", 0.3)
    line = proxy_module._RequestLine(1, name="Test AI")
    log: list = []

    async def job(name, keys, timeout=10):           # an AI that does one thing at a time: each request holds the place for 0.04 s, then gives it back
        await line.acquire(timeout, 0, name, 5.0, keys)
        log.append(name)
        await asyncio.sleep(0.04)
        line.release()
    with caplog.at_level(logging.INFO):
        first = asyncio.create_task(job("dialogue-0", ("dialogue",)))
        await asyncio.sleep(0.005)
        bg = asyncio.create_task(job("memory", ("memory",), timeout=0.2))          # its own timeout is SHORTER than the time talking keeps it waiting
        talks = []
        for i in range(1, 16):                       # talking keeps arriving, always one waiting ahead of the memory job
            talks.append(asyncio.create_task(job(f"dialogue-{i}", ("dialogue",))))
            await asyncio.sleep(0.04)
        await asyncio.gather(first, bg, *talks)
    assert "memory" in log, "never dropped: held back for talking, its wait was extended instead of refused"
    assert log.index("memory") < len(log) - 1, "and it ran before the talking stopped: within its limit, not starved"
    notes = [r.getMessage() for r in caplog.records if "while voice and talking went first" in r.getMessage()]
    assert len(notes) == 1 and notes[0].startswith("Test AI: background work (memory) waited"), "one log line for the long hold, none per line"


@pytest.mark.asyncio
async def test_with_no_talking_waiting_the_line_works_as_before(proxy_module):
    line = proxy_module._RequestLine(1)
    await line.acquire(1)
    with pytest.raises(proxy_module._RequestLineTimeout):
        await line.acquire(0.05, 3, "Memory", 5.0, ("memory",))          # not held back by talking: the usual timeout still applies
    assert line.queued == 0


@pytest.mark.asyncio
async def test_this_pcs_models_get_a_line_as_wide_as_their_places(proxy_module, monkeypatch):
    places = {"gemma-4-12b": 2}
    monkeypatch.setattr(proxy_module, "local_svc", types.SimpleNamespace(facts_of_server=lambda m: {"parallel": places[m]} if m in places else {}))
    monkeypatch.setattr(proxy_module, "_local_lines", {})
    assert proxy_module._local_line("local/unknown") is None, "a model MultiProxy didn't start keeps the engine's own queue"
    line = proxy_module._local_line("gemma-4-12b")
    assert line is not None and line.limit == 2 and line.name == "This PC's gemma-4-12b"
    s1 = await proxy_module._acquire_request_slot("local", "r1", model="gemma-4-12b", keys=("memory",), rank=5)
    s2 = await proxy_module._acquire_request_slot("local", "r2", model="gemma-4-12b", keys=("memory",), rank=5)
    order: list = []

    async def go(name, keys):
        s = await proxy_module._acquire_request_slot("local", name, model="gemma-4-12b", keys=keys, rank=5, job_label=name)
        order.append(name)
        return s
    bg = asyncio.create_task(go("diary", ("DiaryGeneration",)))
    await asyncio.sleep(0.01)
    talk = asyncio.create_task(go("dialogue", ("dialogue",)))
    await asyncio.sleep(0.01)
    assert order == [], "both places taken: they wait in MultiProxy"
    s1.release()
    await asyncio.sleep(0.02)
    assert order == ["dialogue"], "the talking one goes first on this PC's model too"
    s2.release()
    await asyncio.sleep(0.02)
    assert order == ["dialogue", "diary"]
    for s in await asyncio.gather(bg, talk):
        s.release()
    places["gemma-4-12b"] = 3
    assert proxy_module._local_line("gemma-4-12b").limit == 3, "a restart with another number of places resizes the line"
