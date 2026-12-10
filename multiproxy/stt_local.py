"""Speech to text on this PC (2026-11-21): Qwen3-ASR and Moonshine, run by the same audio.cpp engine the voices use.

SkyrimNet's External Whisper posts an OpenAI-style multipart upload to MultiProxy's `/v1/audio/transcriptions` (the address never changes). With "On this PC" chosen the clip is
handed to a local engine program (one model, its own port, 127.0.0.1 only) and SkyrimNet is answered `{"text": ...}` exactly as the xAI route does. What was tested on the real
engine (docs/experiments, 2026-11-20): a WAV is passed through unchanged (the engine resamples; Ogg is refused), the model id must be the engine's own (`asr`), `language` is
used by Qwen3-ASR and ignored by Moonshine, extra OpenAI fields are ignored, the engine answers `{"text", "timing"}` and `timing` is dropped.

New module on purpose: nothing here edits the Courier's files (voice_engine.py and the others). The engine program is the voice engine's own copy when one is installed (no second
download); otherwise this installs the engine into its own folder from the same pinned archives through the same kept-downloads store.

Never kept: the sound and the words stay in memory for the length of the request (no log line carries either). The one log line says how many seconds of sound and how long it took.

On a device (2026-12-03): the same engine runs on a Courier device (stt_courier.py imports this module there, so nothing here may import FastAPI at load time; the request
side imports it, and `stt_xai`, when a request comes). One device at a time: `here_fn` says whether this device is the one, else `remote` (stt_remote.py) answers the clip.
"""
from __future__ import annotations

import asyncio
import importlib
import json
import os
import re
import subprocess
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Optional

import aiohttp

import hidden_process
import disk_reads
import program_uninstall
import safe_paths
import voice_engine as ve
from local_models import LocalModelError, _free_port, kill_tree_sync, unpack_archive
from voice_downloads import FileSpec, InternetSource, link_or_copy

def _xai():
    """The request side's checks and errors (stt_xai.py, which needs FastAPI): main device only, so it is looked up when a request comes, never when this module loads
    (a Courier device loads this module and has no FastAPI; its own clips arrive already checked)."""
    return importlib.import_module("stt_xai")


if TYPE_CHECKING:                               # (the request side only: a Courier device has no FastAPI)
    from fastapi import Request
    from fastapi.responses import JSONResponse

CONFIG_KEY = "stt_local"                      # in config.json: the model key while "On this PC" is chosen (the xAI tick `stt_xai` is the other choice; never both)
ENGINE_ID = "asr"
_HF = "https://huggingface.co/audio-cpp/audio.cpp-gguf/resolve/e36610ac69b5262e914a52635324050bee8f1ad2/"      # the commit the voices already use


@dataclass(frozen=True)
class SttModel:
    key: str
    name: str
    line: str                  # the one muted line on the card
    family: str                # the engine's own family name
    file: FileSpec
    licence: str
    graphics_gb: float         # measured on an RTX 5090: graphics memory in use once loaded (2026-11-20)
    takes_prompt: bool = False  # the request's `prompt` (names and spellings to listen for) is passed on: proven for Qwen3-ASR only (names 3 of 9 right without it, 9 of 9 with it)


MODELS = {
    "qwen3asr": SttModel("qwen3asr", "Qwen3-ASR", "Works in many languages.", "qwen3_asr",
                         FileSpec(name="qwen3-asr-0.6b-q8_0.gguf", url=_HF + "Qwen3-ASR-0.6B-GGUF/qwen3-asr-0.6b-q8_0.gguf", size=1_151_272_416,
                                  sha256="6c44ec2fb4cee513892d7863c1fcc3ea6b699ffa4d899b0ef4ab19956d9544f7"), "Apache-2.0", 1.5, takes_prompt=True),
    "moonshine": SttModel("moonshine", "Moonshine", "English only. The lightest.", "moonshine_asr",
                          FileSpec(name="moonshine-streaming-medium-q8_0.gguf", url=_HF + "Moonshine-Streaming-GGUF/moonshine-streaming-medium-q8_0.gguf", size=315_584_192,
                                   sha256="3a2c57b0b16efb55fc30495d5f6d8350eddeabdb3c36fa3f7bbad89d2e7b5775"), "MIT", 0.7),
}

LOAD_SECONDS = 120
WARMUP_SECONDS = 30
REQUEST_SECONDS = 30
PROMPT_MAX = 500                              # the longest list of names passed on to a model that listens for them
PORTS = (19000, 19049)

NOT_RUNNING = "Speech to text on this PC isn't running. Press Start in the Voice tab."
STARTING = "Speech to text on this PC is still starting. Try again in a moment."
NOT_INSTALLED = "Model not installed · The speech to text model isn't installed. Install it in the Voice tab."
ONLY_WAV = "WAV format required · MultiProxy can only read `WAV` recordings here."
NOT_READ = "Couldn't read recording · The speech to text model couldn't read that recording."
NO_WORDS = "No reply in time · The speech to text model didn't answer in time. Try again."
NO_ENGINE = "PC not supported · This PC can't run the speech to text program."
CHOSEN_NOT_INSTALLED = "Model not installed · `{name}` is selected but not installed yet. Install it, or choose Off."
NO_ROOM = "Not enough disk space · `{name}` needs about {need} free, and only {free} is available on that drive."
LOW_VRAM = "Low graphics memory · `{name}` needs about {need}, with only {free} of graphics memory free. Pick another option or close other programs."
DISK_MARGIN = 512 * 1024 ** 2


class RemoteRefused(Exception):
    """A device that runs speech to text for this one said no, in its own plain words (not running, busy...)."""
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


@dataclass
class Job:
    key: str
    total: int
    done: int = 0
    state: str = "running"       # running | done | error | cancelled
    error: str = ""
    task: Optional[asyncio.Task] = field(default=None, repr=False)
    cancel_asked: bool = field(default=False, repr=False)

    def to_json(self) -> dict:
        return {"state": self.state, "done": self.done, "total": self.total, "error": self.error, "percent": int(self.done * 100 / self.total) if self.total else 0}


class LocalStt:
    def __init__(self, load_cfg: Callable[[], dict], save_cfg: Callable[[dict], None], engine, store, folder_fn: Callable[[], Path], log: Callable[[str], None],
                 source_factory: Optional[Callable] = None, launcher: Optional[Callable] = None, clock: Callable[[], float] = time.time, port_range: tuple = PORTS,
                 here_fn: Callable[[], bool] = lambda: True, remote=None):
        self.load_cfg, self.save_cfg, self.engine, self.store, self._folder_fn = load_cfg, save_cfg, engine, store, folder_fn
        self._log, self.lines = log, deque(maxlen=200)          # its own recent lines, for the Log button
        self._here_fn, self.remote = here_fn, remote
        self._source_factory = source_factory or InternetSource
        self._launcher = launcher or (lambda exe, cfg: [str(exe), "--config", str(cfg)])
        self.clock, self._port_range = clock, port_range
        self.state, self.detail = "stopped", ""            # stopped | starting | ready | error
        self.running_key: Optional[str] = None
        self.proc = None
        self.backend = "cpu"                               # what the running program was started on
        self.port = 0
        self.jobs: dict = {}
        self._from_voice = False             # the running program is the voice engine's own (it stops while those files are replaced or removed)
        self._resume_key: Optional[str] = None
        self._resume_task: Optional[asyncio.Task] = None
        self.let_go_at = 0.0                 # when it was last stopped for that (courier_events.py)
        users = getattr(engine, "engine_users", None)
        if users is not None:
            users.append(self)
        self.last: Optional[dict] = None
        self._lock = asyncio.Lock()
        self._active = 0
        self._recent: list = []
        self._session: Optional[aiohttp.ClientSession] = None

    def log(self, message: str) -> None:
        self.lines.append(time.strftime("%H:%M:%S ") + message)
        self._log(message)

    def log_tail(self) -> str:
        return "\n".join(self.lines)

    # ---- the voice engine's files are being replaced or removed (voice_engine.engine_files_free) ----
    async def release_engine_files(self) -> None:
        """Speech to text that runs the voice engine's program stops until the files are in place again."""
        if not self._from_voice:
            return
        async with self._lock:
            if self.running_key:
                self._resume_key, self.let_go_at = self.running_key, time.time()
            await self._stop_quietly()

    def resume_engine_files(self) -> None:
        key, self._resume_key = self._resume_key, None
        if key:
            self._resume_task = asyncio.ensure_future(self._resume(key))

    async def _resume(self, key: str) -> None:
        try:
            if self.chosen() != key or not self.here():
                return
            if self.engine_exe() is None:          # the voice was uninstalled with its engine: speech to text unpacks its own copy from the kept downloads
                build = self._build()
                if not all(self.store.has(f) for f in list(build.files) + [MODELS[key].file]):          # (never a download nobody asked for)
                    self.running_key, self.state, self.detail = key, "error", NO_ENGINE
                    self.log(f"Speech to text: {NO_ENGINE}")
                    return
                await self.start_install(key).task
            await self.start(key)
        except Exception as e:
            self.log(f"Speech to text didn't start again ({getattr(e, 'message', e.__class__.__name__)})")

    def here(self) -> bool:
        """This device runs speech to text (else the device `remote` names does)."""
        try:
            return bool(self._here_fn())
        except Exception:
            return True

    # ---- what is chosen ----
    def chosen(self) -> Optional[str]:
        k = self.load_cfg().get(CONFIG_KEY)
        return k if k in MODELS else None

    def enabled(self) -> bool:
        return self.chosen() is not None

    def on_card(self) -> list:
        """The running speech to text program when it holds graphics memory, for LocalModels.others_on_card (the chat engine cannot see it)."""
        proc, key = self.proc, self.running_key
        if proc is None or proc.poll() is not None or key not in MODELS or self.backend == "cpu":
            return []
        return [{"name": "speech to text", "pid": proc.pid, "loading": self.state == "starting", "card": None, "estimate": lambda: int(MODELS[key].graphics_gb * 1024)}]

    # ---- places ----
    @property
    def folder(self) -> Path:
        return Path(self._folder_fn())

    @property
    def models_dir(self) -> Path:
        return self.folder / "stt-models"

    @property
    def own_engine_dir(self) -> Path:
        return self.folder / "stt-engine"

    @disk_reads.remembered
    def engine_exe(self) -> Optional[Path]:
        """The voice engine's own program when there is one, else this feature's own copy."""
        for d in (self.engine.engine_dir, self.own_engine_dir):
            if d.is_dir() and safe_paths.is_local_fixed(d):
                for p in d.rglob(ve.ENGINE_EXE):
                    return p
        return None

    @disk_reads.remembered
    def installed(self, key: str) -> bool:
        m = MODELS[key]
        p = self.models_dir / m.file.name
        try:
            return p.is_file() and p.stat().st_size == m.file.size
        except OSError:
            return False

    # ---- install ----
    def _build(self):
        hw = self.engine.hardware()
        key, reasons = ve.choose_build(hw, "Speech to text")
        if key is None or key not in self.engine.builds:
            raise LocalModelError(400, " ".join(reasons) or NO_ENGINE)
        return self.engine.builds[key]

    def start_install(self, key: str) -> Job:
        if key not in MODELS:
            raise LocalModelError(400, "Unknown model · MultiProxy doesn't recognize that model.")
        live = self.jobs.get(key)
        if live and live.state == "running":
            return live
        m = MODELS[key]
        need_engine = self.engine_exe() is None
        build = self._build() if need_engine else None
        total = (0 if self.store.has(m.file) else m.file.size) + (sum(f.size for f in build.files if not self.store.has(f)) if build else 0)
        job = Job(key, total)
        self.jobs[key] = job
        self.log(f"Download started: speech to text model {m.name} ({m.file.size / 1024**3:.1f} GB, {m.file.name})")
        job.task = asyncio.ensure_future(self._install(job, m, build))
        return job

    async def _install(self, job: Job, m: SttModel, build) -> None:
        def on_bytes(n: int) -> None:
            job.done = max(0, job.done + n)
        source = self._source_factory()
        try:
            if build is not None:
                archives = [await self.store.get(f, source, on_bytes) for f in build.files]
                target = self.own_engine_dir
                if target.exists():
                    await asyncio.to_thread(program_uninstall.remove_tree, target, 4, 0.5)
                for a in archives:
                    await asyncio.to_thread(unpack_archive, a, target)
                exe = self.engine_exe()
                if exe is None:
                    raise LocalModelError(502, "Download failed · Press Install to try again.")
                if os.name != "nt":
                    os.chmod(exe, 0o755)
            kept = await self.store.get(m.file, source, on_bytes)
            await asyncio.to_thread(link_or_copy, kept, self.models_dir / m.file.name)
            job.state = "done"
            self.log(f"Download finished: speech to text model {m.name}")
        except asyncio.CancelledError:
            job.state = "cancelled"
            self.log(f"Download stopped: speech to text model {m.name} ({'you pressed Cancel' if job.cancel_asked else 'MultiProxy was closing or restarting'})")
            raise
        except LocalModelError as e:
            job.state, job.error = "error", e.message
            self.log(f"Download failed: speech to text model {m.name}: {job.error}")
        except Exception as e:
            job.state, job.error = "error", "Install failed · Something went wrong while installing. Try again."
            self.log(f"Download failed: speech to text model {m.name}: {e.__class__.__name__}")

    def cancel_install(self, key: str) -> bool:
        job = self.jobs.get(key)
        if job and job.state == "running" and job.task:
            job.cancel_asked = True
            job.task.cancel()
            return True
        return False

    # ---- run ----
    async def _http(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None, sock_connect=3))
        return self._session

    def _write_config(self, m: SttModel, port: int, backend: str) -> Path:
        cfg = {"host": "127.0.0.1", "port": port, "backend": backend, "device": 0, "threads": 1, "lazy_load": False,
               "models": [{"id": ENGINE_ID, "family": m.family, "path": str(self.models_dir / m.file.name).replace("\\", "/"), "task": "asr", "mode": "streaming"}]}
        self.folder.mkdir(parents=True, exist_ok=True)
        p = self.folder / "stt-server.json"
        p.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
        return p

    def _backend(self) -> str:
        try:
            return self._build().backend
        except LocalModelError:
            return "cpu"

    async def start(self, key: str) -> None:
        async with self._lock:
            if self.running_key == key and self.state in ("starting", "ready") and self.proc and self.proc.poll() is None:
                return
            if key not in MODELS or not self.installed(key):
                raise LocalModelError(409, NOT_INSTALLED)
            exe = self.engine_exe()
            if exe is None:
                raise LocalModelError(409, NO_ENGINE)
            await self._stop_quietly()
            m = MODELS[key]
            self.port = _free_port(*self._port_range)
            self.backend = await asyncio.to_thread(self._backend)
            cfg = self._write_config(m, self.port, self.backend)
            self.running_key, self.state, self.detail = key, "starting", "Loading the model…"
            self.log(f"Speech to text: starting {m.name} on port {self.port}")
            began = self.clock()
            extra = {"start_new_session": True} if os.name != "nt" else {}
            self._from_voice = self.engine.engine_dir in exe.parents
            if self._from_voice and self.engine.swapping:          # the voice engine is being replaced: started again when it is back
                self._resume_key = key
                self.running_key, self.state, self.detail = None, "stopped", ""
                return
            try:
                self.proc = hidden_process.popen(self._launcher(exe, cfg), cwd=str(exe.parent), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **extra)
            except OSError as e:
                self.state, self.detail = "error", f"Model couldn't start · Couldn't start `{m.name}` ({e.__class__.__name__})."
                self.log(self.detail)
                return
            hidden_process.tie_to_this_process(self.proc)          # (on a Courier: it ends when the Courier does)
            if self._from_voice:
                self.engine.note_helper(self.proc.pid, Path(self._launcher(exe, cfg)[0]).name, "stt")
            if not await self._wait_healthy():
                return
            try:                                           # a real warm-up request before it reports ready
                await self._ask(ve.make_silence_wav(1.0, 16000), "clip.wav", "", WARMUP_SECONDS)
            except Exception as e:
                if self.proc.poll() is not None:
                    self.state, self.detail = "error", f"Model stopped starting · `{m.name}` stopped while starting."
                else:
                    self.state, self.detail = "error", f"Model test failed · `{m.name}` started, but its test failed."
                self.log(f"Speech to text: {self.detail} ({e.__class__.__name__})")
                await self._stop_quietly(keep_state=True)
                return
            self.state, self.detail = "ready", ""
            self.log(f"Speech to text: {m.name} is ready after {self.clock() - began:.1f} s")

    async def _wait_healthy(self) -> bool:
        session = await self._http()
        deadline = time.monotonic() + LOAD_SECONDS
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                self.state, self.detail = "error", f"Model stopped starting · `{MODELS[self.running_key].name}` stopped while starting."
                self.log(f"Speech to text: {self.detail} (exit code {self.proc.returncode})")
                return False
            try:
                async with session.get(f"http://127.0.0.1:{self.port}/health", timeout=aiohttp.ClientTimeout(total=3)) as r:
                    if r.status == 200:
                        return True
            except (aiohttp.ClientError, asyncio.TimeoutError):
                pass
            await asyncio.sleep(0.25)
        self.state, self.detail = "error", "Model timed out loading · Took too long to load. Close other programs and try again."
        self.log(f"Speech to text: {self.detail}")
        await self._stop_quietly(keep_state=True)
        return False

    async def _stop_quietly(self, keep_state: bool = False) -> None:
        proc, self.proc = self.proc, None
        if proc is not None and proc.poll() is None:
            await asyncio.to_thread(kill_tree_sync, proc.pid)        # only the program this started, by its own id
        if proc is not None and self._from_voice:
            await asyncio.to_thread(self.engine.forget_ended_helper, proc)
        if not keep_state:
            self.state, self.detail, self.running_key = "stopped", "", None

    async def stop(self) -> None:
        async with self._lock:
            was = self.running_key
            await self._stop_quietly()
            if was:
                self.log(f"Speech to text: {MODELS[was].name} stopped")
            if self._session is not None and not self._session.closed:
                await self._session.close()
            self._session = None

    async def settle(self) -> None:
        """Make the engine match the choice (called after the choice changes, and once when MultiProxy starts): the chosen installed model runs, nothing else does.
        Speech to text chosen on another device: nothing runs here (one device at a time)."""
        want = self.chosen() if self.here() else None
        if want is None:
            if self.running_key:
                await self.stop()
            return
        if not self.installed(want):
            if self.running_key:
                await self.stop()
            return
        if self.running_key != want or self.state not in ("starting", "ready"):
            await self.start(want)

    async def uninstall(self, key: str) -> None:
        if key not in MODELS:
            raise LocalModelError(400, "Unknown model · MultiProxy doesn't recognize that model.")
        if self.running_key == key:
            await self.stop()
        try:
            (self.models_dir / MODELS[key].file.name).unlink(missing_ok=True)
        except OSError:
            raise LocalModelError(409, "Model still in use · Stop the model first.")
        if self.chosen() == key:
            cfg = self.load_cfg()
            cfg.pop(CONFIG_KEY, None)
            self.save_cfg(cfg)
        self.log(f"Speech to text: {MODELS[key].name} removed")

    # ---- the request ----
    async def _ask(self, sound: bytes, filename: str, language: str, timeout: float, prompt: str = "") -> dict:
        form = aiohttp.FormData()
        form.add_field("model", ENGINE_ID)                                  # the engine's own id: it refuses whisper-1 and the like
        if language:
            form.add_field("language", language)
        if prompt:
            form.add_field("prompt", prompt)
        form.add_field("file", sound, filename=filename, content_type="audio/wav")
        session = await self._http()
        async with session.post(f"http://127.0.0.1:{self.port}/v1/audio/transcriptions", data=form, timeout=aiohttp.ClientTimeout(total=timeout)) as r:
            raw = await r.read()
            if r.status != 200:
                raise _EngineRefused(r.status)
            data = json.loads(raw)
            if not isinstance(data.get("text"), str):
                raise ValueError("no text")
            return data

    def _where(self) -> str:
        return "on this PC" if self.here() or self.remote is None else f"on {self.remote.label()}"

    def _fail(self, code: str, started: float, message: str, status: int, kind: str) -> JSONResponse:
        stt_xai = _xai()
        self.last = {"at": self.clock(), "took": round(time.monotonic() - started, 1), "ok": False}
        self.log(f"Speech to text {self._where()} failed: {code}.")
        return stt_xai.error(message, status, kind)

    async def _receive(self, request: Request, started: float):
        stt_xai = _xai()
        chunks, total = [], 0

        async def read():
            nonlocal total
            async for chunk in request.stream():
                total += len(chunk)
                if total > stt_xai.MAX_BYTES:
                    return False
                chunks.append(chunk)
            return True
        try:
            ok = await asyncio.wait_for(read(), stt_xai.UPLOAD_S)
        except asyncio.TimeoutError:
            return self._fail("slow_upload", started, stt_xai.SLOW_UPLOAD, 408, "timeout")
        if not ok:
            return self._fail("too_big", started, stt_xai.TOO_BIG, 413, "request_too_large")
        return chunks

    def _allowed_now(self) -> bool:
        stt_xai = _xai()
        now = self.clock()
        self._recent = [t for t in self._recent if now - t < 60]
        if len(self._recent) >= stt_xai.PER_MINUTE:
            return False
        self._recent.append(now)
        return True

    async def transcribe(self, request: Request) -> JSONResponse:
        stt_xai = _xai()
        started = time.monotonic()
        if self._active >= stt_xai.MAX_AT_ONCE:
            self.log(f"Speech to text {self._where()} failed: too_many_at_once.")
            return stt_xai.error(stt_xai.TOO_MANY_AT_ONCE, 429, "rate_limit_exceeded")
        self._active += 1
        try:
            return await self._transcribe(request, started)
        finally:
            self._active -= 1

    async def _transcribe(self, request: Request, started: float) -> JSONResponse:
        stt_xai = _xai()
        from fastapi.responses import JSONResponse
        if not self._allowed_now():
            self.log(f"Speech to text {self._where()} failed: rate_limit.")
            return stt_xai.error(stt_xai.TOO_MANY, 429, "rate_limit_exceeded")
        rem = None if self.here() or self.remote is None else self.remote          # another device runs it: the clip is checked here, then sent there
        if rem is not None:
            problem = rem.not_ready()
            if problem:
                return self._fail("not_running", started, problem, 503, "service_unavailable")
        elif self.state == "starting":
            return self._fail("starting", started, STARTING, 503, "service_unavailable")
        elif self.state != "ready" or not self.proc or self.proc.poll() is not None:
            return self._fail("not_running", started, NOT_RUNNING, 503, "service_unavailable")
        try:
            if int(request.headers.get("content-length", "0") or 0) > stt_xai.MAX_BYTES:
                return self._fail("too_big", started, stt_xai.TOO_BIG, 413, "request_too_large")
        except ValueError:
            pass
        chunks = await self._receive(request, started)
        if isinstance(chunks, JSONResponse):
            return chunks
        ctype_in = request.headers.get("content-type", "")
        body = b"".join(chunks)
        chunks.clear()

        def read():
            parts = stt_xai.parse_form(ctype_in, body)
            return parts, stt_xai.find_sound(ctype_in, body, parts)
        parts, sent = await asyncio.to_thread(read)
        if sent is None:
            return self._fail(stt_xai.no_sound_words(request.url.path, ctype_in, body, parts), started, stt_xai.NO_FILE, 400, "invalid_request_error")
        _name, _ctype, sound = sent
        del body
        try:
            length = await asyncio.to_thread(stt_xai.wav_seconds, sound)
        except ValueError:
            return self._fail("bad_wav", started, stt_xai.NOT_A_SOUND, 400, "invalid_request_error")
        if length is None:                                  # not a WAV: the engine takes WAV (Ogg is refused) and MultiProxy has no converter, so it says so
            return self._fail("not_wav", started, ONLY_WAV, 415, "invalid_request_error")
        if length > stt_xai.MAX_SECONDS:
            return self._fail("too_long", started, stt_xai.TOO_LONG, 413, "request_too_large")
        lang = parts.get("language", (None, "", b""))[2].decode("utf-8", "replace").strip()
        lang = lang if stt_xai._LANGUAGE.match(lang) else ""          # a short code or nothing: a long name is left out
        try:
            hints = ""
            model = MODELS.get(rem.model() if rem is not None else self.running_key)
            if model is not None and model.takes_prompt:
                hints = " ".join(parts.get("prompt", (None, "", b""))[2].decode("utf-8", "replace").split())[:PROMPT_MAX]
            if rem is not None:
                data = await rem.ask(sound, lang, hints, REQUEST_SECONDS)
            else:
                data = await self._ask(sound, "audio.wav", lang, REQUEST_SECONDS, hints)
        except asyncio.TimeoutError:
            return self._fail("timeout", started, NO_WORDS, 504, "timeout")
        except _EngineRefused as e:
            return self._fail(f"engine_{e.status}", started, NOT_READ, 502, "bad_gateway")
        except RemoteRefused as e:
            return self._fail(f"device_{e.status}", started, e.message, e.status if 400 <= e.status < 600 else 502, "service_unavailable")
        except (aiohttp.ClientError, OSError, ValueError):
            if rem is not None:
                return self._fail("device_unreachable", started, rem.unreachable(), 503, "service_unavailable")
            return self._fail("engine_unreachable", started, NOT_RUNNING, 503, "service_unavailable")
        finally:
            del sound
        took = time.monotonic() - started
        self.last = {"at": self.clock(), "took": round(took, 1), "ok": True}
        self.log(f"Speech to text {self._where()}: {length:.1f} s of sound, answered in {took:.1f} s.")
        return JSONResponse({"text": data["text"]})

    async def answer_clip(self, sound: bytes, language: str, prompt: str) -> dict:
        """A clip the main device checked and sent on (stt_courier.py): {"text"}. Raises RemoteRefused (not running, starting), asyncio.TimeoutError, _EngineRefused."""
        if self.state == "starting":
            raise RemoteRefused(503, STARTING)
        if self.state != "ready" or not self.proc or self.proc.poll() is not None or self.running_key not in MODELS:
            raise RemoteRefused(503, NOT_RUNNING)
        started = time.monotonic()
        hints = " ".join(str(prompt or "").split())[:PROMPT_MAX] if MODELS[self.running_key].takes_prompt else ""
        try:
            data = await self._ask(sound, "audio.wav", language, REQUEST_SECONDS, hints)
        except (aiohttp.ClientError, ValueError):
            self.last = {"at": self.clock(), "took": round(time.monotonic() - started, 1), "ok": False}
            raise RemoteRefused(503, NOT_RUNNING)
        except Exception:
            self.last = {"at": self.clock(), "took": round(time.monotonic() - started, 1), "ok": False}
            raise
        took = time.monotonic() - started
        self.last = {"at": self.clock(), "took": round(took, 1), "ok": True}
        self.log(f"Speech to text: a clip from the main device, answered in {took:.1f} s.")
        return {"text": data["text"]}

    # ---- does it fit (the same check as the voices and the decision model: this device's own free graphics memory, next to what already runs on it) ----
    def fit(self, key: str) -> dict:
        """{verdict: ok | warn | refuse, reasons, warnings} for installing or running `key` on this device. Asks the graphics driver: a worker thread only."""
        if key not in MODELS:
            raise LocalModelError(400, "Unknown model · MultiProxy doesn't recognize that model.")
        m = MODELS[key]
        out = {"verdict": "ok", "reasons": [], "warnings": [], "model": key}
        hw = self.engine.hardware()
        need_disk = 0 if self.installed(key) or self.store.has(m.file) else m.file.size
        if self.engine_exe() is None:
            build, reasons = ve.choose_build(hw, "Speech to text")
            if build is None or build not in self.engine.builds:
                out.update(verdict="refuse", reasons=list(reasons) or [NO_ENGINE])
                return out
            need_disk += sum(f.size for f in self.engine.builds[build].files if not self.store.has(f))
        if need_disk and hw.free_disk_bytes is not None and hw.free_disk_bytes < need_disk + DISK_MARGIN:
            out.update(verdict="refuse", reasons=[NO_ROOM.format(name=m.name, need=ve.gb_plain(need_disk + DISK_MARGIN), free=ve.gb_plain(hw.free_disk_bytes))])
            return out
        need = int(m.graphics_gb * 1024 ** 3)
        free = hw.free_vram_bytes
        if free is not None and self.running_key in MODELS and self.proc is not None and self.proc.poll() is None and self.backend != "cpu":
            free += int(MODELS[self.running_key].graphics_gb * 1024 ** 3)          # what runs now stops for the switch, so its memory counts as room
        if free is not None and free < need:
            out["warnings"].append(LOW_VRAM.format(name=m.name, need=ve.gb_plain(need), free=ve.gb_plain(free)))
            out["verdict"] = "warn"
        return out

    # ---- the card ----
    @disk_reads.for_status
    def status(self) -> dict:
        last = {"ago": max(0.0, self.clock() - self.last["at"]), "took": self.last["took"], "ok": self.last["ok"]} if self.last else None
        want = self.chosen()
        rows = []
        for k, m in MODELS.items():
            job = self.jobs.get(k)
            installed = self.installed(k)
            rows.append({"key": k, "name": m.name, "line": m.line, "installed": installed, "sizeBytes": m.file.size, "licence": m.licence,
                         "graphicsBytes": int(m.graphics_gb * 1024 ** 3), "downloadBytes": 0 if installed or self.store.has(m.file) else m.file.size,
                         "running": self.running_key == k and self.state in ("starting", "ready"), "state": self.state if self.running_key == k else ("stopped" if installed else "not_installed"),
                         "detail": self.detail if self.running_key == k else "", "job": job.to_json() if job and job.state in ("running", "error") else None})
        warn = CHOSEN_NOT_INSTALLED.format(name=MODELS[want].name) if want and not self.installed(want) else ""
        return {"local": want, "rows": rows, "warning": warn, "last": last, "state": self.state, "running": self.running_key, "detail": self.detail}


class _EngineRefused(Exception):
    def __init__(self, status: int):
        super().__init__(status)
        self.status = status


class SttSwitch:
    """What the shared address asks: `enabled()` and `transcribe(request)`. xAI answers while its tick is on, the local model while "On a device" is chosen (this device or the
    one `LocalStt.remote` names: the same front checks the clip), else nothing (off)."""

    def __init__(self, xai, local: LocalStt, inworld=None):
        self.xai, self.local, self.inworld = xai, local, inworld

    def _cloud(self):
        """The cloud choice that is on (xAI, else Inworld), or None."""
        return next((c for c in (self.xai, self.inworld) if c is not None and c.enabled()), None)

    def enabled(self) -> bool:
        return self._cloud() is not None or self.local.enabled()

    async def transcribe(self, request: Request) -> JSONResponse:
        return await (self._cloud() or self.local).transcribe(request)
