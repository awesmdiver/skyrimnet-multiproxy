"""The voice engine moved (2026-11-30) and the Courier with it (build 31): a second PC whose Courier still lists the old engine files, then the same PC after Update Courier.

Stand-ins only: a real Courier on 127.0.0.1 with a fake engine behind it (tests/test_voice_courier.py's rig). "The old Courier" is the rig's own engine list while the main
device has moved to another one; "the update" is a new engine manager over the SAME voice folder with the new list, which is what swapping the program files amounts to
(the update helper itself is proved in test_courier_updater.py).
"""
import io
import zipfile
from dataclasses import replace

import pytest

import courier as cr
import courier_update_sender as cus
import voice_courier
import voice_engine as ve
from tests.test_courier_update_sender import FakeRemote, FakeRemotes, package, sender  # noqa: F401  (`package` is a fixture)
from tests.test_voice_courier import PC, install, log, move_to, rig, speak, until  # noqa: F401  (`rig` is a fixture)
from tests.test_voice_steps import needs_node, run
from tests.test_voice_takes import breeze_card
from tests.voice_helpers import fake_launcher, good_hardware, make_release, sha

pytestmark = pytest.mark.asyncio
OLD_VERSION = "v0.9.6"
REFUSED = f"Courier version mismatch · Update MultiProxy Courier on `{PC}` with the newest download, then try again."
NEEDS_UPDATE = f"Courier needs update · Update Courier on `{PC}` before setting up this voice. Press Update Courier in Overview, then try again."


async def test_a_second_pc_on_build_30_is_offered_this_build_and_one_already_on_it_is_not(package):
    assert cr.COURIER_BUILD >= 31
    old, current = FakeRemote("MSI", build=30), FakeRemote("Kitchen", build=cr.COURIER_BUILD + 1)          # (`package` holds the build after this one)
    s = sender(FakeRemotes(old, current), package)
    assert [r.id for r in s.eligible()] == ["MSI"]
    assert s.status()["devices"]["MSI"]["build"] == 30 and cus.version_of(s.package().build) == f"1.{cr.COURIER_BUILD + 1}"


async def test_update_courier_is_named_only_when_it_is_offered_and_would_fix_it(package, tmp_path, monkeypatch):
    s = sender(FakeRemotes(), package)
    assert s.fixes_older(FakeRemote("MSI", build=cr.COURIER_BUILD)) is True
    assert s.fixes_older(FakeRemote("MSI", build=cr.COURIER_BUILD + 1)) is False, "already on the carried build"
    assert s.fixes_older(FakeRemote("MSI", build=cr.COURIER_BUILD + 2)) is False, "newer"
    assert s.fixes_older(FakeRemote("MSI", build=None)) is False, "no build number: can't tell"
    assert s.fixes_older(FakeRemote("MSI", update=False)) is False, "it cannot update itself"
    assert s.fixes_older(FakeRemote("MSI", online=False)) is False, "no button for a device that is not answering"
    no_file = sender(FakeRemotes(), tmp_path / "not-there.zip")
    assert no_file.fixes_older(FakeRemote("MSI")) is False, "no update file, so no button"
    monkeypatch.setattr(cus, "program_courier_build", lambda: cr.COURIER_BUILD + 2)
    assert s.fixes_older(FakeRemote("MSI")) is False, "the carried update is behind this program's own Courier"
    monkeypatch.setattr(cus, "program_courier_build", lambda: None)
    assert s.fixes_older(FakeRemote("MSI")) is False, "this program's own build can't be read"


async def test_this_programs_courier_build_is_read_from_the_code(tmp_path):
    assert cus.program_courier_build() == cr.COURIER_BUILD
    assert cus.program_courier_build(tmp_path / "courier.py") is None


async def test_the_program_hands_the_voice_the_update_courier_answer():
    import multiproxy
    assert multiproxy.voice_handles.remote.update_fixes == multiproxy.update_sender.fixes_older


async def working_voice_on_the_old_engine(rig):
    job, _ = await install(rig)
    assert job["state"] == "done", job
    assert await until(lambda: rig.c_engine.state == "ready")
    rig.c_engine._write_state(engine=OLD_VERSION)          # (what a voice set up before the move has on record)
    rig.courier.voice.invalidate()
    await move_to(rig, PC)
    assert await until(lambda: ((rig.remote.report or {}).get("voice") or {}).get("ready"), 10)


def move_the_main_device(rig):
    """The main device now has the new engine release: other bytes, so another size and checksum."""
    builds, _ = make_release(rig.tmp / "new-release", model_bytes=b"fake model " * 1000, backend="cuda")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(f"bin/{ve.ENGINE_EXE}", b"not a real program, the newer one")
    data = buf.getvalue()
    spec = ve.FileSpec("engine-fake-new.zip", "http://unused.invalid/engine-fake-new.zip", len(data), sha(data))
    (rig.src / spec.name).write_bytes(data)
    new = {"fake": replace(builds["fake"], files=(spec,))}
    rig.g_engine.builds = new
    return new


async def update_the_courier(rig, builds):
    """The program files are swapped and the Courier starts again: a new engine manager with the new list, over the same voice folder and kept downloads."""
    old = rig.c_engine
    await old.close()
    engine = ve.VoiceEngine(lambda: rig.tmp / "c" / "voice", old.store, builds=builds, model=old.model, launcher=fake_launcher, hardware_fn=good_hardware,
                            port_range=(28950, 28999))
    rig.courier.voice = voice_courier.CourierVoice(lambda: rig.tmp / "c" / "voice", lambda: rig.tmp / "c" / "downloads", log, engine=engine,
                                                   changed=rig.courier.signal_change)
    rig.c_engine = engine
    return engine


async def heard(rig, line):
    audio, sse = await speak(rig.client, line)
    return bool(audio) and audio[:4] == b"RIFF"


async def engine_check(rig):
    rig.courier.voice.invalidate()          # (the Courier keeps its voice status for a few seconds; a test asks again sooner than a player can)
    r = await rig.client.get(f"/config/voice/engine-check?pc={PC}")
    assert r.status_code == 200, r.text
    return r.json()


# What the Courier says about itself (its build, whether it can take an update) -> may the lines send the player to Update Courier, and what a refused setup says.
# The carried update is one build after this program's.
NEWER = "MultiProxy needs update · MultiProxy on your main device needs to be updated."
SAME = f"Voice files don't match · `{PC}`'s Courier is up to date. Press **Get log** and send the file."
COURIERS = {
    "older": (cr.COURIER_BUILD, True, True, NEEDS_UPDATE),
    "newer": (cr.COURIER_BUILD + 2, True, False, NEWER),
    "same as the carried update": (cr.COURIER_BUILD + 1, True, False, NEWER),
    "no build number": (None, True, False, REFUSED),
    "cannot update itself": (cr.COURIER_BUILD - 1, False, False, REFUSED),
    "already on this program's build": (cr.COURIER_BUILD, False, False, SAME),
}


def as_courier(rig, package, monkeypatch, which):
    """The real rig's Courier reports as `which`, and the main device has the real Update Courier sender (`package`: a signed update one build after this program's)."""
    build, can, fixes, _ = COURIERS[which]
    s = sender(rig.remotes, package)
    rig.handles.remote.update_fixes, rig.handles.remote.update_facts = s.fixes_older, s.facts
    apply = rig.remotes._apply_report

    def reported(r, rep):
        courier = {k: v for k, v in (rep.get("courier") or {}).items() if k != "build"}
        if build is not None:
            courier["build"] = build
        apply(r, {**rep, "courier": courier, "capabilities": {**(rep.get("capabilities") or {}), "update": can}})

    monkeypatch.setattr(rig.remotes, "_apply_report", reported)
    reported(rig.remote, rig.remote.report)
    return fixes


@pytest.mark.parametrize("which", list(COURIERS))
async def test_before_the_update_the_voice_still_speaks_setting_up_is_refused_and_the_check_says_what_will_fix_it(rig, package, monkeypatch, which):
    await working_voice_on_the_old_engine(rig)
    move_the_main_device(rig)
    assert await heard(rig, "Still here."), "a voice already set up keeps working"
    fixes = as_courier(rig, package, monkeypatch, which)
    d = await engine_check(rig)
    line = COURIERS[which][3]
    extra = {} if line in (NEEDS_UPDATE, REFUSED) else {"courierSays": line}
    assert d == {"installed": OLD_VERSION, "newest": ve.ENGINE_VERSION, "upToDate": False, "courierOld": True, "courierFix": fixes, **extra}
    job, _ = await install(rig)
    assert job["state"] == "error" and job["error"] == line
    assert "copying" not in [s for s, _ in rig.handles.remote.jobs[PC].trail], "refused before anything is downloaded or copied"
    assert rig.c_engine.installed() and await heard(rig, "And after the refusal.")


async def test_after_the_update_the_same_voice_still_speaks_and_the_new_engine_can_be_set_up(rig):
    await working_voice_on_the_old_engine(rig)
    new = move_the_main_device(rig)
    folder = rig.tmp / "c" / "voice"
    before = {p.relative_to(folder).as_posix(): p.stat().st_size for p in folder.rglob("*") if p.is_file() and p.parent.name in ("models", "bin")}
    engine = await update_the_courier(rig, new)
    assert engine.installed() and engine._read_state()["engine"] == OLD_VERSION, "the voice set up before is still installed, on the engine it had"
    assert {p.relative_to(folder).as_posix(): p.stat().st_size for p in folder.rglob("*") if p.is_file() and p.parent.name in ("models", "bin")} == before
    await rig.client.post("/config/voice/pc/start", json={"id": PC})
    assert await until(lambda: engine.state == "ready")
    await rig.handles.remote._refresh(rig.remote)
    assert await heard(rig, "Same voice, newer Courier.")
    assert await engine_check(rig) == {"installed": OLD_VERSION, "newest": ve.ENGINE_VERSION, "upToDate": False, "courierOld": False, "courierFix": False}
    assert (await rig.client.post("/config/voice/pc/uninstall", json={"id": PC})).status_code == 200
    job, _ = await install(rig)
    assert job["state"] == "done", job
    assert await until(lambda: engine.state == "ready")
    assert engine.find_exe().read_bytes() == b"not a real program, the newer one"
    assert await engine_check(rig) == {"installed": ve.ENGINE_VERSION, "newest": ve.ENGINE_VERSION, "upToDate": True, "courierOld": False, "courierFix": False}
    assert await heard(rig, "On the new engine.")


async def test_the_check_is_about_the_other_device_not_this_one(rig):
    await working_voice_on_the_old_engine(rig)
    assert (await rig.client.get("/config/voice/engine-check")).json()["installed"] is None, "this device has no voice"
    assert (await engine_check(rig))["installed"] == OLD_VERSION, "the other one does"


async def test_a_device_that_does_not_answer_is_an_error_not_an_answer_about_this_one(rig):
    await rig.courier.stop()
    r = await rig.client.get(f"/config/voice/engine-check?pc={PC}")
    assert r.status_code >= 400 and "installed" not in r.json()


@needs_node
@pytest.mark.parametrize("key,answer,said", [
    ("msi", "{upToDate: true, installed: 'v9', newest: 'v9'}", "You have the newest engine MultiProxy has been tested with (v9)."),
    ("msi", "{upToDate: false, installed: 'v8', newest: 'v9', courierOld: true, courierFix: true}",
     "Courier needs update · Update Courier on `MSI` before getting engine `v9`. Press **Update Courier** in **Overview**, then try again."),
    ("msi", "{upToDate: false, installed: 'v8', newest: 'v9', courierOld: true, courierFix: false}",
     "Courier version mismatch · Update MultiProxy Courier on `MSI` with the newest download, then try again."),
    ("msi", "{upToDate: false, installed: 'v8', newest: 'v9', courierOld: false}", "A newer engine (v9) is ready. Uninstall and install again to update."),
    ("msi", "{upToDate: false, installed: null, newest: 'v9'}", "Voice not installed · This voice isn't installed on `MSI` yet."),
    ("this", "{upToDate: false, installed: null, newest: 'v9'}", "Voice not installed · This voice isn't installed on this device yet."),
])
def test_check_for_an_update_asks_about_the_device_on_the_card(key, answer, said):
    ov = breeze_card()
    ov["location"] = key
    if key != "this":
        ov["pcs"] = [{"id": "msi", "name": "MSI", "online": True, "hasVoice": True, "voice": {"installed": True, "model": "breeze", "state": "stopped"}}]
    got = run(ov, f"""const asked = []; global.fetch = async u => {{ asked.push(u); return {{ ok: true, json: async () => ({answer}) }}; }};
        const menu = vcMenuHtml('{key}', vcInfo('{key}'));
        await vcCheckEngine('{key}'); posts.push([asked, vcNote, menu])""")
    asked, note, menu = got["posts"][-1]
    assert asked == ["/config/voice/engine-check" + ("" if key == "this" else "?pc=msi")] and note == {key: said}
    assert f"onclick=\"vcCheckEngine('{key}')\"" in menu


@needs_node
def test_a_check_that_fails_says_so():
    got = run(breeze_card(), "global.fetch = async () => ({ ok: false, json: async () => ({ detail: 'x' }) }); await vcCheckEngine('this'); posts.push(vcNote)")
    assert got["posts"][-1] == {"this": "Couldn't check right now · Try checking again later."}
