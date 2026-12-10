"""Fish Audio S2 Pro as a voice (2026-12-09): its entry and pins, moods as words in square brackets (never `instruct`, never a <|...|> tag), the clip's words always sent,
streamed pieces read at 44.1 kHz (not 24), the licence step and the notice kept with the files. Stand-ins only: no engine, no download."""
import asyncio
import base64
import io
import json
import re
import struct
import wave

import pytest

import voice_engine as ve
import voice_inworld
import voice_service as vs
import voice_ui
from tests.voice_helpers import make_engine

FISH = ve.VOICE_MODELS["fish"]
CLIP = b"RIFF" + b"\x00" * 40
WORDS = "Hello there, this is the clip."


def spoken(line: str) -> str:
    converted, _dropped = vs.convert_for("fish", line)
    return ve.spoken_parts(FISH, converted)[0]


# ---- the entry ----------------------------------------------------------------------------------------------------------------------
def test_the_entry_and_its_pins():
    assert (FISH.family, FISH.task, FISH.engine_id) == ("fish_audio", "tts", "fish")
    assert FISH.file.name == "fish-audio-s2-pro-q8_0.gguf" and FISH.file.size == 6_317_915_552
    assert FISH.file.sha256 == "4f051347079cfb61f9ef2996f67057229e486fefce31374721b5690940dfc34a"
    assert "445cb2157d72040b54cff1809424bd072fa9707b" in FISH.file.url and "/resolve/main/" not in FISH.file.url          # a commit, never `main`
    assert FISH.needs_clip and FISH.needs_words and FISH.companion is ve.ASR_FILE and FISH.brackets
    assert not FISH.directions and not FISH.uses_tags and FISH.takes == ()
    assert dict(FISH.options)["session_options"] == {"fish_audio.reference_cache_slots": 128, "fish_audio.codec_window_frames": 32}
    assert FISH.built_with == "Built with Fish Audio" and "personal, non-commercial" in FISH.license_note


def test_the_licence_and_the_notice_that_go_with_the_files():
    assert [f.name for f in FISH.licence_files] == ["fish-audio-s2-pro-LICENSE.md"]
    assert FISH.licence_files[0].size == 10_360 and "fishaudio/s2-pro" in FISH.licence_files[0].url and "/main/" not in FISH.licence_files[0].url
    name, text = FISH.notice
    assert name == "fish-audio-s2-pro-NOTICE.txt"
    assert text.strip() == "This model is licensed under the Fish Audio Research License, Copyright © 39 AI, INC. All Rights Reserved."
    assert FISH.paper_names() == ["fish-audio-s2-pro-LICENSE.md", name]
    assert FISH.license_who == "Fish Audio" and FISH.license_url == ve.FISH_LICENSE_URL and FISH.license_version


@pytest.mark.asyncio
async def test_installing_writes_the_notice_beside_the_model_and_uninstalling_one_voice_takes_it_away(tmp_path):
    engine, _src, _store = make_engine(tmp_path)
    engine._apply_model("fish")
    engine.models_dir.mkdir(parents=True, exist_ok=True)
    (engine.models_dir / FISH.notice[0]).write_text(FISH.notice[1], "utf-8")
    for spec in (FISH.file, ve.ASR_FILE, *FISH.licence_files):
        (engine.models_dir / spec.name).write_bytes(b"x")
    other = ve.VOICE_MODELS["voxcpm2"]
    (engine.models_dir / other.file.name).write_bytes(b"y")
    await engine._uninstall_one("fish", ["voxcpm2"])
    assert not (engine.models_dir / FISH.notice[0]).exists() and not (engine.models_dir / FISH.file.name).exists() and (engine.models_dir / other.file.name).exists()


# ---- moods as words in brackets -----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("tag,word", [("emotion:fear", "scared"), ("emotion:anger", "angry"), ("emotion:sadness", "sad"), ("emotion:amusement", "amused"),
                                      ("emotion:surprise", "surprised"), ("emotion:disgust", "disgusted"), ("emotion:enthusiasm", "excited"),
                                      ("style:whispering", "whispering"), ("style:shouting", "shouting"), ("prosody:speed_slow", "slow"), ("prosody:speed_fast", "fast"),
                                      ("prosody:pitch_low", "low voice"), ("sfx:laughter", "laughing"), ("sfx:sigh", "sigh"), ("sfx:cough", "clears throat"),
                                      ("sfx:crying", "crying"), ("sfx:screaming", "screaming")])
def test_each_tested_mood_and_sound_becomes_its_one_bracket(tag, word):
    """The spellings of measure-tags.json (docs/experiments/data/fish-audio): `[scared] I did not expect to see you here tonight.`"""
    assert spoken(f"<|{tag}|>I did not expect to see you here tonight.") == f"[{word}] I did not expect to see you here tonight."


def test_a_mood_tag_is_never_read_aloud_or_sent_as_a_direction():
    line = "<|emotion:fear|>I did not expect you. <|sfx:laughter|> Ha."
    words, how = ve.spoken_parts(FISH, vs.convert_for("fish", line)[0])
    assert words == "[scared] I did not expect you. [laughing] Ha." and how == "" and "<|" not in words and "|>" not in words


def test_two_moods_two_brackets_and_every_other_tag_is_dropped():
    assert spoken("<|style:whispering|><|emotion:anger|>Get out.") == "[whispering] [angry] Get out."
    assert spoken("Hello <|prosody:pause|> there <|prosody:expressive_high|> ok") == "Hello [pause] there ok"
    assert spoken("<|sfx:burping|>Excuse me.") == "Excuse me."                     # no tested bracket for it: dropped, never read aloud
    assert ve.bracket_line("A <|made:up|> tag <|say:half whispering|> here") == "A tag here"


def test_a_free_form_tag_stays_as_a_tidy_bracket_and_is_capped():
    assert spoken("Wait, [half-whispering] come here.") == "Wait, [half whispering] come here."
    long = " ".join(["[" + "very " * 10 + "sad]"] * 5) + " Hi."
    out = ve.bracket_line(long)
    assert len(re.findall(r"\[[^\]]+\]", out)) < 5 and out.endswith("Hi.")          # the extra ones went: ve.BRACKET_FREE_MAX


def test_a_line_with_only_a_sound_is_answered_with_silence_like_any_other_voice():
    converted, dropped = vs.convert_for("fish", "<|sfx:laughter|>")
    assert vs.nothing_to_say("fish", converted, dropped)


def test_fish_gets_its_tags_kept_for_the_conversion_while_the_others_are_unchanged():
    assert vs.voice_sounds("fish") == "keep" and vs.voice_sounds("higgs") is True and vs.voice_sounds("breeze") is False
    assert vs.free_tags_for("fish") == "bracket" and vs.free_tags_for("breeze") == "direct" and vs.free_tags_for("higgs") == "remove"
    assert vs.convert_for("breeze", "<|sfx:laughter|>Ha.")[0] == "Ha." and vs.convert_for("higgs", "<|sfx:laughter|>")[0].startswith("<|sfx:laughter|>")


# ---- the request ---------------------------------------------------------------------------------------------------------------------
def fish_engine(tmp_path):
    engine, _src, _store = make_engine(tmp_path)
    engine._apply_model("fish")
    return engine


def test_a_line_always_goes_with_the_clips_words_and_never_with_instruct_or_guidance(tmp_path):
    body = fish_engine(tmp_path)._speech_body("<|emotion:fear|>Run!", CLIP, None, 7, None, None, WORDS, 6, False)
    assert body["input"] == "[scared] Run!" and body["reference_text"] == WORDS and body["model"] == "fish" and body["voice_ref"]["type"] == "base64"
    assert "instruct" not in body and "guidance_scale" not in body and "speed" not in body and "language" not in body


def test_without_the_clips_words_nothing_is_sent_to_the_engine(tmp_path):
    with pytest.raises(ve.NeedsWords):
        fish_engine(tmp_path)._speech_body("Hello.", CLIP, None, 7, None, None, "  ", None, False)
    with pytest.raises(ve.VoiceEngineError):
        fish_engine(tmp_path)._speech_body("Hello.", None, None, 7, None, None, "", None, False)          # (a clip is needed too)


def test_streaming_loads_the_entry_in_streaming_mode(tmp_path):
    engine = fish_engine(tmp_path)
    engine.set_inworld_door(True)
    cfg = json.loads(engine._write_server_config(28999, "cuda").read_text("utf-8"))
    entry = cfg["models"][0]
    assert engine.streaming_entry and entry["mode"] == "streaming" and entry["family"] == "fish_audio" and entry["id"] == "fish"
    assert entry["session_options"]["fish_audio.reference_cache_slots"] == 128
    engine.set_inworld_door(False)
    assert json.loads(engine._write_server_config(28999, "cuda").read_text("utf-8"))["models"][0]["mode"] == "offline"


# ---- streaming: 44.1 kHz ------------------------------------------------------------------------------------------------------------
class FakeStream:
    """An engine's streamed answer: SSE events with base64 16-bit PCM and no sample rate anywhere."""
    headers = {"Content-Type": "text/event-stream"}

    def __init__(self, pieces):
        body = b"".join(b"data: " + json.dumps({"type": "audio", "audio": base64.b64encode(p).decode()}).encode() + b"\n\n" for p in pieces) + b"data: [DONE]\n\n"
        self.content = self

        async def one():
            yield body
        self._it = one

    def iter_any(self):
        return self._it()


async def pieces_of(r, rate=None):
    return [x async for x in (ve.engine_pieces(r) if rate is None else ve.engine_pieces(r, rate))]


@pytest.mark.asyncio
async def test_fish_pieces_are_read_at_44100_and_breeze_pieces_at_24000():
    pcm = struct.pack("<4h", 1, 2, 3, 4)
    assert ve.FISH_STREAM_RATE == 44100 == FISH.stream_rate and ve.VOICE_MODELS["breeze"].stream_rate == 24000
    assert ve.stream_rate_of("fish") == 44100 and ve.stream_rate_of("breeze") == 24000 and ve.stream_rate_of("inworld") == ve.SRC_RATE
    assert await pieces_of(FakeStream([pcm]), ve.stream_rate_of("fish")) == [(pcm, 44100)]
    assert await pieces_of(FakeStream([pcm])) == [(pcm, 24000)]


def test_a_44100_hz_piece_reaches_the_player_at_the_right_speed():
    """One second of Fish's sound is 44,100 samples; handed on at SkyrimNet's 48,000 Hz it must be 48,000 samples (1.0 s), not the 1.84 s that reading it as 24 kHz gave."""
    one_second = struct.pack("<%dh" % 44100, *([1000, -1000] * 22050))
    out = voice_inworld.Resampler(44100, 48000).feed(one_second)
    assert abs(len(out) / 2 - 48000) < 5
    wrong = voice_inworld.Resampler(24000, 48000).feed(one_second)
    assert len(wrong) / 2 > 88000                    # (what was heard before: nearly twice as long)


@pytest.mark.asyncio
async def test_a_streamed_answer_put_back_together_keeps_the_voices_rate(tmp_path):
    pcm = struct.pack("<%dh" % 4410, *range(4410))
    wav = await ve.VoiceEngine._whole_wav(FakeStream([pcm]), FISH.stream_rate)
    with wave.open(io.BytesIO(wav)) as w:
        assert w.getframerate() == 44100 and w.getnframes() == 4410


def test_the_voice_tab_and_the_engine_agree_on_which_voices_stream():
    js = re.search(r"const VC_STREAM_KEYS = \[([^\]]*)\]", voice_ui.VOICE_JS).group(1)
    assert [k.strip().strip("'\"") for k in js.split(",")] == list(ve.STREAMING_VOICES) == ["breeze", "fish"]


# ---- the rest of the picture ----------------------------------------------------------------------------------------------------
def test_a_voice_that_has_no_languages_listed_is_never_refused_for_one():
    assert "fish" not in vs.VOICE_LANGUAGES                # (it says 83 languages; none was clearly good, so nothing is promised or blocked)


def test_the_clip_places_and_the_prepared_voices_are_the_four_the_engine_keeps():
    assert vs.CLIP_PLACES["fish"] == vs.PREPARE_MODELS["fish"][1] == 128
    assert dict(FISH.options)["session_options"]["fish_audio.reference_cache_slots"] == 128
