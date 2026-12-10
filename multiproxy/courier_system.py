"""MultiProxy Courier: what this device reports about itself, and the few things it does to it (2026-10-01).

Built to design/multiproxy-courier-mockup.html. Everything here is small and honest: a reading we can't
take comes back as None ("not available"), never a made-up number. Works on Windows and Linux; nothing
here imports the rest of MultiProxy except the graphics-card detector.

  * graphics cards (a list: a device with two cards reports both), system memory, free disk, battery, uptime
  * keep this device awake (Windows: "keep the system awake" request; Linux: a sleep inhibitor)
  * start with Windows (a per-user Run entry: no admin needed)
  * the Windows firewall rule's wording (the rule itself is added by the setup script, with Windows' own OK prompt)
"""
from __future__ import annotations

import ctypes
import os
import re
import shutil
import subprocess

import hidden_process  # every program started from here goes through it: no console window flashing up
import native_probe
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Optional

STARTUP_NAME = "MultiProxy Courier"
FIREWALL_RULE_NAME = "MultiProxy Courier"


def _run(cmd: list, timeout: float = 10) -> Optional[str]:
    ans = native_probe.answer(cmd)             # Windows: read in-process, no program started (see native_probe.py)
    if ans is not None:
        return ans
    try:
        flags = 0x08000000 if os.name == "nt" else 0          # no console window flashing up
        r = hidden_process.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=flags)
    except Exception:
        return None
    return r.stdout if r.returncode == 0 else None


# --------------------------------------------------------------------------------------------
# Graphics cards
# --------------------------------------------------------------------------------------------
def _num(text: str) -> Optional[float]:
    """"[N/A]", "N/A", "Not Supported" and friends mean the card doesn't say: None, never 0."""
    t = (text or "").strip()
    if not re.fullmatch(r"\d+(\.\d+)?", t):
        return None
    return float(t)


def parse_nvidia_cards(csv_text: str) -> list[dict]:
    """`nvidia-smi --query-gpu=name,memory.used,memory.total,utilization.gpu,temperature.gpu --format=csv,noheader,nounits`"""
    cards = []
    for line in (csv_text or "").splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 5 or not parts[0]:
            continue
        used, total, busy, temp = (_num(p) for p in parts[1:5])
        cards.append({
            "name": parts[0], "vendor": "nvidia",
            "memory_used_mb": int(used) if used is not None else None,
            "memory_total_mb": int(total) if total is not None else None,
            "busy_percent": int(busy) if busy is not None else None,
            "temperature_c": int(temp) if temp is not None else None,
            "stats_available": busy is not None or temp is not None,
        })
    return cards


_DRIVER_INFO: dict = {}


def nvidia_driver_info(run: Callable[..., Optional[str]] = _run, ttl: float = 600.0) -> dict:
    """`{"driver": "581.80", "cuda": "13.5"}` from the header of the plain `nvidia-smi` screen (either part missing when it can't be read), kept ten minutes: a driver does not change while a program runs,
    and the report is asked for every few seconds. Only these two numbers leave the device (they are for the main device's log)."""
    now = time.monotonic()
    if _DRIVER_INFO and now - _DRIVER_INFO.get("at", 0) < ttl:
        return dict(_DRIVER_INFO["info"])
    info: dict = {}
    try:
        text = run(["nvidia-smi"]) or ""
        d = re.search(r"Driver Version:\s*([0-9][0-9.]*)", text)
        c = re.search(r"CUDA\s+(?:UMD\s+)?Version:\s*([0-9]+\.[0-9]+)", text)
        if d:
            info["driver"] = d.group(1)
        if c:
            info["cuda"] = c.group(1)
    except Exception:
        info = {}
    _DRIVER_INFO.clear()
    _DRIVER_INFO.update(at=now, info=info)
    return dict(info)


def read_gpus(run: Callable[..., Optional[str]] = _run, detect: Optional[Callable[[], Any]] = None) -> list[dict]:
    """Every graphics card, with what each one will tell us. NVIDIA cards come from nvidia-smi (busy % and
    temperature included); other cards come from the card detector with name and memory only, and
    `stats_available: False` so the desktop says "not available" instead of showing a fake number."""
    out = run(["nvidia-smi", "--query-gpu=name,memory.used,memory.total,utilization.gpu,temperature.gpu",
               "--format=csv,noheader,nounits"])
    import gpu_choice
    cards = parse_nvidia_cards(out) if out else []
    if cards:
        info = nvidia_driver_info(run)
        for c in cards:
            c.update(info)
    others = _other_cards([c["name"] for c in cards])
    if cards:
        return gpu_choice.listed_rows(cards + others)
    if others:
        return gpu_choice.listed_rows(others)
    if detect is None:
        from local_models import detect_gpu as detect
    try:
        g = detect()
    except Exception:
        g = None
    if not g:
        return []
    return [{"name": g.name, "vendor": g.vendor, "memory_used_mb": None, "memory_total_mb": g.memory_mb,
             "busy_percent": None, "temperature_c": None, "stats_available": False}]


def _other_cards(have: list) -> list:
    """Cards that are not NVIDIA (AMD, Intel, any other maker; Windows: every adapter DXGI lists, Linux: AMD) with their name and memory total, and how much is in use when the Windows
    counters say. No busy % or temperature (those readings are NVIDIA's until AMD's own are added): `stats_available` False, so nothing is drawn for them, never a zero."""
    try:
        import gpu_adapters
        adapters = gpu_adapters.list_adapters()
    except Exception:
        return []
    out = []
    for a in adapters:
        if a.vendor == "nvidia" or any(a.name.lower() in h.lower() or h.lower() in a.name.lower() for h in have):
            continue
        used = None
        if a.luid is not None:
            try:
                import gpu_counters
                used = gpu_counters.adapter_used_mb(a.luid)
            except Exception:
                used = None
        out.append({"name": a.name, "vendor": a.vendor, "memory_used_mb": used, "memory_total_mb": a.memory_mb,
                    "busy_percent": None, "temperature_c": None, "stats_available": False})
    if any(c["vendor"] == "amd" for c in out):
        add_amd_temperatures(out)
    return out


def add_amd_temperatures(cards: list, rows: Optional[list] = None) -> list:
    """An AMD card's temperature (2026-12-04, Overview's Machines card) from AMD's own driver library, as Benchmarks reads it (gpu_amd.read_rows), matched by the card's name; a card
    the library does not name, or whose temperature it does not give, keeps None. Only `temperature_c` changes: `stats_available` stays as it was. Never raises."""
    try:
        if rows is None:
            import gpu_amd
            rows = gpu_amd.read_rows()
        temps = {}
        for r in rows or []:
            if r.get("temp_c") is not None:
                temps.setdefault(str(r.get("name") or ""), []).append(r["temp_c"])
        for c in cards:
            got = temps.get(str(c.get("name") or ""))
            if c.get("vendor") == "amd" and c.get("temperature_c") is None and got and len(got) == 1:          # (two cards of one name: not certain which is which)
                c["temperature_c"] = int(round(got[0]))
    except Exception:
        pass
    return cards


# --------------------------------------------------------------------------------------------
# system memory, disk, battery, uptime
# --------------------------------------------------------------------------------------------
def parse_meminfo(text: str) -> Optional[dict]:
    vals = {m.group(1): int(m.group(2)) for m in re.finditer(r"^(\w+):\s+(\d+) kB", text or "", flags=re.M)}
    if "MemTotal" not in vals or "MemAvailable" not in vals:
        return None
    total = vals["MemTotal"] // 1024
    return {"total_mb": total, "used_mb": total - vals["MemAvailable"] // 1024}


def read_pc_memory() -> Optional[dict]:
    if sys.platform == "win32":
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
        st = MEMORYSTATUSEX()
        st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
            return None
        total = st.ullTotalPhys // (1024 * 1024)
        return {"total_mb": total, "used_mb": total - st.ullAvailPhys // (1024 * 1024)}
    try:
        return parse_meminfo(Path("/proc/meminfo").read_text())
    except OSError:
        return None


class CpuMeter:
    """How busy the whole processor is (every program on the PC), smoothed (2026-12-04, Overview's Machines card): the average of the last `keep` readings, each the processor's
    busy share since the reading before (benchmarks_sampler's own reading, GetSystemTimes on Windows, /proc/stat on Linux). A reading less than `min_gap` seconds after the last one
    is not taken (too short to mean anything): the current figure is given again. None until two snapshots exist, or when the processor can't be read. Never raises."""

    def __init__(self, keep: int = 3, min_gap: float = 1.0, reader: Optional[Callable[[], Optional[tuple]]] = None, clock: Callable[[], float] = time.monotonic):
        import collections
        self.keep, self.min_gap, self.clock = keep, min_gap, clock
        self._reader = reader
        self._last: Optional[tuple] = None
        self._last_at = 0.0
        self._recent = collections.deque(maxlen=max(1, keep))
        self.read()                                                       # the first snapshot, so the next reading already has a figure

    def _snapshot(self) -> Optional[tuple]:
        if self._reader is not None:
            return self._reader()
        import benchmarks_sampler
        return benchmarks_sampler.read_cpu_times()

    def figure(self) -> Optional[int]:
        return round(sum(self._recent) / len(self._recent)) if self._recent else None

    def read(self) -> Optional[int]:
        try:
            now = self.clock()
            if self._last is not None and now - self._last_at < self.min_gap:
                return self.figure()
            snap = self._snapshot()
            if snap is None:
                return self.figure()
            import benchmarks_sampler
            busy = benchmarks_sampler.cpu_util_between(self._last, snap)
            self._last, self._last_at = snap, now
            if busy is not None:
                self._recent.append(busy)
            return self.figure()
        except Exception:
            return None


def read_disk(path: Optional[Path]) -> Optional[dict]:
    """Free space on the drive the models live on."""
    try:
        p = Path(path) if path else Path.home()
        while not p.exists() and p != p.parent:
            p = p.parent
        u = shutil.disk_usage(p)
    except OSError:
        return None
    return {"path": str(path or p), "free_gb": round(u.free / 1024 ** 3, 1), "total_gb": round(u.total / 1024 ** 3, 1)}


def read_power() -> dict:
    """Battery and plug. A desktop has no battery: `has_battery: False`, nothing else invented."""
    none = {"has_battery": False, "battery_percent": None, "plugged_in": None}
    if sys.platform == "win32":
        class SYSTEM_POWER_STATUS(ctypes.Structure):
            _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte), ("BatteryLifePercent", ctypes.c_ubyte),
                        ("SystemStatusFlag", ctypes.c_ubyte), ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]
        st = SYSTEM_POWER_STATUS()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(st)):
            return none
        return interpret_power_status(st.ACLineStatus, st.BatteryFlag, st.BatteryLifePercent)
    try:
        base = Path("/sys/class/power_supply")
        bats = [p for p in base.iterdir() if (p / "type").read_text().strip() == "Battery"]
        if not bats:
            return none
        pct = int((bats[0] / "capacity").read_text().strip())
        status = (bats[0] / "status").read_text().strip().lower()
        return {"has_battery": True, "battery_percent": pct, "plugged_in": status in ("charging", "full", "not charging")}
    except (OSError, ValueError):
        return none


def interpret_power_status(ac_line: int, battery_flag: int, percent: int) -> dict:
    """Windows' GetSystemPowerStatus: ACLineStatus 1 = plugged in, 0 = on battery, 255 = unknown;
    BatteryFlag 128 = no battery at all; BatteryLifePercent 255 = unknown."""
    if battery_flag == 128 or battery_flag == 255 and percent == 255:
        return {"has_battery": False, "battery_percent": None, "plugged_in": None}
    return {"has_battery": True, "battery_percent": int(percent) if percent <= 100 else None,
            "plugged_in": {1: True, 0: False}.get(ac_line)}


def read_uptime_seconds() -> Optional[int]:
    if sys.platform == "win32":
        f = ctypes.windll.kernel32.GetTickCount64
        f.restype = ctypes.c_ulonglong
        return int(f() // 1000)
    try:
        return int(float(Path("/proc/uptime").read_text().split()[0]))
    except (OSError, ValueError, IndexError):
        return None


# --------------------------------------------------------------------------------------------
# Keep this device awake
# --------------------------------------------------------------------------------------------
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


class KeepAwake:
    """While on, this device doesn't go to sleep. Windows: a thread holds a "system required" request for as
    long as it lives (the request belongs to the thread that made it). Linux: `systemd-inhibit` holds a
    sleep lock for as long as its child process runs. Turning it off, or the Courier quitting, lets go."""

    def __init__(self, backend: Optional["_AwakeBackend"] = None):
        self._backend = backend or (_WindowsAwake() if sys.platform == "win32" else _LinuxAwake())
        self._on = False

    @property
    def on(self) -> bool:
        return self._on

    def set(self, enabled: bool) -> bool:
        """True when the request now matches what was asked."""
        if enabled and not self._on:
            self._on = bool(self._backend.start())
        elif not enabled and self._on:
            self._backend.stop()
            self._on = False
        return self._on == bool(enabled)


class _AwakeBackend:
    def start(self) -> bool: ...
    def stop(self) -> None: ...


class _WindowsAwake(_AwakeBackend):
    def __init__(self):
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._ok = threading.Event()

    def start(self) -> bool:
        self._stop.clear()
        self._ok.clear()
        ready = threading.Event()

        def hold():
            k = ctypes.windll.kernel32
            k.SetThreadExecutionState.restype = ctypes.c_ulong
            if k.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED):
                self._ok.set()
            ready.set()
            self._stop.wait()
            k.SetThreadExecutionState(ES_CONTINUOUS)               # let go

        self._thread = threading.Thread(target=hold, name="courier-keep-awake", daemon=True)
        self._thread.start()
        ready.wait(5)
        return self._ok.is_set()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(5)


class _LinuxAwake(_AwakeBackend):
    def __init__(self):
        self._proc: Optional["subprocess.Popen"] = None

    def start(self) -> bool:
        exe = shutil.which("systemd-inhibit")
        if not exe:
            return False
        try:
            self._proc = hidden_process.popen([exe, "--what=sleep:idle", "--who=MultiProxy Courier",
                                           "--why=This device is running AI models for your main device", "--mode=block",
                                           "sleep", "infinity"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError:
            return False
        time.sleep(0.2)
        return self._proc.poll() is None

    def stop(self) -> None:
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(5)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self._proc = None


# --------------------------------------------------------------------------------------------
# Start with Windows
# --------------------------------------------------------------------------------------------
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
# Where Task Manager and Settings > Apps > Startup keep a player's own "off" for a Run entry: a binary value of the same name. An odd first byte is off (3), an even one on
# (2, 6); no value is on. Windows starts nothing for an "off" entry although the Run entry is still there.
APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"


class StartWithWindows:
    """A per-user "Run" entry (no admin needed). `registry` is a winreg-like module, so tests never touch the
    real one. On Linux the installer makes a systemd service instead and this reports it isn't its job."""

    def __init__(self, command: str, registry: Any = None, name: str = STARTUP_NAME):
        self.command, self.name = command, name
        self._reg = registry
        if self._reg is None and sys.platform == "win32":
            import winreg
            self._reg = winreg

    @property
    def supported(self) -> bool:
        return self._reg is not None

    def _read(self, key: str) -> Any:
        """This entry's own value under `key`, or None (no key, no value, or it can't be read)."""
        if not self.supported:
            return None
        try:
            with self._reg.OpenKey(self._reg.HKEY_CURRENT_USER, key, 0, self._reg.KEY_READ) as k:
                value, _ = self._reg.QueryValueEx(k, self.name)
                return value
        except OSError:
            return None

    def _marked_off(self) -> bool:
        mark = self._read(APPROVED_KEY)
        return isinstance(mark, (bytes, bytearray)) and len(mark) > 0 and mark[0] % 2 == 1

    def is_on(self) -> bool:
        """What Windows will really do at sign-in: the entry is there and Windows hasn't switched it off."""
        return bool(self._read(RUN_KEY)) and not self._marked_off()

    def keep_on(self) -> bool:
        """For a saved setting that says on: make Windows agree (write a missing entry, take away Windows' "off" for this one entry). Writes nothing when it is on already.
        True when Windows will start it, False when Windows wouldn't allow the change."""
        return self.is_on() or (self.set(True, clear_windows_off=True) and self.is_on())

    def refresh(self, belongs_to: str = "") -> bool:
        """An entry this program made earlier (an older install pointed it at pythonw.exe, which Windows lists as "Python") is rewritten to the current command. Only the entry
        under this program's own value name, only while it is there, and only when its value names `belongs_to` (this program's folder) so another install's entry is
        never taken over. Windows' own "off" for it is left as it is. True when it rewrote it."""
        value = self._read(RUN_KEY)
        if not value or str(value) == self.command or (belongs_to and belongs_to.lower() not in str(value).lower()):
            return False
        return self.set(True)

    def set(self, enabled: bool, clear_windows_off: bool = False) -> bool:
        """Write or remove the Run entry. `clear_windows_off` also takes away Windows' "off" mark for this one entry: for the player's own click, and for `keep_on` (the saved
        setting says on). False when Windows wouldn't allow the change."""
        if not self.supported:
            return False
        try:
            with self._reg.OpenKey(self._reg.HKEY_CURRENT_USER, RUN_KEY, 0, self._reg.KEY_SET_VALUE) as k:
                if enabled:
                    self._reg.SetValueEx(k, self.name, 0, self._reg.REG_SZ, self.command)
                else:
                    try:
                        self._reg.DeleteValue(k, self.name)
                    except FileNotFoundError:
                        pass
            if enabled and clear_windows_off and self._marked_off():          # no mark means on, so removing it is enough
                with self._reg.OpenKey(self._reg.HKEY_CURRENT_USER, APPROVED_KEY, 0, self._reg.KEY_SET_VALUE) as k:
                    self._reg.DeleteValue(k, self.name)
            return True
        except OSError:
            return False


# --------------------------------------------------------------------------------------------
# The Windows firewall rule (added by the setup script, narrowly)
# --------------------------------------------------------------------------------------------
def firewall_commands(port: int, discovery_port: int, program: str = "") -> list[list[str]]:
    """The two rules the setup script adds (it runs them elevated, after Windows' own OK prompt): the
    Courier's port, and the "I'm here" finder. Private networks ONLY, never Public, from this network only (`remoteip=LocalSubnet`),
    named for the Courier, and for the Courier's own program when it is given (`program=`)."""
    base = ["netsh", "advfirewall", "firewall", "add", "rule", f"name={FIREWALL_RULE_NAME}", "dir=in", "action=allow",
            "profile=private", "remoteip=LocalSubnet"]
    extra = [f"program={program}"] if program else []
    return [base + ["protocol=TCP", f"localport={int(port)}"] + extra, base + ["protocol=UDP", f"localport={int(discovery_port)}"] + extra]
