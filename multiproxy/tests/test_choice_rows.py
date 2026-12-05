"""Choice rows (2026-11-23): one look for every choice list, the key warning on the title line, and a key link that opens the provider it names."""
import json
import re
import shutil
import subprocess

import pytest

import help_ui
import voice_ui

SRC = open(voice_ui.__file__, encoding="utf-8").read()


def test_the_chosen_row_has_the_green_bar_and_no_coloured_border():
    assert re.search(r"\.vc-opt\.on \{ border-left:3px solid var\(--ok\)", SRC)
    assert "border-color:var(--accent)" not in re.search(r"\.vc-opt\.on[^\n]*", SRC).group(0)
    # every choice list (streaming, Inworld voice, speech to text) draws its rows with the one class
    assert SRC.count("name=\"vcStrChoice\"") == 2 and "vcIwChoice" in SRC and "vcSttChoice" in SRC
    assert SRC.count("'<label class=\"vc-opt'") + SRC.count("'<label class=\"vc-opt' +") + SRC.count("'<label class=\"vc-tile'") + SRC.count("'<label class=\"vc-tile' +") >= 4


def test_no_active_pill_anywhere():
    assert "vc-tkpill act" not in SRC and ">Active<" not in SRC
    assert ".vc-tkpill.act" not in SRC
    assert "vc-tkpill\">In use" not in SRC, "no In use pill: the green border says it (director 2026-12-02)"


def test_the_key_warning_and_the_reasons_sit_on_the_title_line():
    # the warning is a sibling of the bold title inside .vc-optttl, right-aligned; it is no longer a second line
    assert SRC.count('<div class="vc-optttl"><b>') == 4
    assert SRC.count("mpWarn(note, { tag: 'span', html: true, cls: 'lm-warn vc-optwarn' })") == 2          # the shared warning line (steps_ui.py mpWarn)
    assert "(!c.available && why ? vcWarn(why, { tag: 'span', cls: 'lm-warn vc-optwarn' })" in SRC          # the streaming reason: the voice tab's own warning line
    assert re.search(r"\.vc-optwarn \{[^}]*margin-left:auto", SRC) and re.search(r"\.vc-optttl \{[^}]*flex-wrap:wrap", SRC)
    assert "<div class=\"lm-warn vc-optwarn\">" not in SRC


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
@pytest.mark.parametrize("pid", ["inworld", "xai", "typesafe", "claude"])
def test_the_key_link_opens_that_provider_and_focuses_its_key_box(pid, tmp_path):
    js = help_ui.HELP_JS if hasattr(help_ui, "HELP_JS") else open(help_ui.__file__, encoding="utf-8").read()
    start = js.index("function helpGoSetup(id)")
    end = js.index("function openHelp(")
    code = js[start:end]
    h = tmp_path / "h.js"
    h.write_text(
        "const calls = []; const box = {scrollIntoView: () => calls.push('scroll'), focus: () => calls.push('focus')};\n"
        "function showMainTab(t) { calls.push('tab:' + t); } function selectProvider(i) { calls.push('pick:' + i); }\n"
        "const document = {getElementById: i => i === 'keyInput' ? box : null}; const history = {replaceState: (a, b, u) => calls.push('url:' + u)};\n"
        + code + "\ngoProviderKey(" + json.dumps(pid) + "); console.log(JSON.stringify(calls));\n", encoding="utf-8")
    calls = json.loads(subprocess.run(["node", str(h)], capture_output=True, text=True, check=True).stdout)
    assert calls[:2] == ["tab:setup", "pick:" + pid] and "focus" in calls and calls[-1] == "focus"


def test_every_key_link_in_the_voice_tab_uses_the_shared_helper():
    assert "showMainTab(\\'setup\\')" not in SRC
    assert SRC.count("keyIconButton('inworld', 'Add your Inworld key')") == 1 and "keyOnly('inworld', 'Inworld key needed · Needs your Inworld key.')" in SRC and "keyOnly('xai', 'xAI key needed · Needs your xAI key.')" in SRC and "Needs your xAI key. ' +" not in SRC, "the key icon button (it calls goProviderKey), not a text link"
