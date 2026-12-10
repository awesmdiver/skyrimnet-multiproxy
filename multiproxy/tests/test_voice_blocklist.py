"""SkyrimNet's voice blocklist (voice_blocklist.py): when its revision is new, everything made from SkyrimNet's clips is set aside. Stand-in folders only."""
import asyncio
import hashlib
import io
import json
import math
import struct
import wave

import pytest

import ready_voices
import voice_blocklist
from tests.test_voice_courier import PC, installed_rig, move_to, rig  # noqa: F401  (the Courier rig)
from tests.test_voice_enroll import KEY, enroll
from voice_clips import ClipStore
from voice_inworld_cloud import InworldVoice


def wav(freq=220.0, secs=3.0, rate=24000):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * freq * i / rate))) for i in range(int(secs * rate))))
    return out.getvalue()


def skyrimnet(tmp_path, revision):
    folder = tmp_path / "SkyrimNet"
    (folder / "voice_blocklist").mkdir(parents=True, exist_ok=True)
    (folder / "voice_blocklist" / "index.json").write_text(json.dumps({"schema": 1, "revision": revision, "packs": []}), encoding="utf-8")
    return str(folder)


def store(tmp_path):
    clips = ClipStore(lambda: tmp_path / "voice" / "clips")
    clips.enroll("blocked", wav(200), "old words")
    clips.keep_skyrimnet("mine", wav(210))
    clips.add("mine", wav(300), "my words")
    return clips


def watch(clips, folder):
    w = voice_blocklist.Watch(lambda: clips)
    w.folder_fn = lambda: folder
    clips.look = w.check
    return w


def replaced(clips):
    return sorted(p.name.split(".")[0] + p.suffix for p in clips.replaced_folder.iterdir())


def test_revision_read(tmp_path):
    assert voice_blocklist.read_revision(skyrimnet(tmp_path, 3)) == "3"
    assert voice_blocklist.read_revision(str(tmp_path / "nowhere")) == ""
    assert voice_blocklist.read_revision(None) == ""
    (tmp_path / "SkyrimNet" / "voice_blocklist" / "index.json").write_text("[1", encoding="utf-8")
    assert voice_blocklist.read_revision(str(tmp_path / "SkyrimNet")) == ""


def test_first_look_sets_skyrimnet_clips_aside_and_keeps_the_players(tmp_path):
    clips = store(tmp_path)
    w = watch(clips, skyrimnet(tmp_path, 3))
    after = []
    w.after.append(after.append)
    assert clips.resolve("blocked", None) is None                     # (the first use looks)
    assert after == [{"blocked", "mine"}]
    assert clips.audio("blocked", "skyrimnet") is None and clips.words_for("blocked") == ""
    assert [r["voice"] for r in clips.listing()] == ["mine"]
    assert clips.audio("mine", "yours") is not None and clips.words_for("mine") == "my words"
    assert replaced(clips) == ["blocked.txt", "blocked.wav", "mine.wav"]


def test_only_a_new_revision_sets_aside_again(tmp_path):
    clips = store(tmp_path)
    folder = skyrimnet(tmp_path, 3)
    w = watch(clips, folder)
    w.check(True)
    fallback = wav(400)
    assert clips.resolve("blocked", fallback) is not None             # what SkyrimNet sends now is learned
    w.check(True)
    assert clips.audio("blocked", "skyrimnet") == fallback
    skyrimnet(tmp_path, 4)
    w.check(True)
    assert clips.audio("blocked", "skyrimnet") is None


def test_unreadable_list_sets_aside_once_only(tmp_path):
    clips = store(tmp_path)
    w = watch(clips, str(tmp_path / "nowhere"))
    w.check(True)
    assert clips.audio("blocked", "skyrimnet") is None
    clips.keep_skyrimnet("blocked", wav(400))
    w.check(True)
    assert clips.audio("blocked", "skyrimnet") is not None
    assert w.current() == ""


def test_nothing_is_looked_at_until_the_folder_is_known(tmp_path):
    clips = store(tmp_path)
    w = voice_blocklist.Watch(lambda: clips)
    w.check(True)
    assert clips.audio("blocked", "skyrimnet") is not None and w.current() is None


def test_ready_copies_go_aside_and_cannot_come_back(tmp_path):
    copies = ready_voices.PreparedCopies(lambda: str(tmp_path / "ready-voices"))
    copies.save("blocked", wav(200), "old words")
    assert copies.set_aside(str(tmp_path / "replaced")) == 1
    assert copies.load("blocked") is None and copies.keys() == []
    assert len(list((tmp_path / "replaced").iterdir())) == 2


def test_inworld_copy_of_a_set_aside_clip_is_not_spoken_with(tmp_path):
    cloud = InworldVoice(lambda: "k", lambda: None, lambda: tmp_path / "inworld_voices.json", lambda m: None)
    mine = hashlib.sha256(b"my clip").hexdigest()
    cloud._put("blocked", {"sha": "abc", "voiceId": "ws__old"})
    cloud._put("mine", {"sha": mine, "voiceId": "ws__mine"})
    assert cloud.set_aside(lambda key: mine if key == "mine" else None) == 1
    assert cloud._copy_of("blocked", "abc") is None and cloud._copy_of("mine", mine) == "ws__mine"
    assert cloud._row("blocked") == {"voiceId": "ws__old", "setAside": True}          # (kept so that the next copy removes it from the account)

    async def nothing(*a, **k):
        return None

    async def refused(*a, **k):
        return None, "full"
    cloud._account_voice, cloud._make_copy = nothing, refused
    assert asyncio.run(cloud.voice_for("blocked", wav(), "")) != "ws__old"


class Courier:
    def __init__(self, old=False):
        self.sent, self.old = [], old
        self.online, self.client = True, self

    async def voice_post(self, what, body, timeout=30):
        if self.old:
            raise RuntimeError("404")
        self.sent.append((what, body["revision"]))
        return {}


class Remotes:
    def __init__(self, **devices):
        self.devices = devices

    def _courier(self, pc):
        return self.devices[pc]


def test_each_device_is_told_once_and_one_that_was_off_when_it_is_back():
    msi, old, now = Courier(), Courier(old=True), ["3"]
    msi.online = False
    devices = voice_blocklist.Devices(Remotes(msi=msi, old=old), lambda: now[0])

    async def run():
        assert await devices.tell("msi") is False and msi.sent == []
        msi.online = True
        assert await devices.tell("msi") and await devices.tell("msi")
        now[0] = "4"
        assert await devices.tell("msi")
        assert await devices.tell("old") is False
    asyncio.run(run())
    assert msi.sent == [("clips/blocklist", "3"), ("clips/blocklist", "4")]


def test_a_device_that_could_not_be_told_hands_no_skyrimnet_clip_back():
    from voice_remote import VoiceRemote
    import clips_cache

    class Old(Courier):
        label = "old"
        report = {}

        async def voice_get(self, what):
            if what == "clips":
                return {"clips": [{"voice": "blocked", "source": "skyrimnet", "hasSkyrimNet": True}, {"voice": "mine", "source": "yours", "hasSkyrimNet": True}]}
            return {"wavB64": "AAAA"}
    old = Old(old=True)
    remote = VoiceRemote.__new__(VoiceRemote)
    remote.remotes, remote.clips_cache = Remotes(old=old), clips_cache.RemoteClips()
    remote.blocklist = voice_blocklist.Devices(remote.remotes, lambda: "3")

    async def run():
        rows = await remote.clips_list("old", fresh=True)
        assert rows == [{"voice": "mine", "source": "yours", "hasSkyrimNet": False}]
        assert await remote.clips_audio("old", "blocked", "skyrimnet") is None
        assert await remote.clips_audio("old", "mine", "yours") is not None
    asyncio.run(run())


def test_registrations_are_forgotten_so_skyrimnet_sends_them_again(tmp_path):
    from voice_service import VoiceService

    class Engine:
        waiting_fn = None

        def status(self):
            return {}
    service = VoiceService(Engine(), lambda: tmp_path / "work", log=lambda m: None)
    service._save_enrolled({"blocked": {"title": "Blocked", "sha": "x"}})
    gone = []
    service.replaced_listeners.append(gone.append)
    service.set_aside_registrations({"kept_only"})
    assert service.enrolled() == {} and gone == ["blocked", "kept_only"]


@pytest.mark.asyncio
async def test_a_real_courier_is_told_before_its_next_line_and_skyrimnet_registers_again(rig, tmp_path):  # noqa: F811
    await installed_rig(rig)
    await move_to(rig, PC)
    folder = skyrimnet(tmp_path, 3)
    rig.handles.blocklist.folder_fn = lambda: folder
    sound = wav(220, 1.0, 16000)
    assert (await enroll(rig.client, audio=sound)).status_code == 200
    there = rig.c_engine.clips
    assert there.audio(KEY, "skyrimnet") == sound
    skyrimnet(tmp_path, 4)
    rig.handles.blocklist.check(True)
    assert rig.handles.service.enrolled() == {}
    assert there.audio(KEY, "skyrimnet") == sound, "nothing has been said to it yet"
    await rig.client.post("/v1/audio/speech", json={"model": "higgs", "input": "Hello there.", "voice": KEY})
    assert there.audio(KEY, "skyrimnet") is None, "told before the line"
    assert there.blocklist_state()["current"] == "4" and list(there.replaced_folder.glob(f"{KEY}.*.wav"))
    assert (await enroll(rig.client, audio=sound)).status_code == 200
    assert there.audio(KEY, "skyrimnet") == sound, "learned again from what SkyrimNet sends now"
