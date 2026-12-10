"""A start-by-itself on another device that failed is tried again a few times, patiently (voice_wiring.py and decision_wiring.py share this).

The start-by-itself used to run once when a device first came online. If that one start failed (the laptop was still waking its network or its Courier, the request timed out), the
model stayed off for the whole session. Now each wiring gives this a `step(first)`; it re-checks EVERY condition each time it runs and raises `Retryable(reason)` only for a failure
that can pass (an error, a timeout, a device still starting). Anything else (a condition turned false, a Stop, the device offline, the choice switched off) just returns, quietly.

Main PC only (not a Courier file). One attempt at a time per device and service: starting a new sequence for a key cancels the old one.
"""
from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional

RETRY_DELAYS = (15, 45, 120)          # seconds before the 2nd, 3rd and 4th try: three more tries over about three minutes


class Retryable(Exception):
    """A failed start that may pass on a later try. `reason` is the short, clean text for the log."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def retryable(e: Exception) -> bool:
    """Can a failed `act(..., "start")` pass on a later try? A device that did not answer, timed out or was still starting (no status, 408, 429, or 5xx) can; a refusal that
    says why (not installed, licence not accepted, busy with something else: 4xx) cannot."""
    status = getattr(e, "status", None)
    return not isinstance(status, int) or status >= 500 or status in (408, 429)


def after(seconds: int) -> str:
    return f"{seconds // 60} minute{'s' if seconds // 60 != 1 else ''}" if seconds >= 60 and seconds % 60 == 0 else f"{seconds} seconds"


class Retries:
    def __init__(self, logger, delays: Optional[tuple] = None, sleep: Optional[Callable[[float], Awaitable]] = None):
        self.logger, self._delays, self._sleep = logger, delays, sleep          # (None: read RETRY_DELAYS and asyncio.sleep when used, so a test can shorten them)
        self.tasks: dict = {}          # (device id, service) -> the running sequence

    @property
    def delays(self) -> tuple:
        return tuple(self._delays if self._delays is not None else RETRY_DELAYS)

    async def sleep(self, seconds: float) -> None:
        await (self._sleep or asyncio.sleep)(seconds)

    def cancel(self, key) -> None:
        t = self.tasks.pop(key, None)
        if t is not None and not t.done():
            t.cancel()

    def start(self, key, what: str, label: str, step: Callable[[bool], Awaitable]) -> Optional[asyncio.Task]:
        """Begin a sequence for this device and service (the first try at once). An older one for the same key is cancelled: never two at a time."""
        self.cancel(key)
        task = asyncio.get_running_loop().create_task(self._run(key, what, label, step))
        self.tasks[key] = task
        return task

    async def _run(self, key, what: str, label: str, step) -> None:
        tries = len(self.delays) + 1
        try:
            for i in range(tries):
                try:
                    await step(i == 0)
                    return
                except Retryable as e:
                    if i == tries - 1:
                        self.logger.warning(f"The {what} didn't start on {label} by itself after {tries} tries: {e.reason}")
                        return
                    self.logger.info(f"The {what} didn't start on {label}; trying again in {after(self.delays[i])} ({i + 1} of {len(self.delays)})")
                    await self.sleep(self.delays[i])
        except asyncio.CancelledError:
            raise
        except Exception:
            self.logger.exception(f"Starting the {what} on {label} by itself stopped on an unexpected error")
        finally:
            if self.tasks.get(key) is asyncio.current_task():
                self.tasks.pop(key, None)
