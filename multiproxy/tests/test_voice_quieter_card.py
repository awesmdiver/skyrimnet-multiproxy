"""Voice tab: a quieter card, no noise lines, a moving Start button and a plain fold (2026-11-24)."""
import re

import pytest

import steps_ui
import voice_emotions
import voice_ui
from tests.test_voice_running_card import card, draw, row_buttons
from tests.test_voice_steps import needs_node, plain


@needs_node
class TestTheCard:
    def test_starting_has_no_loading_line_and_the_button_carries_the_turning_ring(self):
        h = draw(card("getting_ready", detail="Loading the voice…"))
        assert "Loading the voice" not in plain(h)
        assert '<button class="vc-go vc-busy" disabled>Starting...</button>' in h
        stopped = draw(card("stopped"))
        assert "vc-busy" not in stopped and '<button class="vc-go" onclick=' in stopped, "the ring is only on while it is busy"
        assert "vc-busy" not in draw(card("ready"))

    def test_the_ring_is_off_under_reduced_motion_and_the_button_keeps_one_width(self):
        css = voice_ui.VOICE_CSS if hasattr(voice_ui, "VOICE_CSS") else open(voice_ui.__file__, encoding="utf-8").read()
        assert "@media (prefers-reduced-motion:reduce) { button.vc-busy::before { display:none } }" in css
        assert ".vc-btns button.vc-go { min-width:8.4rem }" in css and "animation:vcSpin" in css

    def test_no_state_pill_on_the_name_row(self):
        for state in ("ready", "stopped", "getting_ready"):
            h = draw(card(state))
            assert "vc-pill" not in h, state
        assert "vc-pill" not in open(voice_ui.__file__, encoding="utf-8").read()

    def test_the_clips_line_is_said_only_when_copying_failed(self):
        ok = draw(card("ready"), pre="vcCarry = vcCarryText(4, '', 'msi');")
        assert "came along" not in plain(ok) and "could not be copied" not in plain(ok)
        out = draw(card("ready"), pre="vcCarry = vcCarryText(4, 'The folder could not be written.', 'msi');")
        t = plain(out)
        assert "Your clips could not be copied to" not in t and "Action didn't finish · The folder could not be written. The voice itself isn't affected." in t
        assert re.search(r'<div class="mp-wl vc-warn"[^>]*>.*The folder could not be written. The voice itself isn\'t affected', out)


@needs_node
class TestTheFolds:
    def test_closed_fold_css_draws_only_the_line(self):
        css = steps_ui.CSS
        assert re.search(r"\.mp-card\.mp-fold:not\(\[open\]\) \{ background:none; border:0;", css) and ".mp-card.mp-fold:not([open]) .mp-chip { display:none }" in css

    def test_the_voice_fold_and_the_other_voice_step_cards_are_one_card_with_the_fold_as_heading(self):
        h = draw(card("stopped"))
        assert h.count("<details class=\"mp-card vc-fold mp-fold\"") >= 1 and "Start here" not in plain(h).split("How to connect")[0][-40:]
        assert "How to add a clip" in voice_ui.VOICE_JS and "How to connect SkyrimNet to speech" in voice_ui.VOICE_JS
        js = voice_ui.VOICE_JS
        assert "mpSteps(VC_STT_STEPS" not in js and "mpSteps(VC_CLIPS_STEPS" not in js and "mpSteps(VC_STR_STEPS" not in js

    def test_a_list_is_never_drawn_bare(self):
        assert "function mpSteps(items, opts) {" in steps_ui.JS and 'mp-card mp-plain' in steps_ui.JS and "function mpList(" in steps_ui.JS


class TestTheWords:
    def test_the_heading_says_choice_and_the_speeds_line_is_gone(self):
        js = voice_ui.VOICE_JS
        assert "<span>Choice</span>" in js and "<span>Take</span>" not in js
        assert "These speeds just compare the four choices." not in js and "The creator recommends a graphics card" in js


class TestThePreviewPopup:
    def test_one_status_line_fixed_columns_average_row_from_the_start(self):
        js, css = voice_emotions.JS, voice_emotions.CSS
        assert "he-warn" not in js and "he-count" not in js and js.count("he-status") == 1
        assert re.search(r"\.he-status \{ min-height:1\.4em", css), "one reserved line"
        assert re.search(r"\.he-tbl \{[^}]*table-layout:fixed", css) and "min-width:46rem" in css and '<colgroup><col style="width:9rem">' in js
        assert "HE_NUMBERS.map(() => '<col>')" in js, "the six strength columns share the rest equally"
        assert "he-wrap" in js and "overflow-x:auto" in css, "a narrow window scrolls inside the pop-up"
        assert "if (s && s.averages) h +=" not in js and '<tr class="he-avg">' in js and "he-dash" in js, "the Average time row is always there, dashes until the figures come"

    def test_the_preview_button_sits_at_the_right_end_as_an_outlined_accent_button(self):
        css, js = voice_emotions.CSS, voice_emotions.JS
        assert 'class="ghost he-prev"' in js and "he-strength" in js
        line = re.search(r"\.he-strength \.he-prev \{[^}]*\}", css).group(0)
        assert "margin-left:auto" in line and "border:1px solid var(--accent)" in line and "color:var(--accent-text)" in line
        assert ".he-strength .he-prev:hover { background:color-mix(in srgb, var(--accent) 14%, transparent) }" in css and ":focus-visible { outline:2px solid var(--accent)" in css
        assert ".he-strength { display:flex; align-items:center; flex-wrap:wrap;" in css
