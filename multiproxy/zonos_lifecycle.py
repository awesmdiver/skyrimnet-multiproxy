"""The life of a voice line for the managed Zonos voice engine (step 2 of the Zonos build order, 2026-11-21). NOT wired into any page, setting or route yet: a self-contained module that the
endpoint in MultiProxy will call, with a fake engine in its tests (tests/zonos_fakes.py) and a Gradio-shaped test endpoint (tests/zonos_lifecycle_server.py).

Why it exists: docs/roadmap/zonos-skyrimnet-contract.md. SkyrimNet reads the event stream of a line for 15 s, and when that times out it reads THE SAME EVENT again after 0.5 s and again after
1.0 s (three reads, 46.5 s), then drops the line and never asks again; a stop closes the read and is never re-read. A slow line must therefore never build a queue of dead work, a retry must never
start new work or be answered with an error, and a model change must never answer a line with the wrong model.

The pieces (all state lives in `LineManager`, one lock, no threads of its own, an injected clock so tests need no sleeping):
  * Jobs: one per event id, with the model it asked for pinned. `submit()` never returns an error to SkyrimNet: a refused line is a job whose first read answers `event: error` (that drops only
    that line). A re-read replays the result for `keep_result_s` after it is made.
  * Deadline and abandonment: a line lives `deadline_s` (46.5 + 2 s margin) from its first read. It is abandoned when its stream closed and the same event was not read again within
    `reread_grace_s` (2 s: longer than SkyrimNet's 1.0 s wait), at the deadline, or when it was never read. Waiting: removed, never started. Running: interrupted if the engine can be interrupted
    safely, otherwise left to finish and its result thrown away.
  * Admission: refused at once (and logged) when the device is offline, the model failed to load a moment ago, free graphics memory is short, the waiting list is full (`max_waiting`), or the
    engine's own estimate says the line cannot be finished before its deadline.
  * One model at a time: `switching` is a state machine (see MODEL STATES below). Unload before load. The short silent clip is answered ONLY while the new model is genuinely unloading/loading.
The engine (real or fake) is a small non-blocking interface, see `Engine` below. Everything here is thread-safe."""
import collections
import logging
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

SILENT = "silent"          # the result of a line answered with the short silent clip

# ---- the plain lines this module logs and hands to the endpoint (the design side words the final text) --------------------------------------------------------------------------
MSG = {
    "offline": "Voice device offline · The device making voices is offline.",
    "memory": "Not enough graphics memory · Not enough free graphics memory on `{device}` for this voice model. Close another AI engine or pick another device.",
    "busy": "Voice is busy · The voice engine is busy with other lines, so this line was skipped.",
    "too_long": "Line too long · This line is too long to make in time and was skipped.",
    "switching": "Switching voice model · Voice engine is switching voice models right now, so this line was skipped.",
    "other_model_busy": "Voice is busy · Voice engine is finishing a long line for another voice model, so this line was skipped.",
    "model_changed": "Voice model changed · The voice model changed, so this line was skipped.",
    "load_failed": "Voice model didn't load · Couldn't load the voice model (`{reason}`), so this line was skipped.",
    "engine_failed": "Voice line not made · The voice engine couldn't make this line.",
    "stopped": "Line stopped · This line was stopped.",
    "expired": "Line unavailable · This line is no longer available.",
    "unknown": "Unknown line · The voice engine doesn't recognize this line.",
}


class Engine:
    """What the manager needs from an engine (the real one wraps zonos_engine behind the same shape; tests/zonos_fakes.py has a fake). Every method returns at once; results arrive later through
    the callbacks, called by whoever drives the engine (never while the manager holds its lock for longer than one call).
        status() -> {"online": bool, "memory_free_mb": int, "device": str}
        model_memory_mb(model) -> int                          graphics memory the model needs once loaded
        load_seconds(model) -> float                           an estimate, used by admission
        estimate_seconds(model, request) -> float              an estimate for making this line, used by admission
        remaining_seconds(job_id) -> float                     for the line being made now
        can_interrupt(job_id) -> bool                          can the running line be stopped safely, right now?
        cancel_line(job_id) -> bool                            stop it; True once the engine is free again
        start_line(job_id, model, request, done)               done(ok: bool, result_or_reason)
        unload(done)                                           done(ok, reason)
        load(model, done)                                      done(ok, reason)"""


@dataclass
class Config:
    deadline_s: float = 46.5 + 2.0     # SkyrimNet's three 15 s reads with 0.5 s and 1.0 s waits (46.5 s from the first read) plus 2 s of margin
    reread_grace_s: float = 2.0        # a closed stream not read again within this is a stop or a give-up (SkyrimNet re-reads after 0.5 s, then 1.0 s)
    first_read_s: float = 5.0          # a call that is never read at all is dead after this
    keep_result_s: float = 60.0        # a made line (or its refusal) stays readable this long: a re-read must always be answered
    max_waiting: int = 2               # lines waiting for the engine (not counting the one being made)
    switch_wait_s: float = 10.0        # a non-interruptible line for the old model may still need this long when a switch begins; more than that and the new line is refused
    load_failed_cooldown_s: float = 30.0   # after a failed load, lines are refused with the reason for this long, then the next line tries again
    memory_margin_mb: int = 1024       # free graphics memory that must remain after the model is loaded (raise it when the same card plays the game)
    silent_seconds: float = 0.6        # the length of the short silent clip (the endpoint makes it; SkyrimNet plays it as silence)


class Job:
    __slots__ = ("id", "model", "request", "created", "first_read", "deadline", "open_streams", "closed_at", "state", "result", "reason", "ended", "abandon_reason", "orphan")

    def __init__(self, id, model, request, now, deadline_s):
        self.id, self.model, self.request, self.created = id, model, request, now
        self.first_read = None
        self.deadline = now + deadline_s
        self.open_streams = 0
        self.closed_at = None
        self.state = "waiting"             # waiting | running | done | silent | error | abandoned
        self.result = None
        self.reason = ""
        self.ended = None
        self.abandon_reason = ""
        self.orphan = False                # abandoned while the engine could not be interrupted: its result is thrown away when it arrives


TERMINAL = ("done", "silent", "error", "abandoned")


class LineManager:
    # MODEL STATES (self.state): unloaded -> unloading (old model leaving) -> loading (new model coming) -> ready;  loading may end in failed (cooldown, then the next line tries again).
    def __init__(self, engine, clock: Callable[[], float] = time.monotonic, cfg: Optional[Config] = None, log: Optional[Callable[[str, str], None]] = None,
                 remember: Optional[Callable[[str], None]] = None, remembered_model: Optional[str] = None):
        self.engine, self.clock, self.cfg = engine, clock, cfg or Config()
        self._log = log or (lambda level, text: logging.getLogger("proxy").log(logging.INFO if level == "info" else logging.WARNING, text))
        self._remember = remember or (lambda m: None)
        self.lock = threading.RLock()
        self.jobs: dict = {}
        self.waiting = collections.deque()
        self.running: Optional[Job] = None
        self.state = "unloaded"
        self.model: Optional[str] = None             # the model that is loaded (ready)
        self.target: Optional[str] = None            # the model being unloaded-for / loaded
        self.pending_switch: Optional[str] = None    # a switch waiting for the running line of the old model to end
        self.failed_until = 0.0
        self.failed_reason = ""
        self.last_model = remembered_model           # the last model SkyrimNet asked for (remembered across restarts by the caller)
        self.counters = collections.Counter()

    # ---------------------------------------------------------------- logging
    def log(self, text, level="info"):
        self._log(level, text)

    # ---------------------------------------------------------------- start
    def startup(self):
        """No preload follows SkyrimNet (nothing it sends at game start carries the model). What the first line after a start does: if a model is remembered it is loaded now, in the background,
        so a first line for that same model finds it ready (or loading: then it gets the short silent clip); a first line for any other model starts the switch itself and gets the silent clip."""
        with self.lock:
            if self.last_model and self.state == "unloaded":
                self.log(f"Zonos: loading the voice model SkyrimNet used last ({self.last_model}) so the first line finds it ready.")
                self._begin_switch(self.last_model)

    # ---------------------------------------------------------------- the call: one job per event id
    def submit(self, event_id: str, model: str, request: Any) -> Job:
        """A line asked for with `model`. Never raises and never refuses by exception: a refused line is a job in state `error`, which the first read turns into `event: error`."""
        with self.lock:
            now = self.clock()
            self._purge(now)
            if event_id in self.jobs:
                return self.jobs[event_id]                  # the same event again: never new work
            job = Job(event_id, model, request, now, self.cfg.deadline_s)
            self.jobs[event_id] = job
            self.counters["lines"] += 1
            self.last_model = model
            self._remember(model)
            st = self.engine.status()
            if not st.get("online", True):
                return self._refuse(job, "offline", MSG["offline"])
            if self.state == "failed" and now < self.failed_until:
                return self._refuse(job, "load_failed", MSG["load_failed"].format(reason=self.failed_reason))
            if self.state in ("unloading", "loading"):
                if self.target == model:
                    return self._silent(job)                # the model is genuinely on its way: the short silent clip
                return self._refuse(job, "switching", MSG["switching"])
            if self.pending_switch is not None:
                if self.pending_switch == model:
                    self._enqueue(job)                      # waits for the old line to end, then becomes the silent clip when the load begins
                    return job
                return self._refuse(job, "switching", MSG["switching"])
            if self.state == "ready" and self.model == model:
                return self._admit(job, now)
            return self._start_switch_for(job, st, now)     # unloaded, failed (cooldown over) or ready with another model

    def _start_switch_for(self, job, st, now):
        need = self.engine.model_memory_mb(job.model)
        freed = self.engine.model_memory_mb(self.model) if (self.state == "ready" and self.model) else 0
        if st.get("memory_free_mb", 10 ** 9) + freed < need + self.cfg.memory_margin_mb:
            return self._refuse(job, "memory", MSG["memory"].format(device=st.get("device", "this device")))
        if self.running is not None and self.running.model != job.model:
            if not self.engine.can_interrupt(self.running.id) and self.engine.remaining_seconds(self.running.id) > self.cfg.switch_wait_s:
                return self._refuse(job, "other_model_busy", MSG["other_model_busy"])
        self._enqueue(job)
        self._begin_switch(job.model)
        return job

    def _admit(self, job, now):
        waiting = [j for j in self.waiting if j.state == "waiting"]
        if len(waiting) >= self.cfg.max_waiting:
            return self._refuse(job, "busy", MSG["busy"])
        ahead = sum(self.engine.estimate_seconds(j.model, j.request) for j in waiting)
        if self.running is not None:
            ahead += self.engine.remaining_seconds(self.running.id)
        if now + ahead + self.engine.estimate_seconds(job.model, job.request) > job.deadline:
            return self._refuse(job, "too_long", MSG["too_long"])
        self._enqueue(job)
        self._pump()
        return job

    def _enqueue(self, job):
        self.waiting.append(job)

    # ---------------------------------------------------------------- ending a job
    def _finish(self, job, state, result=None, reason=""):
        job.state, job.result, job.reason, job.ended = state, result, reason, self.clock()

    def _refuse(self, job, key, text):
        self.counters["refused_" + key] += 1
        self._finish(job, "error", reason=text)
        self.log(f"Zonos: a line was skipped: {text}", "warn")
        return job

    def _silent(self, job):
        self.counters["silent_clips"] += 1
        self._finish(job, "silent", result=SILENT)
        self.log(f"Zonos: the voice model {self.target} is still loading, so this line was answered with a short silence. (The first line after a model change is lost; the next ones are spoken.)")
        return job

    # ---------------------------------------------------------------- the read side (one call per stream the endpoint holds open)
    def open_stream(self, event_id: str) -> bool:
        """A read of the event begins. False for an event we never heard of (the endpoint answers an error). A re-read cancels any pending abandonment."""
        with self.lock:
            job = self.jobs.get(event_id)
            if job is None:
                return False
            now = self.clock()
            job.open_streams += 1
            job.closed_at = None
            if job.first_read is None:
                job.first_read = now
                job.deadline = now + self.cfg.deadline_s
            else:
                self.counters["rereads"] += 1
            return True

    def poll(self, event_id: str):
        """What a held-open stream should say now: ("wait", None) | ("complete", result) | ("silent", None) | ("error", plain text). A finished line is replayed on every call."""
        with self.lock:
            job = self.jobs.get(event_id)
            if job is None:
                return "error", MSG["unknown"]
            if job.state == "done":
                return "complete", job.result
            if job.state == "silent":
                return "silent", None
            if job.state == "error":
                return "error", job.reason
            if job.state == "abandoned":
                return "error", MSG["stopped"] if job.abandon_reason != "deadline" else MSG["expired"]
            return "wait", None

    def close_stream(self, event_id: str):
        """A read ended (answered, timed out or cut by SkyrimNet). If no read is left and the line is not finished, abandonment is armed: another read within the grace cancels it."""
        with self.lock:
            job = self.jobs.get(event_id)
            if job is None:
                return
            job.open_streams = max(0, job.open_streams - 1)
            if job.open_streams == 0 and job.state not in TERMINAL:
                job.closed_at = self.clock()

    # ---------------------------------------------------------------- time
    def tick(self):
        """Call often (the endpoint calls it every few tens of milliseconds, tests call it after moving the fake clock)."""
        with self.lock:
            now = self.clock()
            for job in list(self.jobs.values()):
                if job.state in TERMINAL:
                    continue
                if now >= job.deadline:
                    self._abandon(job, "deadline")
                elif job.first_read is None and now - job.created >= self.cfg.first_read_s:
                    self._abandon(job, "never_read")
                elif job.open_streams == 0 and job.closed_at is not None and now - job.closed_at >= self.cfg.reread_grace_s:
                    self._abandon(job, "closed")
            self._purge(now)
            self._pump()

    def _purge(self, now):
        for k in [k for k, j in self.jobs.items() if j.state in TERMINAL and j.ended is not None and now - j.ended >= self.cfg.keep_result_s and not (j.orphan and self.running is j)]:
            del self.jobs[k]

    # ---------------------------------------------------------------- abandoning
    def _abandon(self, job, why):
        if job.state in TERMINAL:
            return
        self.counters["abandoned_" + why] += 1
        job.abandon_reason = why
        if job.state == "waiting":
            try:
                self.waiting.remove(job)
            except ValueError:
                pass
            self._finish(job, "abandoned")
            self.log(f"Zonos: SkyrimNet stopped waiting for a line that had not started ({why}); it was never made.")
            return
        # running
        if self.engine.can_interrupt(job.id) and self.engine.cancel_line(job.id):
            self._finish(job, "abandoned")
            self.running = None
            self.counters["interrupted"] += 1
            self.log(f"Zonos: SkyrimNet stopped waiting for a line ({why}); it was stopped in the engine.")
            return
        job.orphan = True
        self._finish(job, "abandoned")
        self.counters["orphaned"] += 1
        self.log(f"Zonos: SkyrimNet stopped waiting for a line ({why}) that the engine cannot stop safely; it will finish and be thrown away.")

    # ---------------------------------------------------------------- model switching
    def _begin_switch(self, model):
        """Start (or arrange) the change to `model`: lines for the other model that wait are refused, the running one is stopped when it safely can be or waited for, then unload, then load."""
        for j in [j for j in self.waiting if j.model != model and j.state == "waiting"]:
            self.waiting.remove(j)
            self._refuse(j, "model_changed", MSG["model_changed"])
        if self.running is not None and self.running.model != model:
            if self.engine.can_interrupt(self.running.id) and self.engine.cancel_line(self.running.id):
                j = self.running
                self.running = None
                self._refuse(j, "model_changed", MSG["model_changed"])
            else:
                self.pending_switch = model            # the old line finishes first (admission already limited how long that can be)
                self.log(f"Zonos: waiting for the last line of the old voice model before switching to {model}.")
                return
        self._start_unload_load(model)

    def _start_unload_load(self, model):
        self.pending_switch = None
        self.target = model
        self.counters["switches"] += 1
        self.log(f"Zonos: switching the voice model: {self.model or 'nothing loaded'} -> {model}. The old model is unloaded before the new one is loaded.")
        for j in [j for j in self.waiting if j.model == model and j.state == "waiting"]:
            self.waiting.remove(j)
            self._silent(j)
        had = self.model is not None
        self.state = "unloading" if had else "loading"
        self.model = None
        if had:
            self.engine.unload(lambda ok, reason="": self._unloaded(model, ok, reason))
        else:
            self.engine.load(model, lambda ok, reason="": self._loaded(model, ok, reason))

    def _unloaded(self, model, ok, reason=""):
        with self.lock:
            if self.state != "unloading" or self.target != model:
                return
            self.state = "loading"
            self.engine.load(model, lambda ok2, reason2="": self._loaded(model, ok2, reason2))

    def _loaded(self, model, ok, reason=""):
        with self.lock:
            if self.state != "loading" or self.target != model:
                return
            if ok:
                self.state, self.model, self.target = "ready", model, None
                self.log(f"Zonos: the voice model {model} is loaded and ready.")
            else:
                self.state, self.model, self.target = "failed", None, None
                self.failed_reason = reason or "unknown reason"
                self.failed_until = self.clock() + self.cfg.load_failed_cooldown_s
                self.counters["load_failures"] += 1
                self.log(f"Zonos: the voice model {model} could not be loaded ({self.failed_reason}).", "warn")
                for j in [j for j in self.waiting if j.state == "waiting"]:
                    self.waiting.remove(j)
                    self._refuse(j, "load_failed", MSG["load_failed"].format(reason=self.failed_reason))
            self._pump()

    # ---------------------------------------------------------------- the engine works one line at a time
    def _pump(self):
        if self.pending_switch is not None and self.running is None and self.state in ("ready", "unloaded", "failed"):
            self._start_unload_load(self.pending_switch)
            return
        if self.state != "ready" or self.running is not None or self.pending_switch is not None:
            return
        while self.waiting:
            job = self.waiting.popleft()
            if job.state != "waiting":
                continue
            if job.model != self.model:
                self._refuse(job, "model_changed", MSG["model_changed"])
                continue
            job.state = "running"
            self.running = job
            self.engine.start_line(job.id, job.model, job.request, lambda ok, payload, _id=job.id: self._line_done(_id, ok, payload))
            return

    def line_done(self, event_id, ok, payload):          # for engines that call back without the closure above
        self._line_done(event_id, ok, payload)

    def _line_done(self, event_id, ok, payload):
        with self.lock:
            job = self.jobs.get(event_id)
            if job is None:
                return
            if self.running is job:
                self.running = None
            if job.orphan or job.state == "abandoned":
                self.log("Zonos: a line SkyrimNet no longer wanted finished in the engine and was thrown away.")
            elif ok:
                self._finish(job, "done", result=payload)
            else:
                self.counters["engine_failures"] += 1
                self._finish(job, "error", reason=MSG["engine_failed"])
                self.log(f"Zonos: the engine could not make a line ({payload}).", "warn")
            self._pump()

    # ---------------------------------------------------------------- for the machine page and for tests
    def snapshot(self):
        with self.lock:
            return {"state": self.state, "model": self.model, "target": self.target, "pending_switch": self.pending_switch, "running": self.running.id if self.running else None,
                    "waiting": len([j for j in self.waiting if j.state == "waiting"]), "jobs_kept": len(self.jobs), "last_model": self.last_model, "counters": dict(self.counters)}
