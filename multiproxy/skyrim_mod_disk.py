r"""Which version of the Skyrim mod is installed, read from its file on disk, so a missing or old mod can be flagged before Skyrim starts (2026-12-04). Read-only: nothing is written,
nothing of Vortex's or Mod Organizer 2's is changed. Nothing from MultiProxy is imported here.

The file: `SKSE\Plugins\SkyrimNetMultiProxy.dll`.
  * Vortex, or no mod manager: deployed into Skyrim's own `Data` folder.
  * Mod Organizer 2: kept in MO2's own folders. The instance's `ModOrganizer.ini` gives the base, mods, profiles and overwrite folders and the selected profile; the mods
    enabled in that profile's `modlist.txt` (a `+` line, highest priority first) are searched, then `overwrite` (which beats every mod), then Skyrim's `Data` (which every
    mod beats). A mod is MO2's layout (`<mod>\SKSE\...`) or, kept as the SkyrimNet finder does, `<mod>\Data\SKSE\...`.
The instance is found only from folders MultiProxy already knows (no guessing): the folder the player picked for SkyrimNet, SkyrimNet's resolved folder, and the linked Skyrim
folder and its parent (skyrimnet_finder.py's rule: an MO2 instance next to a Stock Game folder).

The version: the DLL has no Windows version resource. It exports SKSE's `SKSEPlugin_Version` data (skse_plugin_api.h in the mod's repo), whose second 32-bit field is the plugin
version, packed as major << 24 | minor << 16 | patch << 4 (main.cpp, kPluginVersion). That is read straight from the file's export table.
Since 2026-12-04 the mod also exports `SkyrimNetMultiProxy_FullVersion`, a C string with MultiProxy's full version, a test build's suffix included ("5.0.0-test38"):
read first, so one test build's mod can be told from the next. A DLL without it (built before) gives the packed X.Y.Z.

look() answers {"state": "found" | "missing" | "unknown", "version": "5.0.0" | "", "path": the DLL or ""}:
  missing = every place that could hold it was looked at and none does; unknown = no folder is known, or an MO2 profile can't be read (then nothing is said).
"""
import os
import re
import struct
from typing import Iterable, Optional

DLL = ("SKSE", "Plugins", "SkyrimNetMultiProxy.dll")
_EXPORT = b"SKSEPlugin_Version"
_FULL_EXPORT = b"SkyrimNetMultiProxy_FullVersion"
_FULL_RE = re.compile(r"^\d+\.\d+\.\d+(-[0-9A-Za-z.]+)?$")
_version_cache: dict = {}             # path -> ((mtime, size), version): the file is read again only when it changes


# ---- the version inside the DLL ----
def _parse_version(data: bytes) -> str:
    """"5.0.0-test38" from the DLL's SkyrimNetMultiProxy_FullVersion export, else "5.0.0" from its SKSEPlugin_Version export, or "" when the file isn't a DLL
    carrying either."""
    try:
        if data[:2] != b"MZ":
            return ""
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        if data[pe:pe + 4] != b"PE\0\0":
            return ""
        n_sections, = struct.unpack_from("<H", data, pe + 6)
        opt_size, = struct.unpack_from("<H", data, pe + 20)
        opt = pe + 24
        magic, = struct.unpack_from("<H", data, opt)
        dirs = opt + (112 if magic == 0x20B else 96)
        exp_rva, exp_size = struct.unpack_from("<II", data, dirs)
        if not exp_rva:
            return ""
        sections = []
        for i in range(n_sections):
            s = opt + opt_size + 40 * i
            vsize, va, rsize, raw = struct.unpack_from("<IIII", data, s + 8)
            sections.append((va, max(vsize, rsize), raw))

        def off(rva: int) -> int:
            for va, size, raw in sections:
                if va <= rva < va + size:
                    return raw + rva - va
            raise ValueError("address outside the file")

        e = off(exp_rva)
        n_names, funcs, names, ords = struct.unpack_from("<IIII", data, e + 24)
        found = {}                                                        # export name -> its data's file offset
        for i in range(n_names):
            name_off = off(struct.unpack_from("<I", data, off(names) + 4 * i)[0])
            for want in (_EXPORT, _FULL_EXPORT):
                if data[name_off:name_off + len(want) + 1] == want + b"\0":
                    ordinal, = struct.unpack_from("<H", data, off(ords) + 2 * i)
                    found[want] = off(struct.unpack_from("<I", data, off(funcs) + 4 * ordinal)[0])
        if _FULL_EXPORT in found:                                         # the full version, a test build's suffix included (mods from 2026-12-04 on)
            o = found[_FULL_EXPORT]
            end = data.find(b"\0", o, o + 64)
            full = data[o:end].decode("ascii", "replace") if end > o else ""
            if _FULL_RE.match(full):
                return full
        if _EXPORT in found:
            packed, = struct.unpack_from("<I", data, found[_EXPORT] + 4)  # dataVersion, then pluginVersion
            if not packed:
                return ""
            return f"{(packed >> 24) & 0xFF}.{(packed >> 16) & 0xFF}.{(packed >> 4) & 0xFFF}"
    except (struct.error, ValueError, IndexError):
        return ""
    return ""


def dll_version(path: str) -> str:
    """The mod version in that DLL ("" when it can't be read). Cached until the file changes."""
    try:
        st = os.stat(path)
    except OSError:
        return ""
    key = (st.st_mtime, st.st_size)
    got = _version_cache.get(path)
    if got and got[0] == key:
        return got[1]
    try:
        with open(path, "rb") as f:
            v = _parse_version(f.read(32 * 1024 * 1024))
    except OSError:
        v = ""
    _version_cache[path] = (key, v)
    return v


# ---- Mod Organizer 2 ----
def _ini_value(raw: str) -> str:
    v = raw.strip().strip('"')
    if v.lower().startswith("@bytearray(") and v.endswith(")"):
        v = v[len("@bytearray("):-1]
    return v.replace("\\\\", "\\")


def _read_ini(instance: str) -> dict:
    """ModOrganizer.ini's few settings that matter here (lower-case keys), {} when there is none."""
    out = {}
    try:
        with open(os.path.join(instance, "ModOrganizer.ini"), "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if "=" in line and not line.lstrip().startswith((";", "#", "[")):
                    k, v = line.split("=", 1)
                    k = k.strip().lower()
                    if k in ("selected_profile", "base_directory", "mod_directory", "profiles_directory", "overwrite_directory"):
                        out.setdefault(k, _ini_value(v))
    except OSError:
        pass
    return out


def _mo2_folder(ini: dict, key: str, base: str, default: str) -> str:
    v = ini.get(key) or ""
    if not v:
        return os.path.join(base, default)
    v = v.replace("%BASE_DIR%", base).replace("%base_dir%", base)
    return os.path.normpath(v if os.path.isabs(v) else os.path.join(base, v))


def is_instance(folder: str) -> bool:
    return bool(folder) and (os.path.isfile(os.path.join(folder, "ModOrganizer.ini")) or
                             (os.path.isdir(os.path.join(folder, "mods")) and os.path.isdir(os.path.join(folder, "profiles"))))


def _enabled_mods(profiles: str, profile: str) -> Optional[list]:
    """The profile's enabled mods, highest priority first, or None when it can't be read."""
    if not profile:
        try:
            names = [n for n in os.listdir(profiles) if os.path.isfile(os.path.join(profiles, n, "modlist.txt"))]
        except OSError:
            return None
        if len(names) != 1:
            return None                                                   # several profiles and none named: no guessing
        profile = names[0]
    if os.sep in profile or "/" in profile or profile in (".", ".."):
        return None
    try:
        with open(os.path.join(profiles, profile, "modlist.txt"), "r", encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return None
    return [ln[1:].strip() for ln in lines if ln.startswith("+") and ln[1:].strip()]


def _in_mod(mod_dir: str) -> Optional[str]:
    for c in (os.path.join(mod_dir, *DLL), os.path.join(mod_dir, "Data", *DLL)):
        if os.path.isfile(c):
            return c
    return None


def from_instance(instance: str) -> tuple:
    """(dll path or None, readable): the DLL MO2 would give the game from this instance (overwrite, then the enabled mods by priority). readable is False when the
    profile can't be read and overwrite doesn't hold it, so nothing can be said."""
    ini = _read_ini(instance)
    base = _mo2_folder(ini, "base_directory", instance, "") if ini.get("base_directory") else instance
    hit = _in_mod(_mo2_folder(ini, "overwrite_directory", base, "overwrite"))
    if hit:
        return hit, True
    mods = _enabled_mods(_mo2_folder(ini, "profiles_directory", base, "profiles"), ini.get("selected_profile", ""))
    if mods is None:
        return None, False
    mods_dir = _mo2_folder(ini, "mod_directory", base, "mods")
    for name in mods:
        hit = _in_mod(os.path.join(mods_dir, name))
        if hit:
            return hit, True
    return None, True


def find_instance(folders: Iterable[str]) -> str:
    """The first MO2 instance among the known folders or the folders above them, "" when none."""
    for folder in folders:
        if not folder:
            continue
        cur = os.path.normpath(folder)
        while True:
            if is_instance(cur):
                return cur
            up = os.path.dirname(cur)
            if up == cur:
                break
            cur = up
    return ""


# ---- the answer ----
def look(skyrim_path: str = "", known_folders: Iterable[str] = ()) -> dict:
    """Where the mod is and which version. skyrim_path: the linked Skyrim folder. known_folders: other folders MultiProxy knows (the SkyrimNet pick, SkyrimNet's
    resolved folder); MO2 is looked for in them, above them, and in the Skyrim folder's parent."""
    skyrim_path = skyrim_path if skyrim_path and os.path.isdir(skyrim_path) else ""
    places = [f for f in known_folders if f and os.path.isdir(f)]
    if skyrim_path:
        places += [skyrim_path, os.path.dirname(os.path.normpath(skyrim_path))]
    instance = find_instance(places)
    if not instance and not skyrim_path:
        return {"state": "unknown", "version": "", "path": ""}
    if instance:
        hit, readable = from_instance(instance)
        if hit:
            return {"state": "found", "version": dll_version(hit), "path": hit}
        if not readable:
            return {"state": "unknown", "version": "", "path": ""}
    if skyrim_path:
        data = os.path.join(skyrim_path, "Data", *DLL)
        if os.path.isfile(data):
            return {"state": "found", "version": dll_version(data), "path": data}
    return {"state": "missing", "version": "", "path": ""}
