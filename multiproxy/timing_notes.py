"""Timing notes (2026-12-07): when do we first learn someone is talking or fighting. TEST BUILDS ONLY (`enabled(version)`): a release writes nothing and has no route.

One JSON line per signal, stamped with this PC's time to the millisecond, in `timing-notes.log` in the logs folder:
  src "probe"    what the test plugin (skyrim-probe/) posted to POST /local/skyrim/activity (local_channel.py): `kind`, `on`, `n`, `name` (a menu or event), `who`, `id`, `age`
  src "mod"      a report from the released mod, with its kind (`spoke` also has SkyrimNet's event type and the speaker)
  src "request"  a chat, transcription (`stt`) or voice request: at "arrive", "heard" (a recording fully received: its length, partial or not) and "answer" (first bytes back)
  src "log"      the next speaker, read from SkyrimNet's log
Never any words said or typed: only the fields named here are kept, and a transcription's text fields are never read.

The log is never watched. A signal that says talk is starting (`SpeakerWatch.trigger`) reads what is new in SkyrimNet.log for a few seconds, until the line that names the next speaker
shows ("PromptAssembly: Starting for NPC <name>"), then stops. Nothing acts on the name: this only measures.

Nothing here may slow or break a request: notes go on a queue that a thread writes, a full queue drops them, and every failure is silent. The file stays on this PC and is not part of a
problem report. It is capped at MAX_BYTES with one older copy.
"""
import itertools
import json
import os
import queue
import re
import threading
import time
from typing import Callable, Optional

import skyrimnet_speakers
import stt_capture
import stt_xai

FILE_NAME = "timing-notes.log"
MAX_BYTES = 5 * 1024 * 1024
QUEUE_MAX = 2000
READ_FOR_S = 10.0                  # a signal reads the log for at most this long ...
READ_AT_MOST_S = 30.0              # ... and more signals meanwhile never stretch one read past this
READ_EVERY_S = 0.05
BACK_BYTES = 32 * 1024             # the line may already be there when the signal arrives
BACK_SECONDS = 3.0
AUDIO_MAX = 25 * 1024 * 1024
_ASSEMBLY = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)(?:\.(\d+))?\].*?PromptAssembly: Starting for NPC (.+?) using template ")
_KIND = re.compile(r"^[a-z_]{1,24}$")
_NAME = re.compile(r"^[\w \-./\[\]']{1,64}$")          # a menu, event or character name: nothing with sentence punctuation
_ID = re.compile(r"^[0-9A-Fa-f]{1,8}$")


def enabled(version: str) -> bool:
    return "test" in str(version or "").lower()


def stamp(t: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) + ".%03d" % (int(t * 1000) % 1000)


def clean_signal(body: dict) -> Optional[dict]:
    """The probe's signal with only the fields we keep, or None when it is not one. Anything else it carried is dropped."""
    kind = body.get("kind") if isinstance(body, dict) else None
    if not isinstance(kind, str) or not _KIND.match(kind):
        return None
    out = {"kind": kind}
    if isinstance(body.get("on"), bool):
        out["on"] = body["on"]
    for field in ("n", "age"):
        v = body.get(field)
        if isinstance(v, int) and not isinstance(v, bool) and -(10 ** 12) < v < 10 ** 12:
            out[field] = v
    for field in ("name", "who"):
        v = body.get(field)
        if isinstance(v, str) and _NAME.match(v):
            out[field] = v
    if isinstance(body.get("id"), str) and _ID.match(body["id"]):
        out["id"] = body["id"]
    return out


class TimingNotes:
    def __init__(self, path_fn: Callable[[], str], clock: Callable[[], float] = time.time, max_bytes: int = MAX_BYTES, watch: Optional["SpeakerWatch"] = None):
        self.path_fn, self.clock, self.max_bytes = path_fn, clock, max_bytes
        self.queue: queue.Queue = queue.Queue(QUEUE_MAX)
        self.watch = watch if watch is not None else SpeakerWatch(self.note, clock=clock)
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    # ---- writing ----
    def note(self, src: str, kind: str, extra: Optional[Callable[[], dict]] = None, **fields) -> None:
        """Queue one line. `extra()` adds fields on the writing thread (work that must not happen on a request)."""
        try:
            line = {"t": stamp(self.clock()), "src": src, "kind": kind, **{k: v for k, v in fields.items() if v is not None}}
            self.queue.put_nowait((line, extra))
            if self._thread is None:
                with self._lock:
                    if self._thread is None:
                        self._thread = threading.Thread(target=self._write, name="timing-notes", daemon=True)
                        self._thread.start()
        except Exception:
            pass

    def _write(self) -> None:
        while True:
            line, extra = self.queue.get()
            try:
                if extra is not None:
                    try:
                        line.update(extra())
                    except Exception:
                        pass
                path = self.path_fn()
                os.makedirs(os.path.dirname(path), exist_ok=True)
                if os.path.exists(path) and os.path.getsize(path) >= self.max_bytes:
                    os.replace(path, path + ".1")
                with open(path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(line, ensure_ascii=False) + "\n")
            except Exception:
                pass
            finally:
                self.queue.task_done()

    def flush(self) -> None:
        self.queue.join()

    # ---- the signals ----
    def probe(self, signal: dict) -> None:
        kind = signal["kind"]
        self.note("probe", kind, **{k: v for k, v in signal.items() if k != "kind"})
        if (kind == "recording" and signal.get("on") is True) or (kind == "textentry" and signal.get("on") is False):          # talking started, or a typed line was just closed
            self.watch.trigger(kind)

    def mod(self, kind: str, event: str = "", who: str = "") -> None:
        self.note("mod", kind, event=event or None, who=who or None)
        if kind == "spoke" and event.startswith("dialogue_player"):          # the player's line was sent
            self.watch.trigger("player_line")


class SpeakerWatch:
    """A short read of SkyrimNet's log, started by a signal and never otherwise."""

    def __init__(self, note: Callable, path_fn: Callable[[], Optional[str]] = skyrimnet_speakers.find_log, clock: Callable[[], float] = time.time,
                 read_for: float = READ_FOR_S, every: float = READ_EVERY_S):
        self.note, self.path_fn, self.clock, self.read_for, self.every = note, path_fn, clock, read_for, every
        self._lock = threading.Lock()
        self._until = 0.0
        self.thread: Optional[threading.Thread] = None

    def trigger(self, why: str) -> None:
        try:
            with self._lock:
                since = self.clock()
                self._until = since + self.read_for
                if self.thread is not None:
                    return
                self.thread = threading.Thread(target=self._run, args=(why, since), name="timing-log-read", daemon=True)
                self.thread.start()
        except Exception:
            self.thread = None

    def _run(self, why: str, since: float) -> None:
        try:
            self._read(why, since)
        except Exception:
            pass
        finally:
            with self._lock:
                self.thread = None

    def _read(self, why: str, since: float) -> None:
        path = self.path_fn()
        if not path:
            self.note("log", "no_log", trigger=why)
            return
        with open(path, "rb") as f:
            size = f.seek(0, os.SEEK_END)
            f.seek(max(0, size - BACK_BYTES))
            if size > BACK_BYTES:
                f.readline()          # (a line cut in half by where the read began)
            rest = b""
            while True:
                data = rest + f.read(1024 * 1024)
                parts = data.split(b"\n")
                rest = parts.pop()
                for raw in parts:
                    if b"PromptAssembly: Starting for NPC " not in raw:
                        continue
                    m = _ASSEMBLY.match(raw.decode("utf-8", errors="replace"))
                    at = skyrimnet_speakers._log_time(m.group(1), m.group(2)) if m else None
                    if at is not None and at >= since - BACK_SECONDS:
                        self.note("log", "speaker", who=m.group(3).strip()[:64], line=stamp(at), trigger=why)
                        return
                now = self.clock()
                if now >= min(self._until, since + READ_AT_MOST_S):
                    self.note("log", "speaker_none", trigger=why)
                    return
                time.sleep(self.every)


# ---- the requests ----
def classify(method: str, path: str, content_type: str) -> Optional[str]:
    """Which of the requests we time this is: "chat", "stt", "voice", "voice_ready" (the gradio engine's second call, answered when the sound is made) or None."""
    p = path[len("/voice"):] if path == "/voice" or path.startswith("/voice/") else path
    if method == "POST":
        if p == "/v1/chat/completions":
            return "chat"
        if p == "/v1/audio/transcriptions" or (p in ("", "/") and "multipart" in content_type):
            return "stt"
        if p in ("/gradio_api/call/generate_audio", "/v1/audio/speech", "/tts/v1/voice", "/tts/v1/voice:stream"):
            return "voice"
    elif method == "GET" and p.startswith("/gradio_api/call/generate_audio/"):
        return "voice_ready"
    return None


def recording_facts(content_type: str, body: bytes) -> dict:
    """A transcription request's sound length and whether it says it is partial. Field NAMES only: a text field's value (it can hold words) is never read."""
    out = {"partial": "unknown", "bytes": len(body)}
    names = []
    for name, _filename, _ptype, data, is_file in stt_capture._multipart_parts(content_type, body):
        if re.match(r"^[\w\-.\[\]]{1,40}$", name or ""):
            names.append(name)
        if is_file:
            try:
                seconds = stt_xai.wav_seconds(data)
            except ValueError:
                seconds = None
            if seconds is not None:
                out["seconds"] = round(seconds, 2)
        elif re.search(r"partial|interim", name or "", re.I):
            out["partial"] = "yes" if bytes(data[:8]).strip().lower() in (b"true", b"1", b"yes") else "no"
    out["fields"] = sorted(names)
    return out


class TimingMiddleware:
    """Plain ASGI, outermost: notes a timed request's arrival and its first bytes back. It passes every message on unchanged."""

    def __init__(self, app, notes: TimingNotes, job_fn: Callable[[], dict] = dict):
        self.app, self.notes, self.job_fn = app, notes, job_fn
        self.count = itertools.count(1)

    async def __call__(self, scope, receive, send):
        kind, content_type = None, ""
        try:
            if scope["type"] == "http":
                content_type = next((v.decode("latin-1") for k, v in scope.get("headers", ()) if k == b"content-type"), "")
                kind = classify(scope.get("method", ""), scope.get("path", ""), content_type.lower())
        except Exception:
            kind = None
        if kind is None:
            await self.app(scope, receive, send)
            return
        n = next(self.count)
        self.notes.note("request", kind, at="arrive", n=n)
        chunks, state = [], {"size": 0, "heard": False, "status": None, "answered": False}

        async def listening_receive():
            message = await receive()
            try:
                if kind == "stt" and not state["heard"] and message["type"] == "http.request":
                    chunk = message.get("body", b"")
                    state["size"] += len(chunk)
                    if state["size"] <= AUDIO_MAX:
                        chunks.append(chunk)
                    if not message.get("more_body"):
                        state["heard"] = True
                        whole = b"".join(chunks) if state["size"] <= AUDIO_MAX else b""
                        chunks.clear()
                        self.notes.note("request", kind, extra=lambda: recording_facts(content_type, whole), at="heard", n=n)
            except Exception:
                pass
            return message

        async def watching_send(message):
            try:
                if message["type"] == "http.response.start":
                    state["status"] = message["status"]
                elif message["type"] == "http.response.body" and not state["answered"] and (message.get("body") or not message.get("more_body")):
                    state["answered"] = True
                    facts = self.job_fn() if kind == "chat" else {}
                    self.notes.note("request", kind, at="answer", n=n, status=state["status"], **facts)
            except Exception:
                pass
            await send(message)

        await self.app(scope, listening_receive, watching_send)
