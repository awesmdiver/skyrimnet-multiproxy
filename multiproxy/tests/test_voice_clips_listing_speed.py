"""The voice clips list is quick on a device with many voices (Courier 35, 2026-12-03).

Before: making the list cost the square of the number of voices (for each voice both clip folders were listed again, and each kept clip read, cleaned and
checksummed again): 3.5 s for 400 stand-in voices on a fast disk, 8 to 11 s on the voice device. Now each folder is listed once and what the list needs of a
clip file is remembered by path, size and modified time. The rows must be exactly the same as the old code's, on the same stand-in folder.
"""
import io
import os
import time
import wave

import voice_clips as vc

VOICES = 400


def wav(rate=16000, seconds=0.2, tone=1):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes([tone % 256, 0]) * int(rate * seconds))
    return buf.getvalue()


def old_listing(s: vc.ClipStore) -> list:
    """ClipStore.listing as it was in Courier 34 (word for word), kept here to compare against."""
    yours, kept = s._yours(), s._kept()
    out = []
    for key in sorted(set(yours) | set(kept)):
        words, words_from = s.words_info(key)
        row = {"voice": key, "source": "skyrimnet", "hasWords": bool(words), "words": words, "wordsFrom": words_from, "wordsFailed": not words and s.words_failed(key), "file": None, "seconds": None, "supported": True, "hasSkyrimNet": key in kept, "skyrimnetSeconds": None}
        if key in kept:
            try:
                row["skyrimnetSeconds"] = vc.seconds_of(kept[key].read_bytes())
            except OSError:
                pass
            row["seconds"] = row["skyrimnetSeconds"]
        if key in yours:
            prepared, seconds = s._check(yours[key])
            row.update(source="yours", file=yours[key].name, supported=prepared is not None, seconds=seconds)
            if prepared is None:
                row["seconds"] = None
        out.append(row)
    return out


def stand_in(root):
    """A clips folder like a long-played save: VOICES kept SkyrimNet clips (16 kHz, so each is cleaned; some already plain 24 kHz), some of the player's own clips
    (one in a format that can't be used), typed words, automatic words made for the cleaned clip, for the clip as kept, and stale ones, a words file in capitals."""
    folder, kept = root / "clips", root / "clips" / "from-skyrimnet"
    kept.mkdir(parents=True)
    for i in range(VOICES):
        key = f"voice{i:03d}"
        (kept / f"{key}.wav").write_bytes(wav(24000 if i % 5 == 0 else 16000, 0.2 + (i % 7) * 0.05, tone=i))
    for i in range(0, VOICES, 25):
        (folder / f"Voice{i:03d}.WAV").write_bytes(wav(22050, 0.3, tone=i + 1))          # the player's own clip
    (folder / "voice001.mp3").write_bytes(b"ID3" + b"\0" * 200)                        # one the engine can't use
    (folder / "mine_only.wav").write_bytes(wav(24000, 0.25))                             # a voice SkyrimNet never sent
    (folder / "voice050.txt").write_text("Typed words win.", encoding="utf-8")
    (kept / "voice051.txt").write_text("   typed   beside the kept clip ", encoding="utf-8")
    (folder / "VOICE052.TXT").write_text("Capital letters in the name.", encoding="utf-8")
    s = vc.ClipStore(lambda: folder)
    for i in range(60, 120):
        key = f"voice{i:03d}"
        clip = s.current_clip(key) if i % 3 else (kept / f"{key}.wav").read_bytes()            # cleaned, or as kept (the very first line)
        made_for = s.clip_hash(clip) if i % 4 else "0" * 64                                      # every 4th is stale
        (kept / f"{key}.txt").write_text(f"{s.AUTO_MARK}{made_for}\nauto words {i}\n", encoding="utf-8")
    (kept / "voice075.txt").write_text(f"{s.AUTO_MARK}{s.clip_hash(s.current_clip('voice075'))}\n\n", encoding="utf-8")       # automatic but empty
    return folder


def fresh(folder, failed=()):
    s = vc.ClipStore(lambda: folder)
    for key in failed:
        s.note_words_failed(key, s.current_clip(key))
    return s


def timed(fn):
    t0 = time.perf_counter()
    out = fn()
    return out, time.perf_counter() - t0


def test_the_list_is_the_same_as_before_and_quicker(tmp_path):
    folder = stand_in(tmp_path)
    failed = ("voice130", "voice131", "voice050")
    new_store, old_store = fresh(folder, failed), fresh(folder, failed)
    old_rows, old_s = timed(lambda: old_listing(old_store))
    new_rows, new_s = timed(new_store.listing)
    again_rows, again_s = timed(new_store.listing)
    print(f"\n{VOICES} stand-in voices: old {old_s:.2f} s; new {new_s:.2f} s the first time, {again_s:.3f} s after that")
    assert len(old_rows) == VOICES + 1
    assert new_rows == old_rows, "the same rows, field for field"
    assert again_rows == old_rows
    assert {r["voice"] for r in old_rows if r["wordsFailed"]} == {"voice130", "voice131"}
    assert sum(r["wordsFrom"] == "auto" for r in old_rows) > 30 and sum(r["wordsFrom"] == "typed" for r in old_rows) == 3
    assert new_s < old_s and again_s < old_s / 5


def test_a_changed_file_is_read_again(tmp_path):
    folder = stand_in(tmp_path)
    s = fresh(folder)
    s.listing()
    kept = folder / "from-skyrimnet"
    (kept / "voice200.wav").write_bytes(wav(16000, 0.9, tone=9))                     # a new clip for a voice (a new size)
    os.utime(kept / "voice200.wav", ns=(1, 1))
    (kept / "voice201.txt").write_text(f"{s.AUTO_MARK}{s.clip_hash(s.current_clip('voice201'))}\nnew words\n", encoding="utf-8")
    (folder / "voice001.mp3").unlink()
    (folder / "Voice001.wav").write_bytes(wav(24000, 0.4))
    assert s.listing() == old_listing(fresh(folder))
