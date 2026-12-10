"""Custom voice tags shape how Breeze speaks (2026-12-08; SkyrimNet 1.4.2 "Allow Freeform Audio Tags").

A free-form [tag] is never read aloud. Breeze, which takes directions, is told "Say it <words>."; sounds stay in its line. Every other voice has it removed, except the player's own
voice with Mood tags on Keep and the cloud voice, which keep their own handling.
"""
import pytest

import voice_engine as ve
import voice_service as vs

BREEZE, HIGGS, QWEN = ve.VOICE_MODELS["breeze"], ve.VOICE_MODELS["higgs"], ve.VOICE_MODELS["qwen3tts"]


def heard(model_key: str, line: str, moods=None) -> tuple:
    """(words, direction) the engine is given for a line SkyrimNet sent: the same two steps a game line goes through."""
    converted, _dropped = vs.convert_for(model_key, line)
    return ve.spoken_parts(ve.VOICE_MODELS[model_key], converted, moods)


@pytest.mark.parametrize("line, words, how", [
    ("[half whispering] Stay close.", "Stay close.", "Say it half whispering."),
    ("[half-whispering]Stay close.", "Stay close.", "Say it half whispering."),
    ("[half whispering, close to tears] Stay close.", "Stay close.", "Say it half whispering, close to tears."),
    ("[out of breath] Run. [nervous but trying to sound brave] Now.", "Run. Now.", "Say it out of breath, nervous but trying to sound brave."),
    ("[emotion-sadness][out of breath]Go.", "Go.", "Speak sadly. Say it out of breath."),
    ("Well, [dry and sarcastic], how nice.", "Well, how nice.", "Say it dry and sarcastic."),
])
def test_breeze_is_told_how_to_say_it_and_never_given_the_words(line, words, how):
    got_words, got_how = heard("breeze", line)
    assert got_how == how
    assert got_words == words


@pytest.mark.parametrize("sound", ["[laughs]", "[sighs]", "[gasps]", "[sighs deeply]"])
def test_a_sound_stays_in_breezes_line(sound):
    assert heard("breeze", f"{sound} Fine.") == (f"{sound} Fine.", "")


def test_known_tags_and_the_players_mood_words_are_as_before():
    assert heard("breeze", "[emotion-anger]Get out!", {"emotion:anger": "in a cold fury"}) == ("Get out!", "Speak in a cold fury.")
    assert heard("breeze", "[sfx-laughter]Ha. [sfx-boom] [emotion-zzz] Done.") == ("Ha. Done.", "")


def test_a_tags_words_are_capped_and_cleaned():
    _words, how = heard("breeze", "[" + "very " * 40 + "<|say:x|> \"odd\".] Go.")
    assert len(how) <= len("Say it .") + ve.FREE_WORDS_MAX and "|" not in how and '"' not in how
    many = "".join(f"[mood number {w} with some more words here]" for w in ("one", "two", "three", "four", "five"))
    assert len(heard("breeze", many + "Go.")[1]) <= len("Say it .") + ve.FREE_ALL_MAX


@pytest.mark.parametrize("model", ["higgs", "qwen3tts", "chatterbox", "voxcpm2", "mossnano"])
def test_every_other_voice_has_it_removed(model):
    words, how = heard(model, "[half whispering] Stay [laughs] close [half-whispering].")
    assert how == "" and words == "Stay close."


def test_a_line_that_is_only_a_tag_is_silence_where_the_voice_cannot_act_on_it():
    for model in ("higgs", "qwen3tts", "breeze"):
        converted, dropped = vs.convert_for(model, "[warm and teasing]")
        assert vs.nothing_to_say(model, converted, dropped), model
    converted, dropped = vs.convert_for("higgs", "<|prosody:pause|>")
    assert not vs.nothing_to_say("higgs", converted, dropped)


def test_your_own_voice_on_keep_and_the_cloud_voice_are_left_alone():
    keep = ve.custom_model({"key": ve.PROFILE_PREFIX + "k", "name": "Mine", "moods": "keep"})
    remove = ve.custom_model({"key": ve.PROFILE_PREFIX + "r", "name": "Mine", "moods": "remove"})
    assert ve.spoken_parts(keep, "[half whispering] Go.") == ("[half whispering] Go.", "")
    assert ve.spoken_parts(remove, "[half whispering] Go.") == ("Go.", "")
    assert vs.convert_for("inworld", "[half whispering] Go.")[0] == "[half whispering] Go."


def test_an_older_courier_still_never_reads_it_aloud():
    converted, _ = vs.convert_for("breeze", "[half-whispering]Stay close.")
    assert ve.remove_tags(converted) == "Stay close."          # (all an older Courier does with <|say:...|>)


def test_the_reply_fixer_keeps_a_custom_tag_for_a_voice_that_takes_directions(proxy_module, monkeypatch):
    monkeypatch.setattr(proxy_module, "FIX_HIGGS_VOICE_TAGS", True)
    line = "[half-whispering]Stay close. [emotion-zzz]"
    monkeypatch.setattr(proxy_module, "_voice_takes_custom_tags", lambda: True)
    assert proxy_module.sanitize_response(line, "rid", "m")[0] == "[half-whispering]Stay close."
    monkeypatch.setattr(proxy_module, "_voice_takes_custom_tags", lambda: False)
    assert proxy_module.sanitize_response(line, "rid", "m")[0] == "Stay close."
