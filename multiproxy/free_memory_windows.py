"""What Free memory while you play reads from Windows, and the only two things it ever does to another program: ASK a window to close (what its X does) and START
a program again. There is deliberately no way here to end a process.

Nothing here reads another program's command line (it can hold keys).
"""
from __future__ import annotations

import ctypes
import os
import subprocess
from dataclasses import dataclass
from typing import Optional

from free_memory_rules import Proc

MIB = 1024 * 1024
WM_CLOSE = 0x0010
_QUERY_LIMITED = 0x1000


@dataclass
class Win:
    handle: int
    pid: int
    enabled: bool = True          # False: a dialog of its own is up (a save prompt); it is left alone
    hung: bool = False


class _UnicodeString(ctypes.Structure):
    _fields_ = [("Length", ctypes.c_ushort), ("MaximumLength", ctypes.c_ushort), ("Buffer", ctypes.c_void_p)]


class _SystemProcess(ctypes.Structure):          # the head of SYSTEM_PROCESS_INFORMATION (only what is read)
    _fields_ = [("NextEntryOffset", ctypes.c_ulong), ("NumberOfThreads", ctypes.c_ulong), ("WorkingSetPrivateSize", ctypes.c_longlong),
                ("HardFaultCount", ctypes.c_ulong), ("NumberOfThreadsHighWatermark", ctypes.c_ulong), ("CycleTime", ctypes.c_ulonglong),
                ("CreateTime", ctypes.c_longlong), ("UserTime", ctypes.c_longlong), ("KernelTime", ctypes.c_longlong), ("ImageName", _UnicodeString),
                ("BasePriority", ctypes.c_long), ("UniqueProcessId", ctypes.c_void_p), ("InheritedFromUniqueProcessId", ctypes.c_void_p),
                ("HandleCount", ctypes.c_ulong), ("SessionId", ctypes.c_ulong)]


class _MemoryStatus(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def _dll(name: str):
    return ctypes.WinDLL(name, use_last_error=True)          # a copy of our own: the types set here never change anyone else's


class WindowsSystem:
    def __init__(self):
        from ctypes import wintypes as w
        self._w = w
        k, a, u = _dll("kernel32"), _dll("advapi32"), _dll("user32")
        k.OpenProcess.restype = w.HANDLE
        k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
        k.CloseHandle.argtypes = [w.HANDLE]
        k.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
        k.GetApplicationUserModelId.argtypes = [w.HANDLE, ctypes.POINTER(ctypes.c_uint32), w.LPWSTR]
        a.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
        a.GetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD)]
        self._enum = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        u.EnumWindows.argtypes = [self._enum, w.LPARAM]
        for fn in (u.IsWindowVisible, u.IsWindowEnabled, u.IsHungAppWindow, u.GetWindowTextLengthW):
            fn.argtypes = [w.HWND]
        u.GetWindow.argtypes = [w.HWND, w.UINT]
        u.GetWindow.restype = w.HWND
        u.GetWindowLongW.argtypes = [w.HWND, ctypes.c_int]
        u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
        u.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
        self._k, self._a, self._u = k, a, u
        self.windows_dir = os.environ.get("SystemRoot") or r"C:\Windows"

    # ---- reading --------------------------------------------------------------------------------------------------------------------------------------
    def names(self) -> list:
        """`[(program file name, pid)]`, the cheap list: all the watcher needs to see the game, every few seconds while it runs."""
        import native_probe
        found = native_probe.process_list()
        if found is None:
            raise OSError("The process list could not be read")
        return found

    def processes(self) -> list:
        """Every process: number, parent, name, session, start time and private memory in one call, then path and elevation for each one Windows lets us ask."""
        nt = _dll("ntdll")
        nt.NtQuerySystemInformation.argtypes = [ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong)]
        nt.NtQuerySystemInformation.restype = ctypes.c_long
        size = 1 << 20
        for _ in range(6):
            buf = ctypes.create_string_buffer(size)
            need = ctypes.c_ulong(0)
            status = nt.NtQuerySystemInformation(5, buf, size, ctypes.byref(need)) & 0xFFFFFFFF
            if status == 0:
                break
            if status != 0xC0000004:          # not "the buffer is too small"
                raise OSError(f"The process list could not be read (0x{status:08X})")
            size = max(size * 2, need.value + (1 << 16))
        else:
            raise OSError("The process list could not be read")
        out, offset = [], 0
        while True:
            e = _SystemProcess.from_buffer(buf, offset)
            pid = int(e.UniqueProcessId or 0)
            if pid:
                name = ctypes.wstring_at(e.ImageName.Buffer, e.ImageName.Length // 2) if e.ImageName.Buffer else "System"
                path, elevated = self._path_and_elevation(pid)
                out.append(Proc(pid=pid, ppid=int(e.InheritedFromUniqueProcessId or 0), name=name, path=path, session=int(e.SessionId),
                                started=int(e.CreateTime), system_bytes=int(e.WorkingSetPrivateSize), elevated=elevated))
            if not e.NextEntryOffset:
                return out
            offset += e.NextEntryOffset

    def _path_and_elevation(self, pid: int) -> tuple:
        w = self._w
        h = self._k.OpenProcess(_QUERY_LIMITED, False, pid)
        if not h:
            return None, None
        try:
            buf, n = ctypes.create_unicode_buffer(1024), w.DWORD(1024)
            path = buf.value if self._k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) else None
            return path, self._elevated(h)
        finally:
            self._k.CloseHandle(h)

    def _elevated(self, process) -> Optional[bool]:
        w = self._w
        token = w.HANDLE()
        if not self._a.OpenProcessToken(process, 0x0008, ctypes.byref(token)):          # TOKEN_QUERY
            return None
        try:
            value, n = w.DWORD(0), w.DWORD(0)
            if not self._a.GetTokenInformation(token, 20, ctypes.byref(value), ctypes.sizeof(value), ctypes.byref(n)):          # TokenElevation
                return None
            return bool(value.value)
        finally:
            self._k.CloseHandle(token)

    def we_are_elevated(self) -> bool:
        k = _dll("kernel32")
        k.GetCurrentProcess.restype = self._w.HANDLE
        return self._elevated(k.GetCurrentProcess()) is not False          # not knowing counts as elevated

    def session(self) -> int:
        out = self._w.DWORD(0)
        self._k.ProcessIdToSessionId(os.getpid(), ctypes.byref(out))
        return int(out.value)

    def windows(self) -> list:
        """The windows that have an X a person could press: visible, not owned by another window, not a tool window, with a title (what the taskbar shows,
        other virtual desktops included)."""
        u, w, out = self._u, self._w, []

        def each(hwnd, _):
            if u.IsWindowVisible(hwnd) and not u.GetWindow(hwnd, 4) and not (u.GetWindowLongW(hwnd, -20) & 0x80) and u.GetWindowTextLengthW(hwnd):
                pid = w.DWORD(0)
                u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                out.append(Win(handle=int(hwnd), pid=int(pid.value), enabled=bool(u.IsWindowEnabled(hwnd)), hung=bool(u.IsHungAppWindow(hwnd))))
            return True

        u.EnumWindows(self._enum(each), 0)
        return out

    def graphics_mb(self) -> Optional[dict]:
        """`{pid: MB on the graphics cards}`: what Windows charges to each program (gpu_counters: "Local Usage"); None when the counters cannot be read."""
        import gpu_counters
        snap = gpu_counters.read_snapshot()
        if snap is None:
            return None
        out: dict = {}
        for procs in snap.procs.values():
            for pid, p in procs.items():
                if p.dedicated is not None:
                    out[pid] = out.get(pid, 0) + p.dedicated / MIB
        return out

    def totals(self) -> dict:
        """`{"system": {"usedMb", "totalMb"} or None, "graphics": the same for the biggest card, or None}`."""
        system = graphics = None
        m = _MemoryStatus()
        m.dwLength = ctypes.sizeof(m)
        if self._k.GlobalMemoryStatusEx(ctypes.byref(m)):
            system = {"usedMb": int((m.ullTotalPhys - m.ullAvailPhys) / MIB), "totalMb": int(m.ullTotalPhys / MIB)}
        try:
            import gpu_adapters
            import gpu_counters
            cards = [c for c in gpu_adapters.list_adapters() if c.memory_mb]
            if cards:
                card = max(cards, key=lambda c: c.memory_mb)
                used = gpu_counters.adapter_used_mb(card.luid)
                if used is not None:
                    graphics = {"usedMb": used, "totalMb": card.memory_mb}
        except Exception:
            graphics = None
        return {"system": system, "graphics": graphics}

    def store_app_id(self, pid: int) -> Optional[str]:
        """A Store app's id (it cannot be started from its file path); None for any other program."""
        h = self._k.OpenProcess(_QUERY_LIMITED, False, pid)
        if not h:
            return None
        try:
            n = ctypes.c_uint32(512)
            buf = ctypes.create_unicode_buffer(512)
            return buf.value if self._k.GetApplicationUserModelId(h, ctypes.byref(n), buf) == 0 else None
        finally:
            self._k.CloseHandle(h)

    def description(self, path: str) -> Optional[str]:
        """The program's own name from its file ("Google Chrome"), or None."""
        try:
            v = _dll("version")
            v.GetFileVersionInfoSizeW.argtypes = [self._w.LPCWSTR, ctypes.c_void_p]
            v.GetFileVersionInfoW.argtypes = [self._w.LPCWSTR, self._w.DWORD, self._w.DWORD, ctypes.c_void_p]
            v.VerQueryValueW.argtypes = [ctypes.c_void_p, self._w.LPCWSTR, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_uint)]
            size = v.GetFileVersionInfoSizeW(path, None)
            if not size:
                return None
            data = ctypes.create_string_buffer(size)
            if not v.GetFileVersionInfoW(path, 0, size, data):
                return None
            ptr, n = ctypes.c_void_p(), ctypes.c_uint()
            if not v.VerQueryValueW(data, "\\VarFileInfo\\Translation", ctypes.byref(ptr), ctypes.byref(n)) or n.value < 4:
                return None
            lang, page = (ctypes.c_ushort * 2).from_address(ptr.value)
            if not v.VerQueryValueW(data, f"\\StringFileInfo\\{lang:04x}{page:04x}\\FileDescription", ctypes.byref(ptr), ctypes.byref(n)) or not n.value:
                return None
            return ctypes.wstring_at(ptr.value, n.value).rstrip("\0").strip() or None
        except Exception:
            return None

    # ---- the two things done to other programs --------------------------------------------------------------------------------------------------------
    def ask_close(self, win: Win) -> bool:
        """Post the close request, as the window's X does. Posted, never sent: a busy program cannot hold MultiProxy up."""
        pid = self._w.DWORD(0)
        self._u.GetWindowThreadProcessId(win.handle, ctypes.byref(pid))
        if pid.value != win.pid:          # the window is gone (its number may belong to someone else now)
            return False
        return bool(self._u.PostMessageW(win.handle, WM_CLOSE, 0, 0))

    def _user_environment(self) -> dict:
        """The environment a program started from the Start menu would get, not MultiProxy's own."""
        try:
            env_dll, a, k = _dll("userenv"), self._a, _dll("kernel32")
            k.GetCurrentProcess.restype = self._w.HANDLE
            env_dll.CreateEnvironmentBlock.argtypes = [ctypes.POINTER(ctypes.c_void_p), self._w.HANDLE, self._w.BOOL]
            env_dll.DestroyEnvironmentBlock.argtypes = [ctypes.c_void_p]
            token, block = self._w.HANDLE(), ctypes.c_void_p()
            if not a.OpenProcessToken(k.GetCurrentProcess(), 0x0008 | 0x0002, ctypes.byref(token)):          # TOKEN_QUERY | TOKEN_DUPLICATE
                raise OSError("no token")
            try:
                if not env_dll.CreateEnvironmentBlock(ctypes.byref(block), token, False):
                    raise OSError("no environment")
                out, address = {}, block.value
                while True:
                    item = ctypes.wstring_at(address)
                    if not item:
                        break
                    address += (len(item.encode("utf-16-le")) + 2)
                    name, sep, value = item[1:].partition("=")          # (item[1:] keeps the odd "=C:" entries from splitting at their first character)
                    if sep:
                        out[item[0] + name] = value
                env_dll.DestroyEnvironmentBlock(block)
                if not out:
                    raise OSError("empty environment")
                return out
            finally:
                k.CloseHandle(token)
        except Exception:
            return {k_: v for k_, v in os.environ.items() if not k_.upper().startswith(("MULTIPROXY_", "PYTHON"))}

    def start(self, exe: str, args: list) -> None:
        """Start a program on its own: detached, outside MultiProxy's job, with the person's normal rights (the feature is off when MultiProxy is elevated)."""
        flags = 0x00000008 | 0x00000200 | 0x01000000          # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_BREAKAWAY_FROM_JOB
        quiet = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=os.path.dirname(exe) or None)
        try:
            subprocess.Popen([exe, *args], creationflags=flags, env=self._user_environment(), **quiet)
        except PermissionError:          # a job that lets nothing leave (a mod manager's): hand it to the Windows shell, which is outside it
            subprocess.Popen([os.path.join(self.windows_dir, "explorer.exe"), exe], **quiet)

    def start_store_app(self, store_id: str) -> None:
        subprocess.Popen([os.path.join(self.windows_dir, "explorer.exe"), f"shell:AppsFolder\\{store_id}"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
