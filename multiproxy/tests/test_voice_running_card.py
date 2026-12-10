"""The Voice card when the voice runs (mockup-voice-devices.html): the device's row (dot and state word), one filled button, the
SkyrimNet steps folded into "How to connect SkyrimNet" while the voice is Ready (open by themselves until the person chooses), the fold remembering what the person did.

The page's script runs under Node with a stand-in page, each state drawn from a fake overview."""
import re

import pytest

from tests.test_voice_last_known import with_msi
from tests.test_voice_steps import _running, needs_node, overview, plain, run_with
from tests.test_voice_take_name import msi

FIT_MSI = " ".join(f"vcFit['msi|{k}'] = {{ fit: null, at: Date.now() + 1e9 }};" for k in ("higgs", "breeze"))


def card(state="ready", **eng):
    o = _running(state)
    o["thisEngine"].update(eng)
    return o


def draw(ov, tail="", pre=""):
    return run_with(ov, pre + FIT_MSI + " vcRender();" + tail)["html"]


def row_buttons(h):
    """[(text, class)] of the buttons on the first device's row (not the menu, not the fold)."""
    row = h.split('<div class="vc-btns" onclick="event.stopPropagation()">', 1)[1].split('<span class="vc-menu-wrap">', 1)[0]
    return [(plain(t).strip(), c) for c, t in re.findall(r'<button(?: class="([^"]*)")?[^>]*>(.*?)</button>', row)]


def fold_open(h):          # the voice card's own "How to connect SkyrimNet" fold (the speech and clip cards have folds of their own)
    m = re.search(r'<details class="mp-card vc-fold mp-fold"( open)?><summary[^>]*><span class="mp-fold-t">How to connect SkyrimNet</span>', h)
    return bool(m and m.group(1))


@needs_node
class TestTheStates:
    def test_ready_says_the_state_once_has_one_filled_button_and_folds_the_steps(self):
        h = draw(card("ready"))
        t = plain(h)
        assert "vc-pill" not in h and t.count("Running") == 1, "the row says it once: a dot and a word"
        assert "is set up on this device" not in t and "Ready." not in t
        assert row_buttons(h) == [("Test", ""), ("Shut down", "ghost vc-shut")]                  # the one filled button; Shut down outlined (red only on hover)
        assert "Log" not in [b for b, _ in row_buttons(h)] and "Engine output" not in [b for b, _ in row_buttons(h)]
        assert not fold_open(h) and "How to connect SkyrimNet" in t and "http://192.168.0.5:8000" in t and 'class="mp-copyi"' in h
        assert h.count('Press <b>Save</b>, then <b>Test Voice</b>.') == 1                                                    # the steps are drawn once, inside the fold

    def test_stopped_has_a_filled_start_a_stopped_pill_and_the_steps_open(self):
        h = draw(card("stopped"))
        assert row_buttons(h) == [("Start", "vc-go")] and "vc-pill" not in h and "Stopped" in plain(h)
        assert fold_open(h) and "Test" not in plain(h).split("How to connect")[0]

    @pytest.mark.parametrize("state", ["died", "error"])
    def test_failed_keeps_its_own_words_has_start_and_the_steps_open(self, state):
        h = draw(card(state, detail="Higgs voice couldn't start with this setup. Open **Log** to see why."))
        assert "couldn't start with this setup. Open Log to see why." in plain(h) and "vc-pill" not in h
        assert [b for b, _ in row_buttons(h)][0] == "Start" and fold_open(h)

    def test_starting_shows_a_disabled_starting_button_and_the_steps_open(self):
        h = draw(card("getting_ready", detail="Warming up…"))
        assert row_buttons(h) == [("Starting...", "vc-go vc-busy")] and 'disabled' in h.split('<div class="vc-btns" onclick="event.stopPropagation()">')[1].split("</button>")[0] and "Warming up" not in plain(h) and fold_open(h)

    def test_a_voice_on_another_device_reads_the_same(self):
        h = draw(msi("standard"))
        assert "<b>MSI</b>" in h and "Breeze" in plain(h) and "vc-pill" not in h and not fold_open(h)
        assert [b for b, _ in row_buttons(h)] == ["Test", "Shut down"], "the primary's row comes first, with no Make primary"

    def test_an_unreachable_device_has_no_shut_down_and_the_steps_open(self):
        ov = with_msi(online=False, voice=None, hasVoice=True, lastKnown={"model": "higgs", "installedModels": ["higgs"], "installed": True}, supportedModels=["higgs"], autostart=True)
        h = draw(ov)
        assert "Shut down" not in h.split("How to connect")[0] and fold_open(h)

    def test_no_voice_installed_shows_setup_not_the_running_card(self):
        h = draw(overview())
        assert '<span class="mp-fold-t">How to connect SkyrimNet</span>' not in h and "vc-pill" not in h and "Next: Download" in plain(h)

    def test_the_menu_holds_log_engine_output_and_every_other_action(self):
        h = draw(card("ready"), pre="vcMenu = 'this'; ")
        menu = h.split('<div class="vc-menu"', 1)[1].split("</div>", 1)[0]
        for item in ("Log", "Engine output", "Change voice (model)…", "Start when MultiProxy starts", "Check for an update", "Uninstall"):
            assert item in plain(menu), item
        assert menu.index("Log") < menu.index("Engine output") < menu.index("Change voice")


@needs_node
class TestTheFoldRemembers:
    CLICK = "mpFoldClick({ preventDefault() {} }, 'voice:this', %s); "

    def test_opening_it_by_hand_survives_the_pages_own_redraws_until_it_is_closed(self):
        ov = card("ready")
        opened = draw(ov, tail=" " + self.CLICK % "false" + "vcRender(); vcRender();")
        assert fold_open(opened)
        closed = draw(ov, tail=" " + self.CLICK % "false" + self.CLICK % "true" + "vcRender();")
        assert not fold_open(closed)

    def test_an_untouched_stopped_voice_starts_open_and_a_click_closes_it_for_good_across_redraws(self):
        assert fold_open(draw(card("stopped")))
        h = draw(card("stopped"), tail=" " + self.CLICK % "true" + "vcRender(); vcRender();")
        assert not fold_open(h)

    def test_a_stopped_voice_closed_by_hand_can_be_opened_again(self):
        h = draw(card("stopped"), tail=" " + self.CLICK % "true" + self.CLICK % "false" + "vcRender();")
        assert fold_open(h)

    def test_a_ready_voice_opened_by_hand_stays_open_across_redraws(self):
        h = draw(card("ready"), tail=" " + self.CLICK % "false" + "vcRender(); vcRender();")
        assert fold_open(h)

    def test_it_is_remembered_per_device_and_not_before_anyone_clicks(self):
        assert not fold_open(draw(card("ready")))
        h = draw(card("ready"), tail=" mpFoldUser['voice:msi'] = true; vcRender();")
        assert not fold_open(h)                                                                    # another device's choice does not open this one
        assert fold_open(draw(card("ready"), tail=" mpFoldUser['voice:this'] = true; vcRender();"))

    def test_the_summary_click_goes_through_the_fold_function_and_the_copy_icon_does_not_toggle_it(self):
        h = draw(card("ready"))
        assert "onclick=\"mpFoldClick(event, 'voice:this', false); vcRender()\"" in h
        assert "onclick=\"event.stopPropagation(); mpCopyIcon(this)\"" in h


@needs_node
def test_no_pill_says_ready_or_stopped():
    h = draw(card("ready"))
    assert "How to connect SkyrimNet" in h and ">Ready<" not in h
    assert "vc-pill" not in draw(card("stopped"))


@needs_node
def test_the_fold_sits_above_the_device_rows_before_the_takes():
    # 2026-12-05, the director: How to connect SkyrimNet sits above the voice's own row
    h = draw(msi("standard"))
    assert h.index('<details class="mp-card vc-fold mp-fold"') < h.index('class="vc-dvh') < h.index("How it should sound")
