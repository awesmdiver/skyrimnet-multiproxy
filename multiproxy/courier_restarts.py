"""After a Courier update, the services that ran on that device start again, and say so (2026-12-04).

An update restarts the Courier, and since Courier 36 every engine closes with the Courier that started it. On the director's MSI (test31) MultiProxy's own
"start the voice there" went out while the update was finishing; the voice did come back (Most natural, the 16-bit Breeze, loads slowly), but for minutes nothing
said what was going on. This keeps it in one place, on the main device only (no Courier file changes):

  * Just before the update is applied, what runs there is noted (voice, decision model, speech to text, models in the built-in llama.cpp). It was running, so it comes back
    whatever "Start other devices' models myself" says (2026-12-07): that switch is only about what starts when MultiProxy starts. What the person stops meanwhile stays
    stopped (`note_stopped`).
  * While it is applied, nothing is sent to that device: a start asked for meanwhile (a device coming online starts its voice and decisions by itself) is held, and added.
  * When the update ends, each one that is not running is started again (one log line each, naming the device) and followed until it is ready (one log line, with how long
    it took). The Overview's machine row and the Other devices row say so on the "Updating Courier" line (`line`).
  * Any start sent to a device is followed the same way (`watch`): the device answers but the service is not running (the start was lost) -> sent again, once, with a log line;
    still "starting" after STUCK_SECONDS -> the device is asked afresh (its report applied, so the page shows the real state) and the follow ends with a log line.

The services are registered by the modules that own them (`register`): voice_wiring (voice, speech to text), decision_wiring (decisions), multiproxy (llama.cpp models).
"""
import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Optional

import manual_start

UP = ("ready", "too_slow")                                          # running (too_slow is running, only slow)
STARTING = ("starting", "getting_ready", "loading")
WAS_RUNNING = UP + STARTING                                          # what counts as "running before the update"
FAILED = ("died", "error", "failed")                                # a clear failure: said, never started again by itself
POLL_SECONDS = 3.0                 # how often a followed start asks the device
SETTLE_SECONDS = 15.0              # a start that the device still shows as stopped this long after it was sent was lost (the Courier restarting): sent again, once
STUCK_SECONDS = 420.0              # "starting" for longer than this: the device is asked afresh and the follow ends (the voice's slowest way to start is 300 s to load, plus its warm-up)
GIVE_UP_SECONDS = 900.0            # a follow never runs longer than this (a device that went away and never came back)
BEFORE_MAX_SECONDS = 600.0         # a hold older than this is let go (an update whose end was never seen)

ORDER = ("voice", "decisions", "stt")          # the order a line names them in; models come last


@dataclass
class Kind:
    name: str
    read: Callable[[dict], dict]                  # report -> {key: (word, state, arg)}: word as a log line names it ("voice", "model Qwen3 4B"), state, what `start` needs
    start: Callable[[object, str, object], Awaitable]          # (remote, key, arg): start that one there


@dataclass
class Plan:
    services: dict                                # {key: (word, arg)} to start again after the update
    phase: str = "before"                         # before (the update is being applied) | restarting (it ended: they are starting again)
    at: float = field(default_factory=time.time)
    left: set = field(default_factory=set)        # keys still being followed in the restarting phase
    held: set = field(default_factory=set)        # keys that were NOT running: a start asked for by itself during the update (the switch still counts for these)


def line_words(keys) -> str:
    """The services a line names, in plain words: "voice and decisions", "voice, decisions and 2 models"."""
    keys = list(keys)
    names = [{"voice": "voice", "decisions": "decisions", "stt": "speech to text"}[k] for k in ORDER if k in keys]
    models = sum(1 for k in keys if str(k).startswith("model:"))
    if models:
        names.append(f"{models} model{'s' if models != 1 else ''}")
    if not names:
        return ""
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


class Restarts:
    def __init__(self, remotes, log: Optional[logging.Logger] = None, poll: float = POLL_SECONDS, settle: float = SETTLE_SECONDS, stuck: float = STUCK_SECONDS,
                 give_up: float = GIVE_UP_SECONDS):
        self.remotes, self.log = remotes, log or logging.getLogger("multiproxy")
        self.poll, self.settle, self.stuck, self.give_up = poll, settle, stuck, give_up
        self.kinds: dict = {}
        self.by_hand: Callable[[], bool] = lambda: False          # "Start other devices' models myself" (set by multiproxy, read live): nothing that was not running starts
        self._off: set = set()                    # {(device id, key)} the person stopped it there: not brought back, not sent again
        self.plans: dict = {}                     # {device id: Plan}
        self._follows: dict = {}                  # {(device id, key): task}

    def register(self, name: str, read: Callable[[dict], dict], start: Callable[[object, str, object], Awaitable]) -> None:
        self.kinds[name] = Kind(name, read, start)

    def services(self, report: Optional[dict]) -> dict:
        out = {}
        for k in self.kinds.values():
            try:
                out.update(k.read(report or {}) or {})
            except Exception:
                pass
        return out

    def _kind_of(self, key: str) -> Optional[Kind]:
        return self.kinds.get("models" if str(key).startswith("model:") else key)

    # ---- the update ------------------------------------------------------------------------------------------------------------------------
    def before_update(self, r) -> None:
        """The update is about to be applied on that device: note what runs there now, and hold every start until it ends."""
        running = {k: (w, a) for k, (w, s, a) in self.services(r.report).items() if s in WAS_RUNNING}
        old = self.plans.get(r.id)
        held: set = set()
        if old is not None and old.phase == "before":
            held = old.held - set(running)
            running = {**old.services, **running}
        self._off = {x for x in self._off if x[0] != r.id}
        self.plans[r.id] = Plan(running, held=held)

    def not_applied(self, r) -> None:
        """The device said it is busy: the update was not applied. Nothing restarts, nothing is held (a start held meanwhile goes now)."""
        plan = self.plans.get(r.id)
        if plan is not None and plan.phase == "before":
            del self.plans[r.id]

    def holding(self, pc: str) -> bool:
        plan = self.plans.get(pc)
        if plan is None or plan.phase != "before":
            return False
        if time.time() - plan.at > BEFORE_MAX_SECONDS:
            del self.plans[pc]
            return False
        return True

    def hold(self, pc: str, key: str, word: str, arg=None) -> bool:
        """A start for that device while its update is being applied: kept, and sent when the update ends. True when it was held (do not send it now)."""
        if not self.holding(pc):
            return False
        plan = self.plans[pc]
        if key not in plan.services:
            plan.services[key] = (word, arg)
            plan.held.add(key)
        self._off.discard((pc, key))
        self.log.info(f"Starting the {word} on {self._label(pc)} after its Courier update (it is updating now)")
        return True

    def coming_back(self, pc: str, key: str) -> bool:
        """That one was running there when its update began and is still to be started again or followed."""
        plan = self.plans.get(pc)
        return plan is not None and key not in plan.held and key in (plan.services if plan.phase == "before" else plan.left)

    def stopped(self, pc: str, key: str) -> None:
        """The person stopped it on that device (or moved it away): it is not brought back and no start is sent again. "model:*" is every model there."""
        plan = self.plans.get(pc)
        keys = [key]
        if key == "model:*":
            known = list(plan.services if plan else []) + [k for d, k in self._follows if d == pc]
            keys = [k for k in known if str(k).startswith("model:")]
        for k in keys:
            self._off.add((pc, k))
            if plan is not None:
                if plan.phase == "before":
                    plan.services.pop(k, None)
                else:
                    plan.left.discard(k)

    def after_update(self, r) -> None:
        """The update ended (whatever the result): start again what ran there before and is not running now, and follow each until it is ready."""
        plan = self.plans.get(r.id)
        if plan is None or plan.phase != "before":
            return
        if not plan.services:
            del self.plans[r.id]
            return
        plan.phase, plan.at, plan.left = "restarting", time.time(), set(plan.services)
        try:
            asyncio.get_running_loop().create_task(self._restore(r, plan))
        except RuntimeError:
            del self.plans[r.id]

    async def _restore(self, r, plan: Plan) -> None:
        try:
            await asyncio.gather(*(self._bring_back(r, plan, key, word, arg) for key, (word, arg) in list(plan.services.items())), return_exceptions=True)
        finally:
            if self.plans.get(r.id) is plan:
                del self.plans[r.id]

    async def _bring_back(self, r, plan: Plan, key: str, word: str, arg) -> None:
        try:
            if (r.id, key) in self._off:
                return
            was_running = key not in plan.held
            state = (self.services(r.report).get(key) or (word, None, arg))[1]
            if state in WAS_RUNNING:
                sent = None                           # (it came back by itself, or is coming: followed, not started twice)
            elif not was_running and self.by_hand():  # (it was not running, and the switch was turned on while the update ran)
                self.log.info(f"{manual_start.OTHER_TITLE} is on: not restarting the {word} on {r.label}")
                return
            else:
                self.log.info(f"Restarting the {word} on {r.label} after the Courier update")
                await self._send(r, key, word, arg)
                sent = time.time()
            await self._follow(r, key, word, arg, sent, after_update=True, was_running=was_running)
        finally:
            plan.left.discard(key)

    # ---- any start sent to a device -----------------------------------------------------------------------------------------------------------
    def watch(self, r, key: str, word: str, arg=None) -> None:
        """A start was just sent to that device: follow it (sent again once if it was lost, asked afresh if it stays "starting")."""
        self._off.discard((r.id, key))
        old = self._follows.get((r.id, key))
        if old is not None and not old.done():
            return
        try:
            self._follows[(r.id, key)] = asyncio.get_running_loop().create_task(self._follow(r, key, word, arg, time.time(), after_update=False))
        except RuntimeError:
            pass

    async def _send(self, r, key: str, word: str, arg) -> bool:
        kind = self._kind_of(key)
        if kind is None:
            return False
        try:
            await kind.start(r, key, arg)
            return True
        except Exception as e:
            self.log.warning(f"The {word} on {r.label} didn't start: {getattr(e, 'message', None) or e.__class__.__name__}")
            return False

    async def _ask(self, r) -> bool:
        """The device's report, fresh (and shown on the pages). False when it didn't answer."""
        try:
            rep = await asyncio.wait_for(r.client.fetch_report(), 10)
        except Exception:
            return False
        try:
            self.remotes._apply_report(r, rep)
        except Exception:
            r.report = rep
        return True

    async def _follow(self, r, key: str, word: str, arg, sent: Optional[float], after_update: bool, was_running: bool = False) -> None:
        t0, resent = time.time(), False
        why = "after the Courier update" if after_update else "after it was started"
        while True:
            await asyncio.sleep(self.poll)
            now = time.time()
            if now - t0 > self.give_up or (r.id, key) in self._off:
                return
            if not await self._ask(r):
                continue                                  # (not answering: the Courier may still be restarting)
            state = (self.services(r.report).get(key) or (word, None, arg))[1]
            if state in UP:
                if after_update:
                    self.log.info(f"The {word} on {r.label} is ready again after the Courier update ({now - t0:.0f} s)")
                elif resent:
                    self.log.info(f"The {word} on {r.label} is running ({now - t0:.0f} s after it was started)")
                return
            if state in STARTING:
                if now - t0 > self.stuck:
                    self.log.warning(f"The {word} on {r.label} still says it is starting after {now - t0:.0f} s {why}. MultiProxy stopped waiting for it: "
                                     f"its row shows what that device says now")
                    return
                continue
            if state in FAILED:
                self.log.warning(f"The {word} on {r.label} didn't start {why}: that device says it stopped with an error")
                return
            if sent is not None and now - sent < self.settle:
                continue                                  # (the device may not have taken the start in yet)
            if (r.id, key) in self._off or (not was_running and self.by_hand()):
                return                                    # (stopped by the person, or it was not running and the switch is on: never sent again)
            if resent:
                self.log.warning(f"The {word} on {r.label} still isn't running {why}, even after it was started again. Its row shows Stopped, with Start")
                return
            resent = True
            self.log.info(f"The {word} on {r.label} wasn't running {why}, so it was started again")
            if not await self._send(r, key, word, arg):
                return
            sent = time.time()

    # ---- what the pages say ---------------------------------------------------------------------------------------------------------------------
    def line(self, pc: str) -> Optional[dict]:
        """{"phase": "before" | "restarting", "words": "voice and decisions", "many": bool} for the device's "Updating Courier" line, or None when there is nothing to say."""
        plan = self.plans.get(pc)
        if plan is None:
            return None
        keys = plan.services if plan.phase == "before" else plan.left
        words = line_words(keys)
        if not words:
            return None
        return {"phase": plan.phase, "words": words, "many": len(keys) > 1 or words.endswith("models")}

    def _label(self, pc: str) -> str:
        try:
            return self.remotes._courier(pc).label
        except Exception:
            return pc


def of(remotes) -> Optional[Restarts]:
    """The one tracker for that device list (made on first use). None when there is no device list."""
    if remotes is None:
        return None
    rs = getattr(remotes, "restarts", None)
    if rs is None:
        rs = Restarts(remotes)
        try:
            remotes.restarts = rs
        except Exception:
            return rs
    return rs


def note_stopped(remotes, pc: str, key: str) -> None:
    """For the routes behind a person's Stop or move: see `Restarts.stopped`."""
    rs = of(remotes)
    if rs is not None:
        rs.stopped(pc, key)


def note_text(line: Optional[dict]) -> str:
    """The words after "Updating Courier": "voice and decisions restart after" / "voice restarts after" / "voice and decisions restarting"."""
    if not line:
        return ""
    if line["phase"] == "before":
        return f"{line['words']} {'restart' if line['many'] else 'restarts'} after"
    return f"{line['words']} restarting"
