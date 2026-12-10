"""The Qwen3-TTS voice needs the words spoken in its reference clip; a refusal from the engine reads as one plain sentence (never the engine's raw text)."""
import asyncio
import json
import logging

import pytest

import voice_engine as ve
from tests.test_voice_models import fake_models, install_voice, KEYS  # noqa: F401
from voice_downloads import FolderSource
from tests.voice_helpers import make_engine

RAW = "Qwen3 voice clone ICL mode requires reference text"


async def ready_qwen(tmp_path, monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    engine, src, _ = make_engine(tmp_path)
    fake_models(engine, src)
    await install_voice(engine, src, "qwen3tts")
    return engine


@pytest.mark.asyncio
async def test_the_test_line_carries_words_so_a_cloning_engine_that_wants_them_starts(tmp_path, monkeypatch):
    log = tmp_path / "requests.jsonl"
    engine = await ready_qwen(tmp_path, monkeypatch, FAKE_NEEDS_TEXT="1", FAKE_LOG=str(log))
    try:
        assert engine.status()["state"] == "ready"
        first = json.loads(log.read_text(encoding="utf-8").splitlines()[0])
        assert first["reference_text"] == ve.WARMUP_WORDS
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_a_real_line_without_the_words_is_a_plain_sentence_and_with_them_it_goes(tmp_path, monkeypatch):
    log = tmp_path / "requests.jsonl"
    engine = await ready_qwen(tmp_path, monkeypatch, FAKE_NEEDS_TEXT="1", FAKE_LOG=str(log))
    try:
        with pytest.raises(ve.VoiceEngineError) as e:
            await engine.synthesize("Hello.", b"RIFFfake", voice="femalenord")
        assert e.value.message == ve.NEEDS_WORDS and "{" not in e.value.message
        engine.clips.set_words("femalenord", "The road north is dangerous.")
        (engine.clips_dir / "femalenord.wav").write_bytes(ve_wav())
        res = await engine.synthesize("Hello.", None, voice="femalenord")
        assert res.wav
        last = json.loads(log.read_text(encoding="utf-8").splitlines()[-1])
        assert last["reference_text"] == "The road north is dangerous."
    finally:
        await engine.close()


def ve_wav():
    return ve.make_silence_wav(2.0)


@pytest.mark.asyncio
async def test_an_engine_refusal_at_the_test_line_shows_one_plain_sentence_and_the_raw_text_only_in_the_log(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_WARMUP_FAIL", "1")                       # the stand-in answers the test line with a 500 and a JSON body
    engine, src, _ = make_engine(tmp_path)
    fake_models(engine, src)
    await engine.select_model("qwen3tts")
    engine.start_install(FolderSource(src))
    for _ in range(600):
        if engine.job and engine.job.state != "running":
            break
        await asyncio.sleep(0.05)
    try:
        d = engine.status()["detail"]
        assert "{" not in d and "}" not in d and "(500)" not in d and "failed to start" not in d
        assert d.startswith("Voice test failed · `Qwen3-TTS voice` started, but its test line failed")
        assert "(Line refused): Voice answered `500`: warm-up failed." in d          # since #390 the sentence says why, in plain words, without the engine's raw JSON
        assert "warm-up failed" in engine.log_tail()
    finally:
        await engine.close()


def test_the_engines_own_words_for_a_missing_transcript_become_the_plain_sentence(tmp_path):
    engine, _, _ = make_engine(tmp_path)
    e = engine._refusal(500, json.dumps({"error": {"message": RAW}}))
    assert isinstance(e, ve.NeedsWords) and e.message == ve.NEEDS_WORDS


def test_higgs_never_needs_the_words_and_sends_them_only_when_known(tmp_path):
    engine, _, _ = make_engine(tmp_path)
    assert "reference_text" not in engine._speech_body("Hi.", b"x", None, None, None, None)
    assert engine._speech_body("Hi.", b"x", None, None, None, None, "Words.")["reference_text"] == "Words."



# ---- the voice works out the words of a clip by itself (Qwen3-ASR); typing them stays as the fallback ---------------------------------------------------------
import wave  # noqa: E402
from pathlib import Path  # noqa: E402

import voice_clips as vc  # noqa: E402
from voice_courier import CourierVoice  # noqa: E402


def asr_calls(path: Path) -> list:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def other_wav():
    return ve.make_silence_wav(3.0, rate=16000)


async def ready_with_asr(tmp_path, monkeypatch, **env):
    log = tmp_path / "asr.jsonl"
    engine = await ready_qwen(tmp_path, monkeypatch, FAKE_NEEDS_TEXT="1", FAKE_ASR_LOG=str(log), **env)
    return engine, log


@pytest.mark.asyncio
async def test_a_clip_without_words_is_transcribed_once_kept_and_reused(tmp_path, monkeypatch):
    engine, log = await ready_with_asr(tmp_path, monkeypatch, FAKE_LOG=str(tmp_path / "speech.jsonl"))
    try:
        engine.clips.add("femalenord", ve_wav())                       # a clip the person added without typing the words
        for _ in range(3):
            assert (await engine.synthesize("Hello.", None, voice="femalenord")).wav
        calls = asr_calls(log)
        assert len(calls) == 1 and calls[0]["model"] == ve.ASR_ID and calls[0]["rate"] == 16000 and calls[0]["fields"] == []     # once; a 16 kHz clip; the language is left to the model
        sent = [json.loads(x)["reference_text"] for x in (tmp_path / "speech.jsonl").read_text(encoding="utf-8").splitlines()]
        assert sent[-3:] == ["Hello there, this is the clip."] * 3
        kept = (engine.clips_dir / "femalenord.txt").read_text(encoding="utf-8")
        assert kept.startswith(vc.ClipStore.AUTO_MARK) and kept.endswith("Hello there, this is the clip.\n")
        row = next(r for r in engine.clips_rows() if r["voice"] == "femalenord")
        assert (row["words"], row["wordsFrom"], row["hasWords"], row["wordsFailed"], row["canTranscribe"]) == ("Hello there, this is the clip.", "auto", True, False, True)
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_a_clip_skyrimnet_sent_is_transcribed_before_its_first_line_and_the_words_sit_beside_the_kept_clip(tmp_path, monkeypatch):
    engine, log = await ready_with_asr(tmp_path, monkeypatch)
    try:
        assert (await engine.synthesize("Hello.", ve_wav(), voice="maleeventonedquiet")).wav
        assert (await engine.synthesize("Again.", ve_wav(), voice="maleeventonedquiet")).wav
        assert len(asr_calls(log)) == 1
        assert (engine.clips.kept_folder / "maleeventonedquiet.txt").is_file() and not (engine.clips_dir / "maleeventonedquiet.txt").exists()
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_two_lines_of_a_new_voice_at_once_transcribe_it_once(tmp_path, monkeypatch):
    engine, log = await ready_with_asr(tmp_path, monkeypatch, FAKE_ASR_DELAY="0.5")
    try:
        engine.clips.add("femalenord", ve_wav())
        await asyncio.gather(*[engine.synthesize(f"Line {i}.", None, voice="femalenord") for i in range(3)])
        assert len(asr_calls(log)) == 1
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_typed_words_win_over_worked_out_ones_and_are_never_transcribed_over(tmp_path, monkeypatch):
    engine, log = await ready_with_asr(tmp_path, monkeypatch, FAKE_LOG=str(tmp_path / "speech.jsonl"))
    try:
        engine.clips.add("femalenord", ve_wav())
        await engine.synthesize("Hello.", None, voice="femalenord")                  # worked out: one call
        assert engine.clips.words_info("femalenord") == ("Hello there, this is the clip.", "auto")
        engine.clips.set_words("femalenord", "The road north is dangerous.")         # typed over it
        assert engine.clips.words_info("femalenord") == ("The road north is dangerous.", "typed")
        await engine.synthesize("Hello.", None, voice="femalenord")
        assert len(asr_calls(log)) == 1
        assert json.loads((tmp_path / "speech.jsonl").read_text(encoding="utf-8").splitlines()[-1])["reference_text"] == "The road north is dangerous."
        assert engine.clips.save_auto_words("femalenord", ve_wav(), "Something else.") is False          # an automatic result never replaces typed words
        assert engine.clips.words_for("femalenord") == "The road north is dangerous."
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_a_changed_clip_is_transcribed_again(tmp_path, monkeypatch):
    engine, log = await ready_with_asr(tmp_path, monkeypatch)
    try:
        engine.clips.add("femalenord", ve_wav())
        await engine.synthesize("Hello.", None, voice="femalenord")
        monkeypatch.setenv("FAKE_ASR_TEXT", "A different clip says this.")
        engine.clips.add("femalenord", other_wav())                                   # replaced: the old automatic words belong to the old clip
        assert engine.clips.words_for("femalenord") == ""
        await engine.synthesize("Hello.", None, voice="femalenord")
        assert len(asr_calls(log)) == 2 and engine.clips.words_for("femalenord") == "A different clip says this."
    finally:
        await engine.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("knob", ["FAKE_ASR_FAIL", "FAKE_ASR_EMPTY"])
async def test_a_failed_or_empty_transcription_falls_back_to_the_plain_sentence_and_is_not_retried_at_every_line(tmp_path, monkeypatch, knob):
    engine, log = await ready_with_asr(tmp_path, monkeypatch, **{knob: "1"})
    try:
        engine.clips.add("femalenord", ve_wav())
        for _ in range(2):
            with pytest.raises(ve.VoiceEngineError) as e:
                await engine.synthesize("Hello.", None, voice="femalenord")
            assert e.value.message == ve.NEEDS_WORDS
        assert len(asr_calls(log)) == 2                                               # the graphics card, then the processor: once, not once per line
        row = next(r for r in engine.clips_rows() if r["voice"] == "femalenord")
        assert (row["hasWords"], row["wordsFailed"], row["canTranscribe"]) == (False, True, True)
        assert not (engine.clips_dir / "femalenord.txt").exists()
        engine.clips.set_words("femalenord", "Typed words.")                          # the typed box still works
        assert (await engine.synthesize("Hello.", None, voice="femalenord")).wav
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_a_failed_try_is_made_again_once_the_wait_is_over(tmp_path, monkeypatch):
    engine, log = await ready_with_asr(tmp_path, monkeypatch, FAKE_ASR_FAIL="1")
    try:
        engine.clips.add("femalenord", ve_wav())
        with pytest.raises(ve.VoiceEngineError):
            await engine.synthesize("Hello.", None, voice="femalenord")
        monkeypatch.delenv("FAKE_ASR_FAIL")
        monkeypatch.setattr(vc.ClipStore, "RETRY_AFTER_SECONDS", 0)
        assert (await engine.synthesize("Hello.", None, voice="femalenord")).wav
        assert engine.clips.words_info("femalenord")[1] == "auto"
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_without_the_words_model_the_voice_behaves_as_before(tmp_path, monkeypatch):
    engine, log = await ready_with_asr(tmp_path, monkeypatch)
    try:
        (engine.models_dir / engine.vmodel.companion.name).unlink()
        engine.clips.add("femalenord", ve_wav())
        assert engine.can_transcribe() is False
        with pytest.raises(ve.VoiceEngineError) as e:
            await engine.synthesize("Hello.", None, voice="femalenord")
        assert e.value.message == ve.NEEDS_WORDS and asr_calls(log) == []
        row = next(r for r in engine.clips_rows() if r["voice"] == "femalenord")
        assert row["canTranscribe"] is False and row["wordsFailed"] is False
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_higgs_and_chatterbox_never_start_a_transcription(tmp_path, monkeypatch):
    log = tmp_path / "asr.jsonl"
    monkeypatch.setenv("FAKE_ASR_LOG", str(log))
    engine, src, _ = make_engine(tmp_path)
    fake_models(engine, src)
    await install_voice(engine, src, "chatterbox")
    try:
        engine.clips.add("femalenord", ve_wav())
        await engine.synthesize("Hello.", None, voice="femalenord")
        assert asr_calls(log) == [] and not (engine.clips_dir / "femalenord.txt").exists()
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_the_words_model_is_downloaded_with_the_voice_and_counted_in_its_size(tmp_path, monkeypatch):
    engine, src, _ = make_engine(tmp_path)
    fake_models(engine, src)
    await engine.select_model("qwen3tts")
    comp = engine.vmodel.companion
    job = engine.start_install(FolderSource(src))
    assert job.total >= engine.model.size + comp.size
    for _ in range(600):
        if job.state != "running":
            break
        await asyncio.sleep(0.05)
    try:
        assert job.state == "done" and (engine.models_dir / comp.name).is_file() and engine.can_transcribe()
        assert engine.fit_check().need_disk_bytes >= comp.size
    finally:
        await engine.close()


def test_the_words_model_is_pinned_like_the_other_voice_files():
    q = ve.VOICE_MODELS["qwen3tts"]
    assert q.companion is ve.ASR_FILE and ve.VOICE_MODELS["higgs"].companion is None and ve.VOICE_MODELS["chatterbox"].companion is None
    assert (ve.ASR_FILE.name, ve.ASR_FILE.size) == ("qwen3-asr-0.6b-f16.gguf", 1_880_642_016)
    assert ve.ASR_FILE.sha256 == "5472337d26df8e58fdfabc3ae58a149fbb200578c576b4c660f2985c07da1736"
    assert ve.ASR_FILE.url.startswith("https://huggingface.co/audio-cpp/audio.cpp-gguf/resolve/e36610ac69b5262e914a52635324050bee8f1ad2/") and ve.ASR_FILE.url.endswith(ve.ASR_FILE.name)


@pytest.mark.parametrize("said,words", [
    ("language English<asr_text>The road north is dangerous.", "The road north is dangerous."),
    ("  Hello   there.\n", "Hello there."),
    ("language None<asr_text>", ""), ("language None", ""), ("", ""), ("   ", ""), ("...", ""), ("<asr_text>", ""),
])
def test_what_the_transcription_model_says_is_cleaned_and_an_empty_result_is_empty(said, words):
    assert ve.clean_transcript(said) == words


def test_the_clip_given_to_the_transcription_model_is_16_khz_mono():
    with wave.open(__import__("io").BytesIO(vc.asr_clip(ve_wav())), "rb") as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2) and abs(w.getnframes() / 16000 - 2.0) < 0.01


def test_an_automatic_words_file_names_its_clip_and_a_hand_edited_one_counts_as_typed(tmp_path):
    s = vc.ClipStore(lambda: tmp_path / "clips")
    s.add("femalenord", ve_wav())
    clip = s.current_clip("femalenord")
    assert s.save_auto_words("femalenord", clip, "Words made by the voice.") is True
    assert s.words_info("femalenord") == ("Words made by the voice.", "auto")
    (tmp_path / "clips" / "femalenord.txt").write_text("Words I typed in a text editor.", encoding="utf-8")        # the marker line is gone: it is the person's
    assert s.words_info("femalenord") == ("Words I typed in a text editor.", "typed")


@pytest.mark.asyncio
async def test_the_courier_carries_it_the_words_model_is_listed_with_the_voice_and_a_relayed_line_gets_its_words(tmp_path, monkeypatch):
    log = tmp_path / "asr.jsonl"
    speech = tmp_path / "speech.jsonl"
    for k, v in (("FAKE_NEEDS_TEXT", "1"), ("FAKE_ASR_LOG", str(log)), ("FAKE_LOG", str(speech))):
        monkeypatch.setenv(k, v)
    engine, src, _ = make_engine(tmp_path)
    fake_models(engine, src)
    await install_voice(engine, src, "qwen3tts")
    cv = CourierVoice(lambda: tmp_path / "voice", lambda: tmp_path / "downloads", logging.getLogger("t"), engine=engine)
    try:
        comp = engine.vmodel.companion
        need = cv.files_needed("qwen3tts")
        assert [f["name"] for f in need["files"]][-2:] == [engine.model.name, comp.name] and need["files"][-1]["role"] == "model" and need["files"][0]["role"] == "engine"
        assert comp.name in cv._specs()
        # a clip arrives over the Courier (as the main device sends it) with no words, then a line is relayed: the Courier's own voice works the words out
        import base64
        cv.clips_add("femalenord", "yours", base64.b64encode(ve_wav()).decode("ascii"))
        async with engine.open_speech("Hello.", None, voice="femalenord") as r:
            assert (await r.read())
        assert len(asr_calls(log)) == 1
        assert json.loads(speech.read_text(encoding="utf-8").splitlines()[-1])["reference_text"] == "Hello there, this is the clip."
        row = cv.clips_listing()["clips"][0]
        assert row["wordsFrom"] == "auto" and row["canTranscribe"] is True
        assert cv.clips_words("femalenord", "My own words.")["clip"]["wordsFrom"] == "typed"      # the Edit box reaches it too
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_uninstalling_one_voice_beside_another_takes_its_words_model_with_it(tmp_path, monkeypatch):
    engine, src, _ = make_engine(tmp_path)
    fake_models(engine, src)
    await install_voice(engine, src, "chatterbox")
    await install_voice(engine, src, "qwen3tts")
    try:
        comp = engine.models_dir / engine.vmodel.companion.name
        assert comp.is_file()
        await engine.uninstall(model_key="qwen3tts")
        assert not comp.exists() and not (engine.models_dir / "qwen3tts.gguf").exists() and (engine.models_dir / "chatterbox.gguf").is_file()
    finally:
        await engine.close()
