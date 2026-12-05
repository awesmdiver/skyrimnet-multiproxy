"""Sound-effect tags leave no spoken word behind for a voice that cannot make the sound (2026-11-21).

SkyrimNet sends nine sound-effect tags (cough, laughter, crying, screaming, burping, humming, sigh, sniff, sneeze) as `<|sfx:laughter|>` or `[sfx-laughter]`. Higgs makes them (it keeps its
tags and the written sound after each). Breeze, Qwen3-TTS, VoxCPM2, MOSS-TTS Nano and Chatterbox cannot: the tag goes, NO sound word ("Haha", "Ahem", ...) is left behind, and the text
around it is tidied. A line that is nothing but sound effects is answered with a moment of silence (no engine, no error). Emotion tags are not touched.
"""
import asyncio
import re
import secrets

import pytest

import voice_service as vs
from voice_engine import VOICE_MODELS

SFX = ["cough", "laughter", "crying", "screaming", "burping", "humming", "sigh", "sniff", "sneeze"]
NO_SOUND_VOICES = ["breeze", "qwen3tts", "voxcpm2", "mossnano", "chatterbox"]
WORDS = {"Ahem", "Haha", "Hmm", "Ah", "Burp", "Uh", "Sniff", "Achoo"}


def spellings(name):
    return [f"<|sfx:{name}|>", f"[sfx-{name}]"]


@pytest.mark.parametrize("voice", NO_SOUND_VOICES)
def test_these_voices_cannot_make_the_sounds_and_higgs_can(voice):
    assert vs.voice_uses_tags(voice) is False and vs.voice_uses_tags("higgs") is True
    assert vs.voice_uses_tags("a-voice-nobody-knows") is True, "nothing known: nothing changes"


@pytest.mark.parametrize("name", SFX)
@pytest.mark.parametrize("voice", NO_SOUND_VOICES)
def test_each_tag_in_both_spellings_leaves_no_word_and_clean_spacing(name, voice):
    sounds = vs.voice_uses_tags(voice)
    assert sounds is False
    for tag in spellings(name):
        cases = {
            f"Well, {tag} I suppose.": "Well, I suppose.",
            f"{tag} Hello there.": "Hello there.",
            f"{tag}Hello there.": "Hello there.",
            f"Hello there. {tag}": "Hello there.",
            f"Please. {tag} Not funny.": "Please. Not funny.",
            f"Wait,{tag}fine.": "Wait, fine.",
            f"Wait, {tag}, fine.": "Wait, fine.",
            f"Hi{tag}. Bye": "Hi. Bye",
            f"One {tag}{tag} two": "One two",
            f"One {tag} {tag} two": "One two",
        }
        for raw, want in cases.items():
            got, dropped = vs.convert_tags(raw, sounds=sounds)
            assert got == want, (raw, got)
            assert "<|" not in got and "sfx" not in got and dropped == []


def test_two_different_tags_in_a_row_go_as_one_and_no_sound_word_is_left():
    got, _ = vs.convert_tags("I know, <|sfx:sigh|><|sfx:sniff|> it hurts.", sounds=False)
    assert got == "I know, it hurts."
    for w in WORDS:
        assert w not in got


def test_a_line_that_is_only_a_tag_becomes_empty_text():
    for tag in ("<|sfx:cough|>", "[sfx-laughter]", "<|sfx:sigh|> <|sfx:sniff|>", "  [sfx-sneeze]  "):
        assert vs.convert_tags(tag, sounds=False)[0] == ""
        assert not vs.has_words(vs.convert_tags(tag, sounds=False)[0])


def test_emotion_style_and_prosody_tags_are_not_touched():
    got, _ = vs.convert_tags("<|emotion:fear|> No <|sfx:crying|> way <|style:whispering|>please[prosody-pause].", sounds=False)
    assert got == "<|emotion:fear|> No way <|style:whispering|>please<|prosody:pause|>."
    assert vs.convert_tags("<|emotion:fear|>Run.", sounds=False)[0] == vs.convert_tags("<|emotion:fear|>Run.")[0] == "<|emotion:fear|>Run."


@pytest.mark.parametrize("name", SFX)
def test_higgs_is_unchanged_it_keeps_the_tag_and_its_written_sound(name):
    word = vs.SFX[name]
    got = vs.convert_tags(f"Well, <|sfx:{name}|> I suppose.")[0]
    assert got == f"Well, <|sfx:{name}|>{word} I suppose."
    assert vs.convert_tags(f"Well, [sfx-{name}] I suppose.") == vs.convert_tags(f"Well, <|sfx:{name}|> I suppose.")
    assert vs.convert_tags(f"Well, <|sfx:{name}|> I suppose.", sounds=True)[0] == got


# ---- through the service: what a line really becomes, and a tag-only line ----
class StubEngine:
    def __init__(self, model):
        self.model, self.spoke = model, 0

    def status(self):
        return {"ready": True, "model": self.model, "modelName": self.model}


def make_service(tmp_path, model):
    return vs.VoiceService(StubEngine(model), lambda: tmp_path / "work", log=lambda m: logs.append(m))


logs: list = []


@pytest.mark.asyncio
@pytest.mark.parametrize("voice,expect", [("breeze", "Well, I suppose."), ("qwen3tts", "Well, I suppose."), ("voxcpm2", "Well, I suppose."), ("mossnano", "Well, I suppose."),
                                          ("chatterbox", "Well, I suppose."), ("higgs", "Well, <|sfx:sigh|>Uh I suppose.")])
async def test_the_line_the_voice_is_given(tmp_path, voice, expect):
    svc = make_service(tmp_path, voice)
    job = await svc.start_parsed({"text": "Well, <|sfx:sigh|> I suppose.", "ref": None, "temperature": None})
    job.task.cancel()
    assert job.text == expect


@pytest.mark.asyncio
async def test_a_line_of_only_sound_effects_is_a_moment_of_silence_not_an_error_and_never_reaches_the_engine(tmp_path):
    logs.clear()
    svc = make_service(tmp_path, "breeze")
    job = await svc.start_parsed({"text": "[sfx-laughter]", "ref": None, "temperature": None})
    assert job.done.is_set() and job.result_path and (svc.results / job.result_path).is_file() and getattr(job, "task", None) is None
    assert any("only sound effects" in m or "nothing to say but sound effects" in m for m in logs)
    # Higgs makes the sound, so its line (tag and written sound) still goes to the engine
    higgs = make_service(tmp_path, "higgs")
    job = await higgs.start_parsed({"text": "[sfx-laughter]", "ref": None, "temperature": None})
    job.task.cancel()
    assert job.text == "<|sfx:laughter|>Haha" and not job.done.is_set()
