"""The voice backups put into the app (voice_backups.py has the rules): the routes the Routing page uses, the background look at every place, keeping each backup's voice
running, and keeping the voice files in step."""
import asyncio
import time
from pathlib import Path
from typing import Callable, Optional

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

import manual_start
import voice_backups as vb
from voice_remote import RemoteVoiceEngine

START_AGAIN_SECONDS = 60.0          # a backup that is not running is asked to start at most this often
SYNC_AGAIN_SECONDS = 30.0           # after copying to a device failed
SPEAKS = ("ready", "too_slow")                            # a voice in one of these states has taken over
RUNNING = SPEAKS + ("starting", "getting_ready")          # one in these holds its device's graphics memory
WHICH_DEVICE = "Voice list not saved · Refresh the page and try again."


class Wiring:
    def __init__(self, load_cfg, save_cfg, settings_dir, engine, cloud, remote, routed, service, remotes, inworld_key, courier_pcs: Callable[[], list], logger,
                 stopped_pcs: set, shut_down_here: set, pc_autostart: Callable[[str], bool], stop_here: Callable, start_here: Callable, start_on: Callable):
        self.load_cfg, self.save_cfg, self.engine, self.cloud, self.remote, self.routed, self.service = load_cfg, save_cfg, engine, cloud, remote, routed, service
        self.remotes, self.inworld_key, self.courier_pcs, self.logger = remotes, inworld_key, courier_pcs, logger
        self.stopped_pcs, self.shut_down_here, self.pc_autostart = stopped_pcs, shut_down_here, pc_autostart
        self.stop_here, self.start_here, self.start_on = stop_here, start_here, start_on
        self.stop_on: Optional[Callable] = None                          # async (device): stop its voice (set by voice_wiring)
        self.npc_maker: Callable[[], Optional[str]] = lambda: None          # the place chosen to make NPC voices (set by multiproxy)
        self.ahead_voices: Callable[[], list] = lambda: []          # the followers' and pinned voices, in that order (set by multiproxy)
        self._ahead_task: Optional[asyncio.Task] = None
        self.left: set = set()          # devices the voice moved off, still running until `heir` speaks
        self.heir = ""
        self._remote_engines: dict = {}
        self._tried_start: dict = {}
        self._synced_at: dict = {}
        self._dirty: set = set()
        self._task: Optional[asyncio.Task] = None
        self._sync_task: Optional[asyncio.Task] = None
        self.files = None
        self._forgetting: dict = {}          # device -> (when it was last asked, the task)
        self._told: set = set()
        if remote is not None:
            self.files = vb.Files(lambda: engine.clips, remote, lambda: Path(settings_dir()) / "voice_backup_files.json", logger.info,
                                  registered=lambda voice: voice in service.enrolled())
        self.backups = vb.Backups(load_cfg, self.engine_of, self.device_of, self.label_of, self.cloud_ready, log=logger.info, files=self.files,
                                  counts_path=lambda: Path(settings_dir()) / "voice_backup_counts.json")
        service.backups = self.backups
        if self.files is not None:
            self.files.words = service          # (remembered words travel with the clips: voice_service.WordsMemory)
        service.replaced_listeners.append(lambda key: self.changed())
        service.deleted_listeners.append(self.deleted)

    # ---- what a place is ----
    def device_of(self, place: str):
        return next((r for r in self.courier_pcs() if r.id == place), None)

    def label_of(self, place: str) -> str:
        if place == vb.THIS:
            return "This device"
        r = self.device_of(place)
        return r.label if r is not None else place

    def engine_of(self, place: str):
        if place == vb.THIS:
            return self.engine
        if place == vb.CLOUD:
            return self.cloud
        if place == str(self.load_cfg().get("voice_location") or vb.THIS):
            return self.routed.remote
        eng = self._remote_engines.get(place)
        if eng is None:
            base = self.routed.remote
            eng = self._remote_engines[place] = RemoteVoiceEngine(self.remotes, lambda p=place: p, base._work_dir_fn, log=base.log, strength_fn=base._strength_fn, moods_fn=base._moods_fn)
            eng.waiting_fn = lambda: self.service.queue.waiting
            eng.blocklist = base.blocklist          # (a backup device is told SkyrimNet's voice blocklist before its line too)
        return eng

    def cloud_ready(self) -> bool:
        cfg = self.load_cfg()
        return bool((self.inworld_key() or "").strip()) and bool(cfg.get("voice_inworld_confirmed") or cfg.get("voice_cloud") == vb.CLOUD)

    def extra(self) -> list:
        """The saved backups (as places), whether or not their device is still there."""
        return [str(p) for p in self.load_cfg().get(vb.KEY) or []]

    # ---- a voice nothing uses is stopped (it would only hold graphics memory) ----
    def needed(self, place: str) -> bool:
        """First place, backup, or the device that makes the NPC voices."""
        return place in self.backups.chain() or place in self.extra() or place == self.npc_maker()

    def _state(self, place: str) -> str:
        """The state of the voice at a place ("" for a device that is offline or gone)."""
        if place == vb.CLOUD:
            return "ready" if self.cloud_ready() else ""
        if place == vb.THIS:
            return str(getattr(self.engine, "state", ""))
        r = self.device_of(place)
        return str(((r.report or {}).get("voice") or {}).get("state") or "") if r is not None and r.online is not False else ""

    async def stop_unused(self, place: str, just_installed: bool = False) -> str:
        """Stop the voice there unless it is needed. Returns this PC's warning when it would not stop, else "".
        `just_installed`: the install started it, so another device is told to stop whatever its last report says."""
        if place == vb.CLOUD or self.needed(place):
            return ""
        if place == vb.THIS:
            return await self.stop_here() or ""
        if self.stop_on is not None:
            asyncio.ensure_future(self.stop_on(place, True) if just_installed else self.stop_on(place))
        return ""

    async def moved(self, old: str, new: str) -> str:
        """The first place changed from `old` to `new`: `old` is stopped once `new` speaks, so a move that fails leaves it running."""
        if old != new:
            self.left.add(old)
        self.left.discard(new)
        self.heir = new
        self.start()
        return await self.stop_left()

    async def stop_left(self) -> str:
        warn = ""
        for place in list(self.left):
            if place not in self.left or (self._state(self.heir) not in SPEAKS and self._state(place) in RUNNING):
                continue
            self.left.discard(place)
            warn = await self.stop_unused(place) or warn
        return warn

    # ---- the background ----
    def start(self) -> None:
        if self._task is None or self._task.done():
            try:
                self._task = asyncio.get_running_loop().create_task(self._run())
            except RuntimeError:
                pass

    async def _run(self) -> None:
        while True:
            try:
                self.step()
            except Exception as e:                    # the look must never stop
                self.logger.warning(f"Voice backups: the background check failed ({e.__class__.__name__})")
            await asyncio.sleep(vb.CHECK_EVERY)

    # ---- a deleted voice ----
    def deleted(self, voice: str, everything: bool = False) -> None:
        """`voice` was deleted here: every device in the list drops it too (and the one the voice runs on while a cloud voice speaks)."""
        if self.files is None:
            return
        places = self.backups.chain() + [str(self.load_cfg().get("voice_location") or vb.THIS)]
        self.files.drop(sorted({p for p in places if p != vb.CLOUD and self.device_of(p) is not None}), voice, everything)
        self._forgetting.clear()
        self.start()
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return          # (the background look does it)
        self.keep_deletions()

    def keep_deletions(self) -> None:
        if self.files is None:
            return
        now = time.monotonic()
        for pc in list(self.files.deleted()):
            r = self.device_of(pc)
            at, task = self._forgetting.get(pc, (-SYNC_AGAIN_SECONDS, None))
            if r is None or r.online is False or r.client is None or (task is not None and not task.done()) or now - at < SYNC_AGAIN_SECONDS:
                continue
            self._forgetting[pc] = (now, asyncio.ensure_future(self._forget_on(pc)))

    async def _forget_on(self, pc: str) -> None:
        try:
            await self.files.forget_deleted(pc)
            self._told.discard(pc)
        except Exception as e:
            if pc not in self._told:
                self._told.add(pc)
                self.logger.info(f"Voice files: {self.label_of(pc)} still has a deleted voice ({getattr(e, 'message', e.__class__.__name__)}). It is tried again.")

    def step(self) -> None:
        self.keep_deletions()
        if self.left:
            asyncio.ensure_future(self.stop_left())
        self.backups.check()
        if not self.backups.has():
            return
        self.keep_running()
        self.keep_files()
        self.keep_ahead()

    # ---- Inworld as a backup: voices copied before a line needs them ----
    def _cloud_is_backup(self) -> bool:
        return vb.CLOUD in self.backups.chain()[1:]

    def ask_ahead(self) -> bool:
        """Inworld is a backup, but the words about copying ahead were never agreed to, nor shown and turned down: the page asks once."""
        cfg = self.load_cfg()
        return self._cloud_is_backup() and bool((self.inworld_key() or "").strip()) and not cfg.get(vb.AHEAD_KEY) and not cfg.get(vb.AHEAD_ASKED_KEY)

    def ahead_order(self) -> list:
        """The voices to copy ahead: the player's own first, then the followers', then the pinned."""
        clips = getattr(self.engine, "clips", None)
        mine = sorted(v for v in ({**clips._kept(), **clips._yours()} if clips is not None else {}) if v == "player" or v.startswith("player_"))
        try:
            others = list(self.ahead_voices())
        except Exception:
            others = []
        return list(dict.fromkeys(mine + [v for v in others if v]))

    def keep_ahead(self) -> None:
        if (self.cloud is None or (self._ahead_task is not None and not self._ahead_task.done()) or not self.load_cfg().get(vb.AHEAD_KEY)
                or not self._cloud_is_backup() or not self.cloud_ready()):
            return
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return
        self._ahead_task = asyncio.ensure_future(self._copy_ahead())

    async def _copy_ahead(self) -> None:
        try:
            await self.cloud.copy_ahead(self.ahead_order(), busy=lambda: bool(self.service.queue.waiting or self.service.queue.active))          # a real line always goes first
        except Exception as e:
            self.logger.warning(f"Voice backups: copying ahead to Inworld failed ({e.__class__.__name__})")

    def keep_running(self) -> None:
        """Each backup's voice stays running on its own device, so it can step in at once. The player's own Shut down and "Start ... myself" are respected."""
        cfg, now = self.load_cfg(), time.monotonic()
        for place in self.backups.chain()[1:]:
            if place == vb.CLOUD or now - self._tried_start.get(place, -START_AGAIN_SECONDS) < START_AGAIN_SECONDS:
                continue
            if place == vb.THIS:
                if manual_start.is_on(cfg) or "this" in self.shut_down_here or not self.engine.installed() or getattr(self.engine, "state", "") not in ("stopped", "died"):
                    continue
                self._tried_start[place] = now
                asyncio.ensure_future(self.start_here())
                continue
            r = self.device_of(place)
            v = ((r.report or {}).get("voice") or {}) if r else {}
            if (r is None or r.online is False or manual_start.other_is_on(cfg) or place in self.stopped_pcs or not self.pc_autostart(place)
                    or not v.get("installed") or not v.get("licenseAccepted") or v.get("state") not in ("stopped", "died")):
                continue
            self._tried_start[place] = now
            asyncio.ensure_future(self.start_on(place))

    def changed(self) -> None:
        """A voice clip or its words were added, changed or removed."""
        self._dirty.update(p for p in self.backups.chain() if p not in (vb.THIS, vb.CLOUD))

    def _due(self, place: str) -> bool:
        r = self.device_of(place)
        if r is None or r.online is False or r.client is None or not ((r.report or {}).get("voice") or {}).get("installed"):
            self._synced_at.pop(place, None)          # looked over again as soon as it is back
            return False
        since = time.monotonic() - self._synced_at.get(place, -vb.RECONCILE_EVERY)
        return since >= vb.RECONCILE_EVERY or place in self._dirty or (not self.files.complete(place) and since >= SYNC_AGAIN_SECONDS)

    def keep_files(self) -> None:
        if self.files is None or (self._sync_task is not None and not self._sync_task.done()):
            return
        chain = self.backups.chain()
        due = [p for p in chain if p not in (vb.THIS, vb.CLOUD) and self._due(p)]          # the first place comes first: what only it has is copied here before it goes on
        if due:
            self._sync_task = asyncio.ensure_future(self.sync(due, chain[0]))

    async def sync(self, places: list, first: str) -> None:
        for place in places:
            self._dirty.discard(place)
            self._synced_at[place] = time.monotonic()
            try:
                await self.files.sync(place, primary=place == first)
            except Exception as e:
                self.logger.info(f"Voice files: couldn't copy to {self.label_of(place)} ({getattr(e, 'message', e.__class__.__name__)}). It is tried again.")

    # ---- the player's clips, while there are backups: the main PC keeps the master copy ----
    async def keep(self, pc: str, voice: str, here: Callable, there: Callable):
        """`here()` changes the main PC's copy; `there()` the first place's, which catches up later when it can't be reached now."""
        out = here()
        try:
            await there()
            if self.files is not None:
                self.files.pushed(pc, voice)
        except Exception as e:
            self.logger.info(f"Voice files: {self.label_of(pc)} will get the change when it is back ({getattr(e, 'message', e.__class__.__name__)}).")
        return out

    # ---- for the pages ----
    def cover(self) -> str:
        """The backup speaking in place of a first place that can't, else ""."""
        chain = self.backups.chain()
        if len(chain) < 2 or not self.backups.why_not(chain[0]):
            return ""
        ready = next((p for p in chain[1:] if not self.backups.why_not(p)), None)
        return self.backups.name(ready) if ready else ""

    def view(self) -> dict:
        b = self.backups
        chain = b.chain()
        whys = {p: b.look(p) for p in chain}
        lit = b.pick()
        covered = any(not whys[p] for p in chain[1:])
        cards = []
        for i, p in enumerate(chain):
            why = whys[p]
            if not why:
                dot = "green"
            elif i == 0:
                dot = "amber" if covered else "red"
            else:
                dot = "amber" if why == vb.OFFLINE else "grey"
            cards.append({"id": p, "model": b.model_name(p), "where": b.where_name(p), "state": why or "Ready", "dot": dot, "lit": p == lit})
        options = []
        for p in [vb.THIS] + [r.id for r in self.courier_pcs()] + [vb.CLOUD]:
            if p in chain:
                continue
            why = b.why_not(p)
            if why == vb.COPYING:
                why = ""          # (it is copied to once it is in the list)
            if p == vb.CLOUD:
                row = {"id": p, "label": "Inworld · cloud"}
                if not why:
                    row["state"] = "Ready"
                if (self.inworld_key() or "").strip():
                    if why or not self.load_cfg().get(vb.AHEAD_KEY):
                        row["ask"] = True          # the yes (or the yes to the newer words) is missing: asked right here
                        row.setdefault("state", "")
                elif why:
                    row["setup"] = True
                options.append(row)
            elif why == vb.SETUP:
                options.append({"id": p, "label": f"{b.where_name(p)} · no voice yet", "setup": True})
            else:
                r = self.device_of(p)
                if why == vb.OFFLINE and not ((r.report or {}).get("voice") or {}).get("installed"):
                    options.append({"id": p, "label": f"{b.where_name(p)} · no voice yet", "setup": True})
                else:
                    options.append({"id": p, "label": b.name(p), "state": why or "Ready"})
        return {"places": cards, "options": options, "counts": b.counts(), "askAhead": self.ask_ahead()}

    # ---- changing the list ----
    async def set_places(self, places: list) -> None:
        before = self.backups.chain()
        known = {vb.THIS, vb.CLOUD} | {r.id for r in self.courier_pcs()}
        out: list = []
        for p in places:
            p = str(p)
            if p not in known or (p == vb.CLOUD and p not in before and not self.cloud_ready()):          # (the cloud voice only after the player said yes to sending it their voices)
                raise ValueError(WHICH_DEVICE)
            if p not in out:
                out.append(p)
        if not out:
            raise ValueError(WHICH_DEVICE)
        cfg = self.load_cfg()
        vb.save_chain(cfg, out)
        self.save_cfg(cfg)
        for p in before:
            if p not in out and self.files is not None:
                self.files.forget(p)
        for p in before:          # not in the list any more (the old first place waits for the new one: `moved`)
            if p not in out and p != before[0]:
                await self.stop_unused(p)
        if out[0] != before[0]:
            await self.moved(before[0], out[0])
        self._tried_start.clear()
        self._synced_at.clear()
        if before[0] == vb.CLOUD and out[0] != vb.CLOUD:
            getattr(self, "left_cloud", lambda: None)()          # (a Standard | Streaming switch flipped while Inworld spoke is applied to this device's voice now)
        if out[0] != before[0] and out[0] != vb.CLOUD:          # a new first place that is not running is started
            if out[0] == vb.THIS:
                if self.engine.installed() and getattr(self.engine, "state", "") in ("stopped", "died"):
                    asyncio.ensure_future(self.start_here())
            else:
                asyncio.ensure_future(self.start_on(out[0]))
        self.start()
        self.step()

    def mount(self, app: FastAPI) -> None:
        @app.get("/config/voice/backups")
        async def voice_backups_get():
            return self.view()

        @app.post("/config/voice/backups")
        async def voice_backups_set(request: Request):
            """{"places": ["<first>", "<backup 1>", ...]}: "this", a device's id or "inworld"."""
            data = await request.json()
            try:
                await self.set_places(list(data.get("places") or []))
            except ValueError as e:
                return JSONResponse({"detail": str(e)}, status_code=400)
            return self.view()

        @app.post("/config/voice/backups/setup")
        async def voice_backups_setup(request: Request):
            """"Set it up on the Voice tab" from + Add backup: {"pc": "<device>" | "this"}. It joins the list now, so installing there never takes over or stops anything."""
            data = await request.json()
            pc = str(data.get("pc") or "")
            if pc == vb.CLOUD:
                return self.view()          # the cloud voice needs only its key (Providers): nothing to set up here
            if pc not in {vb.THIS} | {r.id for r in self.courier_pcs()}:
                return JSONResponse({"detail": WHICH_DEVICE}, status_code=400)
            cfg = self.load_cfg()
            if pc not in self.backups.chain():
                cfg[vb.KEY] = self.extra() + [pc]
                self.save_cfg(cfg)
                self.start()
            return self.view()
