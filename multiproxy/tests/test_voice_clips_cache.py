"""The Voice tab and the Quick Test tab no longer wait for the clips list on every refresh (clips_cache.py).

Before: each refresh asked the voice device for its whole clips list, 8 to 11 s on a device with a few hundred voices (5.0.0-test28), and Quick Test waited for it
before every spoken line. Now the last list is answered at once and brought up to date in the background; a changed clip set shows on the next refreshes."""
import asyncio
import io
import time
import types
import wave

import pytest

import clips_cache
import voice_clips
import voice_remote


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class SlowDevice:
    """A stand-in voice device that takes `delay` seconds to send its clips list."""

    def __init__(self, delay=0.4):
        self.delay, self.asked, self.clips, self.fail = delay, 0, ["serana"], None

    async def list(self):
        self.asked += 1
        await asyncio.sleep(self.delay)
        if self.fail:
            raise self.fail
        return [{"voice": v} for v in self.clips]


async def timed(coro):
    t = time.perf_counter()
    out = await coro
    return out, time.perf_counter() - t


@pytest.mark.asyncio
async def test_a_slow_device_is_waited_for_once_and_a_new_clip_shows_on_the_next_refreshes():
    clock, dev = Clock(), SlowDevice()
    cache = clips_cache.RemoteClips(clock=clock)
    rows, took = await timed(cache.get(("msi", "breeze"), dev.list))
    assert [r["voice"] for r in rows] == ["serana"] and took >= 0.35, "the very first list is waited for"
    rows, took = await timed(cache.get(("msi", "breeze"), dev.list))
    assert took < 0.05 and dev.asked == 1, "a refresh right after does not ask again"

    dev.clips.append("galmar")                       # the device keeps a new SkyrimNet clip during play
    clock.t += clips_cache.FRESH_SECONDS + 1
    rows, took = await timed(cache.get(("msi", "breeze"), dev.list))
    assert took < 0.05 and [r["voice"] for r in rows] == ["serana"], "the next refresh never waits on the device again"
    await asyncio.sleep(dev.delay + 0.2)              # (the background question lands)
    rows, took = await timed(cache.get(("msi", "breeze"), dev.list))
    assert took < 0.05 and [r["voice"] for r in rows] == ["serana", "galmar"], "the changed clip set shows on the refresh after"


@pytest.mark.asyncio
async def test_two_refreshes_at_once_share_one_question():
    dev = SlowDevice()
    cache = clips_cache.RemoteClips(clock=Clock())
    a, b = await asyncio.gather(cache.get("msi", dev.list), cache.get("msi", dev.list))
    assert a == b and dev.asked == 1


@pytest.mark.asyncio
async def test_a_clip_changed_from_here_is_never_hidden_by_an_older_answer():
    dev = SlowDevice(delay=0.2)
    cache = clips_cache.RemoteClips(clock=Clock())
    early = asyncio.ensure_future(cache.get(("msi", "breeze"), dev.list))
    await asyncio.sleep(0.05)
    dev.clips.append("serana2")
    cache.forget("MSI")                              # (a clip was added on that device while the old question was still out)
    await early
    rows = await cache.get(("msi", "breeze"), dev.list)
    assert [r["voice"] for r in rows] == ["serana", "serana2"] and dev.asked == 2


@pytest.mark.asyncio
async def test_a_device_that_stops_answering_shows_its_error_on_the_next_refresh():
    clock, dev = Clock(), SlowDevice(delay=0.05)
    cache = clips_cache.RemoteClips(clock=clock)
    await cache.get("msi", dev.list)
    dev.fail = RuntimeError("MSI didn't answer.")
    clock.t += clips_cache.FRESH_SECONDS + 1
    await cache.get("msi", dev.list)                 # (the old list; the background question fails)
    await asyncio.sleep(0.2)
    with pytest.raises(RuntimeError):
        await cache.get("msi", dev.list)


@pytest.mark.asyncio
async def test_adding_removing_or_typing_words_on_a_device_forgets_its_list():
    seen = []

    async def voice_post(path, body, timeout=60):
        seen.append(path)
        return {"clip": {}}
    r = types.SimpleNamespace(label="MSI", client=types.SimpleNamespace(voice_post=voice_post), online=True, report={})
    vr = object.__new__(voice_remote.VoiceRemote)
    vr.remotes = types.SimpleNamespace(_courier=lambda pc: r)
    vr.clips_cache = clips_cache.RemoteClips(clock=Clock())
    for call in (lambda: vr.clips_add("MSI", "serana", b"x"), lambda: vr.clips_words("MSI", "serana", "hi"), lambda: vr.clips_remove("MSI", "serana")):
        vr.clips_cache._rows[("msi", "breeze")] = ([{"voice": "old"}], 0.0)
        await call()
        assert ("msi", "breeze") not in vr.clips_cache._rows
    assert seen == ["clips/add", "clips/words", "clips/remove"]


def _wav(seconds=1.0):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(b"\x01\x00" * int(16000 * seconds))
    return buf.getvalue()


def test_this_devices_list_is_made_again_only_when_a_clip_file_changes(tmp_path):
    folder = tmp_path / "clips"
    (folder / "from-skyrimnet").mkdir(parents=True)
    (folder / "from-skyrimnet" / "serana.wav").write_bytes(_wav())
    store = voice_clips.ClipStore(lambda: folder)
    made = []
    real = store.listing
    store.listing = lambda: (made.append(1), real())[1]
    engine = types.SimpleNamespace(clips=store, model_key="breeze", can_transcribe=lambda: False)
    clips_cache.forget_local()
    assert [r["voice"] for r in clips_cache.local_rows(engine)] == ["serana"]
    assert [r["voice"] for r in clips_cache.local_rows(engine)] == ["serana"] and len(made) == 1, "nothing changed: not made again"
    (folder / "galmar.wav").write_bytes(_wav(2.0))
    assert [r["voice"] for r in clips_cache.local_rows(engine)] == ["galmar", "serana"] and len(made) == 2, "a new clip shows on the next refresh"
    assert all("canTranscribe" in r for r in clips_cache.local_rows(engine))
