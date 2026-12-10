"""Voice tab (2026-12-02): "How to connect SkyrimNet" follows the Standard | Streaming switch. Standard voice: SkyrimNet's OpenAI-Compatible steps. Streaming voice,
as soon as it is picked, also while the voice restarts for it (2026-12-03): the Inworld steps (vcStrSteps), in the same fold, and nowhere else. Not available: the Standard steps."""
import pytest

import voice_ui
from tests.test_voice_running_card import FIT_MSI
from tests.test_voice_steps import _running, needs_node, plain, run_with

OPENAI = "Set TTS Engine to OpenAI-Compatible"
INWORLD = "Set TTS Engine to Inworld"
STREAM_ON = "turn on Stream Audio"


def page(model="breeze", streaming=None):
    o = _running("ready")
    o["thisEngine"]["model"] = model
    o["model"] = model
    if streaming:
        o["streaming"] = {"visible": True, "available": True, "voice": model, "words": [], "why": "", "error": "", **streaming}
    return plain(run_with(o, FIT_MSI + " vcRender();")["html"])


@needs_node
@pytest.mark.parametrize("choice, state, inworld", [
    ("standard", "ready", False),
    ("streaming", "ready", True),
    ("streaming", "switching", True),           # (still restarting: the steps for the pick, at once)
    ("streaming", "stopped", True),
    ("standard", "switching", False),
])
def test_the_fold_shows_the_steps_for_the_way_that_works_now(choice, state, inworld):
    t = page(streaming={"choice": choice, "state": state})
    fold = t[t.index("How to connect SkyrimNet"):]
    assert (INWORLD in fold) is inworld and (OPENAI in fold) is not inworld, (choice, state)
    assert t.count(INWORLD) == (1 if inworld else 0), "the Inworld steps are drawn once, in the fold"
    assert t.count(STREAM_ON) == (1 if inworld else 0)


@needs_node
def test_the_switch_keeps_no_second_copy_of_the_steps():
    t = page(streaming={"choice": "streaming", "state": "ready"})
    assert t.count(INWORLD) == 1 and "How to connect streaming voice" not in t
    assert "How to connect streaming voice" not in voice_ui.VOICE_JS and "vcStrAddr" not in voice_ui.VOICE_JS


@needs_node
def test_higgs_keeps_its_own_steps_whatever_the_choice_says():
    t = page(model="higgs", streaming={"choice": "streaming", "state": "ready"})
    assert "Set TTS Engine to Higgs" in t and INWORLD not in t
