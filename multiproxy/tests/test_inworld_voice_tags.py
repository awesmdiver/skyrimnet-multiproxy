"""Moods and custom tags on Inworld's cloud voice: one instruction in brackets in front of the line, never a <|...|> code."""
import pytest

import voice_inworld_cloud as vic
import voice_service as vs

from test_inworld_voice import KEY, fake  # noqa: F401  (fake: the stand-in Inworld)


def sent(line, moods=None):
    return vic.inworld_pieces(vs.convert_for("inworld", line)[0], moods)


@pytest.mark.parametrize("line, expected", [
    ("[emotion-fear]Run.", "[speak fearfully, with a shaky voice] Run."),
    ("<|emotion:anger|>Out. <|prosody:pause|>Now.", '[speak angrily] Out. <break time="700ms" /> Now.'),
    ("[half-whispering]Stay close.", "[half whispering] Stay close."),
    ("[emotion-sadness] [out of breath] Go.", "[speak sadly, out of breath] Go."),
    ("Well, [laughs] fine.", "Well, [laughs] fine."),
    ("[screams] Run!", "[screams] Run!"),
    ("Well, [sfx-sigh] fine.", "Well, [sigh] fine."),
    ("[emotion-sadness][sfx-sigh]Haah, go.", "[speak sadly] [sigh] go."),
    ("[sfx-laughter]Haha! You fool.", "[laugh] You fool."),
    ("[sfx-sigh]He left.", "[sigh] He left."),
    ("Run.[sfx-cough][sfx-sniff] Now.", "Run. [cough] [sniff] Now."),
    ("Well, [sfx-humming] fine.", "Well, fine."),
    ("[sfx-screaming]Ah, no!", "Ah, no!"),
    ("Wait[prosody-long_pause].", 'Wait <break time="1500ms" />.'),
    ("[breathe] Calm now.", "[breathe] Calm now."),
])
def test_what_inworld_is_sent(line, expected):
    assert sent(line) == [expected]


def test_the_players_own_mood_words_are_used_and_cannot_break_the_brackets():
    assert sent("[emotion-fear]Run.", {"emotion:fear": "like [a] <mouse>"}) == ["[speak like a mouse] Run."]


def test_a_line_converted_for_another_voice_never_sends_a_code():
    assert vic.inworld_pieces("<|say:out of breath|><|emotion:anger|>Go.") == ["[speak angrily, out of breath] Go."]


def test_every_piece_of_a_long_line_carries_the_instruction():
    pieces = sent("[emotion-anger]" + "Leave this house at once. " * 200)
    assert len(pieces) > 1
    assert all(p.startswith("[speak angrily] ") and vic.utf16_units(p) <= vic.LIMIT_UNITS for p in pieces)


def test_speak_changes_pieces_each_carry_the_instruction():
    import quicktest_voice as qv
    words = '[speak calmly. and low] The road north is closed tonight. [sigh] We will have to wait here until morning. <break time="700ms" /> Sit by the fire with me.'
    pieces = vic.exact_pieces(words, qv.reply_pieces)
    assert len(pieces) == 3
    assert all(p.startswith("[speak calmly. and low] ") and p.count("[speak") == 1 for p in pieces)


def test_a_new_instruction_takes_over_and_reset_ends_it():
    assert vic.carry_instruction(["[whisper]", "One.", "[shout] Two.", "Three.", "[reset] Four.", "Five."]) == [
        "[whisper] One.", "[shout] Two.", "[shout] Three.", "[reset] Four.", "Five."]


def test_a_long_text_is_never_cut_inside_a_pause():
    pieces = vic.split_text('word <break time="700ms" /> ' * 40, 100)
    assert len(pieces) > 1 and all(p.count("<break") == p.count("/>") for p in pieces)


def test_a_line_that_is_only_an_instruction_is_silence_and_a_lone_sound_is_made():
    for line, silent in (("[warm and teasing]", True), ("[emotion-fear]", True), ("[laughs]", False),
                         ("[sfx-sigh]Haah.", False), ("[sfx-humming]", True), ("[prosody-pause]", True)):
        converted, dropped = vs.convert_for("inworld", line)
        assert vs.nothing_to_say("inworld", converted, dropped) is silent, line


def test_the_reply_fixer_leaves_custom_tags_for_inworld():
    assert vs.free_tags_for("inworld") == "instruct"


@pytest.mark.asyncio
async def test_the_request_to_inworld_carries_the_instruction(tmp_path, fake):
    import json
    voice = vic.InworldVoice(lambda: KEY, lambda: None, lambda: tmp_path / "v.json", lambda m: None, base=fake.base)
    voice.moods_fn = lambda: {"emotion:fear": "like a mouse"}
    said = []
    real = voice._call

    async def spy(method, path, what, payload=None, **kw):
        if what == "line":
            said.append(payload["text"])
        return await real(method, path, what, payload, **kw)
    voice._call = spy
    await voice.synthesize(vs.convert_for("inworld", "[emotion-fear]Run.")[0], None)
    await voice.synthesize("", None, exact={"words": "[speak like a mouse] <|emotion:fear|>Run.", "how": ""})
    assert said == ["[speak like a mouse] Run.", "[speak like a mouse] Run."]
