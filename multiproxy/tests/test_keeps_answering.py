"""A dropped connection never closes a listening port, and a busy drive never holds the server (2026-12-09: both happened on port 8000 while big models loaded)."""
import asyncio
import json
import logging
import sys
import threading
import time

import pytest
from aiohttp import ClientSession, web

import disk_reads
import listener_guard
from tests.voice_helpers import make_engine
from voice_downloads import DownloadStore

only_windows = pytest.mark.skipif(sys.platform != "win32", reason="the listener that closes itself is Windows' own")


def fail_next_accepts(monkeypatch, times: int):
    """The real thing: the accept completes with 'the network name is no longer available' (WinError 64), `times` times."""
    import _overlapped
    from asyncio import windows_events
    register = windows_events.IocpProactor._register
    left = {"n": times}

    def failing(self, ov, obj, callback):
        if left["n"] and callback.__name__ == "finish_accept":
            left["n"] -= 1

            def gave_up(trans, key, ov):
                raise OSError(22, "The specified network name is no longer available", None, 64)
            return register(self, ov, obj, gave_up)
        return register(self, ov, obj, callback)
    monkeypatch.setattr(windows_events.IocpProactor, "_register", failing)
    return left


async def serve():
    app = web.Application()

    async def ok(request):
        return web.Response(text="here")
    app.router.add_get("/", ok)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    return runner, site._server.sockets[0].getsockname()[1]


async def ask(port: int) -> str:
    async with ClientSession() as s:
        async with s.get(f"http://127.0.0.1:{port}/", headers={"Connection": "close"}) as r:
            return await r.text()


@only_windows
def test_a_failed_accept_leaves_the_port_open_and_says_one_line(monkeypatch, caplog):
    listener_guard.install(logging.getLogger("guard-test"))

    async def run():
        reported = []
        asyncio.get_running_loop().set_exception_handler(lambda loop, c: reported.append(c["message"]))
        left = fail_next_accepts(monkeypatch, 3)
        runner, port = await serve()
        try:
            # (each failed accept takes one waiting caller with it: ask until one is answered)
            for _ in range(8):
                try:
                    assert await asyncio.wait_for(ask(port), 3) == "here"
                    if not left["n"]:
                        break
                except (OSError, asyncio.TimeoutError):
                    pass
            assert left["n"] == 0 and await asyncio.wait_for(ask(port), 3) == "here"
        finally:
            await runner.cleanup()
        return reported
    with caplog.at_level(logging.WARNING, "guard-test"):
        reported = asyncio.run(run())
    lines = [m for m in caplog.messages if "still listening" in m]
    assert len(lines) == 1 and "was dropped before it could be answered" in lines[0]
    assert "Accept failed on a socket" not in reported


class SlowStore(DownloadStore):
    delay = 0.0

    def _index_path(self):
        time.sleep(self.delay)
        return super()._index_path()


def test_a_status_read_on_a_busy_drive_gives_the_last_answer_without_waiting(tmp_path):
    (tmp_path / "index.json").write_text(json.dumps({"a": {"sha256": "1"}}), encoding="utf-8")
    (tmp_path / "a").write_bytes(b"123")
    store = SlowStore(lambda: tmp_path)
    with disk_reads.status():
        assert store.listing()["totalBytes"] == 3
    store.delay = 2.0
    began = time.monotonic()
    with disk_reads.status():
        for _ in range(5):
            assert store.listing()["totalBytes"] == 3
    assert time.monotonic() - began < 1.0
    store.delay = 0.0
    assert store.listing()["totalBytes"] == 3          # outside a status read: the disk itself


def test_a_quick_drive_is_always_read_fresh_and_actions_never_see_an_old_answer(tmp_path):
    engine, _, _ = make_engine(tmp_path)
    with disk_reads.status():
        assert engine._read_state() == {}
    engine._write_state(active="x")
    with disk_reads.status():
        assert engine._read_state() == {"active": "x"}


def test_the_voice_status_does_not_read_the_download_list_on_the_calling_thread(tmp_path, monkeypatch):
    engine, _, _ = make_engine(tmp_path)
    readers = []
    real = json.load
    monkeypatch.setattr(json, "load", lambda f, *a, **k: (readers.append(threading.current_thread().name), real(f, *a, **k))[1])
    (tmp_path / "downloads").mkdir()
    (tmp_path / "downloads" / "index.json").write_text("{}", encoding="utf-8")
    engine.status()
    assert readers and all(n.startswith("disk-read") for n in readers)


@only_windows
def test_the_tray_lock_keeps_listening_after_a_failed_accept():
    import multiproxy_tray
    lock = multiproxy_tray.SingleInstance(port=29391)
    assert lock.acquire()
    real, opened = lock._sock, threading.Event()

    class Once:
        failed = False

        def accept(self):
            if not Once.failed:
                Once.failed = True
                raise OSError(10054, "reset")
            return real.accept()

        def __getattr__(self, name):
            return getattr(real, name)
    lock._sock = Once()
    try:
        lock.serve(opened.set)
        assert multiproxy_tray.SingleInstance(port=29391).tell_existing(b"open")
        assert opened.wait(5) and Once.failed
    finally:
        lock.release()
