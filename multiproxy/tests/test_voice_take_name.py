"""A device's row names the Breeze sound in use: "Breeze · Standard" (mockup-voice-devices.html).

Page script under Node. The take comes from the same value the "How it should sound" choice reads (`i.take`, the engine's `take_key`); unknown = the old line, never a guess.
"""
import pytest

from tests.test_voice_last_known import BREEZE_VOICE, with_msi
from tests.test_voice_takes import FIT_OFF, breeze_card, takes_json
from tests.test_voice_steps import needs_node, plain, run

LABELS = {"quickest": "Quickest", "standard": "Standard", "more": "More natural", "most": "Most natural"}
FIT_MSI = FIT_OFF + " " + " ".join(f"vcTakeFit['msi|{k}'] = {{ fit: null, at: Date.now() + 1e9 }};" for k in LABELS)


def name_line(h: str) -> str:
    return h.split('<div class="vc-dvv">', 1)[1].split("</div>", 1)[0]          # the first row's voice column (the primary's row comes first)


def msi(take="standard", model="breeze", **kw):
    v = {**BREEZE_VOICE, "model": model, "installedModels": [model]}
    if take:
        v.update(take=take, takes=takes_json(take, (take,)))
    return with_msi(online=True, voice=v, hasVoice=True, supportedModels=["higgs", "qwen3tts", "chatterbox", "breeze"], autostart=True, **kw)


@needs_node
class TestTheNameLine:
    @pytest.mark.parametrize("take", list(LABELS))
    def test_this_pc_says_which_sound_it_is_using_and_only_the_voice_name_is_bold(self, take):
        h = run(breeze_card(chosen=take, on_disk=(take,)), FIT_OFF + "vcRender()")["html"]
        assert ">Breeze · " + LABELS[take] + "</span>" in name_line(h)

    @pytest.mark.parametrize("take", list(LABELS))
    def test_a_device_says_it_too(self, take):
        h = run(msi(take), FIT_MSI + "vcRender()")["html"]
        assert "<b>MSI</b>" in h and ">Breeze · " + LABELS[take] + "</span>" in name_line(h)
        assert 'title="Breeze · ' + LABELS[take] + '"' in h                                    # one line with an ellipsis, the whole line on hover

    def test_a_device_that_did_not_say_keeps_todays_line_and_never_shows_standard(self):
        for ov in (msi(None), with_msi(online=False, voice=None, hasVoice=True, lastKnown={"model": "breeze", "installedModels": ["breeze"], "installed": True},
                                       supportedModels=["breeze"], autostart=True)):
            n = plain(name_line(run(ov, FIT_MSI + "vcRender()")["html"]))
            assert n.strip() == "Breeze"

    def test_a_change_of_take_changes_the_line_and_the_choice_agrees(self):
        a = run(breeze_card(chosen="standard"), FIT_OFF + "vcRender()")["html"]
        b = run(breeze_card(chosen="more", on_disk=("standard", "more")), FIT_OFF + "vcRender()")["html"]
        assert "Breeze · Standard<" in name_line(a) and "Breeze · More natural<" in name_line(b)
        assert 'value="more" checked' in b and 'value="standard" checked' in a                     # the "How it should sound" choice reads the same value

    def test_the_other_voices_keep_their_lines(self):
        h = run(breeze_card(model="higgs"), FIT_OFF + "vcRender()")["html"]          # this PC, Higgs running (the engine even reports a take)
        assert "·" not in name_line(h) and ">Higgs</span>" in name_line(h)
        for model in ("higgs", "qwen3tts", "chatterbox"):
            n = plain(name_line(run(msi(None, model=model), FIT_MSI + "vcRender()")["html"]))
            assert "·" not in n and n.strip()



def starting(ov, take, state="starting"):
    """The same overview with this PC's voice (or MSI's) restarting on `take`."""
    e = ov["thisEngine"] if ov.get("thisEngine", {}).get("model") == "breeze" and ov.get("location", "this") == "this" else None
    if e is not None:
        e.update(state=state, label="Starting", ready=False, take=take, takes=takes_json(take, (take, "standard")))
    return ov


@needs_node
class TestSwitchingTo:
    """While the voice restarts for a choice just made, the title reads "switching to {Choice} voice"; once ready, "{Choice} voice" again (director 2026-12-02)."""

    def test_this_pc_says_switching_to_while_it_restarts_and_the_plain_words_once_ready(self):
        ov = starting(breeze_card(chosen="more", on_disk=("standard", "more")), "more")
        h = run(ov, FIT_OFF + "vcTakeSwitch['this'] = { to: 'more', posting: true }; vcRender()")["html"]
        assert "Breeze · switching to More natural<" in name_line(h) and "Starting..." in h
        ready = run(breeze_card(chosen="more", on_disk=("standard", "more")), FIT_OFF + "vcTakeSwitch['this'] = { to: 'more', posting: false }; vcRender(); vcRender()")["html"]
        assert "Breeze · More natural<" in name_line(ready) and "switching to" not in ready

    def test_a_plain_start_keeps_todays_words(self):
        h = run(starting(breeze_card(chosen="standard"), "standard"), FIT_OFF + "vcRender()")["html"]
        assert "Breeze · Standard<" in name_line(h) and "switching to" not in h

    def test_a_device_says_it_too(self):
        ov = msi("standard")
        ov["pcs"][0]["voice"].update(state="starting", label="Starting", ready=False)
        h = run(ov, FIT_MSI + "vcTakeSwitch['msi'] = { to: 'standard', posting: false }; vcRender()")["html"]
        assert "Breeze · switching to Standard<" in name_line(h)
        assert 'title="Breeze · switching to Standard"' in h

    def test_picking_a_choice_redraws_at_once_even_with_the_radio_still_focused(self):
        ov = breeze_card(chosen="standard", on_disk=("standard", "most"))
        tail = (FIT_OFF + "vcRender(); global.lmPost = () => new Promise(() => {});"
                "document.activeElement = { tagName: 'INPUT', id: '', closest: () => ({}), blur() { document.activeElement = null; } };"
                "vcChooseTake('this', 'most'); await new Promise(r => setTimeout(r, 20))")
        h = run(ov, tail)["html"]
        assert 'value="most" checked' in h and 'value="standard" checked' not in h
        assert '<label class="vc-tk run"><input type="radio" name="vcTake-this" value="standard"' in h          # the green stays on the sound really in use

    def test_the_green_stays_on_the_old_sound_while_it_restarts_and_moves_by_itself_once_ready(self):
        ov = starting(breeze_card(chosen="most", on_disk=("standard", "most")), "most")          # the device already saved Most natural and is restarting on it
        h = run(ov, FIT_OFF + "vcTakeSwitch['this'] = { to: 'most', from: 'standard', posting: true }; vcRender()")["html"]
        assert '<label class="vc-tk run"><input type="radio" name="vcTake-this" value="standard"' in h and 'value="most" checked' in h
        ready = run(breeze_card(chosen="most", on_disk=("standard", "most")), FIT_OFF + "vcTakeSwitch['this'] = { to: 'most', from: 'standard', posting: false }; vcRender()")["html"]
        assert '<label class="vc-tk run"><input type="radio" name="vcTake-this" value="most" checked' in ready and "In use" not in plain(ready)

    def test_a_failed_switch_keeps_the_green_on_what_really_runs(self):
        ov = breeze_card(chosen="standard", on_disk=("standard", "most"))
        tail = (FIT_OFF + "vcRender(); global.lmPost = async () => { throw new Error('No luck.'); };"
                "vcChooseTake('this', 'most'); await new Promise(r => setTimeout(r, 80))")
        h = run(ov, tail)["html"]
        assert '<label class="vc-tk run"><input type="radio" name="vcTake-this" value="standard" checked' in h and "switching" not in h
