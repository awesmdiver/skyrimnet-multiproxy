"""Which running programs are one app, which can be closed at all, and which we would leave running (Free memory while you play, 2026-12-06).

Pure rules over a list of `Proc`: nothing here reads or touches the PC. The plan is docs/plans/2026-12-06-free-memory-while-you-play.md; its last section wins:
we SUGGEST, the player decides. Windows' own parts are never listed at all. Only three other kinds can never be ticked (closing cannot work, or would defeat the point):
administrator programs and services, MultiProxy and what it runs, Skyrim and its loaders.
"""
from __future__ import annotations

import hashlib
import ntpath
import re
from dataclasses import dataclass, field
from typing import Iterable, Optional

LIST_OVER_MB = 1024          # an app is listed when it holds more than this in system OR graphics memory

# Reasons (on-screen words). LOCKED: no tick box. Windows' own parts are locked too but never listed, so they have no words. SUGGESTED: "Better left running", the player may tick it.
LOCKED = {
    "admin": "Runs as administrator, can't be closed",
    "service": "Runs in the background, can't be closed",
    "multiproxy": "MultiProxy, can't be closed",
    "skyrim": "Skyrim, can't be closed",
}
SUGGESTED = {
    "skyrimnet": "Skyrim needs it",
    "launcher": "Game launcher",
    "modmanager": "Mod manager",
    "ai": "Your AI may run on it",
    "security": "Security",
    "vpn": "VPN",
    "audio": "Sound and microphone",
    "vr": "VR",
    "hardware": "Cooling and graphics card",
    "sync": "Cloud sync",
    "recording": "Recording",
    "host": "Runs other programs",
    "nowindow": "No window to close",
}


def _names(text: str) -> frozenset:
    return frozenset(f"{n.strip()}.exe" for n in text.split(","))


_CATEGORY_NAMES = {
    "launcher": _names("steam,steamwebhelper,galaxyclient,epicgameslauncher,xboxpcapp,eadesktop,ealauncher,battle.net,upc,ubisoftconnect,rockstargameslauncher,amazon games,playnite.desktopapp"),
    "modmanager": _names("modorganizer"),
    "ai": _names("ollama,ollama app,lm studio,lms,llama-server,llama-cli,koboldcpp,audiocpp_server,audiocpp_cli,comfyui,jan,gpt4all"),
    "security": _names("avastui,avgui,bdagent,seccenter,mbam,mbamtray,nortonui,nortonsecurity,mcuicnt,mcafee,avp,avpui,egui,sophosui,securityhealthsystray"),
    "vpn": _names("nordvpn,expressvpn,protonvpn,protonvpn.client,mullvad vpn,mullvad-gui,surfshark,openvpn,openvpn-gui,openvpnconnect,wireguard,tailscale,tailscale-ipn,cyberghost,pia-client,windscribe"),
    "audio": _names("steelseriesgg,steelseriessonar,steelseriesengine,voicemeeter,voicemeeterpro,voicemeeter8,voicemeeter8x64,voicemeeterpro_x64,nahimic3,sonicstudio3,wavelink,voicemod,nvidia broadcast,krisp,peace,fxsound,sonar"),
    "vr": _names("vrserver,vrcompositor,vrmonitor,vrdashboard,vrwebhelper,ovrserver_x64,oculusclient,oculusdash,virtualdesktop.streamer,virtualdesktop.server,alvr dashboard,pimaxclient,vive console,openxr"),
    "hardware": _names("msiafterburner,rtss,fancontrol,icue,nzxt cam,armourycrate,hwinfo64,hwinfo32,nvidia app,nvidia overlay,nvcontainer,radeonsoftware,l-connect 3,signalrgb,openrgb,gigabytecontrolcenter,msi center,gpu-z"),
    "sync": _names("onedrive,googledrivefs,dropbox,icloudservices,iclouddrive,megasync,nextcloud,syncthing,box"),
    "recording": _names("obs64,obs32,streamlabs obs,streamlabs desktop,xsplit.core,medal,outplayed,overwolf,bandicam,nvidia share,action,fraps"),
    "host": _names("python,pythonw,node,msedgewebview2,java,javaw,dotnet,powershell,pwsh,cmd,windowsterminal,openconsole,conhost,wscript,cscript,bash,qtwebengineprocess"),
}
_CATEGORY_PREFIXES = {"ai": ("llama-", "koboldcpp"), "recording": ("obs-",), "vr": ("pimax", "alvr")}

# A child with one of these names belongs to the app that started it, wherever its file is.
_HELPERS = _names("msedgewebview2,qtwebengineprocess,crashpad_handler,chrome_crashpad_handler,node,cefsharp.browsersubprocess,conhost,openconsole,steamwebhelper")

BROWSERS = _names("chrome,msedge,brave,opera,vivaldi,chromium,firefox,librewolf,waterfox,zen")
_CHROMIUM = _names("chrome,msedge,brave,opera,vivaldi,chromium")

_DISPLAY = {"chrome.exe": "Chrome", "msedge.exe": "Edge", "firefox.exe": "Firefox", "discord.exe": "Discord", "vortex.exe": "Vortex"}

SKYRIM_LOADERS = _names("skse64_loader,skse64_steam_loader,sksevr_loader,sksevr_steam_loader,skyrimselauncher,skyrimlauncher")

_WINDOWS_NAMES = frozenset({"system", "registry", "memory compression", "secure system", "system idle process", "[system process]", "vmmem", "vmmemwsl"})

# Windows' own programs that will not even say where their file is (the desktop's window manager holds gigabytes of graphics memory).
_PROTECTED_WINDOWS_NAMES = _names("dwm,csrss,smss,wininit,winlogon,services,lsass,lsaiso,svchost,fontdrvhost,msmpeng,mpdefendercoreservice,nissrv,audiodg,spoolsv")


# Parts of Windows that live outside the Windows folder: its virus scanner, and the pieces it installs as apps of its own (the widgets board and the like).
_SYSTEM_FOLDERS = ("\\programdata\\microsoft\\windows defender\\", "\\program files\\windows defender", "\\windowsapps\\microsoftwindows.")


@dataclass
class Proc:
    pid: int
    ppid: int
    name: str                                   # the program file's name ("chrome.exe")
    path: Optional[str] = None                  # its full path; None when Windows will not say (a protected program)
    session: int = 1
    started: int = 0                            # creation time, to tell a reused process number apart
    system_bytes: int = 0                       # private working set (Task Manager's "Memory")
    elevated: Optional[bool] = False            # None: could not be asked, treated as elevated


@dataclass
class App:
    id: str
    key: str
    name: str
    exe: Optional[str]                          # what would be started again
    exe_name: str
    procs: list = field(default_factory=list)
    locked: Optional[str] = None                # a LOCKED code: never ticked, never asked to close
    category: Optional[str] = None              # a SUGGESTED code
    closable: list = field(default_factory=list)  # the processes that may be asked to close

    @property
    def browser(self) -> bool:
        return self.exe_name in BROWSERS


def reopen_args(exe_name: str) -> list:
    """A browser started again gets its own rule: Chromium-based ones are asked to bring their tabs back."""
    return ["--restore-last-session"] if exe_name.lower() in _CHROMIUM else []


def app_key(path: str) -> str:
    """One app, whatever its version folder: an update must not lose the player's tick (Discord's app-1.0.x, Store apps' Name_1.2.3_x64__id)."""
    p = ntpath.normpath(path).lower()
    p = re.sub(r"\\app-\d+(\.\d+)+\\", r"\\app-*\\", p)
    return re.sub(r"(\\windowsapps\\[^\\_]+)_\d+(?:\.\d+)+_[^\\]*?(__[^\\]+\\)", r"\1\2", p)


def app_id(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def _inside(path: str, folder: str) -> bool:
    p, f = ntpath.normcase(ntpath.normpath(path)), ntpath.normcase(ntpath.normpath(folder))
    return p.startswith(f.rstrip("\\") + "\\")


def category_of(proc_name: str) -> Optional[str]:
    n = proc_name.lower()
    if "skyrimnet" in n:
        return "skyrimnet"
    for code, names in _CATEGORY_NAMES.items():
        if n in names:
            return code
    for code, prefixes in _CATEGORY_PREFIXES.items():
        if n.startswith(prefixes):
            return code
    return None


def _parent(p: Proc, by_pid: dict) -> Optional[Proc]:
    q = by_pid.get(p.ppid)
    if q is None or q.pid == p.pid or (q.started and p.started and q.started > p.started):          # (a process number used again is not the parent)
        return None
    return q


def our_pids(procs: Iterable[Proc], own_pid: int, own_dirs: Iterable[str]) -> set:
    """MultiProxy and what it runs: itself, the tray app above it, their engines and helper programs. A program MultiProxy merely opened (the browser showing the
    dashboard, a program it reopened) is not "what it runs": only helpers, AI programs and files in MultiProxy's own folders count."""
    procs = list(procs)
    by_pid = {p.pid: p for p in procs}
    dirs = [d for d in own_dirs if d]

    def in_ours(p: Proc) -> bool:
        return "multiproxy" in p.name.lower() or bool(p.path and any(_inside(p.path, d) for d in dirs))

    out = {own_pid} | {p.pid for p in procs if in_ours(p)}
    cur = by_pid.get(own_pid)
    for _ in range(8):                          # upwards: the tray app and the start program, never the shell, a mod manager or the game
        cur = _parent(cur, by_pid) if cur else None
        if cur is None or not (in_ours(cur) or cur.name.lower() in ("python.exe", "pythonw.exe")):
            break
        out.add(cur.pid)
    grew = True
    while grew:
        grew = False
        for p in procs:
            q = _parent(p, by_pid)
            if p.pid not in out and q is not None and q.pid in out and category_of(p.name) in ("host", "ai"):
                out.add(p.pid)
                grew = True
    return out


def group(procs: Iterable[Proc], *, own_pid: int, own_session: int, own_dirs: Iterable[str] = (), windows_dir: str = r"C:\Windows",
          game_names: Iterable[str] = ()) -> dict:
    """`{app id: App}`: every running process in exactly one app."""
    procs = [p for p in procs if p.pid]
    by_pid = {p.pid: p for p in procs}
    ours = our_pids(procs, own_pid, own_dirs)
    game = {g.lower() for g in game_names} | SKYRIM_LOADERS | {"skyrimse.exe", "skyrimvr.exe", "skyrim.exe", "tesv.exe"}

    def special(p: Proc) -> Optional[str]:
        n = p.name.lower()
        if n in game:
            return "skyrim"
        if p.pid in ours:
            return "multiproxy"
        if p.pid <= 4 or n in _WINDOWS_NAMES or (p.path and _inside(p.path, windows_dir)) or (p.path is None and n in _PROTECTED_WINDOWS_NAMES):
            return "windows"
        if p.path and any(folder in p.path.lower() for folder in _SYSTEM_FOLDERS):
            return "windows"
        if n == "msedgewebview2.exe":          # the web view a Windows part draws itself with (search, widgets) is that part
            q = _parent(p, by_pid)
            if q is not None and (special(q) == "windows"):
                return "windows"
        return None

    def lock(p: Proc) -> Optional[str]:
        if p.session != own_session:
            return "service"
        if p.path is None or p.elevated is None or p.elevated:
            return "admin"
        return None

    specials = {p.pid: special(p) for p in procs}
    keys: dict = {}

    def key_of(p: Proc, depth: int = 0) -> str:
        if p.pid in keys:
            return keys[p.pid]
        if specials[p.pid]:
            k = specials[p.pid]
        else:
            k = app_key(p.path) if p.path else f"name:{p.name.lower()}"
            q = _parent(p, by_pid)
            if q is not None and q.path and p.path and not specials[q.pid] and depth < 16:
                folder = ntpath.dirname(q.path)
                under = _inside(p.path, folder) and "\\steamapps\\" not in p.path.lower()[len(folder):]          # (a game under Steam's folder is not Steam)
                helper = p.name.lower() in _HELPERS and category_of(q.name) != "host"
                if under or helper:
                    k = key_of(q, depth + 1)
        keys[p.pid] = k
        return k

    members: dict = {}
    for p in procs:
        members.setdefault(key_of(p), []).append(p)

    out: dict = {}
    for key, group_procs in members.items():
        aid = app_id(key)
        if key in ("windows", "multiproxy", "skyrim"):
            name = {"windows": "Windows desktop", "multiproxy": "MultiProxy", "skyrim": "Skyrim"}[key]
            out[aid] = App(id=aid, key=key, name=name, exe=None, exe_name="", procs=group_procs, locked=key)
            continue
        mains = [p for p in group_procs if (app_key(p.path) if p.path else f"name:{p.name.lower()}") == key]
        main = min(mains or group_procs, key=lambda p: (p.started, p.pid))
        locks = [lock(p) for p in group_procs]
        closable = [p for p, l in zip(group_procs, locks) if l is None]
        exe_name = main.name.lower()
        out[aid] = App(id=aid, key=key, name=_DISPLAY.get(exe_name) or ntpath.splitext(main.name)[0], exe=main.path, exe_name=exe_name, procs=group_procs,
                       locked=None if closable else (lock(main) or locks[0]), category=category_of(main.name), closable=closable)
    return out
