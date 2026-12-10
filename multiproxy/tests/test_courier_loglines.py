"""What the Courier's own log says about a voice setup, the graphics card, refusals and downloads (courier_loglines.py)."""
import asyncio
from types import SimpleNamespace

import pytest
from aiohttp import web

import courier as cr
import courier_loglines as cl
import voice_remote


class Log:
    def __init__(self):
        self.lines = []

    def info(self, m):
        self.lines.append(m)

    warning = error = info


FILES = [{"name": "audiocpp-win-cuda.zip", "size": 650_000_000, "have": False}, {"name": "breeze.gguf", "size": 2_100_000_000, "have": True}]


@pytest.mark.asyncio
async def test_a_setup_says_what_was_asked_and_when_nothing_follows():
    log = Log()
    s = cl.VoiceSetup(log, wait_s=0.05)
    s.asked("Breeze", "Faster", "gaming-pc", FILES, "win-cuda13.3", "v9", [], refused=False)
    assert log.lines == ["Voice setup asked: Breeze, Faster; the main device sends the files; engine v9, build win-cuda13.3",
                         "Voice setup file: audiocpp-win-cuda.zip (650 MB, needed)", "Voice setup file: breeze.gguf (2.1 GB, already here)"]
    await asyncio.sleep(0.15)
    assert len(log.lines) == 4 and "nothing has followed" in log.lines[-1], "said once, not again and again"


@pytest.mark.asyncio
async def test_arriving_files_or_an_install_request_are_not_nothing():
    log, got = Log(), [0]

    def progress():
        got[0] += 1          # bytes keep coming
        return got[0]
    s = cl.VoiceSetup(log, progress, wait_s=0.03)
    s.asked("Breeze", "", "gaming-pc", [], "", "v9", [], refused=False)
    await asyncio.sleep(0.12)
    s.install_asked()
    await asyncio.sleep(0.08)
    assert not any("nothing has followed" in x for x in log.lines)


def test_how_a_setup_ends_carries_its_reason_without_folders_or_keys():
    log = Log()
    s = cl.VoiceSetup(log)
    s.ended_by_main("Setup stopped · **Update** it: C:\\Users\\Someone\\x.zip key sk-abcdefghijklmnop\nforged line")
    s.ended_by_main("", cancelled=True)
    s.asked("Breeze", "", "that-pc", [], "", "v9", ["NVIDIA driver too old · Driver `500` is too old."], refused=True)
    text = "\n".join(log.lines)
    assert "Voice setup stopped by the main device: Setup stopped · Update it:" in text and "Voice setup cancelled on the main device" in text
    assert "Voice setup refused by this device: NVIDIA driver too old · Driver 500 is too old." in text
    assert "Someone" not in text and "sk-abcdefgh" not in text and "**" not in text and all("\n" not in x for x in log.lines)


@pytest.mark.asyncio
async def test_a_job_says_how_it_ended():
    log = Log()

    async def run(job, state, error=""):
        job.state, job.error = state, error
    for state, error in (("done", ""), ("error", "Install failed · The disk is full.")):
        job = SimpleNamespace(state="running", error="", reason="")
        job.task = asyncio.ensure_future(run(job, state, error))
        cl.watch_job(log, job, "Voice setup of Breeze")
        await job.task
        await asyncio.sleep(0)
    assert log.lines == ["Voice setup of Breeze finished", "Voice setup of Breeze failed: Install failed · The disk is full."]


def test_a_refusal_is_written_once_with_its_reason_and_a_relay_never_quotes_the_program():
    log, now = Log(), [1000.0]
    r = cl.Refusals(log, clock=lambda: now[0])
    cl.SAID.set("")
    upstream = web.json_response({"error": {"message": "could not parse: what the player said"}}, status=400)
    r.note("POST", "/v1/chat/completions", upstream)
    assert log.lines == ["Request refused: POST /v1/chat/completions (400): no reason given"]
    refused = web.json_response({"error": {"message": "Not enough disk space · Needs 3 GB."}}, status=507)
    for _ in range(5):
        r.note("POST", "/courier/v1/transfers", refused)
    assert log.lines[1:] == ["Request refused: POST /courier/v1/transfers (507): Not enough disk space · Needs 3 GB."]
    now[0] += cl.REPEAT_QUIET_S + 1
    r.note("POST", "/courier/v1/transfers", refused)
    r.note("GET", "/courier/v1/report", web.json_response({}))
    assert len(log.lines) == 3, "again after ten minutes, and a good answer is never written"


def test_graphics_is_written_at_start_and_only_when_the_reading_changes():
    log, now, engine = Log(), [0.0], [{"kind": "cuda-12.4", "build": "b12977"}]
    g = cl.Graphics(log, lambda: engine[0], clock=lambda: now[0])
    card = {"name": "NVIDIA GeForce RTX 3060", "memory_total_mb": 12288, "vendor": "nvidia", "driver": "560.94", "cuda": "12.6", "memory_used_mb": 1}
    g.note([card], "windows")
    g.note([{**card, "memory_used_mb": 9000}], "windows")          # use goes up and down all the time: not a change
    assert len(log.lines) == 1
    assert "RTX 3060, 12 GB, driver 560.94, CUDA 12.6, Windows; engine build" in log.lines[0] and log.lines[0].endswith("llama.cpp installed: b12977 (cuda-12.4)")
    lost = {**card, "driver": None, "cuda": "13.5"}
    g.note([lost], "windows")
    assert len(log.lines) == 2 and log.lines[1].startswith("Graphics reading changed. ") and "driver unknown, CUDA 13.5" in log.lines[1]
    for _ in range(4):          # flickering between two readings is not written each time
        g.note([card], "windows")
        g.note([lost], "windows")
    assert len(log.lines) <= 3


def test_the_log_file_never_holds_the_pairing_code_or_a_key(tmp_path):
    log = cr.setup_logging(tmp_path, console=False)
    code, token, key = "HJK-234", "zzzzzzzzzzzzzzzzzzzz", "sk-standinstandin123456"
    try:
        why = f"the code {code}, Bearer {token} and {key}"
        s = cl.VoiceSetup(log)
        s.ended_by_main(why)
        s.refused(why)
        cl.SAID.set("")
        cl.Refusals(log).note("POST", "/courier/v1/voice/install", web.json_response({"error": {"message": why}}, status=409))
        for h in log.handlers:
            h.flush()
        text = cr.courier_log_path(tmp_path).read_text(encoding="utf-8")
        assert text.count("\n") == 3 and "Voice setup stopped by the main device" in text and "Request refused" in text
        assert not any(x in text for x in (code, token, key))
    finally:
        for h in list(log.handlers):
            log.removeHandler(h)
            h.close()


@pytest.mark.asyncio
async def test_the_main_device_tells_a_courier_why_it_stopped_a_setup():
    sent = []

    class Client:
        async def voice_get(self, what):
            sent.append(what)
            return {"fit": {"verdict": "refuse", "reasons": ["No room on this device."]}, "files": []}

        async def voice_post(self, action, body=None, timeout=60):
            sent.append((action, body["reason"], body["cancelled"]))
            raise OSError("an older Courier has no such request")

    remote = voice_remote.VoiceRemote.__new__(voice_remote.VoiceRemote)
    remote.log = lambda m: None

    async def refresh(r):
        return None
    remote._refresh = refresh
    r = SimpleNamespace(client=Client(), id="den", label="Den")
    job = voice_remote.RemoteInstall("den", "gaming-pc", voice_remote.DEFAULT_VOICE_MODEL)
    await remote._run(r, job)
    assert job.state == "error"
    assert sent == [f"fit?model={job.model}&setup=gaming-pc", ("setup-end", "No room on den.", False)]
