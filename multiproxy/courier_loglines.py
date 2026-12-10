"""The lines the Courier's own log owes a support question (2026-12-07): what a voice setup asked for and how it ended, the graphics card and engine
this device runs with, every refusal with its reason, and how a download or install here ended.

A tester's second PC would not set up a voice and its log said only that the license had been accepted. Everything here follows two rules: a few clear
lines (nothing that repeats every few seconds), and nothing private (every reason goes through `clean_reason`: no folders, nothing that looks like a key;
the log's own formatter masks pairing codes and tokens on top of that)."""
import asyncio
import json
import re
import time
from contextvars import ContextVar
from typing import Any, Callable, Optional

from courier_events import clean_reason

REASON_CHARS = 220
REPEAT_QUIET_S = 600.0          # the same refusal, or the same graphics reading again, is not written twice within this
NOTHING_FOLLOWED_S = 600.0      # a voice setup that asked for the file list and then did nothing (the main device may be downloading the files first, so this is generous)


def _size(n: Any) -> str:
    try:
        n = float(n)
    except (TypeError, ValueError):
        return "size unknown"
    if n >= 1e9:
        return f"{n / 1e9:.1f} GB"
    return f"{n / 1e6:.0f} MB" if n >= 1e6 else f"{max(1, round(n / 1e3))} KB"


def reason(text: Any) -> str:
    """A screen sentence as a log reason: no formatting marks, one line, no paths or keys."""
    return clean_reason(str(text or "").replace("**", ""), REASON_CHARS) or "no reason given"


def _plain(text: Any, limit: int = 80) -> str:
    """A name that came over the network: printable characters only, so it can never start a second log line."""
    return "".join(c for c in str(text or "") if c.isprintable())[:limit]


# ---- refusals -----------------------------------------------------------------------------------------------------------------------
SAID: ContextVar[str] = ContextVar("courier_refusal", default="")          # what courier._err last said while answering this request

# These relay what a program on this device answered, which can quote what was being said in the game: only a reason the Courier wrote itself is logged for them.
_RELAYS = ("/chat/completions", "/voice/speak", "/voice/preview", "/voice/sample", "/decisions/answer")


class Refusals:
    """One line for every request this Courier answers with an error: what was asked and why not. The same one again within ten minutes is not repeated."""

    def __init__(self, log, clock: Callable[[], float] = time.monotonic):
        self.log, self._clock = log, clock
        self._seen: dict = {}

    def note(self, method: str, path: str, response: Any) -> Optional[str]:
        try:
            status = int(getattr(response, "status", 200))
            if status < 400:
                return None
            why = SAID.get()
            if not why and not any(r in path for r in _RELAYS):
                body = getattr(response, "body", None)
                if isinstance(body, (bytes, bytearray)) and len(body) <= 20_000:
                    try:
                        err = json.loads(body).get("error")
                        why = err.get("message") if isinstance(err, dict) else err
                    except (ValueError, AttributeError):
                        why = ""
            path = _plain(re.sub(r"[^ -~]", "?", path), 120)          # (a path is the caller's text)
            line = f"Request refused: {_plain(method, 8)} {path} ({status}): {reason(why)}"
            now = self._clock()
            if now - self._seen.get(line, -REPEAT_QUIET_S) < REPEAT_QUIET_S:
                return None
            if len(self._seen) > 200:
                self._seen.clear()
            self._seen[line] = now
            self.log.warning(line)
            return line
        except Exception:
            return None          # a log line never breaks the answer


# ---- how a job here ended -------------------------------------------------------------------------------------------------------------
def watch_job(log, job: Any, what: str) -> None:
    """Write one line when this install or download job ends: finished, cancelled, or failed and why. `job` is an engine's job object (state, error, reason, task)."""
    task = getattr(job, "task", None)
    if task is None:
        return

    def ended(t) -> None:
        try:
            if getattr(job, "state", "") == "paused":
                log.info(f"{what} paused")
            elif t.cancelled() or job.state == "cancelled":
                log.info(f"{what} cancelled")
            elif job.state == "done":
                log.info(f"{what} finished")
            else:
                more = getattr(job, "reason", "")
                log.warning(f"{what} failed: {reason(job.error)}" + (f" ({reason(more)})" if more else ""))
        except Exception:
            pass
    task.add_done_callback(ended)


# ---- a voice setup -------------------------------------------------------------------------------------------------------------------
class VoiceSetup:
    """What the main device asked for when it set up a voice here, the files with their sizes, and how it ended. The main device marks the request that opens a
    setup (`fit?setup=...`); looking at what a setup would need is not logged."""

    def __init__(self, log, progress: Callable[[], int] = lambda: 0, wait_s: float = NOTHING_FOLLOWED_S):
        self.log, self.progress, self.wait_s = log, progress, wait_s
        self.voice = ""                      # the voice being set up; "" = no setup waiting for its install
        self._timer: Optional[asyncio.TimerHandle] = None
        self._seen = 0

    def asked(self, name: str, way: str, source: str, files: list, build: str, engine_version: str, fit_reasons: list, refused: bool) -> None:
        self._stop()
        how = "the main device sends the files" if source == "gaming-pc" else "this device downloads the files itself"
        self.log.info(f"Voice setup asked: {_plain(name)}" + (f", {_plain(way)}" if way else "") + f"; {how}; engine {engine_version}" + (f", build {build}" if build else ""))
        for f in files[:12]:
            self.log.info(f"Voice setup file: {_plain(f.get('name'), 120)} ({_size(f.get('size'))}, {'already here' if f.get('have') else 'needed'})")
        if refused:
            self.log.warning(f"Voice setup refused by this device: {reason(' '.join(fit_reasons))}")
            return
        self.voice = _plain(name)
        self._arm()

    def _arm(self) -> None:
        try:
            self._seen = self.progress()
            self._timer = asyncio.get_running_loop().call_later(self.wait_s, self._waited)
        except Exception:
            self._timer = None

    def _waited(self) -> None:
        self._timer = None
        try:
            if self.progress() != self._seen:          # files are still arriving: look again later
                self._arm()
                return
        except Exception:
            pass
        mins = max(1, round(self.wait_s / 60))
        self.log.warning(f"Voice setup of {self.voice}: nothing has followed for {mins} minute{'s' if mins != 1 else ''} (no file arrived and no install was asked for)")
        self.voice = ""

    def _stop(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
        self._timer, self.voice = None, ""

    def install_asked(self) -> None:
        self._stop()

    def refused(self, why: Any) -> None:
        self._stop()
        self.log.warning(f"Voice setup refused by this device: {reason(why)}")

    def ended_by_main(self, why: Any, cancelled: bool = False) -> None:
        self._stop()
        if cancelled:
            self.log.info("Voice setup cancelled on the main device")
        else:
            self.log.warning(f"Voice setup stopped by the main device: {reason(why)}")

    def close(self) -> None:
        self._stop()


# ---- the graphics card and the engine --------------------------------------------------------------------------------------------------
class Graphics:
    """The graphics card(s), driver, CUDA and engine build of this device: written at start, and again only when that reading changes."""

    def __init__(self, log, engine_fn: Callable[[], Optional[dict]], clock: Callable[[], float] = time.monotonic):
        self.log, self.engine_fn, self._clock = log, engine_fn, clock
        self._now: Optional[tuple] = None
        self._said: dict = {}

    def note(self, gpus: list, system: str) -> list:
        try:
            from voice_engine import graphics_card_lines
            rows = [g for g in (gpus or []) if isinstance(g, dict)][:8]
            first = next((g for g in rows if g.get("driver") or g.get("cuda")), rows[0] if rows else {})
            cards = [{"name": g.get("name"), "memory_mb": g.get("memory_total_mb"), "vendor": g.get("vendor") or _vendor(g.get("name"))} for g in rows]
            lines = graphics_card_lines(cards, first.get("driver"), first.get("cuda"), system)
            engine = self.engine_fn() or {}
            have = f"llama.cpp installed: {_plain(engine.get('build'), 24)} ({_plain(engine.get('kind'), 24)})" if engine.get("build") else "llama.cpp not installed"
            lines[0] = f"{lines[0]}; {have}"
            reading = tuple(lines)
            if reading == self._now:
                return []
            changed = self._now is not None
            self._now = reading
            now = self._clock()
            if changed and now - self._said.get(reading, -REPEAT_QUIET_S) < REPEAT_QUIET_S:          # (a reading that flickers is not written each time)
                return []
            if len(self._said) > 50:
                self._said.clear()
            self._said[reading] = now
            out = [("Graphics reading changed. " if changed else "") + line for line in lines]
            for line in out:
                self.log.info(line)
            return out
        except Exception:
            return []          # never breaks the report


def _vendor(name: Any) -> str:
    import gpu_choice
    return gpu_choice.vendor_of(str(name or ""))
