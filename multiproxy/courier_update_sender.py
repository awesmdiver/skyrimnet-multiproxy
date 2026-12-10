"""Sending a signed Courier update from the main device to a Courier device (docs/security-review-update-courier-design.md; the device's side is courier_update.py).

MultiProxy carries ONE signed Courier package (courier-update/MultiProxy-Courier-Update.zip next to the program, put there by the installer build). A file in a folder the person
can write is not trusted by where it is: this module checks the signature itself (update_verify, with the keys compiled into the program) before it says an update is available
and again right before it sends, and the device checks it a third time. A missing or unsigned file means no buttons.

One send is: begin -> the bytes (the shared resumable transfer) -> stage (the device verifies and unpacks) -> apply (the device checks it is not busy and hands over to its helper),
then a wait for the Courier to come back as the new build. The result is a job per device (`UpdateJob`) the page draws; it holds codes, never sentences. Failures are real reasons
only: the codes the device sends (update_verify.WIRE_CODES) plus `unreachable` (it stopped answering) and `no_package`.
"""
import asyncio
import hashlib
import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import file_transfer
import other_pcs
import update_verify as uv

PACKAGE_PATH = Path(__file__).resolve().parent / "courier-update" / "MultiProxy-Courier-Update.zip"
RETURN_WAIT_SECONDS = 30.0         # a Courier that was updated is normally back as the new build well within this
RETURN_GRACE_SECONDS = 150.0       # a restart is expected: a device that stays quiet, or still answers as the old build, gets wait + grace = 180 s in all (the same as UPDATING_WINDOW_SECONDS) before anything is called a failure; the Overview says "Updating Courier" until then
RETURN_POLL_SECONDS = 2.0
UPDATING_WINDOW_SECONDS = 180.0        # how long the Overview says "Updating Courier" for a device that went quiet after the update was applied (then it is plain Offline again)
SEND_RETRY_SECONDS = 120.0
BUSY_RECHECK_SECONDS = 5.0         # a device that said it was busy is asked again this often; the update goes in the moment it is free (director, 2026-12-03)
MAIN_CODES = ("unreachable", "no_package")


def report_looks_busy(report: Optional[dict]) -> bool:
    """What the device's own report already shows as work in progress (a chat being answered, a model loading, a download): no need to ask it to update yet. The device still decides
    (a voice line being made is not in its report); this only spares its log a refusal every few seconds while, say, a long download runs."""
    for p in (report or {}).get("programs") or []:
        if p.get("state") in ("busy", "loading") or any(d.get("state") == "running" for d in p.get("downloads") or []):
            return True
    return False


@dataclass
class Package:
    ok: bool
    build: Optional[int] = None
    path: Optional[Path] = None
    size: int = 0
    sha256: str = ""
    reason: str = ""          # a code from update_verify.CODES, or "missing"

    def to_json(self) -> dict:
        return {"ok": self.ok, "build": self.build}


_cache: dict = {}


def load_package(path: Optional[Path] = None, keys: Optional[list] = None, force: bool = False) -> Package:
    """The carried package, fully checked (signature by a compiled-in key, manifest, every file). Remembered while the file is unchanged; `force` checks it again."""
    path = Path(path or PACKAGE_PATH)
    try:
        st = path.stat()
    except OSError:
        return Package(False, reason="missing")
    key = (str(path), st.st_size, st.st_mtime_ns, None if keys is None else tuple(keys))
    if not force and key in _cache:
        return _cache[key]
    try:
        blob = path.read_bytes()
        manifest, _ = uv.verify_package(blob, keys=keys)
        pkg = Package(True, manifest["build"], path, len(blob), hashlib.sha256(blob).hexdigest())
    except (OSError, uv.UpdateRejected) as e:
        pkg = Package(False, reason=getattr(e, "code", "damaged"))
    _cache.clear()
    _cache[key] = pkg
    return pkg


def device_can_update(report: Optional[dict]) -> bool:
    """Does this Courier's report say it can take an update from here (a Courier from before the updater has no such field)?"""
    return bool(((report or {}).get("capabilities") or {}).get("update") is True)


def program_courier_build(path: Optional[Path] = None) -> Optional[int]:
    """The build of the Courier this MultiProxy's own code belongs to: courier.py's plain `COURIER_BUILD = <integer>` line, read from the file (None when it can't be read)."""
    try:
        return int(re.search(rb"^COURIER_BUILD = (\d+)", Path(path or Path(__file__).with_name("courier.py")).read_bytes(), re.M).group(1))
    except (OSError, AttributeError):
        return None


def version_of(build) -> str:
    """The number a person sees for a build: 1.<build>."""
    return other_pcs.courier_version_of(build)


def device_build(report: Optional[dict]) -> int:
    b = other_pcs.courier_build_of(report)
    return b if isinstance(b, int) else 0


@dataclass
class UpdateJob:
    pc: str
    label: str
    from_build: int
    to_build: int
    state: str = "sending"      # sending | installing | busy (waiting for the device to be free, the update staged there) | failed | done | cancelled
    code: str = ""              # the reason, when state is failed
    anyway: bool = False        # the person pressed Update anyway (at the start, or while it waited)
    wake: asyncio.Event = field(default_factory=asyncio.Event, repr=False)
    done: int = 0
    total: int = 0
    speed: float = 0.0
    cancel: bool = False
    task: Optional[asyncio.Task] = field(default=None, repr=False)
    ended: float = 0.0
    installing_at: float = 0.0   # when the update was applied (the device restarts after this)

    def to_json(self) -> dict:
        return {"state": self.state, "code": self.code, "from": self.from_build, "to": self.to_build,
                "percent": int(self.done * 100 / self.total) if self.total else 0, "speed_bps": int(self.speed)}

    @property
    def active(self) -> bool:
        return self.state in ("sending", "installing")

    @property
    def waiting(self) -> bool:
        """Refused as busy, and still waiting for the device to be free (it updates by itself then)."""
        return self.state == "busy" and self.task is not None and not self.task.done()


class _Transport:
    """What file_transfer.send_file talks to: the begin goes to the update's own route (with its own guard), the rest is the shared transfer."""

    def __init__(self, client, build: int):
        self.client, self.build = client, build

    async def transfer_begin(self, spec: dict) -> dict:
        import courier_client
        try:
            return await self.client.update_call("/courier/v1/update/begin", {"build": self.build, "size": spec["size"], "sha256": spec["sha256"]})
        except courier_client.UpdateRefused as e:
            raise file_transfer.TransferError(e.status, e.code)

    async def transfer_chunk(self, tid, offset, data):
        return await self.client.transfer_chunk(tid, offset, data)

    async def transfer_finish(self, tid):
        return await self.client.transfer_finish(tid)

    async def transfer_cancel(self, tid):
        try:
            await self.client.update_call("/courier/v1/update/cancel", {})
        except Exception:
            pass


def code_of_transfer_error(e: "file_transfer.TransferError") -> str:
    if e.message in uv.WIRE_CODES:
        return e.message
    return {507: "no_space", 422: "bad_package", 413: "bad_package", 502: "unreachable"}.get(e.status, "update_failed")


class UpdateSender:
    def __init__(self, remote_svc, log: Optional[logging.Logger] = None, package_fn: Callable[..., Package] = load_package,
                 wait: float = RETURN_WAIT_SECONDS, grace: float = RETURN_GRACE_SECONDS, poll: float = RETURN_POLL_SECONDS, busy_poll: float = BUSY_RECHECK_SECONDS):
        self.remote, self.log, self.package_fn = remote_svc, log or logging.getLogger("multiproxy"), package_fn
        self.wait, self.grace, self.poll, self.busy_poll = wait, grace, poll, busy_poll
        self.jobs: dict[str, UpdateJob] = {}
        self.test_build = False          # multiproxy.py sets it: a test build's Courier is newer than the public download's
        self._all_task: Optional[asyncio.Task] = None

    # ---- what the page needs ----------------------------------------------------------------------------------------
    def package(self) -> Package:
        return self.package_fn()

    def job_json(self, pc: str) -> Optional[dict]:
        j = self.jobs.get(pc)
        if j and j.state in ("done", "cancelled"):
            return None                                    # success is silent
        if j and j.state == "failed":                        # a failure that no longer applies goes away: the device answers again as the new build (or newer)
            r = getattr(self.remote, "_remotes", {}).get(pc)
            if r is not None and r.online is True and r.report and device_build(r.report) >= j.to_build:
                return None
        if j and j.state == "failed" and j.code == "unreachable":
            r = getattr(self.remote, "_remotes", {}).get(pc)             # "didn't come back" is only true while it hasn't: the moment the device answers again the line goes
            if r is not None and r.online is True and r.report_at > j.ended:
                return None
        return j.to_json() if j else None

    def can_update(self, r, pkg: Optional[Package] = None) -> bool:
        pkg = pkg or self.package()
        return bool(pkg.ok and r.kind == "courier" and r.online is True and device_can_update(r.report) and device_build(r.report) < pkg.build
                    and not (self.jobs.get(r.id) and (self.jobs[r.id].active or self.jobs[r.id].waiting)))

    def fixes_older(self, r) -> bool:
        """May a sentence send the player to Update Courier for this device (voice_remote.py)? Only when its Courier said its build, the button is offered for it (so it is older
        than the carried update and can take it), and the carried update is not behind this program's own Courier. Anything else is "can't tell"."""
        pkg = self.package()
        ours = program_courier_build()
        return bool(other_pcs.courier_build_of(r.report) is not None and self.can_update(r, pkg) and ours is not None and pkg.build >= ours)

    def facts(self, r) -> dict:
        """Why a device's Courier does not match, for the words a line uses and for the log: `state` is "update" (Update Courier fixes it), "updating" or "waiting" (an update that
        would fix it is on its way), "newer" (its Courier is newer than this MultiProxy's), "same" (already on this MultiProxy's build) or "other" (older, or can't tell)."""
        pkg, ours, build, job = self.package(), program_courier_build(), other_pcs.courier_build_of(r.report), self.jobs.get(r.id)
        if job and (job.active or job.waiting) and (ours is None or job.to_build >= ours):
            state = "waiting" if job.waiting else "updating"
        elif self.fixes_older(r):
            state = "update"
        elif ours is not None and build is not None and build >= ours:
            state = "newer" if build > ours else "same"
        else:
            state = "other"
        return {"state": state, "carried": pkg.build if pkg.ok else None, "need": ours}

    def eligible(self) -> list:
        pkg = self.package()
        return [r for r in self.remote.all() if self.can_update(r, pkg)]

    def status(self) -> dict:
        pkg = self.package()
        devices = {}
        for r in self.remote.all():
            if r.kind == "courier":
                rs = self.restarts
                devices[r.id] = {"name": r.label, "build": device_build(r.report) if r.report else None, "canUpdate": device_can_update(r.report), "reported": r.report is not None, "online": r.shown_online(),
                                 "job": self.job_json(r.id), "restart": rs.line(r.id) if rs is not None else None}          # (what starts again after its update: the "Updating to 1.N" line says it)
        return {"package": pkg.to_json(), "need": program_courier_build(), "testBuild": self.test_build, "devices": devices, "eligible": [r.id for r in self.eligible()], "allRunning": bool(self._all_task and not self._all_task.done())}

    def updating_ids(self, now: Optional[float] = None) -> set:
        """The devices whose Courier was told to update and has not answered again yet, for at most UPDATING_WINDOW_SECONDS after that (the Overview says \"Updating Courier\" for them)."""
        now = time.time() if now is None else now
        return {pc for pc, j in self.jobs.items() if j.state == "installing" and j.installing_at and now - j.installing_at < UPDATING_WINDOW_SECONDS}

    def any_active(self) -> bool:
        return any(j.active for j in self.jobs.values()) or bool(self._all_task and not self._all_task.done())

    # ---- start / cancel ---------------------------------------------------------------------------------------------
    @property
    def restarts(self):
        """What ran on a device before its update, started again after it (courier_restarts.py). None when there is none to keep (tests with a bare device list)."""
        try:
            import courier_restarts
            return courier_restarts.of(self.remote)
        except Exception:
            return None

    def _restart_hook(self, name: str, r) -> None:
        rs = self.restarts
        if rs is not None:
            try:
                getattr(rs, name)(r)
            except Exception:
                pass

    def start(self, rid: str, anyway: bool = False) -> UpdateJob:
        r = self.remote._courier(rid)
        pkg = self.package()
        if not pkg.ok:
            raise other_pcs.OtherPcsError(409, "No update file found · There isn't an update file here.")
        live = self.jobs.get(r.id)
        if live and live.active:
            return live
        if live and live.waiting:                       # it is already waiting for the device to be free: Update anyway goes now, a plain Update Courier changes nothing
            if anyway:
                live.anyway = True
                live.wake.set()
            return live
        if r.online is not True:
            raise other_pcs.OtherPcsError(409, f"Can't reach {r.label} · `{r.label}` isn't answering, so it can't be updated right now.")
        if not device_can_update(r.report):
            raise other_pcs.OtherPcsError(409, f"Manual update needed · {('`' + version_of(device_build(r.report)) + '`') if device_build(r.report) else 'This Courier'} is too old to update from here. Update it on that device once.")
        if device_build(r.report) >= pkg.build:
            raise other_pcs.OtherPcsError(409, f"Already up to date · `{r.label}` is already on `{version_of(device_build(r.report))}`.")
        job = UpdateJob(r.id, r.label, device_build(r.report), pkg.build, total=pkg.size, anyway=bool(anyway))
        self.jobs[r.id] = job
        job.task = asyncio.create_task(self._run_and_restart(r, job))
        return job

    async def _run_and_restart(self, r, job: UpdateJob) -> None:
        try:
            await self._run(r, job)
        finally:
            self._restart_hook("after_update", r)          # (whatever the result: what ran there before and is not running now starts again)

    def start_all(self) -> int:
        """Every device that can be updated, one after the other (never together). A failure on one is on its row; the loop goes on to the next."""
        if self._all_task and not self._all_task.done():
            return 0
        todo = [r.id for r in self.eligible()]
        self._all_task = asyncio.create_task(self._run_all(todo))
        return len(todo)

    async def _run_all(self, ids: list) -> None:
        for rid in ids:
            try:
                r = self.remote._courier(rid)
                if not self.can_update(r):
                    continue                             # (updated by hand while it waited its turn, or gone offline)
                job = self.start(rid)
            except other_pcs.OtherPcsError:
                continue
            while job.task and not job.task.done() and not job.waiting:          # a busy device waits on its own row: the next device goes on meanwhile
                await asyncio.wait({job.task}, timeout=0.25)

    def cancel(self, rid: str) -> None:
        job = self.jobs.get(self.remote._courier(rid).id)
        if job and job.state == "sending":
            job.cancel = True

    # ---- one update -------------------------------------------------------------------------------------------------
    def _fail(self, job: UpdateJob, code: str) -> None:
        job.state, job.code, job.ended = "failed", code, time.time()
        self.log.warning(f"Courier update on {job.label}: {version_of(job.from_build)} to {version_of(job.to_build)}: {code}")

    async def _run(self, r, job: UpdateJob) -> None:
        import courier_client
        try:
            pkg = await asyncio.to_thread(self.package_fn, None, None, True) if self.package_fn is load_package else self.package()
            if not pkg.ok or pkg.build != job.to_build:
                return self._fail(job, "no_package")
            job.total = pkg.size
            spec = {"kind": file_transfer.UPDATE_KIND, "model": file_transfer.UPDATE_KIND, "file": file_transfer.UPDATE_FILE, "sha256": pkg.sha256}

            def progress(done, total, speed):
                job.done, job.speed = done, speed

            await file_transfer.send_file(_Transport(r.client, pkg.build), spec, pkg.path, progress, lambda: job.cancel, retry_for=SEND_RETRY_SECONDS)
            job.state, job.done, job.installing_at = "installing", job.total, time.time()
            await r.client.update_call("/courier/v1/update/stage", {"build": pkg.build}, timeout=120)
            before = await self._apply_when_free(r, job, pkg.build)
            if before is False:
                return
            code = await self._wait_for_return(r, job, before)
            if code == "ok":
                job.state, job.ended = "done", time.time()
                self.log.info(f"Courier update on {job.label}: {version_of(job.from_build)} to {version_of(job.to_build)}: ok")
            else:
                self._fail(job, code)
        except file_transfer.SendCancelled:
            job.state, job.ended = "cancelled", time.time()
            self.log.info(f"Courier update on {job.label}: {version_of(job.from_build)} to {version_of(job.to_build)}: cancelled")
        except file_transfer.TransferError as e:
            self._fail(job, code_of_transfer_error(e))
        except courier_client.UpdateRefused as e:
            self._fail(job, e.code if e.code in uv.WIRE_CODES else "update_failed")
        except Exception:                                    # never leave a job saying "sending" forever
            self._fail(job, "unreachable")

    async def _apply_when_free(self, r, job: UpdateJob, build: int):
        """Ask the device to install what it has staged. Busy: the update stays staged there, the row says so, and the device is asked again every `busy_poll` seconds until it is
        free (then it goes in, with no second click), the person presses Update anyway, or the device goes offline (the wait stops quietly: the row is plain Offline again).
        Returns the device's last_update as it was just before the apply that went through, or False when the wait stopped. A restart of MultiProxy forgets the wait: the row
        is plain "Update Courier" again and the device drops what it staged at the next try (or by itself after an hour)."""
        import courier_client
        first = True
        while True:
            if not first:
                try:
                    await asyncio.wait_for(job.wake.wait(), self.busy_poll)
                except asyncio.TimeoutError:
                    pass
                job.wake.clear()
                if r.online is False and not job.anyway:
                    job.state, job.ended = "cancelled", time.time()
                    self.log.info(f"Courier update on {job.label}: {version_of(job.from_build)} to {version_of(job.to_build)}: stopped waiting, {job.label} went offline")
                    await self._drop_staged(r)
                    return False
                if not job.anyway and report_looks_busy(r.report):
                    continue                                  # (its report already shows work going on: don't make it say no again)
            try:
                before = (await r.client.fetch_report()).get("last_update")        # asked afresh: how an EARLIER try ended (a busy refusal, say) is not this try's result
            except Exception:
                if first:
                    raise
                continue                                      # (a moment without an answer while it waits: the offline check above decides)
            first = False
            self._restart_hook("before_update", r)          # (what runs there now, before the Courier restarts and its engines close with it; starts are held meanwhile)
            try:
                await r.client.update_call("/courier/v1/update/apply", {"build": build, "anyway": bool(job.anyway)}, timeout=60)
            except courier_client.UpdateRefused as e:
                if e.code == "busy":
                    self._restart_hook("not_applied", r)
                if e.code != "busy":
                    raise
                if job.state != "busy":
                    job.state, job.code = "busy", "busy"
                    self.log.info(f"Courier update on {job.label}: {version_of(job.from_build)} to {version_of(job.to_build)}: {job.label} is busy, it updates as soon as it's free")
                continue
            if job.state == "busy":
                self.log.info(f"Courier update on {job.label}: {version_of(job.from_build)} to {version_of(job.to_build)}: {job.label} is free, installing"
                              + (" (Update anyway)" if job.anyway else ""))
            job.state, job.code, job.installing_at = "installing", "", time.time()
            return before

    async def _drop_staged(self, r) -> None:
        try:
            await r.client.update_call("/courier/v1/update/cancel", {}, timeout=15)
        except Exception:
            pass

    async def _wait_for_return(self, r, job: UpdateJob, before) -> str:
        """Wait for the Courier to answer as the new build. Returns "ok" or a code. About `wait` seconds is normal; a device that has not answered by then may be rolling
        back (its helper waits up to 90 s for the new Courier), so a silent device gets `grace` more before it is called unreachable."""
        started = time.monotonic()
        while True:
            await asyncio.sleep(self.poll)
            elapsed = time.monotonic() - started
            try:
                rep = await asyncio.wait_for(r.client.fetch_report(), 8)
            except Exception:
                rep = None
            if rep:
                build = device_build(rep)
                if build >= job.to_build:
                    self.remote._apply_report(r, rep)
                    return "ok"
                last = rep.get("last_update")
                if last and last != before:                  # the device says how this try ended
                    self.remote._apply_report(r, rep)
                    code = str(last.get("code") or "")
                    return code if code in uv.WIRE_CODES else "update_failed"
                if elapsed > self.wait + self.grace:          # (the old Courier may answer for a while before it restarts: that is still "Updating", not a failure)
                    self.remote._apply_report(r, rep)
                    return "update_failed"                   # it still answers as the old build after the whole window, and says nothing happened
            elif elapsed > self.wait + self.grace:
                return "unreachable"
