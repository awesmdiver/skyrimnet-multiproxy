"""Check everything answers with a green check beside the button that fades, and never moves the page (2026-11-23).

The all-clear sits in a reserved slot on the SkyrimNet status row, just left of the button. It fades after OV_CHECK_OK_SECONDS, goes at once when the tab is left or another check
starts, never returns by itself, and a result with problems shows no check.
"""
import json
import os
import re
import subprocess
import tempfile

import pytest

import fix_it
import overview_ui
from tests.test_fix_it import NODE
from tests.test_overview import ESC, HARNESS

pytestmark = pytest.mark.skipif(not NODE, reason="node is needed")

GOOD = {"problems": [], "allWell": "No problems found."}
BAD = {"problems": [{"key": "k", "title": "Something", "detail": "d", "steps": None, "action": None}], "allWell": None}


def run(script: str):
    src = HARNESS + ESC + "\n" + overview_ui.JS + "\n" + script
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(src)
        path = f.name
    try:
        out = subprocess.run([NODE, path], capture_output=True, timeout=30)
    finally:
        os.unlink(path)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")
    return json.loads(out.stdout.decode("utf-8"))


def test_the_answer_is_inside_the_button_row_left_of_the_button_and_not_a_new_block():
    o = run("ovCheck.result = %s; ovCheck.okAt = Date.now();\nconst row = ovSkyrimNet({ skyrimnet: null });\nconst page = ovCheckBox();\nconsole.log(JSON.stringify({ row, page }));" % json.dumps(GOOD))
    row = o["row"]
    assert row.startswith('<div class="ov-top">') and row.index("ov-okslot") < row.index("ov-ck") and row.index("ov-okmark") < row.index('class="ghost ov-ck"')
    assert "<svg" in row and "No problems found." in row and 'class="ov-dot' not in row, "a real check glyph, not a coloured dot"
    assert "No problems found" not in o["page"] and 'class="ov-check"' not in o["page"], "no line under the status row any more"


def test_the_slot_is_always_there_with_reserved_width_so_nothing_moves():
    o = run("const row = ovSkyrimNet({ skyrimnet: null });\nconsole.log(JSON.stringify({ row }));")
    assert '<span class="ov-okslot" role="status" aria-live="polite"></span>' in o["row"]
    assert re.search(r"\.ov-okslot \{ flex:0 0 12rem;", overview_ui.CSS) and "height:1.6rem" in overview_ui.CSS.split(".ov-okslot {")[1].split("}")[0]


def test_a_result_with_problems_or_a_running_check_shows_no_check():
    o = run("ovCheck.result = %s; ovCheck.okAt = Date.now(); const bad = ovSkyrimNet({ skyrimnet: null });\n"
            "ovCheck.result = %s; ovCheck.busy = true; const busy = ovSkyrimNet({ skyrimnet: null });\nconsole.log(JSON.stringify({ bad, busy }));" % (json.dumps(BAD), json.dumps(GOOD)))
    assert "ov-okmark" not in o["bad"] and "ov-okmark" not in o["busy"]
    assert "Checking" in o["busy"] and "disabled" in o["busy"], "the button still says it is working, in the same place"


def test_one_named_constant_for_the_sixty_seconds_and_the_timer_uses_it():
    assert "const OV_CHECK_OK_SECONDS = 60" in overview_ui.JS
    o = run("""
const timers = []; global.setTimeout = (fn, ms) => { timers.push(ms); return timers.length; };
global.fetch = async () => ({ ok: true, json: async () => (%s) });
(async () => { await ovCheckRun(); console.log(JSON.stringify({ timers, okAt: !!ovCheck.okAt })); })();
""" % json.dumps(GOOD))
    assert o["okAt"] is True and o["timers"] == [60000]
    o = run("""
const timers = []; global.setTimeout = (fn, ms) => { timers.push(ms); return timers.length; };
global.fetch = async () => ({ ok: true, json: async () => (%s) });
(async () => { await ovCheckRun(); console.log(JSON.stringify({ timers, okAt: !!ovCheck.okAt })); })();
""" % json.dumps(BAD))
    assert o["okAt"] is False and o["timers"] == [], "problems stay listed as before and start no fade"


def test_leaving_the_tab_or_starting_another_check_clears_it_and_it_does_not_come_back():
    o = run("""
ovCheck.result = %s; ovCheck.okAt = Date.now();
const before = ovOkSlot();
ovClosed();
const afterLeave = ovOkSlot(); ovOpened = () => {}; const stillGone = ovOkSlot();
ovCheck.okAt = Date.now(); ovOkClear();
console.log(JSON.stringify({ before, afterLeave, stillGone, okAt: ovCheck.okAt }));
""" % json.dumps(GOOD))
    assert "ov-okmark" in o["before"] and "ov-okmark" not in o["afterLeave"] and "ov-okmark" not in o["stillGone"] and o["okAt"] == 0
    assert "ovOkClear();\n  ovCheck = { busy: true" in overview_ui.JS, "a new check clears the old answer first"


def test_the_fade_ends_by_clearing_and_a_calm_setting_just_removes_it():
    o = run("""
let cleared = 0; global.window.matchMedia = () => ({ matches: true });
ovCheck.result = %s; ovCheck.okAt = Date.now(); ovRepaint = () => { cleared++; };
ovOkFade();
console.log(JSON.stringify({ cleared, okAt: ovCheck.okAt }));
""" % json.dumps(GOOD))
    assert o["cleared"] == 1 and o["okAt"] == 0, "under reduced motion: no fade, it just goes"
    css = overview_ui.CSS
    assert "@media (prefers-reduced-motion:reduce) { .ov-okmark { transition:none } .ov-okmark.fresh { animation:none } }" in css
    assert re.search(r"\.ov-okmark \{[^}]*color:var\(--ok-text\)", css) and not re.search(r"#[0-9a-fA-F]{3,8}\b", css.split(".ov-okslot {")[1].split("@media (width")[0])


def test_the_words_are_announced_politely():
    assert 'role="status" aria-live="polite"' in overview_ui.JS



def test_the_all_clear_never_shows_beside_a_warning_whichever_loads_first():
    o = run("""
const mod = { state: 'missing', line: '⚠️ Mod not installed · The mod is not installed.', package: true, releaseUrl: '' };
ovCheck.result = %s; ovCheck.okAt = Date.now();
const clean = ovSkyrimNet({ skyrimnet: { connected: true, line: '' } });
const warned = ovSkyrimNet({ skyrimnet: { connected: true, line: '' }, skyrimMod: mod });
const okAt = ovCheck.okAt;
const after = ovSkyrimNet({ skyrimnet: { connected: true, line: '' } });
ovCheck.result = %s; ovCheck.okAt = Date.now();
const preset = ovSkyrimNet({ skyrimnet: { connected: true, line: '', preset: 'SkyrimNet preset · Words.' } });
const modOnly = { problems: [{ key: 'status-skyrim-mod', title: mod.line, detail: '', steps: null, action: null, mod: mod }], allWell: null };
ovCheck.result = modOnly; ovCheck.okAt = 0;
ovSkyrimNet({ skyrimnet: { connected: true, line: '' }, skyrimMod: mod });
const repeated = ovCheckBox();
const row = ovSkyrimNet({ skyrimnet: { connected: true, line: '' }, skyrimMod: mod });
ovCheck.result = { problems: modOnly.problems.concat([{ key: 'engine-old', title: 'Model engine too old · Old.', detail: 'Update it now', steps: null, action: { label: 'Update', url: '/u' } }]), allWell: null };
const other = ovCheckBox();
ovSkyrimNet({ skyrimnet: { connected: true, line: '' } });
ovCheck.result = modOnly;
const cleared = ovCheckBox();
console.log(JSON.stringify({ clean, warned, okAt, after, preset, repeated, row, other, cleared }));
""" % (json.dumps(GOOD), json.dumps(GOOD)))
    assert "ov-okmark" in o["clean"], "a clean page keeps its all-clear"
    assert "ov-okmark" not in o["warned"] and "Mod not installed" in o["warned"] and o["okAt"] == 0, "a warning appearing after a clean check takes the all-clear away"
    assert "ov-okmark" not in o["after"], "... and it does not come back by itself"
    assert "ov-okmark" not in o["preset"]
    assert o["repeated"] == "" and "ov-okmark" not in o["row"], "already on the status box: no list and no all-clear (the warning above is the answer)"
    assert "Mod not installed" not in o["other"] and "Model engine too old" in o["other"] and 'onclick="ovCheckAct(1)"' in o["other"], "another problem still lists, its button pointing at its own answer"
    assert "Mod not installed" in o["cleared"] and "mp-modopen" in o["cleared"], "not on the status box (any more): listed, with its own Open button"


def test_the_button_says_what_it_checks_on_hover_and_keyboard_focus():
    o = run("const idle = ovCheckButton(false); ovCheck.busy = true; const busy = ovCheckButton(false);\nconsole.log(JSON.stringify({ idle, busy, tip: OV_CHECK_TIP }));")
    assert o["tip"] == "\n".join(fix_it.HOVER)
    for html in (o["idle"], o["busy"]):
        assert '<b>Checks for:</b><ul><li>Skyrim mod, preset, and voice setup</li>' in html and 'aria-description="Checks for:' in html
        assert html.count("<li>") == len(fix_it.HOVER) - 1 and "Skyrim closed" not in html
    css = overview_ui.CSS
    assert ".ov-hint:hover .ov-tip, .ov-hint:has(:focus-visible) .ov-tip { display:block }" in css
    assert [c.key for c in fix_it.REGISTRY] == ["status", "ports", "pcs", "engine", "claude"], "a new check: add it to fix_it.HOVER too"
