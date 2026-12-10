"""A player's own voice model file (2026-12-08): what counts as one, and sending it to a Courier device.

Every voice file MultiProxy uses is an audio.cpp GGUF that names its voice in its own header (`audiocpp.model_spec.family`: checked on the header of every pinned file),
and carries its tokenizer and settings inside. So a player's file is loaded the way ours is, by path, with OUR family, task and settings; the engine, the words model and
the license files stay ours. The header is all that is read here: a file that is not an audio.cpp voice, or is another voice's, is refused before anything is sent or started.

Where an added file lives:
  * on this device, where the player keeps it (nothing is copied; removing it only forgets it);
  * on another device, as a copy in that device's `<voice folder>/models/own/` (removing it deletes that copy, never the original).

This file is part of the Courier too (courier/courier-files.json), so it imports nothing from the full MultiProxy.
"""
import asyncio
import re
import struct
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import file_transfer
import gguf_header

PREFIX = "own:"               # the "How it should sound" key of an added file: own:<file name>
PINNED = "pinned"             # the key of MultiProxy's own file for a voice that has no other choices
FOLDER = "own"                # inside the voice models folder: the copies another device sent here
KIND = "voice-own"            # the file transfer kind (file_transfer.TransferReceiver)
PROFILE_KIND = "voice-profile"    # the transfer kind of a model that is not on the list, and of the files it needs (voice_profile.py)
KINDS_FOLDER = "kinds"        # inside models/own: <first 16 of the checksum>/<file name>
ARCHITECTURE = "audiocpp"
FAMILY_KEY = "audiocpp.model_spec.family"
_SEARCH_KEYS = 200            # the family sits in the first few keys; the big embedded files come after it
_NAME_MAX = 120
_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"{p}{n}" for p in ("COM", "LPT") for n in range(1, 10)}

NOT_VOICE = "Not a voice file · Pick a `.gguf` voice model file."
NOT_FOUND = "File not found · Couldn't find that file."
SAME_NAME = "Already there · `{device}` has a file with this name."
OLD_COURIER = "Courier needs update · Update Courier on `{device}` to use your own voice file. Press **Update Courier** in **Overview**, then try again."
NOT_ANSWERING = "Can't reach `{device}` · `{device}` didn't answer."
ONE_AT_A_TIME = "Still sending · Wait for the current file to finish, or press **Cancel**."
COPY_STOPPED = "Copy stopped · The file didn't reach `{device}`. Press **Add** to try again."
PROFILE_COPY_STOPPED = COPY_STOPPED.replace("**Add**", "**Add and test**")          # (the button of a model that is not on the list)


class OwnFileError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def family_of(path) -> Optional[str]:
    """The voice family an audio.cpp model file says it is, or None for anything else (not a GGUF, another kind of model, damaged). Reads only the first keys."""
    try:
        with open(path, "rb") as f:
            r = gguf_header._Reader(f)
            if r.take(4) != b"GGUF" or r.num("<I") not in (2, 3):
                return None
            r.num("<Q")                                       # tensor count
            arch = None
            for _ in range(min(r.num("<Q"), _SEARCH_KEYS)):
                key = r.string()
                kind = r.num("<I")
                value = gguf_header._value(r, kind, key in ("general.architecture", FAMILY_KEY))
                if key == "general.architecture":
                    arch = value
                    if arch != ARCHITECTURE:
                        return None
                elif key == FAMILY_KEY:
                    return value if arch == ARCHITECTURE and isinstance(value, str) else None
    except (OSError, gguf_header._Bad, struct.error, ValueError, MemoryError):
        return None
    return None


def wrong_kind(family: str, voice_label: str, catalog: dict) -> str:
    other = next((vm.label for vm in catalog.values() if vm.family == family and not getattr(vm, "custom", False)), "")
    if other:
        return f"Wrong kind of voice · That file is a `{other}` model. Pick a `{voice_label}` file, or change **Voice on this device**."
    return f"Wrong kind of voice · That file isn't a `{voice_label}` model."


def check_file(path, voice: str, catalog: dict) -> Path:
    """The player's file, if it can be that voice: a real `.gguf` of that voice's own family. Raises OwnFileError with the line for the screen."""
    p = Path(str(path or "").strip().strip('"'))
    if not str(path or "").strip() or p.suffix.lower() != ".gguf":
        raise OwnFileError(400, NOT_VOICE)
    if not p.is_file():
        raise OwnFileError(400, NOT_FOUND)
    family = family_of(p)
    if family is None:
        raise OwnFileError(400, NOT_VOICE)
    vm = catalog[voice]
    if family != vm.family:
        raise OwnFileError(400, wrong_kind(family, vm.label, catalog))
    return p


def clean_name(name: str) -> str:
    """A plain file name MultiProxy can use on any device: no folders, only the characters `file_transfer.valid_gguf_name` allows, ending in .gguf."""
    base = re.split(r"[\\/]", str(name or ""))[-1]
    if base.lower().endswith(".gguf"):
        base = base[:-5]
    base = re.sub(r"[^A-Za-z0-9._() \[\]-]", "_", base)
    base = re.sub(r"^[^A-Za-z0-9]+", "", base)[:_NAME_MAX].rstrip(" .")
    if base.split(".")[0].strip().upper() in _RESERVED:          # (names Windows keeps for devices)
        base = "voice-" + base
    return (base or "voice") + ".gguf"


def pinned_names(catalog: dict) -> set:
    """The names of MultiProxy's own voice files (lower case): an added file never takes one."""
    return {f.name.lower() for vm in catalog.values() if not getattr(vm, "custom", False) for f in vm.model_files() + vm.extra_files() + vm.design_files()}


# --------------------------------------------------------------------------------------------------------------------
# The main device's side: sending a file to a Courier device
# --------------------------------------------------------------------------------------------------------------------
@dataclass
class OwnSend:
    pc: str
    label: str
    voice: str
    file: str
    total: int
    done: int = 0
    state: str = "checking"          # checking | sending | paused | error | done | cancelled
    message: str = ""
    cancel: bool = False
    ended: float = 0.0
    task: Optional[asyncio.Task] = field(default=None, repr=False)

    @property
    def running(self) -> bool:
        return self.state in ("checking", "sending", "paused")

    def to_json(self) -> dict:
        return {"voice": self.voice, "file": self.file, "state": self.state, "message": self.message, "done": self.done, "total": self.total}


class OwnSender:
    """One file at a time to each device. A send that fails or is cancelled asks the device to throw away what arrived."""

    def __init__(self, remotes, catalog: dict, log, retry_for: float = 900.0, pause: float = 2.0):
        self.remotes, self.catalog, self.log = remotes, catalog, log
        self.retry_for, self.pause = retry_for, pause
        self.jobs: dict[str, OwnSend] = {}

    def job_json(self, pc: str) -> Optional[dict]:
        job = self.jobs.get(pc)
        if job is None or job.state == "cancelled" or (job.state == "done" and time.time() - job.ended > 5):
            return None
        return job.to_json()

    def start(self, pc: str, voice: str, path: str) -> OwnSend:
        r = self.remotes._courier(pc)
        if r.online is False or r.client is None:
            raise OwnFileError(502, NOT_ANSWERING.format(device=r.label))
        report = (r.report or {}).get("voice") or {}
        if report.get("ownFiles") is not True:
            raise OwnFileError(409, OLD_COURIER.format(device=r.label))
        if voice not in self.catalog:
            raise OwnFileError(400, "Unknown voice · MultiProxy doesn't recognize that voice.")
        live = self.jobs.get(r.id)
        if live is not None and live.running:
            raise OwnFileError(409, ONE_AT_A_TIME)
        p = check_file(path, voice, self.catalog)
        name = clean_name(p.name)
        taken = {str(x).lower() for x in report.get("ownNames") or []} | pinned_names(self.catalog)
        if name.lower() in taken:
            raise OwnFileError(409, SAME_NAME.format(device=r.label))
        job = OwnSend(r.id, r.label, voice, name, p.stat().st_size)
        self.jobs[r.id] = job
        job.task = asyncio.ensure_future(self._run(r, job, p))
        return job

    def start_profile(self, pc: str, files: list, asked: dict) -> OwnSend:
        """Send a model that is not on the list (and the files it needs) to a device, then ask that device to test it. `files`: [(need id or "", Path)], the model first.
        The profile only exists there once everything has arrived."""
        r = self.remotes._courier(pc)
        if r.online is False or r.client is None:
            raise OwnFileError(502, NOT_ANSWERING.format(device=r.label))
        live = self.jobs.get(r.id)
        if live is not None and live.running:
            raise OwnFileError(409, ONE_AT_A_TIME)
        job = OwnSend(r.id, r.label, "", clean_name(files[0][1].name), sum(p.stat().st_size for _, p in files))
        self.jobs[r.id] = job
        job.task = asyncio.ensure_future(self._run_profile(r, job, files, asked))
        return job

    async def _run_profile(self, r, job: OwnSend, files: list, asked: dict) -> None:
        sent, tid, family = [], "", family_of(files[0][1])
        try:
            before = 0
            for need, path in files:
                name, size = clean_name(path.name), path.stat().st_size
                sha = await asyncio.to_thread(file_transfer.sha256_file, path)
                if job.cancel:
                    raise file_transfer.SendCancelled()
                job.file, job.state = name, "sending"
                spec = {"kind": PROFILE_KIND, "family": family, "role": "need" if need else "model", "file": name, "sha256": sha}
                tid = f"{PROFILE_KIND}__{name}"

                def progress(done, total, speed, before=before):
                    job.done, job.state, job.message = before + done, "sending", ""

                def paused(msg):
                    job.state, job.message = "paused", f"Waiting for {r.label} to answer. It will finish on its own."

                await file_transfer.send_file(r.client, spec, path, progress, lambda: job.cancel, on_pause=paused, retry_for=self.retry_for, pause=self.pause)
                sent.append({"id": need, "file": name, "sha256": sha})
                before += size
            if job.cancel:
                raise file_transfer.SendCancelled()
            await r.client.voice_post("profile-add", {**asked, "model": sent[0], "deps": sent[1:]}, timeout=120)
            job.done, job.state, job.message = job.total, "done", ""
        except file_transfer.SendCancelled:
            job.state, job.message = "cancelled", ""
        except Exception as e:
            reason = getattr(e, "message", "") or PROFILE_COPY_STOPPED.format(device=r.label)
            job.state, job.message = "error", reason.replace("{pc}", r.label)
            self.log.warning(f"Sending your own voice to {r.label} failed: {getattr(e, 'message', e)}")
            if tid:
                await file_transfer._quiet(r.client.transfer_cancel(tid))
        if job.state != "done" and sent:
            await file_transfer._quiet(r.client.voice_post("profile-sweep", {}))
        job.ended = time.time()
        try:
            self.remotes._apply_report(r, await r.client.fetch_report())
        except Exception:
            pass

    def cancel(self, pc: str) -> None:
        job = self.jobs.get(self.remotes._courier(pc).id)
        if job is None:
            return
        if job.running:
            job.cancel = True
        elif job.state == "error":
            self.jobs.pop(job.pc, None)          # "Never mind" on a failed send: the line goes

    async def _run(self, r, job: OwnSend, path: Path) -> None:
        tid = f"{KIND}__{job.file}"
        try:
            sha = await asyncio.to_thread(file_transfer.sha256_file, path)
            if job.cancel:
                raise file_transfer.SendCancelled()
            spec = {"kind": KIND, "voice": job.voice, "file": job.file, "sha256": sha}

            def progress(done, total, speed):
                job.done, job.state, job.message = done, "sending", ""

            def paused(msg):
                job.state, job.message = "paused", f"Waiting for {r.label} to answer. It will finish on its own."

            job.state = "sending"
            await file_transfer.send_file(r.client, spec, path, progress, lambda: job.cancel, on_pause=paused, retry_for=self.retry_for, pause=self.pause)
            if job.cancel:          # pressed while the device was checking the whole file: take it away again
                await r.client.voice_post("own-remove", {"file": job.file})
                job.state = "cancelled"
            else:
                job.done, job.state, job.message = job.total, "done", ""
                self.log.info(f"Sent your own voice file {job.file} to {r.label}")
        except file_transfer.SendCancelled:
            job.state, job.message = "cancelled", ""
        except Exception as e:
            reason = e.message.replace("{pc}", r.label) if isinstance(e, file_transfer.TransferError) else COPY_STOPPED.format(device=r.label)
            job.state, job.message = "error", reason
            self.log.warning(f"Sending your own voice file {job.file} to {r.label} failed: {getattr(e, 'message', e)}")
            await file_transfer._quiet(r.client.transfer_cancel(tid))          # (a device that can't be reached drops it by itself: file_transfer expire)
        job.ended = time.time()
        try:
            self.remotes._apply_report(r, await r.client.fetch_report())          # the file shows in the list as soon as it is there
        except Exception:
            pass
