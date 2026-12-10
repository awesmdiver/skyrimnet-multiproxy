"""The second Breeze engine: Breeze-TTS-2.cpp (HoppouAI), an OPTIONAL choice beside audio.cpp (second voice engine, part 1: the spike on one Windows PC).

audio.cpp stays the default and stays untouched. This module is the one small adapter that knows how the other engine is downloaded, started, checked, asked and stopped;
`voice_engine.VoiceEngine` only asks it (`VoiceEngine.second`), so the OpenAI-style door and the Inworld-style door (`voice_inworld.py`) need nothing new.
Plan and measurements: docs/plans/2026-11-23-breeze-tts-2-cpp-second-engine.md. Only the engine's published release, README and docs were read; its source never was.

Choice (kept in `voice-state.json` under `engine2`): {"model": "q4k" | "q8", "use": bool}. Off unless `use` is true (part 2 adds the screen; until then it is a setting in state).

  * Pinned downloads: the v0.1.7 Windows Vulkan zip and the Q4_K / Q8_0 files, size and SHA-256 computed by us (the maker publishes none). Downloaded and verified first, unpacked
    beside the old one and swapped in only when whole, so a failed or blocked download leaves what worked working.
  * "Ready" means: the child we started is alive and OWNS the port, `/health` has the expected shape and says the model is loaded, the engine's own log shows which graphics card it
    uses (an integrated card with a real one present is refused), and a one-word test line made sound. Until then the previous engine keeps serving.
  * Address: a random loopback address (127.x.y.z, not just 127.0.0.1) and a free port the OS gave, no `--cors`, no web page, no `--talk`, no second (WebSocket) port. Nothing but
    MultiProxy is told where it is. A program on this PC that scans every loopback address can still find it (see docs).
  * Several lines at once: a weighted, first-come gate that knows the engine's slots (a line with emotion strength above 1 takes two), the slot count worked out from the free
    graphics memory and the model; a 409 "busy" is waited out for a bounded time.
  * Failure never stops MultiProxy: restarts are limited; BEFORE the first sound a line is tried once on audio.cpp (if it is running); AFTER sound began it is never replayed.
Never logs a line's text or a clip: only lengths and times.
"""
import asyncio
import base64
import io
import json
import os
import random
import re
import socket
import struct
import subprocess
import time
import wave
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Callable, Optional

import aiohttp

import hidden_process
from local_models import kill_tree_sync, unpack_archive
from voice_downloads import FileSpec, InternetSource, link_or_copy
from voice_engine import EngineBusy, SpeechResult, VoiceEngineError, process_image, same_image, _nvidia_query

ENGINE_TAG = "v0.1.7"
ENGINE_EXE = "breeze-server.exe"
_GH = "https://github.com/HoppouAI/Breeze-TTS-2.cpp/releases/download/v0.1.7/"
_HF = "https://huggingface.co/HoppouAI/Breeze-TTS-2.cpp/resolve/e4fae6493ffb8bbeacc402d1b36f18dfa18fc8d5/"
PINS = {
    "zip": FileSpec("breeze-tts-2-v0.1.7-windows-x64-vulkan.zip", _GH + "breeze-tts-2-v0.1.7-windows-x64-vulkan.zip", 72_930_161,
                    "63fb117e5c6b04e33ac513d6ca80c621d01bdbdebcf7a8486f872d181ae3c88f"),
    "q4k": FileSpec("breeze-tts-2-q4_k.gguf", _HF + "breeze-tts-2-q4_k.gguf", 2_538_909_376, "483418fbbb438f5f1c08dbe2b017e42db0f1d126765cd3f772d8622a30a4915c"),
    "q8": FileSpec("breeze-tts-2-q8_0.gguf", _HF + "breeze-tts-2-q8_0.gguf", 3_568_844_480, "a02bcc4b69b0601032727f8040c4942149b1b73aa0f69022fe5aaa6a8f0ef879"),
}
MODEL_KEYS = ("q4k", "q8")                       # Q4_K is the default
DEFAULT_MODEL = "q4k"
GIB = 1024 ** 3
# Graphics memory per model, measured 2026-11-23 on the RTX 5090 with the program's own counter (docs/plans/2026-11-23-breeze-tts-2-cpp-second-engine.md): Q4_K 3.8 GB at the
# peak with one slot and 6.7 GB with three (about 1.4 GB per extra slot); Q8_0 6.0 GB at the peak with one (its memory moved between launches, so it is given room).
BASE_PEAK = {"q4k": int(3.9 * GIB), "q8": int(6.2 * GIB)}
PER_EXTRA_SLOT = int(1.5 * GIB)
HEADROOM = 2 * GIB                                # left for Skyrim and everything else
MAX_SLOTS = 3                                     # measured 2026-11-23 (docs/plans handoff): the third line starts about 2 s sooner than with one slot; a fourth buys nothing on this card
FIRST_LAUNCH_SECONDS = 240.0                      # the very first start builds the graphics shaders (28 s measured)
LAUNCH_SECONDS = 90.0
PORT_TRIES = 3
RESTARTS_ALLOWED = 3                              # within RESTART_WINDOW_SECONDS, then the choice switches back to audio.cpp
RESTART_WINDOW_SECONDS = 600.0
FIRST_SOUND_SECONDS = 25.0                        # a line with no sound after this long counts as stalled
STALL_SECONDS = 20.0                              # no new sound for this long in the middle of a line
BUSY_WAIT_SECONDS = 10.0                          # the longest a 409 "busy" is waited out

NOT_BLOCKED = "Second engine blocked · Files couldn't run—security software may block them. Still using the previous voice engine."
START_FAILED = "Second engine didn't start · The second Breeze engine didn't start. Still using the previous voice engine."
DOWNLOAD_FAILED = "Second engine download failed · Couldn't download it. Nothing changed, and the previous voice engine still works."
NO_CARD = "Graphics card unclear · Couldn't tell which card the second Breeze engine would use, so the previous engine stays on."
STOPPED_LINE = "Second engine stopped · The second Breeze engine stopped while speaking this line."
NOT_RUNNING = "Second engine not running · The second Breeze engine isn't running right now."
GAVE_UP = "Switched back to previous · The second Breeze engine stopped several times, so MultiProxy switched back to the previous one."
LINE_FAILED = "Couldn't speak line · The second Breeze engine couldn't make this line."


# ---------------------------------------------------------------------------------------------------------------------------------
# Small pure helpers (tested one by one)
# ---------------------------------------------------------------------------------------------------------------------------------
def choose_slots(model: str, free_bytes: Optional[int]) -> int:
    """How many lines the engine may make at once, from the free graphics memory and the model: one for the base, one more for each `PER_EXTRA_SLOT` that fits after `HEADROOM`.
    One when the memory is unknown or tight (never fewer than one, never more than MAX_SLOTS). No player setting."""
    if not free_bytes or model not in BASE_PEAK:
        return 1
    room = free_bytes - HEADROOM - BASE_PEAK[model]
    return max(1, min(MAX_SLOTS, 1 + int(room // PER_EXTRA_SLOT))) if room > 0 else 1


def free_vram_bytes() -> Optional[int]:
    row = _nvidia_query("memory.free")
    try:
        return int(float(row[0])) * 1024 * 1024 if row else None
    except (ValueError, IndexError):
        return None


def loopback_address() -> str:
    """A random address in 127.0.0.0/8 (Windows and Linux answer on all of it): a web page that can only guess 127.0.0.1 or localhost does not find the engine."""
    return f"127.{random.randint(1, 254)}.{random.randint(1, 254)}.{random.randint(2, 254)}"


def free_port(host: str) -> int:
    """A port the OS says is free on that address now. (Between this and the engine binding it another program could take it: `SecondEngine.start` checks and tries again.)"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return s.getsockname()[1]


def port_owners(host: str, port: int) -> set:
    """The ids of EVERY program listening on host:port (an empty set when none, or it can't be told). Windows lets a second program bind a port that is already listening, so one
    owner is not enough: the engine's port must have exactly our child on it."""
    try:
        out = hidden_process.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, timeout=20).stdout
    except Exception:
        return set()
    want, found = f"{host}:{port}", set()
    for line in out.splitlines():
        p = line.split()
        if len(p) >= 5 and p[0].upper() == "TCP" and p[1] == want and p[3].upper() == "LISTENING":
            try:
                found.add(int(p[4]))
            except ValueError:
                pass
    return found


_DEVICE = re.compile(r"ggml_vulkan:\s*(\d+)\s*=\s*(.+?)\s*\((.*?)\)\s*\|\s*uma:\s*(\d)")
_BACKEND = re.compile(r"backend:\s*Vulkan(\d+)")


def parse_card(log: str) -> dict:
    """What the engine's own start-up lines say: {"devices": [(index, name, vendor, integrated)], "used": index or None}. The engine prints every graphics device it found and the one it
    uses ("backend: Vulkan0")."""
    devices = [(int(m.group(1)), m.group(2), m.group(3), m.group(4) == "1") for m in _DEVICE.finditer(log)]
    b = _BACKEND.search(log)
    return {"devices": devices, "used": int(b.group(1)) if b else None}


def card_verdict(info: dict) -> tuple:
    """(ok, the card's name or "", reason). Not ok when the log doesn't say which card is used, or when an integrated card is used while a real one is present."""
    used, devices = info.get("used"), info.get("devices") or []
    if used is None or not devices:
        return False, "", "the engine did not say which graphics card it uses"
    mine = next((d for d in devices if d[0] == used), None)
    if mine is None:
        return False, "", "the card it uses is not in its own list"
    if mine[3] and any(not d[3] for d in devices):
        return False, mine[1], f"it uses {mine[1]} (an integrated card) although a separate card is present"
    return True, mine[1], ""


def wav_of(pcm: bytes, rate: int = 24000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


class SlotGate:
    """The engine's slots: strictly first come, first served (a heavy line at the head is never overtaken forever), each line takes `weight` slots (a line with emotion strength
    above 1 takes two, as the engine counts it). A wait is bounded: past it the line gets EngineBusy."""

    def __init__(self, capacity: int = 1):
        self.capacity, self.used = max(1, capacity), 0
        self._waiters: deque = deque()

    def resize(self, capacity: int) -> None:
        self.capacity = max(1, capacity)
        self._grant()

    @property
    def waiting(self) -> int:
        return sum(1 for f, _ in self._waiters if not f.done())

    async def acquire(self, weight: int, timeout: float) -> int:
        w = max(1, min(weight, self.capacity))
        if not self._waiters and self.used + w <= self.capacity:
            self.used += w
            return w
        fut = asyncio.get_running_loop().create_future()
        entry = (fut, w)
        self._waiters.append(entry)
        try:
            await asyncio.wait_for(fut, max(0.001, timeout))
            return w
        except asyncio.TimeoutError:
            self._drop(entry)
            raise EngineBusy()
        except asyncio.CancelledError:
            if fut.done() and not fut.cancelled():
                self.release(w)                    # it was granted a moment before the cancel: give it back
            self._drop(entry)
            raise

    def _drop(self, entry) -> None:
        try:
            self._waiters.remove(entry)
        except ValueError:
            pass
        self._grant()

    def release(self, weight: int) -> None:
        self.used = max(0, self.used - weight)
        self._grant()

    def _grant(self) -> None:
        while self._waiters:
            fut, w = self._waiters[0]
            if fut.done():
                self._waiters.popleft()
                continue
            if self.used + w > self.capacity:
                break
            self._waiters.popleft()
            self.used += w
            fut.set_result(True)


class PcmBody:
    """What the doors read: the engine's raw 24 kHz 16-bit PCM, whole samples only (a split sample is carried to the next piece), with a limit on how long sound may be missing.
    `prime()` waits for the FIRST sound before the answer is handed on, so a failure before any sound can still be repaired (by the previous engine); after that it never is."""

    def __init__(self, resp, first_limit: float = FIRST_SOUND_SECONDS, stall: float = STALL_SECONDS):
        self._resp, self.first_limit, self.stall = resp, first_limit, stall
        self.began = False                       # sound has been handed on: from here on a failure is never repaired by replaying the line
        self._it = None
        self._carry = b""
        self._first: Optional[bytes] = None
        self._ended = False

    async def _next(self, limit: float) -> Optional[bytes]:
        if self._it is None:
            self._it = self._resp.content.iter_any().__aiter__()
        while not self._ended:
            try:
                piece = await asyncio.wait_for(self._it.__anext__(), limit)
            except StopAsyncIteration:
                self._ended = True
                return None
            except asyncio.TimeoutError:
                raise VoiceEngineError(504, STOPPED_LINE)
            except aiohttp.ClientError:
                raise VoiceEngineError(503, STOPPED_LINE)
            data = self._carry + piece
            self._carry = data[len(data) // 2 * 2:]
            data = data[: len(data) // 2 * 2]
            if data:
                return data
        return None

    async def prime(self) -> None:
        self._first = await self._next(self.first_limit)
        if self._first is None:
            raise VoiceEngineError(502, LINE_FAILED)          # the answer ended without any sound

    async def iter_any(self):
        if self._first is not None:
            first, self._first = self._first, None
            self.began = True
            yield first
        while True:
            data = await self._next(self.stall)
            if data is None:
                return
            self.began = True
            yield data


class _Response:
    """Looks like the other engine's answer to the doors: `headers` (with `X-Sample-Rate`, which `voice_inworld.engine_pieces` reads) and `content.iter_any()`."""

    def __init__(self, body: PcmBody, rate: int):
        self.headers = {"Content-Type": "audio/pcm", "X-Sample-Rate": str(rate)}
        self.content = body
        self.status = 200


# ---------------------------------------------------------------------------------------------------------------------------------
# The engine
# ---------------------------------------------------------------------------------------------------------------------------------
class SecondEngine:
    def __init__(self, host, pins: Optional[dict] = None, launcher: Optional[Callable[[Path, list], list]] = None, free_vram_fn: Callable[[], Optional[int]] = free_vram_bytes,
                 owner_fn: Callable[[str, int], set] = port_owners, address_fn: Callable[[], str] = loopback_address):
        self.host = host                                  # the VoiceEngine: its folder, download store, clip store, log and the previous engine
        self.pins = pins or PINS
        self._launcher = launcher or (lambda exe, args: [str(exe)] + args)
        self._free_vram_fn, self._owner_fn, self._address_fn = free_vram_fn, owner_fn, address_fn
        self.state = "off"                                # off | installing | starting | ready | failed
        self.detail = ""
        self.proc = None
        self.addr, self.port = "", 0
        self.slots_now = 1
        self.gate = SlotGate(1)
        self.card = ""
        self.card_ok: Optional[bool] = None
        self.sample_rate = 24000
        self.restarts: list = []
        self.job: Optional[dict] = None
        self._lock = asyncio.Lock()
        self._watch_task: Optional[asyncio.Task] = None
        self._session: Optional[aiohttp.ClientSession] = None
        self._stopping = False
        self._last_previous = 0.0
        self.previous_started = False

    # ---- the choice and the files ----
    def _choice(self) -> dict:
        d = self.host._read_state().get("engine2")
        return d if isinstance(d, dict) else {}

    def model(self) -> str:
        m = self._choice().get("model")
        return m if m in MODEL_KEYS else DEFAULT_MODEL

    def wants(self) -> bool:
        """The player chose it AND the voice is Breeze (the only voice it speaks)."""
        return bool(self._choice().get("use")) and self.host.model_key == "breeze" and getattr(self.host, "own", None) is None and self.installed()

    def choose(self, use: bool, model: Optional[str] = None) -> None:
        c = dict(self._choice())
        c["use"] = bool(use)
        if model in MODEL_KEYS:
            c["model"] = model
        self.host._write_state(engine2=c)

    @property
    def folder(self) -> Path:
        return self.host.folder / "engine2"

    @property
    def exe_dir(self) -> Path:
        return self.folder / "current"

    def exe(self) -> Optional[Path]:
        for p in self.exe_dir.rglob(ENGINE_EXE) if self.exe_dir.is_dir() else ():
            return p
        return None

    def model_path(self, key: Optional[str] = None) -> Path:
        return self.folder / "models" / self.pins[key or self.model()].name

    def installed(self, model: Optional[str] = None) -> bool:
        return self.exe() is not None and self.model_path(model).is_file() and self._choice().get("tag") == ENGINE_TAG

    def active(self) -> bool:
        """The engine lines go to now: chosen, installed and passed every check."""
        return self.state == "ready" and self.proc is not None and self.proc.poll() is None

    def slots(self) -> int:
        return self.slots_now if self.active() else 1

    def log(self, msg: str) -> None:
        self.host.log(msg)

    # ---- install: downloaded and checked first, swapped in only when whole ----
    async def install(self, source=None, model: Optional[str] = None) -> bool:
        """Fetch (pinned, verified) and set up the engine and one model. Returns True when it is installed; on any failure it says why in the log, `detail` holds the plain sentence, and
        what worked before is left exactly as it was (a half-made folder is removed)."""
        model = model if model in MODEL_KEYS else self.model()
        source = source or InternetSource(device="this PC", log=self.log, what="the second Breeze engine's files")
        self.state, self.detail, self.job = "installing", "", {"step": "download", "done": 0, "total": 0}
        staged = self.folder / "staging"
        try:
            specs = [self.pins["zip"], self.pins[model]]
            self.job["total"] = sum(s.size for s in specs)
            done = {"n": 0}

            def on_bytes(n: int) -> None:
                self.job["done"] = done["n"] + n

            for s in specs:
                await self.host.store.get(s, source, on_bytes)
                done["n"] += s.size
            self.job["step"] = "unpack"
            if staged.exists():
                self.host._remove_own_folder(staged)
            await asyncio.to_thread(unpack_archive, self.host.store.path_of(self.pins["zip"].name), staged)
            exe = next(iter(staged.rglob(ENGINE_EXE)), None)
            if exe is None:
                raise VoiceEngineError(502, "Incomplete engine download · The second Breeze engine download was missing the expected program.")
            self.job["step"] = "check"
            await self._can_run(exe)
            self.folder.mkdir(parents=True, exist_ok=True)
            link_or_copy(self.host.store.path_of(self.pins[model].name), self.model_path(model))
            old, prev = self.exe_dir, self.folder / "previous"
            if old.exists():
                if prev.exists():
                    self.host._remove_own_folder(prev)
                os.replace(old, prev)
            os.replace(staged, old)
            c = dict(self._choice())
            c.update(tag=ENGINE_TAG, model=model)
            self.host._write_state(engine2=c)
            self.state, self.job = "off", None
            self.log(f"The second Breeze engine {ENGINE_TAG} is installed ({model}).")
            return True
        except asyncio.CancelledError:
            raise
        except Exception as e:
            plain = e.message if isinstance(e, VoiceEngineError) else NOT_BLOCKED if isinstance(e, OSError) else DOWNLOAD_FAILED
            if not isinstance(e, VoiceEngineError) and not isinstance(e, OSError):
                plain = DOWNLOAD_FAILED
            self.log(f"The second Breeze engine's install failed ({e.__class__.__name__}): {getattr(e, 'message', str(e))[:200]}")
            if staged.exists():
                self.host._remove_own_folder(staged)
            self.state, self.detail, self.job = "off", plain, None
            return False

    async def _can_run(self, exe: Path) -> None:
        """Does the program run at all (a security program may have taken it away or refused it)? `--help` is asked and must answer."""
        try:
            r = await asyncio.to_thread(lambda: hidden_process.run(self._launcher(exe, ["--help"]), capture_output=True, text=True, timeout=30, cwd=str(exe.parent)))
        except (OSError, subprocess.SubprocessError):
            raise VoiceEngineError(502, NOT_BLOCKED)
        if not (r.stdout or r.stderr):
            raise VoiceEngineError(502, NOT_BLOCKED)

    # ---- start: "started" is not "ready" ----
    async def start(self) -> bool:
        """Start the engine and run every check. True only when it is ready; on a failure the plain reason is in `detail`, the process is stopped, and the caller keeps (or starts) the
        previous engine."""
        async with self._lock:
            if self.active():
                return True                                   # a healthy engine is never restarted by a second caller
            await self._stop_locked()
            if not self.installed():
                self.state, self.detail = "failed", START_FAILED
                return False
            self.state, self.detail, self._stopping = "starting", "", False
            first = not self._choice().get("first_run_done")
            limit = FIRST_LAUNCH_SECONDS if first else LAUNCH_SECONDS
            free = await asyncio.to_thread(self._free_vram_fn)
            self.slots_now = choose_slots(self.model(), free)
            self.gate.resize(self.slots_now)
            for attempt in range(PORT_TRIES):
                await self._kill_child()                            # (a try that did not pass leaves nothing running)
                try:
                    if await self._launch(limit):
                        c = dict(self._choice())
                        c["first_run_done"] = True
                        self.host._write_state(engine2=c)
                        self.state, self.detail = "ready", ""
                        self._watch_task = asyncio.ensure_future(self._watch(self.proc))
                        self.log(f"The second Breeze engine is ready ({self.model()}, {self.slots_now} line(s) at once, card: {self.card or 'unknown'}).")
                        return True
                    if self.state == "failed":
                        break
                except asyncio.CancelledError:
                    await self._stop_locked()
                    raise
            await self._stop_locked()
            if self.state != "failed":
                self.state, self.detail = "failed", START_FAILED
            return False

    async def _launch(self, limit: float) -> bool:
        """One try: a random loopback address and a free port, the program started on them, then every readiness check. False means "try another port" (a port taken between our check
        and the engine's bind, or somebody else's service answering there); self.state == "failed" means stop trying."""
        self.addr = self._address_fn()
        try:
            self.port = await asyncio.to_thread(free_port, self.addr)
        except OSError:
            return False
        exe, logf = self.exe(), self.folder / "engine2-stdout.log"
        self.folder.mkdir(parents=True, exist_ok=True)
        out = open(logf, "wb")
        voices = self.folder / "voices"
        voices.mkdir(exist_ok=True)
        args = [str(self.model_path()), "--host", self.addr, "--port", str(self.port), "--ws-port", "-1", "--voices-dir", str(voices), "--parallel", str(self.slots_now)]
        try:
            self.proc = hidden_process.popen(self._launcher(exe, args), cwd=str(exe.parent), stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT)
        except OSError:
            out.close()
            self.state, self.detail = "failed", NOT_BLOCKED
            return False
        finally:
            pass
        self._record_pid(self.proc.pid, exe.name)
        deadline = time.time() + limit
        session = await self._http()
        health = None
        try:
            last_owner_check = time.time()
            while time.time() < deadline:
                if time.time() - last_owner_check > 2.0 and os.name == "nt":          # somebody else listening on our port (Windows lets two programs share one): this port is not ours
                    last_owner_check = time.time()
                    others = (await asyncio.to_thread(self._owner_fn, self.addr, self.port)) - {self.proc.pid}
                    if others:
                        self.log(f"Another program is listening on the port picked for the second Breeze engine (id {sorted(others)[0]}); trying another.")
                        return False
                if self.proc.poll() is not None:                   # gone: a bind that lost the race, or a crash
                    text = self._log_text()
                    if re.search(r"address already in use|bind|listen", text, re.I) and "listening" not in text:
                        self.log(f"The second Breeze engine could not take its port ({self.port}); trying another.")
                        return False
                    self.log(f"The second Breeze engine ended while starting (exit code {self.proc.returncode}).")
                    self.state, self.detail = "failed", START_FAILED
                    return False
                try:
                    async with session.get(f"http://{self.addr}:{self.port}/health", timeout=aiohttp.ClientTimeout(total=3)) as r:
                        j = await r.json(content_type=None) if r.status == 200 else None
                    if isinstance(j, dict) and j.get("status") == "ok" and isinstance(j.get("sample_rate"), int):          # (v0.1.7's health has no `loaded`; a later one does)
                        health = j
                        break
                    if j is not None:                             # something answers there, and it is not the engine's shape
                        raise _Foreign()
                except _Foreign:
                    self.log("An unexpected service answers on the port picked for the second Breeze engine; it was not used.")
                    return False
                except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
                    pass
                await asyncio.sleep(0.25)
            if health is None:
                self.log("The second Breeze engine took too long to get ready.")
                self.state, self.detail = "failed", START_FAILED
                return False
            owners = await asyncio.to_thread(self._owner_fn, self.addr, self.port)
            if owners != {self.proc.pid} and os.name == "nt":    # the child must be the ONLY one that owns the port
                self.log(f"The port picked for the second Breeze engine belongs to another program (ids {sorted(owners)}), not only to the engine we started ({self.proc.pid}); not used.")
                return False
            if health.get("loaded") is False:
                self.state, self.detail = "failed", START_FAILED
                return False
            self.sample_rate = int(health.get("sample_rate") or 24000)
            ok, name, why = card_verdict(parse_card(self._log_text()))
            self.card, self.card_ok = name, ok
            if not ok:
                self.log(f"The second Breeze engine is not used: {why}.")
                self.state, self.detail = "failed", NO_CARD
                return False
            if not await self._test_line():
                self.state, self.detail = "failed", START_FAILED
                return False
            return True
        finally:
            out.close()

    def _log_text(self) -> str:
        try:
            return (self.folder / "engine2-stdout.log").read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    async def _test_line(self) -> bool:
        """One short test line must make sound."""
        try:
            n = 0
            async with self._post_form({"text": "Ready."}, timeout=60) as resp:
                async for piece in resp.content.iter_any():
                    n += len(piece)
            return n > 1000
        except (VoiceEngineError, aiohttp.ClientError, asyncio.TimeoutError):
            self.log("The second Breeze engine's test line made no sound.")
            return False

    async def _http(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None, sock_connect=3))
        return self._session

    # ---- stop: only the program we started, by its id ----
    def _record_pid(self, pid: int, image: str) -> None:
        try:
            (self.folder / "engine2.pid").write_text(json.dumps({"pid": pid, "image": image}), encoding="utf-8")
        except OSError:
            pass

    async def stop(self) -> None:
        async with self._lock:
            self._stopping = True
            await self._stop_locked()

    async def _kill_child(self) -> None:
        """Stop the program of the last try, by its id (never by name)."""
        proc = self.proc
        if proc is not None and proc.poll() is None:
            await asyncio.to_thread(kill_tree_sync, proc.pid)
            for _ in range(40):
                if proc.poll() is not None:
                    break
                await asyncio.sleep(0.1)
        self.proc = None

    async def _stop_locked(self) -> None:
        if self._watch_task is not None:
            self._watch_task.cancel()
            self._watch_task = None
        proc = self.proc
        if proc is not None and proc.poll() is None:
            await asyncio.to_thread(kill_tree_sync, proc.pid)
            for _ in range(40):
                if proc.poll() is not None:
                    break
                await asyncio.sleep(0.1)
        self.proc = None
        # an engine an earlier run left behind: stopped by the id it wrote down, and only when that id still belongs to the same program
        try:
            d = json.loads((self.folder / "engine2.pid").read_text(encoding="utf-8"))
            pid, image = int(d["pid"]), str(d.get("image") or "")
            if same_image(await asyncio.to_thread(process_image, pid), image):
                await asyncio.to_thread(kill_tree_sync, pid)
            (self.folder / "engine2.pid").unlink(missing_ok=True)
        except (OSError, ValueError, KeyError, TypeError):
            pass
        if self.state in ("ready", "starting"):
            self.state = "off"

    async def close(self) -> None:
        await self.stop()
        if self._session is not None and not self._session.closed:
            await self._session.close()

    # ---- a crash: limited restarts, then back to the previous engine ----
    async def _watch(self, proc) -> None:
        try:
            while proc.poll() is None:
                await asyncio.sleep(0.5)
        except asyncio.CancelledError:
            return
        if self._stopping or proc is not self.proc:
            return
        self.log(f"The second Breeze engine stopped by itself (exit code {proc.returncode}).")
        self.state, self.detail = "failed", START_FAILED
        self._sync_host(False)
        now = time.time()
        self.restarts = [t for t in self.restarts if now - t < RESTART_WINDOW_SECONDS] + [now]
        if len(self.restarts) <= RESTARTS_ALLOWED:
            await asyncio.sleep(1.0)
            asyncio.ensure_future(self._restart())
        else:
            self.log(GAVE_UP)
            self.detail = GAVE_UP
            self.choose(False)                              # the choice goes back to audio.cpp (the player can choose it again)
            asyncio.ensure_future(self.host.start())        # and the previous engine is started

    def _sync_host(self, ok: bool) -> None:
        """The voice card and the doors read the host's own state: it says ready only while some engine really is."""
        h = self.host
        if ok:
            h.state, h.detail = "ready", ""
        elif not (h.proc and h.proc.poll() is None):
            h.state, h.detail = "died", START_FAILED

    async def _restart(self) -> None:
        if self._stopping:
            return
        if await self.start():
            self._sync_host(True)
            if self.previous_started:                       # the previous engine was started only to cover the gap: never both loaded together
                self.previous_started = False
                await self.host._stop_quietly(keep_state=True, second=False)
                self._sync_host(True)
        else:
            self.log("The second Breeze engine did not come back; lines go to the previous engine while it is running.")

    # ---- asking it ----
    @asynccontextmanager
    async def _post_form(self, fields: dict, ref_wav: Optional[bytes] = None, weight: int = 1, timeout: float = 120, wait: float = BUSY_WAIT_SECONDS):
        """One request, holding its slots until the answer has been read: yields a `_Response` (raw PCM). A 409 "busy" is waited out for a bounded time."""
        if self.proc is None or self.proc.poll() is not None:
            raise VoiceEngineError(503, NOT_RUNNING)
        began = time.time()
        held = await self.gate.acquire(weight, wait)
        try:
            session = await self._http()
            while True:
                form = aiohttp.FormData()
                for k, v in fields.items():
                    form.add_field(k, str(v))
                if ref_wav is not None:
                    form.add_field("ref_audio", ref_wav, filename="ref.wav", content_type="audio/wav")
                try:
                    async with session.post(f"http://{self.addr}:{self.port}/v1/audio/speech", data=form, timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                        if r.status == 409:
                            if time.time() - began > wait:
                                raise EngineBusy()
                            await asyncio.sleep(0.1)
                            continue
                        if r.status != 200:
                            raise VoiceEngineError(502 if r.status != 503 else 503, LINE_FAILED)
                        body = PcmBody(r)
                        try:
                            yield _Response(body, self.sample_rate)
                            return
                        except (aiohttp.ClientError, asyncio.TimeoutError):
                            raise VoiceEngineError(503, STOPPED_LINE)
                except asyncio.TimeoutError:
                    raise VoiceEngineError(504, STOPPED_LINE)
                except aiohttp.ClientError:
                    raise VoiceEngineError(503, NOT_RUNNING)
        finally:
            self.gate.release(held)

    def _fields(self, body: dict) -> tuple:
        """The audio.cpp-shaped request body the existing code builds (`_speech_body`: tags turned into a direction, strength, seed, clip and its words) as this engine's form."""
        f = {"text": body["input"]}
        if body.get("instruct"):
            f["instruction"] = body["instruct"]
        if body.get("reference_text"):
            f["ref_text"] = body["reference_text"]
        if body.get("seed") is not None:
            f["seed"] = body["seed"]
        weight = 1
        if body.get("guidance_scale") and float(body["guidance_scale"]) > 1:
            f["cfg_scale"] = body["guidance_scale"]
            weight = 2                                     # a line with guidance counts as two slots, as the engine counts it
        ref = base64.b64decode(body["voice_ref"]["data"]) if body.get("voice_ref") else None
        return f, ref, weight

    @asynccontextmanager
    async def open_speech(self, text: str, ref_wav: Optional[bytes] = None, *, voice: Optional[str] = None, busy_timeout_ms: Optional[int] = None, timeout: float = 120,
                          guidance_scale=None, temperature=None, seed=None, top_p=None, exact: Optional[dict] = None, **_ignored):
        """What the doors call (the same name and shape as `VoiceEngine.open_speech`): yields the engine's answer to read in pieces. A failure BEFORE the first sound is tried once on
        audio.cpp (when that is running), so the NPC still speaks; AFTER sound began nothing is replayed."""
        host, sent = self.host, ref_wav
        ref = host.clips.resolve(voice, sent)
        words = await host._line_words(voice, ref)
        body = host._speech_body(text, ref, temperature, seed, top_p, None, words, guidance_scale, exact=exact)
        fields, clip, weight = self._fields(body)
        wait = min(BUSY_WAIT_SECONDS, (busy_timeout_ms or 10000) / 1000.0)
        opened = False
        try:
            async with self._post_form(fields, clip, weight, timeout, wait) as resp:
                await resp.content.prime()                  # the first sound is waited for HERE, so a failure before it can still be repaired below
                opened = True
                yield resp
            return
        except (VoiceEngineError, EngineBusy) as e:
            if opened:
                raise                                       # sound had begun: never replay the line
            if not await self._fallback_ready():
                raise
            self.log(f"The second Breeze engine failed before the first sound ({e.message}); this line is being made by the previous engine.")
        async with host.open_speech(text, ref_wav, voice=voice, busy_timeout_ms=busy_timeout_ms, timeout=timeout, guidance_scale=guidance_scale, temperature=temperature,
                                    seed=seed, top_p=top_p, stream=True, exact=exact, _direct=True) as r:
            yield r

    async def _fallback_ready(self) -> bool:
        """The previous engine (audio.cpp) is running, so a line can be tried there. When it is not, and the second engine's program is gone, it is started in the background so the
        lines after this one have it."""
        h = self.host
        if h.proc and h.proc.poll() is None:
            return True
        if self.proc is None or self.proc.poll() is not None:
            self._start_previous()
        return False

    def _start_previous(self) -> None:
        now = time.time()
        if now - self._last_previous < RESTART_WINDOW_SECONDS / 10:
            return
        self._last_previous = now
        self.previous_started = True
        self.log("The second Breeze engine is not running; the previous voice engine is being started for the lines that follow.")
        asyncio.ensure_future(self.host.start(_previous=True))

    async def synthesize(self, text: str, ref_wav: Optional[bytes] = None, *, voice: Optional[str] = None, busy_timeout_ms: Optional[int] = None, timeout: float = 60,
                         guidance_scale=None, temperature=None, seed=None, top_p=None, exact: Optional[dict] = None, **_ignored) -> SpeechResult:
        """A whole line as a WAV (the complete-file interface the OpenAI-style door uses)."""
        t0 = time.time()
        pcm = bytearray()
        async with self.open_speech(text, ref_wav, voice=voice, busy_timeout_ms=busy_timeout_ms, timeout=timeout, guidance_scale=guidance_scale, temperature=temperature, seed=seed,
                                    top_p=top_p, exact=exact) as r:
            if "X-Sample-Rate" in r.headers:
                async for piece in r.content.iter_any():
                    pcm += piece
                rate = int(r.headers["X-Sample-Rate"])
            else:                                          # the previous engine answered (a fallback): a whole WAV or its stream
                data = await r.read() if hasattr(r, "read") and "event-stream" not in (r.headers.get("Content-Type") or "") else b""
                if data:
                    return SpeechResult(wav=data, wall_ms=(time.time() - t0) * 1000)
                from voice_inworld import engine_pieces
                rate = 24000
                async for p, rate in engine_pieces(r):
                    pcm += p
        wall = (time.time() - t0) * 1000
        audio = len(pcm) / 2 / rate * 1000
        return SpeechResult(wav=wav_of(bytes(pcm), rate), wall_ms=wall, audio_ms=audio, rtf=(wall / audio) if audio else None)

    def status(self) -> dict:
        c = self._choice()
        return {"state": self.state, "detail": self.detail, "installed": self.installed(), "use": bool(c.get("use")), "model": self.model(), "slots": self.slots(),
                "card": self.card, "cardOk": self.card_ok, "waiting": self.gate.waiting, "tag": ENGINE_TAG}


class _Foreign(Exception):
    """Something that is not the engine answers on the port."""
