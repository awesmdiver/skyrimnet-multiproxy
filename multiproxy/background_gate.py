"""Background voice work waits for a quiet graphics card (5.1).

Anything MultiProxy does for the voice in the background (Ready voices today; "Create custom voices" next) asks `BackgroundGate.wait_reason()` before it starts the next voice.
The answer is None ("go") or a short reason ("busy", "slow", "after a line"). Speech and the game come first: nothing here ever delays a real line.

The card is read by the caller's `card_fn()` -> {"busy": 0..100 or None, "free_mb": int or None} or None when it can't be measured. `ReadySide.card_load()` is the real one
(this PC: the NVML reader `gpu_nvml`; a Courier device: the card figures it already reports). Can't measure: one voice every SLOW_SECONDS, never fast.
"""
from __future__ import annotations

import time
from typing import Callable, Optional

BUSY_PERCENT = 60.0     # wait while the card was busier than this in the look-back window below
BUSY_WINDOW = 5.0       # seconds looked back (every reading in the window counts, so one busy moment holds readying back for this long)
MIN_FREE_MB = 1024      # wait while the card has less memory than this free (1 GB)
SLOW_SECONDS = 15.0     # when the card can't be measured: at most one voice this often
AFTER_LINE_SECONDS = 3.0  # a scene's next line usually follows a real line: leave this long after one finishes on the device
LOG_EVERY = 60.0        # the pause/resume log lines are said at most this often


def read_local_card(answer: Optional[Callable] = None) -> Optional[dict]:
    """This PC's NVIDIA card through the NVML reader (the Benchmarks source): the busiest card's utilisation and the smallest free memory. None when it can't be read
    (no NVIDIA card or driver library, an AMD/Intel card, any error)."""
    try:
        if answer is None:
            import gpu_nvml
            answer = gpu_nvml.answer
        text = answer(["nvidia-smi", "--query-gpu=memory.used,memory.total,utilization.gpu", "--format=csv,noheader,nounits"])
        busy, free = None, None
        for line in (text or "").splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 3:
                continue
            used, total, util = (float(p) if p.replace(".", "", 1).isdigit() else None for p in parts[:3])
            if util is not None:
                busy = util if busy is None else max(busy, util)
            if used is not None and total is not None:
                f = total - used
                free = f if free is None else min(free, f)
        if busy is None and free is None:
            return None
        return {"busy": busy, "free_mb": free}
    except Exception:
        return None


def card_from_report(report: Optional[dict]) -> Optional[dict]:
    """A Courier device's card from the report it already sends (`gpus`: busy_percent, memory_used_mb, memory_total_mb). None when it reports nothing usable."""
    try:
        busy, free = None, None
        for g in (report or {}).get("gpus") or []:
            if not isinstance(g, dict):
                continue
            b = g.get("busy_percent")
            if isinstance(b, (int, float)):
                busy = b if busy is None else max(busy, b)
            used, total = g.get("memory_used_mb"), g.get("memory_total_mb")
            if isinstance(used, (int, float)) and isinstance(total, (int, float)) and total > 0:
                f = total - used
                free = f if free is None else min(free, f)
        if busy is None and free is None:
            return None
        return {"busy": busy, "free_mb": free}
    except Exception:
        return None


class BackgroundGate:
    def __init__(self, card_fn: Callable[[], Optional[dict]], last_line_end_fn: Callable[[], Optional[float]] = lambda: None,
                 clock: Callable[[], float] = time.monotonic, log: Callable[[str], None] = lambda m: None):
        """`last_line_end_fn()` is when (same clock) a real line last finished on the device, or None."""
        self.card_fn, self.last_line_end_fn, self.clock, self.log = card_fn, last_line_end_fn, clock, log
        self._seen: list = []          # [(when, busy)] readings inside the window
        self._last_start = -1e9
        self._paused = False
        self._said = -1e9

    def started(self) -> None:
        """Call when a voice is started: sets the pace for a card that can't be measured."""
        self._last_start = self.clock()

    def line_wait_reason(self) -> Optional[str]:
        """Only the line-queue part of the wait, for work that does not use the graphics card (Cloud voice): "after a line" while a real line has just finished on the device, else None."""
        end = self.last_line_end_fn()
        return "after a line" if end is not None and 0 <= self.clock() - end < AFTER_LINE_SECONDS else None

    def pinned_wait_reason(self) -> Optional[str]:
        """For a pinned voice, which is made ready as soon as the voice is quiet (2026-12-09): "after a line", or "busy" while the card is short of memory. A card that is
        only busy (the game is drawing) does not hold it."""
        why = self.line_wait_reason()
        if why:
            return why
        try:
            free = (self.card_fn() or {}).get("free_mb")
        except Exception:
            free = None
        return "busy" if free is not None and free < MIN_FREE_MB else None

    def wait_reason(self) -> Optional[str]:
        now = self.clock()
        why = self._why(now)
        if why and not self._paused:
            self._paused = True
            if now - self._said >= LOG_EVERY:
                self._said = now
                self.log("Background voice work is waiting for the graphics card to be quiet.")
        elif not why and self._paused:
            self._paused = False
            if now - self._said >= LOG_EVERY:
                self._said = now
                self.log("Background voice work carries on (the graphics card is quiet).")
        return why

    def _why(self, now: float) -> Optional[str]:
        end = self.last_line_end_fn()
        if end is not None and 0 <= now - end < AFTER_LINE_SECONDS:
            return "after a line"
        try:
            card = self.card_fn()
        except Exception:
            card = None
        if not card or (card.get("busy") is None and card.get("free_mb") is None):
            self._seen = []
            return "slow" if now - self._last_start < SLOW_SECONDS else None
        busy, free = card.get("busy"), card.get("free_mb")
        if busy is not None:
            self._seen = [(t, b) for t, b in self._seen if now - t <= BUSY_WINDOW] + [(now, busy)]
            if any(b > BUSY_PERCENT for _, b in self._seen):
                return "busy"
        if free is not None and free < MIN_FREE_MB:
            return "busy"
        if busy is None and now - self._last_start < SLOW_SECONDS:      # utilisation unknown (memory only): not fast
            return "slow"
        return None
