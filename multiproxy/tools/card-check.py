#!/usr/bin/env python3
"""MultiProxy "does it work on my card" check (kit version 1). Windows and Linux, Python 3.10 or newer, nothing but the standard library.

It looks at your graphics card, downloads a few small test programs and models into a temporary folder, runs them (a small decision model, two small voices, a speech-to-text model),
times them, writes ONE plain text file, shows you what is in it, and deletes everything it downloaded. It installs nothing on your PC, never touches your own MultiProxy (its settings,
folders or running programs), listens only on this PC (127.0.0.1) and stops only the programs it started itself.

  py card-check.py                     (the .bat next to it does this for you on Windows)
Options (for testing): --yes (do not ask), --dry-run (say what would be done, download nothing), --path auto|cpu|vulkan|cuda (force how the test programs use the PC),
  --cache DIR (use already downloaded files from DIR when they match), --scratch DIR, --out FILE, --send-to TEXT,
  --keep (testing: do not delete the scratch folder), --fake-card "vendor|name|memoryMB|driver" (pretend this card was found: for testing the detection answers), --skip chat,voice,stt (leave a check out).
"""
import argparse
import getpass
import hashlib
import json
import os
import platform
import re
import shutil
import socket
import statistics
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
import wave
import zipfile
from pathlib import Path

KIT_VERSION = "1"
HERE = Path(__file__).resolve().parent
IS_WIN = os.name == "nt"
SEND_TO_DEFAULT = "the person who gave you this kit"

# ---- every line the player sees (one place, for the wording pass) ---------------------------------------------------------------------------------
WORDS = {
    "ask": "This downloads about {mb} MB of test files into a temporary folder and deletes them when finished. Nothing is installed on your PC and your own MultiProxy is not touched. Continue? (y/n) ",
    "declined": "Okay. Nothing was downloaded.",
    "start": "Checking your graphics card and a few small AI programs. This takes a while. Please leave the PC alone until it says it is done.",
    "done": "Done. Your results are in:",
    "shows": "This is exactly what is in that file:",
    "send": "Send that one file to {where}. It has no keys, no personal data, no audio, and no folder names with your Windows name.",
    "cleaned": "Everything the check downloaded has been deleted.",
}
WHAT = "WHAT THIS FILE HAS: your card's name, memory and driver, which build MultiProxy would pick for it, what passed or failed, and some timings. It has no keys, no passwords, no audio, no files from your PC, no folder names and no computer name."


# ---------------------------------------------------------------------------------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------------------------------------------------------------------------------
def load_data() -> dict:
    return json.loads((HERE / "card-check-data.json").read_text(encoding="utf-8"))


def run_text(cmd, timeout=30) -> str:
    try:
        kw = {"creationflags": 0x08000000} if IS_WIN else {}
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL, **kw)
        return (r.stdout or "") if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def which(name):
    return shutil.which(name)


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def http(method, url, body=None, headers=None, timeout=60):
    req = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), {}
    except (urllib.error.URLError, OSError, TimeoutError):
        return 0, b"", {}


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def wav_seconds(data: bytes) -> float:
    import io
    with wave.open(io.BytesIO(data)) as w:
        return w.getnframes() / float(w.getframerate())


# ---------------------------------------------------------------------------------------------------------------------------------------------------
# the card
# ---------------------------------------------------------------------------------------------------------------------------------------------------
VENDORS = {"10de": "nvidia", "1002": "amd", "8086": "intel"}


def vendor_of_name(name: str) -> str:
    n = name.lower()
    if "nvidia" in n or "geforce" in n or "quadro" in n or "rtx" in n:
        return "nvidia"
    if "amd" in n or "radeon" in n or "advanced micro" in n:
        return "amd"
    if "intel" in n:
        return "intel"
    return "other"


def is_integrated(vendor: str, name: str, memory_mb) -> bool:
    n = " ".join(re.sub(r"\((r|tm)\)", "", name.lower()).split())
    if vendor == "intel":
        return not re.search(r"\barc\b", n) or n.replace("intel ", "").strip() == "arc graphics"          # Arc discrete cards have a model (A770, B580, Pro B70); plain "Arc Graphics" is the chip inside newer Core processors
    if vendor == "amd":
        return bool(re.fullmatch(r"(amd )?radeon(\(tm\))? graphics", n.strip())) or (memory_mb is not None and memory_mb < 2048)
    return False


def parse_cuda(text: str):
    m = re.search(r"CUDA\s+(?:UMD\s+)?Version:\s*(\d+)\.(\d+)", text or "")          # "CUDA Version: 12.4", or "CUDA UMD Version: 13.5" on newer drivers
    return (int(m.group(1)), int(m.group(2))) if m else None


def detect_cards() -> list:
    cards = []
    if IS_WIN:
        j = run_text(["powershell", "-NoProfile", "-Command",
                      "Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion,PNPDeviceID | ConvertTo-Json -Compress"], 60)
        mem = run_text(["powershell", "-NoProfile", "-Command",
                        "Get-ItemProperty 'HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Class\\{4d36e968-e325-11ce-bfc1-08002be10318}\\0*' -ErrorAction SilentlyContinue | "
                        "Select-Object DriverDesc,@{n='mem';e={$_.'HardwareInformation.qwMemorySize'}} | ConvertTo-Json -Compress"], 60)
        try:
            rows = json.loads(j) if j.strip() else []
            rows = rows if isinstance(rows, list) else [rows]
        except ValueError:
            rows = []
        try:
            mems = json.loads(mem) if mem.strip() else []
            mems = mems if isinstance(mems, list) else [mems]
        except ValueError:
            mems = []
        by_name = {m.get("DriverDesc"): m.get("mem") for m in mems if isinstance(m, dict)}
        for r in rows:
            name = str(r.get("Name") or "")
            ven = VENDORS.get((re.search(r"VEN_([0-9A-Fa-f]{4})", str(r.get("PNPDeviceID") or "")) or [None, ""])[1].lower(), vendor_of_name(name))
            m = by_name.get(name)
            mb = int(int(m) / 1048576) if isinstance(m, (int, float)) and m else None
            cards.append({"vendor": ven, "name": name, "memory_mb": mb, "driver": str(r.get("DriverVersion") or ""), "source": "windows"})
    else:
        lspci = run_text(["lspci", "-nn"])
        for line in lspci.splitlines():
            if re.search(r"VGA|3D controller|Display controller", line):
                m = re.search(r"\[([0-9a-f]{4}):[0-9a-f]{4}\]", line)
                name = re.sub(r"^[0-9a-f:.]+\s+[^:]+:\s*", "", line)
                name = re.sub(r"\s*\[[0-9a-f]{4}:[0-9a-f]{4}\].*$", "", name).strip()
                cards.append({"vendor": VENDORS.get(m.group(1) if m else "", vendor_of_name(name)), "name": name, "memory_mb": None, "driver": "", "source": "lspci"})
        for i, d in enumerate(sorted(Path("/sys/class/drm").glob("card[0-9]")) if Path("/sys/class/drm").exists() else []):
            try:
                if (d / "device/vendor").read_text().strip() == "0x1002":
                    tot = int((d / "device/mem_info_vram_total").read_text())
                    for c in cards:
                        if c["vendor"] == "amd" and c["memory_mb"] is None:
                            c["memory_mb"], c["source"] = int(tot / 1048576), "sysfs"
                            break
            except (OSError, ValueError):
                pass
    smi = run_text(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"]) if which("nvidia-smi") else ""
    nv = [l.split(", ") for l in smi.strip().splitlines() if l.count(",") >= 2]
    cuda = parse_cuda(run_text(["nvidia-smi"])) if nv else None
    cards = [c for c in cards if c["vendor"] != "nvidia"] + [{"vendor": "nvidia", "name": n[0], "memory_mb": int(float(n[1])), "driver": n[2], "source": "nvidia-smi", "cuda": cuda} for n in nv] \
        if nv else cards
    for c in cards:
        c["integrated"] = is_integrated(c["vendor"], c["name"], c["memory_mb"])
    return cards


def main_card(cards: list):
    """The card MultiProxy would use: a real card before an integrated one, then the largest memory."""
    return max(cards, key=lambda c: (not c.get("integrated"), c.get("memory_mb") or 0)) if cards else None


def driver_number(card):
    try:
        return float(re.match(r"\d+(\.\d+)?", card["driver"]).group(0)) if card and card["vendor"] == "nvidia" else None
    except (AttributeError, ValueError):
        return None


# ---- what MultiProxy would choose (a mirror of voice_engine.choose_build and local_models.engine_options: tests/test_card_check.py compares them on many cards) -------------
def choose_voice_build(system: str, card, rules: dict):
    """(build key, reason when none)."""
    if not card:
        return None, "needs a graphics card"
    drv = driver_number(card)
    if system == "linux":
        if card["vendor"] == "nvidia":
            if drv is not None and drv < rules["driver_min_cuda12_linux"]:
                return None, "driver too old"
            return "linux-cuda12.8", ""
        return ("linux-vulkan", "") if rules["linux_vulkan_measured"] else (None, "AMD and Intel on Linux are not offered yet")
    if card["vendor"] == "nvidia":
        if drv is None or drv >= rules["driver_min_cuda13"]:
            return "win-cuda13.3", ""
        if drv >= rules["driver_min_cuda12"]:
            return "win-cuda12.4", ""
        return None, "driver too old"
    return "win-vulkan", ""


def choose_llama_kind(system: str, card, rules: dict, kinds: list):
    """The engine kind MultiProxy recommends for a chat model."""
    recommended = "cpu"
    if card and card["vendor"] == "nvidia":
        cuda = card.get("cuda")
        picked = None
        if cuda:
            for k in ("cuda-13.4", "cuda-12.8", "cuda-12.4"):
                if k in kinds and tuple(cuda) >= tuple(rules["cuda_needs"][k]):
                    picked = k
                    break
        recommended = picked or "vulkan"
    elif card:
        recommended = "vulkan"
    if recommended == "vulkan" and "vulkan" not in kinds:
        recommended = "cpu"
    return recommended


# ---------------------------------------------------------------------------------------------------------------------------------------------------
# downloads
# ---------------------------------------------------------------------------------------------------------------------------------------------------
class Kit:
    def __init__(self, args, data):
        self.args, self.data = args, data
        self.system = "windows" if IS_WIN else "linux"
        if args.scratch:
            self.scratch = Path(args.scratch).resolve()
            if self.scratch.exists() and any(self.scratch.iterdir()):
                raise SystemExit("The scratch folder must be empty or new: it is deleted when the check ends.")
            self.scratch.mkdir(parents=True, exist_ok=True)
        else:
            self.scratch = Path(tempfile.mkdtemp(prefix="multiproxy-card-check-"))
        self.cache = Path(args.cache) if args.cache else None
        self.procs = []
        self.results = []            # (name, status, why)
        self.speed = {}              # voice name -> {"per_line": [...], "rtf": ...}
        self.facts = {}
        self.mem_notes = []

    # ---- results
    def rec(self, name, status, why=""):
        self.results.append((name, status, why))
        print(f"  [{status}] {name}" + (f" - {why}" if why else ""), flush=True)

    # ---- files
    def fetch(self, f: dict, dest: Path) -> Path:
        """The checked file at `dest` (from the cache when it is there and right, else downloaded). Raises RuntimeError with a plain reason."""
        dest.parent.mkdir(parents=True, exist_ok=True)
        for src in ([self.cache / f["name"]] if self.cache else []) + [dest]:
            if src.is_file() and src.stat().st_size == f["size"] and sha256_of(src) == f["sha256"]:
                if src != dest:
                    shutil.copyfile(src, dest)
                return dest
        part = dest.with_name(dest.name + ".part")
        try:
            with urllib.request.urlopen(urllib.request.Request(f["url"], headers={"User-Agent": "multiproxy-card-check"}), timeout=60) as r, open(part, "wb") as out:
                n = 0
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
                    n += len(chunk)
                    if n // (50 << 20) != (n - len(chunk)) // (50 << 20):
                        print(".", end="", flush=True)
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            raise RuntimeError(f"couldn't download {f['name']} ({e.__class__.__name__})")
        if part.stat().st_size != f["size"] or sha256_of(part) != f["sha256"]:
            part.unlink(missing_ok=True)
            raise RuntimeError(f"{f['name']} didn't pass its safety check")
        os.replace(part, dest)
        return dest

    def unpack(self, files: list, into: Path):
        into.mkdir(parents=True, exist_ok=True)
        for f in files:
            p = self.fetch(f, self.scratch / "downloads" / f["name"])
            if f["name"].endswith(".zip"):
                with zipfile.ZipFile(p) as z:
                    z.extractall(into)
            else:
                with tarfile.open(p) as t:
                    t.extractall(into)

    def find_exe(self, folder: Path, base: str):
        for p in folder.rglob(base + (".exe" if IS_WIN else "")):
            if not IS_WIN:
                p.chmod(0o755)
            return p
        return None

    # ---- programs this kit started (stopped only by their own ids)
    def start(self, cmd, cwd, env_extra=None, log_name="program"):
        env = dict(os.environ)
        env.update(env_extra or {})
        kw = {"creationflags": 0x08000000} if IS_WIN else {"start_new_session": True}
        out = open(self.scratch / f"{log_name}.log", "wb")
        p = subprocess.Popen(cmd, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, **kw)
        self.procs.append(p)
        return p

    def stop(self, p):
        if p and p.poll() is None:
            if IS_WIN:
                subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
            else:
                try:
                    os.killpg(os.getpgid(p.pid), 15)
                except OSError:
                    p.terminate()
            try:
                p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                p.kill()

    def why_stopped(self, log_name: str, base: str) -> str:
        """The reason for a program that stopped: its own last line (cleaned of private words when the file is written)."""
        try:
            lines = [l.strip() for l in (self.scratch / f"{log_name}.log").read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()]
            return f"{base}: {lines[-1][:160]}" if lines else base
        except OSError:
            return base

    def wait_ready(self, p, url, secs):
        t0 = time.time()
        while time.time() - t0 < secs:
            if p.poll() is not None:
                return None
            if http("GET", url, timeout=3)[0] == 200:
                return time.time() - t0
            time.sleep(0.3)
        return None


# ---------------------------------------------------------------------------------------------------------------------------------------------------
# reading the card's memory use and the program's memory while it works
# ---------------------------------------------------------------------------------------------------------------------------------------------------
def card_used_mb(card, probe: dict) -> dict:
    """{reading name: MB used} for this card; {} when it can't be read here."""
    if card and card["vendor"] == "nvidia" and which("nvidia-smi"):
        out = run_text(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"])
        try:
            return {"card": float(out.strip().splitlines()[0])}
        except (ValueError, IndexError):
            return {}
    if IS_WIN:
        out = run_text(["typeperf", "\\GPU Adapter Memory(*)\\Dedicated Usage", "-sc", "1"], 20)
        lines = [l for l in out.splitlines() if l.startswith('"')]
        if len(lines) >= 2:
            names = [x.strip('"') for x in lines[0].split('","')]
            vals = [x.strip('"') for x in lines[1].split('","')]
            res = {}
            for i, (n, v) in enumerate(zip(names[1:], vals[1:])):
                try:
                    res[f"adapter{i}"] = float(v) / 1048576
                except ValueError:
                    pass
            return res
        return {}
    if card and card["vendor"] == "amd":
        for d in Path("/sys/class/drm").glob("card[0-9]"):
            try:
                if (d / "device/vendor").read_text().strip() == "0x1002":
                    return {"card": int((d / "device/mem_info_vram_used").read_text()) / 1048576}
            except (OSError, ValueError):
                pass
    return {}


def process_mb(pid: int):
    if IS_WIN:
        import ctypes
        import ctypes.wintypes as wt

        class PMC(ctypes.Structure):
            _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("a", ctypes.c_size_t), ("b", ctypes.c_size_t), ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", ctypes.c_size_t), ("f", ctypes.c_size_t)]
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = wt.HANDLE
        k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
        h = k32.OpenProcess(0x0410, False, pid)
        if not h:
            return None
        try:
            m = PMC()
            m.cb = ctypes.sizeof(PMC)
            ctypes.WinDLL("psapi").GetProcessMemoryInfo(wt.HANDLE(h), ctypes.byref(m), m.cb)
            return m.WorkingSetSize / 1048576
        finally:
            k32.CloseHandle(wt.HANDLE(h))
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024
    except (OSError, ValueError):
        pass
    return None


class Watch:
    """While something runs: the card's highest used memory (and the lowest before), and the program's highest memory."""
    def __init__(self, card, pid):
        self.card, self.pid = card, pid
        self.base = card_used_mb(card, {})
        self.peak = dict(self.base)
        self.proc_peak = 0.0
        self.stop_flag = False

    def run(self):
        while not self.stop_flag:
            for k, v in card_used_mb(self.card, {}).items():
                self.peak[k] = max(self.peak.get(k, 0), v)
            m = process_mb(self.pid)
            if m:
                self.proc_peak = max(self.proc_peak, m)
            time.sleep(0.2)

    def __enter__(self):
        self.th = threading.Thread(target=self.run, daemon=True)
        self.th.start()
        return self

    def __exit__(self, *a):
        self.stop_flag = True
        self.th.join(timeout=30)

    def card_rise_mb(self):
        if not self.base:
            return None
        return max(self.peak.get(k, 0) - v for k, v in self.base.items())


# ---------------------------------------------------------------------------------------------------------------------------------------------------
# the checks
# ---------------------------------------------------------------------------------------------------------------------------------------------------
def hide_env(path: str) -> dict:
    """Environment for a test program: on the processor path the card is hidden from it (so it cannot be used)."""
    return {"CUDA_VISIBLE_DEVICES": "-1", "HIP_VISIBLE_DEVICES": "-1"} if path == "cpu" else {}


def plan(kit: Kit, card) -> dict:
    d, rules = kit.data, kit.data["rules"]
    path = kit.args.path
    voice_key, why = choose_voice_build(kit.system, card, rules)
    kinds = list(d["llama"][kit.system])
    llama_kind = choose_llama_kind(kit.system, card, rules, kinds)
    out = {"voice_build": voice_key, "voice_why_not": why, "llama_kind": llama_kind}
    # what the test programs use on this run
    if path == "auto":
        out["audio_key"] = voice_key or ("win-vulkan" if kit.system == "windows" else "linux-vulkan")
        out["audio_backend"] = d["audio"]["builds"][out["audio_key"]]["backend"] if voice_key else "cpu"
        out["llama_kind_run"] = llama_kind
        out["llama_ngl"] = 0 if llama_kind == "cpu" else 99
    elif path == "cpu":
        # the voice engine's processor code is only in its NVIDIA builds (its Vulkan builds stop at once on the processor: measured, "illegal instruction"), so a processor-only voice test needs an NVIDIA PC
        nv = card and card["vendor"] == "nvidia"
        out["audio_key"] = voice_key if voice_key and "cuda" in voice_key else ("win-cuda13.3" if kit.system == "windows" else "linux-cuda12.8")
        out["audio_backend"] = "cpu"
        if not nv:
            out["audio_skip"] = "the voice engine has no processor-only build for this kind of PC"
        out["llama_kind_run"], out["llama_ngl"] = "cpu", 0
    elif path == "vulkan":
        out["audio_key"], out["audio_backend"] = ("win-vulkan" if kit.system == "windows" else "linux-vulkan"), "vulkan"
        out["llama_kind_run"], out["llama_ngl"] = "vulkan", 99
    else:   # cuda
        out["audio_key"] = voice_key if voice_key and "cuda" in voice_key else ("win-cuda13.3" if kit.system == "windows" else "linux-cuda12.8")
        out["audio_backend"] = "cuda"
        out["llama_kind_run"] = llama_kind if llama_kind.startswith("cuda") else ("cuda-13.4" if kit.system == "windows" else "cuda-12.8")
        out["llama_ngl"] = 99
    skip = set((kit.args.skip or "").split(","))
    files = []
    if "chat" not in skip:
        files += d["llama"][kit.system][out["llama_kind_run"]] + [d["models"]["laya"]["file"]]
    if ("voice" not in skip or "stt" not in skip) and not out.get("audio_skip"):
        files += d["audio"]["builds"][out["audio_key"]]["files"]
    if "voice" not in skip and not out.get("audio_skip"):
        files += [d["models"]["moss"]["file"], d["models"]["pocket"]["file"], d["models"]["pocket"]["voice"]]
    if "stt" not in skip and not out.get("audio_skip"):
        files += [d["models"]["moonshine"]["file"]]
    seen, total = set(), 0
    for f in files:
        if f["name"] not in seen:
            seen.add(f["name"])
            total += f["size"]
    out["download_mb"] = int(total / 1048576) + 1
    return out


def check_card(kit: Kit, cards, card):
    if not card:
        kit.rec("Graphics card found", "fail", "no graphics card was found")
        return
    mem = card.get("memory_mb")
    kit.rec("Graphics card found", "pass", f"{card['name']}")
    if mem:
        kit.rec("Card memory read", "pass", f"{mem} MB ({card['source']})")
    else:
        kit.rec("Card memory read", "fail" if not card.get("integrated") else "skipped", "the memory could not be read on this PC" if not card.get("integrated") else "integrated card: shares your PC's memory")


def check_choice(kit: Kit, card, p):
    if p["voice_build"]:
        sc = kit.data["audio"]["builds"][p["voice_build"]]["needs_speed_check"]
        kit.rec("Voice build MultiProxy would choose", "pass", p["voice_build"] + (" (with its speed check)" if sc else ""))
    else:
        kit.rec("Voice build MultiProxy would choose", "skipped", f"MultiProxy would not offer a voice here: {p['voice_why_not']}")
    kit.rec("Chat engine MultiProxy would choose", "pass", p["llama_kind"])


def run_chat(kit: Kit, card, p):
    d = kit.data
    try:
        eng = kit.scratch / "llama"
        kit.unpack(d["llama"][kit.system][p["llama_kind_run"]], eng)
        exe = kit.find_exe(eng, "llama-server")
        model = kit.fetch(d["models"]["laya"]["file"], kit.scratch / "models" / d["models"]["laya"]["file"]["name"])
    except RuntimeError as e:
        kit.rec("Small decision model starts and answers", "fail", str(e))
        return
    if not exe:
        kit.rec("Small decision model starts and answers", "fail", "the engine program was not in the download")
        return
    port = free_port()
    cmd = [str(exe), "-m", str(model), "--host", "127.0.0.1", "--port", str(port), "-np", "1", "-c", "4096", "-t", "4", "--no-webui", "--alias", "decisions",
           "-ngl", str(p["llama_ngl"])] + d["models"]["laya"]["extra_args"]
    proc = kit.start(cmd, exe.parent, hide_env(kit.args.path), "chat")
    try:
        with Watch(card, proc.pid) as w:
            load = kit.wait_ready(proc, f"http://127.0.0.1:{port}/health", 240)
            if load is None:
                kit.rec("Small decision model starts and answers", "fail", kit.why_stopped("chat", "the engine stopped") if proc.poll() is not None else "it took too long to start")
                return
            body = json.dumps(d["decision"]).encode()
            http("POST", f"http://127.0.0.1:{port}/v1/systemone", body, {"Content-Type": "application/json"}, 120)          # warm-up
            times = []
            ok = False
            for _ in range(3):
                t0 = time.time()
                st, raw, _h = http("POST", f"http://127.0.0.1:{port}/v1/systemone", body, {"Content-Type": "application/json"}, 120)
                times.append(time.time() - t0)
                try:
                    ok = st == 200 and set(json.loads(raw)["answers"]) >= set(d["decision"]["questions"])
                except (ValueError, KeyError, TypeError):
                    ok = False
        if not ok:
            kit.rec("Small decision model starts and answers", "fail", f"it started but did not give a usable answer (code {st})")
            return
        kit.rec("Small decision model starts and answers", "pass", f"started in {load:.1f} s")
        kit.facts["decision_answer_s"] = round(statistics.median(times), 2)
        kit.facts["decision_load_s"] = round(load, 1)
        kit.facts["decision_ngl"] = p["llama_ngl"]
        kit.facts["decision_proc_mb"] = round(w.proc_peak)
        rise = w.card_rise_mb()
        kit.facts["decision_card_rise_mb"] = None if rise is None else round(rise)
    finally:
        kit.stop(proc)


def multipart(wavbytes: bytes):
    b = "----cardcheck" + uuid.uuid4().hex
    body = (f'--{b}\r\nContent-Disposition: form-data; name="model"\r\n\r\nasr\r\n--{b}\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\n'
            f'Content-Type: audio/wav\r\n\r\n').encode() + wavbytes + f"\r\n--{b}--\r\n".encode()
    return body, f"multipart/form-data; boundary={b}"


def audio_server(kit: Kit, p, family, model_path, task, model_id, port_hint=None):
    eng = kit.scratch / "audio"
    exe = kit.find_exe(eng, "audiocpp_server")
    if not exe:
        raise RuntimeError("the voice engine program was not in the download")
    port = free_port()
    cfg = {"host": "127.0.0.1", "port": port, "backend": p["audio_backend"], "device": 0, "threads": 4, "lazy_load": False,
           "models": [{"id": model_id, "family": family, "path": str(model_path).replace("\\", "/"), "task": task, "mode": "offline"}]}
    cfgp = kit.scratch / f"audio-{model_id}.json"
    cfgp.write_text(json.dumps(cfg), encoding="utf-8")
    proc = kit.start([str(exe), "--config", str(cfgp)], exe.parent, hide_env(kit.args.path), f"audio-{model_id}")
    return proc, port


def speak(port, model_id, text, voice=None):
    body = {"model": model_id, "input": text, "seed": 2026}
    if voice:
        body["voice"] = voice
    t0 = time.time()
    st, raw, _h = http("POST", f"http://127.0.0.1:{port}/v1/audio/speech", json.dumps(body).encode(), {"Content-Type": "application/json"}, 180)
    return st, raw, time.time() - t0


def run_voice(kit: Kit, card, p, which_voice: str):
    d = kit.data
    label = {"moss": "MOSS-TTS Nano", "pocket": "Pocket TTS"}[which_voice]
    name = f"Small voice speaks ({label})"
    try:
        if not (kit.scratch / "audio").exists():
            kit.unpack(d["audio"]["builds"][p["audio_key"]]["files"], kit.scratch / "audio")
        m = d["models"][which_voice]
        folder = kit.scratch / "models" / which_voice
        model = kit.fetch(m["file"], folder / m["file"]["name"])
        if which_voice == "pocket":
            kit.fetch(m["voice"], folder / "embeddings" / m["voice"]["name"])
        proc, port = audio_server(kit, p, m["family"], model, "tts", which_voice)
    except RuntimeError as e:
        kit.rec(name, "fail", str(e))
        return None
    try:
        with Watch(card, proc.pid) as w:
            load = kit.wait_ready(proc, f"http://127.0.0.1:{port}/health", 240)
            if load is None:
                kit.rec(name, "fail", kit.why_stopped(f"audio-{which_voice}", "the voice program stopped") if proc.poll() is not None else "it took too long to start")
                return None
            voice = "alba" if which_voice == "pocket" else None
            st, raw, _t = speak(port, which_voice, "Hello there, this is a warm up line.", voice)
            if st != 200:
                kit.rec(name, "fail", f"the voice program answered with an error (code {st})")
                return None
            per, rtfs, first = [], [], None
            for line in d["lines"]:
                ts = []
                for _ in range(3):
                    st, raw, t = speak(port, which_voice, line, voice)
                    if st != 200:
                        kit.rec(name, "fail", f"a line failed (code {st})")
                        return None
                    ts.append(t)
                    if first is None:
                        first = raw
                secs = wav_seconds(raw)
                med = statistics.median(ts)
                per.append({"made_s": round(med, 2), "speech_s": round(secs, 2), "speed": round(med / secs, 3) if secs else None, "short": secs < 0.14 * len(line.split())})
        rise = w.card_rise_mb()
        good = all(x["speech_s"] > 0.5 for x in per)
        if not good:
            kit.rec(name, "fail", "the voice made no usable sound")
            return None
        cut = sum(1 for x in per if x["short"])
        kit.rec(name, "pass", f"started in {load:.1f} s, spoke 5 lines" + (f" ({cut} of them came out much shorter than the words need: it may have cut them off)" if cut else ""))
        speeds = [x["speed"] for x in per if x["speed"]]
        kit.speed[label] = {"per_line": per, "median_speed": round(statistics.median(speeds), 3), "worst_speed": round(max(speeds), 3), "load_s": round(load, 1),
                            "proc_mb": round(w.proc_peak), "card_rise_mb": None if rise is None else round(rise), "cpu_only": p["audio_backend"] == "cpu"}
        if p["audio_backend"] == "cpu":
            kit.rec(f"Card memory rose while {label} spoke", "skipped", "this run used the processor only")
        elif rise is None:
            kit.rec(f"Card memory rose while {label} spoke", "skipped", "this card's memory use can't be read here")
        else:
            kit.rec(f"Card memory rose while {label} spoke", "pass" if rise >= 100 else "fail", f"up by {int(rise)} MB" if rise >= 100 else f"it moved by only {int(rise)} MB, so the card may not have been used")
        return first
    finally:
        kit.stop(proc)


def run_stt(kit: Kit, card, p, clip, spoken_line):
    d = kit.data
    name = "Speech to text transcribes a clip (Moonshine)"
    if not clip:
        kit.rec(name, "skipped", "no clip to read (a voice check did not pass)")
        return
    try:
        if not (kit.scratch / "audio").exists():
            kit.unpack(d["audio"]["builds"][p["audio_key"]]["files"], kit.scratch / "audio")
        m = d["models"]["moonshine"]
        model = kit.fetch(m["file"], kit.scratch / "models" / "stt" / m["file"]["name"])
        proc, port = audio_server(kit, p, m["family"], model, "asr", "asr")
    except RuntimeError as e:
        kit.rec(name, "fail", str(e))
        return
    try:
        load = kit.wait_ready(proc, f"http://127.0.0.1:{port}/health", 240)
        if load is None:
            kit.rec(name, "fail", kit.why_stopped("audio-asr", "the speech-to-text program stopped") if proc.poll() is not None else "it took too long to start")
            return
        body, ctype = multipart(clip)
        http("POST", f"http://127.0.0.1:{port}/v1/audio/transcriptions", body, {"Content-Type": ctype}, 120)          # warm-up
        ts, text = [], ""
        for _ in range(3):
            t0 = time.time()
            st, raw, _h = http("POST", f"http://127.0.0.1:{port}/v1/audio/transcriptions", body, {"Content-Type": ctype}, 120)
            ts.append(time.time() - t0)
            try:
                text = json.loads(raw).get("text", "") if st == 200 else ""
            except ValueError:
                text = ""
        words = set(re.findall(r"[a-z']+", spoken_line.lower()))
        heard = set(re.findall(r"[a-z']+", text.lower()))
        share = len(words & heard) / max(1, len(words))
        if share >= 0.5:
            kit.rec(name, "pass", f"it understood {int(share * 100)}% of the words")
            kit.facts["stt_s"] = round(statistics.median(ts), 2)
            kit.facts["stt_clip_s"] = round(wav_seconds(clip), 2)
        else:
            kit.rec(name, "fail", f"it understood only {int(share * 100)}% of the words")
    finally:
        kit.stop(proc)


# ---------------------------------------------------------------------------------------------------------------------------------------------------
# the result file
# ---------------------------------------------------------------------------------------------------------------------------------------------------
def private_words() -> list:
    words = []
    for w in (getpass.getuser(), socket.gethostname(), platform.node()):
        if w and len(w) >= 3:
            words.append(w)
    home = str(Path.home())
    return [home, home.replace("\\", "/")] + words


def redact(text: str, extra=()) -> str:
    """Folder names with the person's name, their name, the computer's name and any address-like text are taken out of everything written."""
    for w in sorted(set(private_words()) | set(extra), key=len, reverse=True):
        text = re.sub(re.escape(w), "<hidden>", text, flags=re.I)
    text = re.sub(r"[A-Za-z]:\\Users\\[^\\\s]+(\\[^\s'\"]*)?", "<user folder>", text)          # the whole path under a person's folder goes, not just their name
    text = re.sub(r"/(home|Users)/[^/\s]+(/[^\s'\"]*)?", "<user folder>", text)
    text = re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", "<address>", text)
    text = re.sub(r"\b[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}\b", "<address>", text)
    return text


def cpu_facts() -> dict:
    name = ""
    if IS_WIN:
        name = run_text(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor | Select-Object -First 1).Name"]).strip()
    else:
        try:
            name = next((l.split(":", 1)[1].strip() for l in Path("/proc/cpuinfo").read_text().splitlines() if l.startswith("model name")), "")
        except OSError:
            pass
    ram = None
    try:
        if IS_WIN:
            ram = round(int(run_text(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory"]).strip()) / 1073741824, 1)
        else:
            ram = round(int(next(l.split()[1] for l in Path("/proc/meminfo").read_text().splitlines() if l.startswith("MemTotal"))) / 1048576, 1)
    except (ValueError, OSError, StopIteration):
        pass
    return {"processor": name, "cores": os.cpu_count(), "ram_gb": ram}


def build_report(kit: Kit, cards, card, p, fake) -> str:
    L = []
    add = L.append
    add(f"MULTIPROXY CARD CHECK (kit version {KIT_VERSION})")
    add(WHAT)
    add("")
    add(f"Date: {time.strftime('%Y-%m-%d', time.gmtime())} (UTC)")
    add(f"System: {platform.system()} {platform.release()} ({platform.machine()})")
    c = cpu_facts()
    add(f"Processor: {c['processor'] or 'unknown'} ({c['cores']} threads), memory {c['ram_gb']} GB")
    add(f"How the test programs were run: {kit.args.path}")
    add("")
    add("== CARD ==")
    if card:
        add(f"Card: {card['name']}" + ("   [STAND-IN, for testing]" if fake else ""))
        add(f"Maker: {card['vendor']}" + (" (integrated)" if card.get("integrated") else ""))
        add(f"Memory: {card['memory_mb']} MB" if card.get("memory_mb") else "Memory: not read")
        add(f"Driver: {card['driver'] or 'not read'}" + (f"   CUDA supported by the driver: {card['cuda'][0]}.{card['cuda'][1]}" if card.get("cuda") else ""))
        if len(cards) > 1:
            add("Other cards: " + "; ".join(x["name"] for x in cards if x is not card))
    else:
        add("No graphics card found.")
    add(f"Voice build MultiProxy would choose: {p['voice_build'] or 'none (' + p['voice_why_not'] + ')'}")
    add(f"Chat engine MultiProxy would choose: {p['llama_kind']}")
    add(f"Voice speed-check limit: {kit.data['rules']['speed_limit_rtf']} (a line should take less than this share of its own length)")
    add("")
    add("== CHECKS ==")
    for name, status, why in kit.results:
        add(f"[{status}] {name}" + (f" - {why}" if why else ""))
    add("")
    add("== SPEED (measured on this PC just now) ==")
    f = kit.facts
    if "decision_answer_s" in f:
        add(f"Decision model answer: {f['decision_answer_s']} s (loaded in {f['decision_load_s']} s; {'graphics card' if f['decision_ngl'] else 'processor'}; the program used {f['decision_proc_mb']} MB of memory)")
    for label, s in kit.speed.items():
        add(f"{label}: median {s['median_speed']}x, worst line {s['worst_speed']}x of its own length (under 1.0 keeps up); loaded in {s['load_s']} s; program memory {s['proc_mb']} MB; "
            f"card memory rise while speaking: {'not used (processor only)' if s.get('cpu_only') else 'not read' if s['card_rise_mb'] is None else str(s['card_rise_mb']) + ' MB'}")
        add("  lines (time to make / length of speech): " + ", ".join(f"{x['made_s']} s / {x['speech_s']} s" for x in s["per_line"]))
    if "stt_s" in f:
        add(f"Speech to text: a {f['stt_clip_s']} s clip in {f['stt_s']} s")
    if not (kit.speed or "decision_answer_s" in f or "stt_s" in f):
        add("(nothing was timed)")
    add("")
    add("== END ==")
    return redact("\n".join(L) + "\n", extra=[str(kit.scratch)])


def parse_fake(text: str):
    v, name, mem, drv = (text.split("|") + ["", "", "", ""])[:4]
    return {"vendor": v, "name": name, "memory_mb": int(mem) if mem else None, "driver": drv, "source": "stand-in", "integrated": is_integrated(v, name, int(mem) if mem else None)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--path", choices=["auto", "cpu", "vulkan", "cuda"], default="auto")
    ap.add_argument("--cache")
    ap.add_argument("--scratch")
    ap.add_argument("--out", default=str(Path.cwd() / "multiproxy-card-check.txt"))
    ap.add_argument("--send-to", default=SEND_TO_DEFAULT)
    ap.add_argument("--fake-card")
    ap.add_argument("--skip", default="")
    ap.add_argument("--keep", action="store_true", help="for testing: do not delete the scratch folder at the end")
    args = ap.parse_args(argv)
    data = load_data()
    kit = Kit(args, data)
    try:
        fake = bool(args.fake_card)
        cards = [parse_fake(args.fake_card)] if fake else detect_cards()
        card = main_card(cards)
        p = plan(kit, card)
        if args.dry_run:
            print(f"Would download about {p['download_mb']} MB. Card: {card['name'] if card else 'none'}. Voice build: {p['voice_build']}. Chat engine: {p['llama_kind']}. Test programs run on: {args.path}.")
            return 0
        if not args.yes:
            if input(WORDS["ask"].format(mb=p["download_mb"])).strip().lower() not in ("y", "yes"):
                print(WORDS["declined"])
                return 0
        print(WORDS["start"], flush=True)
        check_card(kit, cards, card)
        check_choice(kit, card, p)
        skip = set(args.skip.split(","))
        if "chat" not in skip:
            run_chat(kit, card, p)
        clip = None
        if p.get("audio_skip"):
            for n in ("Small voice speaks (MOSS-TTS Nano)", "Small voice speaks (Pocket TTS)", "Speech to text transcribes a clip (Moonshine)"):
                kit.rec(n, "skipped", p["audio_skip"])
        else:
            if "voice" not in skip:
                clip = run_voice(kit, card, p, "moss")
                run_voice(kit, card, p, "pocket")
            if "stt" not in skip:
                run_stt(kit, card, p, clip, data["lines"][0])
        report = build_report(kit, cards, card, p, fake)
        Path(args.out).write_text(report, encoding="utf-8")
        print(WORDS["done"], args.out)
        print(WORDS["shows"])
        print(report)
        print(WORDS["send"].format(where=args.send_to))
        return 0
    finally:
        for pr in kit.procs:
            kit.stop(pr)
        if not args.keep:
            shutil.rmtree(kit.scratch, ignore_errors=True)          # only the folder this run made (or was given empty)
        if not args.dry_run:
            print(WORDS["cleaned"])


if __name__ == "__main__":
    sys.exit(main())
