"""Local models, part 1 (2026-09-30): run Gemma 4 and friends on THIS device with llama.cpp.

Built to design/dashboard-local-models-mockup.html (sections 1-3). Everything that isn't the web
routes lives here, in one module with no dependency on multiproxy.py (multiproxy.py imports this, never the
other way round), so it can be unit-tested without starting the proxy:

  * graphics card detection (name + REAL memory -- Windows' usual report caps at 4 GB)
  * which llama.cpp build suits the card, and the pinned build's download list
  * the curated model list (real files, real byte sizes, real checksums) and the fit check
  * resumable, checksum-verified downloads with real progress
  * starting / stopping `llama-server` per model, with crash-safe cleanup of leftovers

See TECHNICAL.md ("Local models, part 1") for the why behind the numbers.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import random
import re
import shutil
import signal
import socket
import subprocess
import threading
import gpu_choice
import gpu_counters
import gpu_nvml
import gpu_guard
import skyrim_peak
import hidden_process  # every program started from here goes through it: no console window flashing up
import disk_reads
import sys
import time
import tarfile
import zipfile
import platform
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

import aiohttp

import download_meter
import download_retry
import read_limit
import https_only
import local_engine_flags
import program_uninstall
import safe_paths
import local_engine_settings
import manual_start
import llama_builds

LOCAL_PREFIX = "local/"

# --------------------------------------------------------------------------------------------
# The pinned engine build. A constant, on purpose: llama.cpp publishes new builds several times a
# day and a model/engine pair that worked yesterday shouldn't change under a player. Bump this by
# hand after testing a newer build (and update ENGINE_FILES below -- the sizes and checksums are
# that build's own, copied from its GitHub release page).
# --------------------------------------------------------------------------------------------
LLAMA_CPP_BUILD = "b12977"
_RELEASE_URL = "https://github.com/ggml-org/llama.cpp/releases/download/{build}/{name}"
# The first build that answers `POST /v1/systemone` itself (llama.cpp's own decision models, ggml-org/llama.cpp#29818, merged 2026-10-02). The decision model needs this one
# or a newer one; an engine downloaded before it is fetched again, once, when the decision model is installed (`engine_exe_current`).
NATIVE_DECISION_MIN_BUILD = 11361
# The Local device tab offers an update only when the newest build is at least this many numbers ahead of the installed one: llama.cpp makes about 22 builds a day, so 300 is
# about two weeks, a real reason to update and not noise on a fresh install (pinned 2026-12-07 at b12977; `scripts/check-llama-pin.py` says how far behind the pin is).
ENGINE_UPDATE_MIN_AHEAD = 300
# The oldest build that takes every flag spelling in local_engine_flags the way the pinned one does (checked by comparing `--help`): the previous pin. From here on, an engine
# MultiProxy downloaded itself gets all the player's settings, however new (Update llama.cpp); a llama-server the player named gets them only up to the pin (`_spelling_known`).
SPELLING_SINCE_BUILD = 11946

# (file name, size in bytes, sha256) per engine kind, exactly as GitHub lists them for the pinned
# build. The NVIDIA builds come as two zips: the program, plus NVIDIA's own runtime libraries.
ENGINE_FILES: dict[str, list[tuple[str, int, str]]] = {
    "cuda-13.4": [
        (f"llama-{LLAMA_CPP_BUILD}-bin-win-cuda-13.5-x64.zip", 234761095, "9498ee96fc0f1864422d0d9cc82edb0d5e604e3dc1b4dc80560d356a5d623a6e"),
        ("cudart-llama-bin-win-cuda-13.5-x64.zip", 426314199, "c2bf4cc202bfbaaa7a0b75f5082457c3811326947bb216059b72839d844e9cba"),
    ],
    "cuda-12.4": [
        (f"llama-{LLAMA_CPP_BUILD}-bin-win-cuda-12.4-x64.zip", 375547503, "0a95aeee1a1289fb88b982f40885d9a404a5d924d127c8f8b75e6242a24a9591"),
        ("cudart-llama-bin-win-cuda-12.4-x64.zip", 391443627, "8c79a9b226de4b3cacfd1f83d24f962d0773be79f1e7b75c6af4ded7e32ae1d6"),
    ],
    "vulkan": [
        (f"llama-{LLAMA_CPP_BUILD}-bin-win-vulkan-x64.zip", 38599391, "7eb25d19b6279242eadcd6bca45a1ffb2660b7de7fe074014ae6e2dc739c511f"),
    ],
    "cpu": [
        (f"llama-{LLAMA_CPP_BUILD}-bin-win-cpu-x64.zip", 25598865, "1c61e1b217253870cd32b1f8b066c8d9873776b30a3f26720f33468361dd78f8"),
    ],
    # The faster builds for one maker's cards (Advanced, offered only when that card is found). Each carries its own runtime, so they need only a recent driver.
    "rocm": [
        (f"llama-{LLAMA_CPP_BUILD}-bin-win-rocm-10.0-x64.zip", 314779399, "b9db5b399f73743623151d88bd246588b733423e8fedc1566228ba08a78d3d9e"),
    ],
    "sycl": [
        (f"llama-{LLAMA_CPP_BUILD}-bin-win-sycl-x64.zip", 174577407, "4719923265119e7cf0ac75db245bcc69878657f5ea33eb0e10d399a3d8a32dd3"),
    ],
}
# Linux (Ubuntu-built, works on most distros), same pinned build. .tar.gz, not .zip. NVIDIA = the program
# plus NVIDIA's runtime libraries (two archives); AMD ROCm and Vulkan/CPU are one archive each.
ENGINE_FILES_LINUX: dict[str, list[tuple[str, int, str]]] = {
    "cuda-13.4": [
        (f"llama-{LLAMA_CPP_BUILD}-bin-ubuntu-cuda-13.5-x64.tar.gz", 233670050, "2681e4e0c6ce86cd6ff90130b830a8afbeeb8da66ecb31003c22fd9b3e12b043"),
        (f"cudart-llama-{LLAMA_CPP_BUILD}-bin-ubuntu-cuda-13.5-x64.tar.gz", 444080262, "3be25df1d65371c4d7bba014ed12b8c4f2fcc557c3df2202b781503b6b876ba2"),
    ],
    "cuda-12.8": [
        (f"llama-{LLAMA_CPP_BUILD}-bin-ubuntu-cuda-12.8-x64.tar.gz", 229754183, "894a5a682bf6dd95782b2f3225da8eb042ec99dc1d934b0d6d8ac1088a2b9ef9"),
        (f"cudart-llama-{LLAMA_CPP_BUILD}-bin-ubuntu-cuda-12.8-x64.tar.gz", 594373580, "55bdcd57443b431f9397a7256dc9d292ceb9b001e452405be0d72662bc948964"),
    ],
    "rocm": [
        (f"llama-{LLAMA_CPP_BUILD}-bin-ubuntu-rocm-10.0-x64.tar.gz", 305991898, "5ceb725790715a57e3dce0f4098bb46e8794fcc7cebb1d8af828d033d6a5f911"),
    ],
    "vulkan": [
        (f"llama-{LLAMA_CPP_BUILD}-bin-ubuntu-vulkan-x64.tar.gz", 36505403, "0c594d3959fc30b3bec61f7a6a488552bc78d97f3793ebd9e96400a4c168381a"),
    ],
    "cpu": [
        (f"llama-{LLAMA_CPP_BUILD}-bin-ubuntu-x64.tar.gz", 23770604, "59087e9af2e630a53bc41949c297b69a34d8c2b5aa6b60e1aa1fe11804d0a76b"),
    ],
}
ENGINE_FILES_LINUX_ARM64: dict[str, list[tuple[str, int, str]]] = {
    "vulkan": [
        (f"llama-{LLAMA_CPP_BUILD}-bin-ubuntu-vulkan-arm64.tar.gz", 29302450, "de471cf4f19b56cf41e08ea224ab821977a5d04073e493719e1b37fea0148611"),
    ],
    "cpu": [
        (f"llama-{LLAMA_CPP_BUILD}-bin-ubuntu-arm64.tar.gz", 19314037, "529eec8ca95e3efda5bfe0adc5d9b14ea034dfeb43d6916028f75e74aa071b8d"),
    ],
}


def _platform() -> str:
    """sys.platform, as a function so tests can pretend to be another operating system."""
    return sys.platform


def engine_files_table() -> dict:
    """The engine downloads for THIS computer's operating system (and, on Linux, processor type)."""
    if _platform().startswith("linux"):
        arm = platform.machine().lower() in ("aarch64", "arm64")
        return ENGINE_FILES_LINUX_ARM64 if arm else ENGINE_FILES_LINUX
    return ENGINE_FILES


def platform_supported() -> bool:
    """Windows and Linux can download and run the engine; macOS isn't covered (yet)."""
    return _platform() == "win32" or _platform().startswith("linux")


ENGINE_LABELS = {
    "cuda-13.4": ("NVIDIA version", "Fastest on NVIDIA cards."),
    "cuda-12.4": ("NVIDIA version", "Fastest on NVIDIA cards."),
    "cuda-12.8": ("NVIDIA version", "Fastest on NVIDIA cards."),
    "rocm": ("AMD version", "Can be faster on AMD cards, but needs a recent AMD driver. If it won't start, MultiProxy switches back to the works-on-anything version."),
    "sycl": ("Intel version", "Can be faster on Intel graphics, but needs a recent Intel driver. If it won't start, MultiProxy switches back to the works-on-anything version."),
    "vulkan": ("Works-on-anything version", "Runs on NVIDIA, AMD and Intel cards. A bit slower on NVIDIA."),
    "cpu": ("No graphics card", "Uses the processor only. Slow; small models only."),
}
# The faster builds for AMD and Intel cards: Advanced, never the default. When one won't start, the works-on-anything (Vulkan) build of the same release takes over.
FAST_KINDS = ("rocm", "sycl")
FALLBACK_NOTE = "Switched to fallback engine · The main version wouldn't start on this card, so MultiProxy switched to the works-on-anything version."
# The oldest NVIDIA CUDA a build needs from the player's driver (their driver reports the newest
# CUDA it can run; a build needing newer than that won't start).
# "cuda-13.4" is the NAME of the CUDA 13 kind, kept because it is saved in settings, in engine folder names and sent between devices. The build behind it moved to CUDA 13.5
# (llama.cpp, about b12100). It needs a 13.5 driver: the RTX 20 and GTX 16 code in it is compiled by the driver, and an older driver cannot read it.
CUDA13_KIND = "cuda-13.4"
_CUDA_NEEDS = {CUDA13_KIND: (13, 5), "cuda-12.8": (12, 8), "cuda-12.4": (12, 4)}

# --------------------------------------------------------------------------------------------
# The curated model list. Real files, confirmed on Hugging Face 2026-09-30 (sizes are the exact
# byte counts Hugging Face reports, sha256 is the file's own LFS checksum). Source:
# lmstudio-community's GGUF conversions of Google's Gemma 4 -- Q4_K_M (a good size/quality balance)
# plus the vision file (mmproj), which a vision model is useless without.
# --------------------------------------------------------------------------------------------
HF_URL = "https://huggingface.co/{repo}/resolve/main/{file}"


def file_url(spec: dict, f: dict) -> str:
    """Where one of a catalog model's files is downloaded from: the file's own repo when it names one (a roleplay model borrows its base model's vision file), else the model's."""
    return HF_URL.format(repo=f.get("repo") or spec["repo"], file=f["file"])


def _gemma(id_, name, blurb, repo, stem, size, sha, mm_size, mm_sha):
    return {
        "id": id_, "name": name, "blurb": blurb, "vision": True, "repo": repo,
        "files": [
            {"file": f"{stem}-Q4_K_M.gguf", "size": size, "sha256": sha, "role": "model"},
            {"file": f"mmproj-{stem}-BF16.gguf", "size": mm_size, "sha256": mm_sha, "role": "mmproj"},
        ],
    }


def _roleplay(id_, name, blurb, repo, file, size, sha, base_id):
    """A roleplay finetune of a stock Gemma 4 (added 2026-12-05, players' favourites on the SkyrimNet Discord). The model file is mradermacher's Q4_K_M conversion (the finetune's
    own repo has no GGUF); the finetune has no vision file of its own, so it uses its base model's one, from the base's own repo (the same architecture: checked with a real
    picture). Size and SHA-256 are Hugging Face's own file listing on that day. `base` names the stock model whose header numbers the fit check and Set me up use."""
    base = next(m for m in CATALOG if m["id"] == base_id)
    mm = dict(next(f for f in base["files"] if f["role"] == "mmproj"), repo=base["repo"])
    return {"id": id_, "name": name, "blurb": blurb, "vision": True, "repo": repo, "base": base_id,
            "files": [{"file": file, "size": size, "sha256": sha, "role": "model"}, mm]}


CATALOG: list[dict] = [
    # E2B and E4B added 2026-10-26: the same source and quant; size and SHA-256 are Hugging Face's own file listing (the LFS oid) for each repo on that day.
    _gemma("gemma-4-e2b", "Gemma 4 E2B", "Smallest, for the weakest PCs. Simpler answers",
           "lmstudio-community/gemma-4-E2B-it-GGUF", "gemma-4-E2B-it",
           3427880384, "71e6e8cb64a76da1a734fb8f6ba389d2784950d9902f5e87244fca0a15190c94",
           986833248, "04125f8e2a1135824e48064c32157356704e6681a9f3af669af321a3c70c39d7"),
    _gemma("gemma-4-e4b", "Gemma 4 E4B", "Small, for PCs with less graphics memory",
           "lmstudio-community/gemma-4-E4B-it-GGUF", "gemma-4-E4B-it",
           5335291936, "0ffb122c8b6921f13cbc34186e052524d0b5803b17f4867b7197a561400b3770",
           991551840, "bdfc4935857658dfdc8d1adebfa3897c2fec8b3323410f4f73ade36d6efa02be"),
    _gemma("gemma-4-12b", "Gemma 4 12B", "Good for dialogue and seeing pictures",
           "lmstudio-community/gemma-4-12B-it-GGUF", "gemma-4-12B-it",
           7381382944, "95d83ba36642b1f385fb906b5962a71763361be3bac930a709945f72d97473f8",
           175115296, "7fd884a5f7d9ee60f6b88e5b51287151e547454b2b60a4a6270bb5434310ad0e"),
    _gemma("gemma-4-26b-a4b", "Gemma 4 26B A4B", "Smarter. Great for dialogue",
           "lmstudio-community/gemma-4-26B-A4B-it-GGUF", "gemma-4-26B-A4B-it",
           16796017248, "e19514d9541344001cb7c8eaf88704b8bf2e5d8f4e9aac12402eed360cffdfc4",
           1194827744, "85f81a6a844d2f63c0fa64fa0899758429df791adb3886cdf09974d7429d0a3e"),
    _gemma("gemma-4-31b", "Gemma 4 31B", "The smartest. Best if this device isn't running the game at the same time",
           "lmstudio-community/gemma-4-31B-it-GGUF", "gemma-4-31B-it",
           18687063904, "8f3479643461601703f717931e399cc440dbd5ada598c025d6296c8165d94be9",
           1200725984, "5e32614a9cdeaf6e30c2f316f0ded1b8edfad1aed1150611fd0b7e0ce36d56af"),
]
# Roleplay finetunes of the 26B and the 31B, each listed right after its base model. Licence: Apache 2.0 (the finetunes' own cards and mradermacher's).
CATALOG.insert(next(i for i, m in enumerate(CATALOG) if m["id"] == "gemma-4-26b-a4b") + 1, _roleplay(
    "gemma-4-irrlicht-26b-a4b", "Irrlicht 26B A4B (roleplay)", "Roleplay-tuned. Great for dialogue",
    "mradermacher/Gemma-4-Irrlicht-Untied-26B-A4B-GGUF", "Gemma-4-Irrlicht-Untied-26B-A4B.Q4_K_M.gguf",
    17211252960, "50a055bb053b10c9f2b0dfb8509daa5a0c9da189ef82bf489dfbcc66f466d371", "gemma-4-26b-a4b"))
CATALOG.insert(next(i for i, m in enumerate(CATALOG) if m["id"] == "gemma-4-31b") + 1, _roleplay(
    "gemma-4-dark-orthia-31b", "Dark Orthia 31B (roleplay)", "Roleplay-tuned and the smartest. Best if this device isn't running the game",
    "mradermacher/Gemma-4-Dark-Orthia-Untied-31B-GGUF", "Gemma-4-Dark-Orthia-Untied-31B.Q4_K_M.gguf",
    19479789632, "607ac7a267b443f096163211b14d9fb0cf9d150cad0f8f76e148cff0670de3de", "gemma-4-31b"))
CATALOG_BY_ID = {m["id"]: m for m in CATALOG}

# --------------------------------------------------------------------------------------------
# Fit check numbers (explained in TECHNICAL.md)
# --------------------------------------------------------------------------------------------
GIB = 1024 ** 3
WORKING_ROOM_BYTES = int(1.5 * GIB)        # the model's short-term memory (context) + scratch space
SKYRIM_SHARE_FRACTION = 0.25               # Skyrim's rough share of the card ...
SKYRIM_SHARE_MIN = 3 * GIB                 # ... but never assume less than 3 GB
SKYRIM_SHARE_MAX = 10 * GIB                # ... or more than 10 GB (a heavily modded 4K game on a big card measured 20 GB)
# When Skyrim's real busiest point is known (the monitor learns it), the guess above isn't used at all:
SKYRIM_EVERYTHING_ELSE = 2 * GIB           # windows, browser, overlays: what else is on the card while playing
SKYRIM_FIT_MARGIN = GIB                    # breathing room below the free memory before it's called a comfortable fit

# llama-server settings: big enough for SkyrimNet's long prompts, two lanes so a dialogue reply and
# a background job don't queue behind each other (the context is split between the lanes).
SERVER_CONTEXT = local_engine_settings.DEFAULT_CTX            # the defaults of a device that never saved settings (local_engine_settings.py)
SERVER_PARALLEL = local_engine_settings.DEFAULT_PARALLEL
# Chat launches run at llama.cpp's default log level. `-lv 4` would print the layer count and the memory breakdown (what the Courier's "how much is on the
# card" display needs), but measured 2026-10-04 on the pinned build it writes about 10x the log of the default (16 KB at start and 4.6 to 7.8 KB per request
# against 1 KB and 0.8 KB) and never stops growing, so it is NOT passed until the log is bounded. Set this to 4 only together with a size cap on the log.
CHAT_LOG_LEVEL: Optional[int] = None
SERVER_PORT_START = 18080                  # never 8000 (this proxy) or 9999
SERVER_PORT_END = 18180
ENGINE_GET_FAILED = "That device could not get {build}. Try again, or check its internet."          # (shown on the engine row of Other devices)
ENGINE_UPDATE_CHECK_SECONDS = 3600         # how long the list of llama.cpp releases is kept before it is read again
SERVER_LOAD_TIMEOUT = 600.0                # seconds a big model may take to load from disk
HEALTH_POLL_SECONDS = 0.5                  # how often a starting model is asked "are you ready yet?"
REQUEST_WAIT_TIMEOUT = 180.0               # how long a chat request waits for a still-loading model


DOWNLOAD_INTERRUPTED = "Download interrupted · Press **Download** to pick up where it left off."
ENGINE_FAILED_OFFLINE = "Software download failed · Couldn't download the software. Check your internet connection and try again."


class LocalModelError(Exception):
    """A plain, player-readable reason a local model can't answer, with the HTTP status to report."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class ModelStopped(LocalModelError):
    """The model is stopped on purpose (by hand, by the graphics memory guard, or "Start this PC's models myself"): MultiProxy refused the request before anything reached
    the model, so it is not the model's failure (the Overview and Speeds never count it against the model; multiproxy._fail_reason calls it "stopped")."""


class DownloadStatusError(download_retry.HttpStatus, LocalModelError):
    """A site answered a download with a status that is not the file. Both things at once: a `LocalModelError` with the usual words for a caller that calls
    `download_file` directly, and the status `download_retry` needs to decide whether to try again and what to say."""

    def __init__(self, status: int, url: str = "", retry_after=None):
        LocalModelError.__init__(self, 502, f"Download failed · The site answered `{status}`. Press **Download** to try again.")
        self.http_status, self.url, self.retry_after = status, url, retry_after


# --------------------------------------------------------------------------------------------
# Graphics card detection
# --------------------------------------------------------------------------------------------
@dataclass
class GpuInfo:
    name: str
    memory_mb: Optional[int]          # None = couldn't be read reliably -> skip the fit check
    vendor: str                       # "nvidia" | "amd" | "intel" | "other"
    cuda: Optional[tuple] = None      # newest CUDA version the driver supports, e.g. (13, 4)
    source: str = ""                  # "nvidia-smi" | "registry" | "dxgi" | "sysfs"
    luid: Optional[int] = None        # Windows: the adapter id the card counters use (gpu_adapters / gpu_counters); None when not known

    def to_json(self) -> dict:
        return {
            "name": self.name, "memoryGb": round(self.memory_mb / 1024, 1) if self.memory_mb else None,
            "vendor": self.vendor,
        }


MIN_CUDA = (12, 4)                       # the oldest CUDA the driver must report for the CUDA engine builds we ship (`cuda-12.4`, `win-cuda12.4`): NVIDIA's own table asks 551.61 or newer on Windows for toolkit 12.4
NVIDIA_DRIVER_PAGE = "https://www.nvidia.com/en-us/drivers/"


def old_driver_notice(gpu: Optional["GpuInfo"]) -> Optional[dict]:
    """The plain notice for a Windows PC whose NVIDIA driver reports a CUDA older than the engines need, or None (any other card, a CUDA that can't be read, a new enough driver,
    or another system: then nothing new is said). `sentence` is what the pages show, `steps` the numbered lines under it, `link` the one word that opens NVIDIA's own driver page."""
    if not gpu or gpu.vendor != "nvidia" or not gpu.cuda or not _platform().startswith("win"):
        return None
    have = (int(gpu.cuda[0]), int(gpu.cuda[1]))
    if have >= MIN_CUDA:
        return None
    reported, needs = "%d.%d" % have, "%d.%d" % MIN_CUDA
    return {"reported": reported, "needs": needs, "sentence": f"Supports CUDA {reported}, needs {needs} or newer.",
            "steps": ["Update from", "Restart MultiProxy."], "link": {"label": "NVIDIA's driver page", "url": NVIDIA_DRIVER_PAGE}}


def vendor_of(name: str) -> str:
    n = name.lower()
    if "nvidia" in n or "geforce" in n or "quadro" in n or "rtx" in n:
        return "nvidia"
    if "amd" in n or "radeon" in n:
        return "amd"
    if "intel" in n:
        return "intel"
    return "other"


def parse_nvidia_smi(query_csv: str, plain_text: str = "") -> list[GpuInfo]:
    """`nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits` -> one GpuInfo per
    card (memory in MiB). `plain_text` is the plain `nvidia-smi` screen, only read for the CUDA
    version its header reports ("CUDA Version: 12.4", or "CUDA UMD Version: 13.4" on newer drivers)."""
    cuda = None
    m = re.search(r"CUDA\s+(?:UMD\s+)?Version:\s*(\d+)\.(\d+)", plain_text or "")
    if m:
        cuda = (int(m.group(1)), int(m.group(2)))
    cards = []
    for line in (query_csv or "").splitlines():
        line = line.strip()
        if not line or "," not in line:
            continue
        name, _, mem = line.rpartition(",")
        try:
            mem_mb = int(float(mem.strip()))
        except ValueError:
            mem_mb = None
        name = name.strip()
        if name:
            cards.append(GpuInfo(name=name, memory_mb=mem_mb, vendor="nvidia", cuda=cuda, source="nvidia-smi"))
    return cards


def parse_rocm_smi(json_text: str) -> list[GpuInfo]:
    """`rocm-smi --showproductname --showmeminfo vram --json` -> one GpuInfo per AMD card. The key
    names differ a little between ROCm versions, so match them loosely."""
    try:
        data = json.loads(json_text)
    except (ValueError, TypeError):
        return []
    cards = []
    if not isinstance(data, dict):
        return cards
    for key, card in data.items():
        if not str(key).lower().startswith("card") or not isinstance(card, dict):
            continue
        name, mem = None, None
        for k, v in card.items():
            kl = str(k).lower()
            if name is None and ("series" in kl or "product name" in kl or "card model" in kl):
                name = str(v).strip()
            if "vram total" in kl and "used" not in kl:
                try:
                    mem = int(int(str(v).strip()) / (1024 * 1024))
                except ValueError:
                    mem = None
        cards.append(GpuInfo(name=name or "AMD Radeon graphics card", memory_mb=mem, vendor="amd", source="rocm-smi"))
    return cards


def _lspci_gpus(run: Callable[..., Any]) -> list[GpuInfo]:
    """Last resort on Linux: the card's name from `lspci` (no memory size, so no fit check)."""
    try:
        out = run(["lspci", "-mm"], capture_output=True, text=True, timeout=10).stdout
    except Exception:
        return []
    cards = []
    for line in out.splitlines():
        low = line.lower()
        if "vga compatible" in low or "3d controller" in low or "display controller" in low:
            parts = [p for p in re.findall(r'"([^"]*)"', line)]
            if len(parts) >= 3:
                name = f"{parts[1]} {parts[2]}".strip()
                cards.append(GpuInfo(name=name, memory_mb=None, vendor=vendor_of(name), source="lspci"))
    return cards


def _registry_gpus() -> list[GpuInfo]:
    """Windows' own record of each display adapter, read from the registry. The real memory size
    lives in a 64-bit value here, unlike the old 32-bit figure most tools print (which tops out at
    4 GB). Works for NVIDIA, AMD and Intel alike."""
    if sys.platform != "win32":
        return []
    try:
        import winreg
    except ImportError:
        return []
    base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    cards = []
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base)
    except OSError:
        return []
    with root:
        i = 0
        while True:
            try:
                sub = winreg.EnumKey(root, i)
            except OSError:
                break
            i += 1
            if not sub.isdigit():
                continue
            try:
                with winreg.OpenKey(root, sub) as k:
                    try:
                        name = str(winreg.QueryValueEx(k, "DriverDesc")[0])
                    except OSError:
                        continue
                    mem = None
                    try:
                        raw = winreg.QueryValueEx(k, "HardwareInformation.qwMemorySize")[0]
                        if isinstance(raw, (bytes, bytearray)):
                            raw = int.from_bytes(raw[:8], "little")
                        mem = int(raw) // (1024 * 1024)
                    except (OSError, ValueError, TypeError):
                        mem = None
            except OSError:
                continue
            if "basic" in name.lower() and "adapter" in name.lower():
                continue
            cards.append(GpuInfo(name=name, memory_mb=mem or None, vendor=vendor_of(name), source="registry"))
    return cards


def _adapter_gpus() -> list[GpuInfo]:
    """Every card from `gpu_adapters` (Windows: DXGI, all makers, the real memory total; Linux: AMD from /sys/class/drm) as GpuInfo."""
    try:
        import gpu_adapters
        return [GpuInfo(name=a.name, memory_mb=a.memory_mb, vendor=a.vendor, source="dxgi" if a.luid is not None else "sysfs", luid=a.luid) for a in gpu_adapters.list_adapters()]
    except Exception:
        return []


def _with_luid(g: GpuInfo) -> GpuInfo:
    """The adapter id (the one the card counters use) for a card nvidia-smi named, found by its name in the Windows adapter list; unchanged when that is not certain."""
    if g.luid is not None or not _platform().startswith("win"):
        return g
    try:
        import dataclasses
        import gpu_adapters
        a = gpu_adapters.match_by_name([x for x in gpu_adapters.list_adapters() if x.vendor == "nvidia"], g.name)
        return dataclasses.replace(g, luid=a.luid) if a is not None and a.luid is not None else g
    except Exception:
        return g


def pick_gpu(cards: list[GpuInfo]) -> Optional[GpuInfo]:
    """The card the models would run on: the one with the most memory (a laptop's built-in
    graphics loses to the real card), preferring a card whose memory we could read."""
    if not cards:
        return None
    return max(cards, key=lambda c: (c.memory_mb or 0, c.vendor in ("nvidia", "amd")))


def detect_gpu(run: Callable[..., Any] = gpu_nvml.run) -> Optional[GpuInfo]:
    """Name + real memory of this device's main graphics card, or None. NVIDIA's own tool first (most
    trustworthy, and it also tells us which CUDA the driver supports), then Windows' registry."""
    cards: list[GpuInfo] = []
    try:
        q = run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=10)
        if q.returncode == 0:
            plain = ""
            try:
                plain = run(["nvidia-smi"], capture_output=True, text=True, timeout=10).stdout
            except Exception:
                pass
            cards = parse_nvidia_smi(q.stdout, plain)
    except Exception:
        cards = []
    best = pick_gpu(cards)
    if best and best.memory_mb:
        return _with_luid(best)
    if _platform().startswith("linux"):
        try:
            r = run(["rocm-smi", "--showproductname", "--showmeminfo", "vram", "--json"], capture_output=True, text=True, timeout=15)
            amd = pick_gpu(parse_rocm_smi(r.stdout)) if r.returncode == 0 else None
        except Exception:
            amd = None
        if amd:
            return amd
        sysfs = pick_gpu(_adapter_gpus())
        if sysfs and sysfs.memory_mb:
            return sysfs
        return best or sysfs or pick_gpu(_lspci_gpus(run))
    dx = pick_gpu(_adapter_gpus())                          # every maker, the real memory total (an NVIDIA card with a reading never gets here: it was returned above)
    if dx and dx.memory_mb:
        return dx
    reg = pick_gpu(_registry_gpus())
    return reg or best or dx


# --------------------------------------------------------------------------------------------
# Which engine build, and does a model fit
# --------------------------------------------------------------------------------------------
def engine_url(build: str, name: str) -> str:
    return _RELEASE_URL.format(build=build, name=name)


def kind_for_driver(kind: str, gpu: Optional[GpuInfo], files: Optional[list] = None) -> str:
    """The kind to DOWNLOAD for a device whose engine is `kind`: the CUDA 13 kind on a driver too old for the files it would now get becomes this system's CUDA 12 kind.
    `files` is a release's own list (its CUDA number is in the file names); without it, the pinned files. Anything else, or a driver that can't be read, stays as it is."""
    if kind != CUDA13_KIND or not gpu or gpu.vendor != "nvidia" or not gpu.cuda:
        return kind
    table = engine_files_table()
    named = [re.search(r"-cuda-(\d+)\.(\d+)-", n) for n, _, _ in (files or table.get(kind, []))]
    need = next(((int(m.group(1)), int(m.group(2))) for m in named if m), _CUDA_NEEDS[CUDA13_KIND])
    if tuple(gpu.cuda) >= need:
        return kind
    return next((k for k in ("cuda-12.8", "cuda-12.4") if k in table), kind)


def engine_total_size(kind: str) -> int:
    return sum(size for _, size, _ in engine_files_table()[kind])


def engine_options(gpu: Optional[GpuInfo]) -> list[dict]:
    """The builds worth offering for this device, recommended one first. NVIDIA owners get the CUDA
    build their driver can run; everyone gets the works-on-anything one; the processor-only one is
    last (and the recommendation when there's no graphics card at all)."""
    table = engine_files_table()
    kinds = []
    recommended = "cpu"
    if gpu and gpu.vendor == "nvidia":
        cuda_kind = None
        if gpu.cuda:
            for k in ("cuda-13.4", "cuda-12.8", "cuda-12.4"):
                if k in table and gpu.cuda >= _CUDA_NEEDS[k]:
                    cuda_kind = k
                    break
        if cuda_kind:
            kinds.append(cuda_kind)
            recommended = cuda_kind
        else:
            recommended = "vulkan"
    elif gpu:
        recommended = "vulkan"
    if "vulkan" in table:
        kinds.append("vulkan")
    elif recommended == "vulkan":
        recommended = "cpu"
    # The faster builds are offered, never recommended, and only for the card that is really there. On Linux ROCm also needs AMD's own tools on the device (`rocm-smi` found it).
    if gpu and gpu.vendor == "amd" and "rocm" in table and (gpu.source == "rocm-smi" or not _platform().startswith("linux")):
        kinds.append("rocm")
    if gpu and gpu.vendor == "intel" and "sycl" in table:
        kinds.append("sycl")
    kinds.append("cpu")
    out = []
    for k in kinds:
        label, blurb = ENGINE_LABELS[k]
        out.append({"kind": k, "label": label, "blurb": blurb, "sizeBytes": engine_total_size(k),
                    "recommended": k == recommended, "advanced": k in FAST_KINDS})
    out.sort(key=lambda o: not o["recommended"])
    return out


def model_total_bytes(files: list[dict]) -> int:
    return sum(f["size"] for f in files)


def fit_check(total_bytes: int, gpu: Optional[GpuInfo], reserve_skyrim: bool = True,
              skyrim_peak_mb: Optional[int] = None) -> Optional[str]:
    """"fits" / "tight" / "too_big" for a model of this total size (weights + vision file) on this
    card, or None when the card's memory couldn't be read (skip the check rather than guess).

    With Skyrim's real busiest point known: free while playing = card - that - 2 GB for everything else;
    fits if the model + working room leaves 1 GB to spare, tight if it only just fits, otherwise too big
    (while Skyrim runs). Unknown yet: a guess of a quarter of the card (3 to 10 GB)."""
    if not gpu or not gpu.memory_mb:
        return None
    card = gpu.memory_mb * 1024 * 1024
    need = total_bytes + WORKING_ROOM_BYTES
    if reserve_skyrim and skyrim_peak_mb:
        free = card - skyrim_peak_mb * 1024 * 1024 - SKYRIM_EVERYTHING_ELSE
        if need <= free - SKYRIM_FIT_MARGIN:
            return "fits"
        if need <= free:
            return "tight"
        return "too_big"
    # On a model-server device there is no Skyrim, so the whole card is the model's.
    skyrim = min(max(int(card * SKYRIM_SHARE_FRACTION), SKYRIM_SHARE_MIN), SKYRIM_SHARE_MAX) if reserve_skyrim else 0
    if need <= card - skyrim:
        return "fits"
    if need <= card:
        return "tight"
    return "too_big"


def fit_why(total_bytes: int, gpu: Optional[GpuInfo], skyrim_peak_mb: Optional[int]) -> str:
    """The numbers behind a verdict, one short line for the dot's hover: "Skyrim peak 27.5 GB, free about 2.4 GB, needs 5.9 GB". Empty when no figure was used."""
    if not gpu or not gpu.memory_mb or not skyrim_peak_mb:
        return ""
    free = max(0, gpu.memory_mb * 1024 * 1024 - skyrim_peak_mb * 1024 * 1024 - SKYRIM_EVERYTHING_ELSE)
    return f"Skyrim peak {fmt_gb(skyrim_peak_mb * 1024 * 1024)}, free about {fmt_gb(free)}, needs {fmt_gb(total_bytes + WORKING_ROOM_BYTES)}"


_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]+")


def clean_text(value: Any, limit: int = 80) -> str:
    """Text that came from another device's report (or any outside source), made safe to put in a log line or a title: every control character (line breaks included) becomes one
    space, the ends are trimmed, and it is cut to `limit` characters. Never raises (a value that is not text is turned into text first). Security review 4.3.0, S3."""
    try:
        text = "" if value is None else str(value)
    except Exception:
        return ""
    return _CONTROL_CHARS.sub(" ", text).strip()[:max(0, int(limit))]


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "model"


def fmt_gb(n: int) -> str:
    return f"{n / 1e9:.1f} GB" if n >= 1e8 else f"{n / 1e6:.0f} MB"


# --------------------------------------------------------------------------------------------
# Downloads
# --------------------------------------------------------------------------------------------
def unpack_archive(archive: Path, dest: Path) -> None:
    """Unpack a .zip (Windows builds) or .tar.gz (Linux builds) into `dest`, refusing any entry that
    would land outside it."""
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    if archive.name.endswith(".zip"):
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():
                if not (root / name).resolve().is_relative_to(root):
                    raise LocalModelError(502, f"Unsafe file in archive · `{archive.name}` contained an unsafe file, so it wasn't unpacked.")
            z.extractall(dest)
        return
    with tarfile.open(archive, "r:*") as t:
        for m in t.getmembers():
            if not (root / m.name).resolve().is_relative_to(root) or m.issym() and not (root / m.name).parent.joinpath(m.linkname).resolve().is_relative_to(root):
                raise LocalModelError(502, f"Unsafe file in archive · `{archive.name}` contained an unsafe file, so it wasn't unpacked.")
        try:
            t.extractall(dest, filter="data")      # Python 3.12+: the safe-by-default extraction rules
        except TypeError:
            t.extractall(dest)                     # older Python: the manual checks above are what protect us


@dataclass
class Job:
    key: str                              # "engine" or "model:<id>"
    label: str
    files: list[dict]                     # {url, dest, size, sha256}
    total: int = 0
    done: int = 0
    state: str = "running"                # running | done | error | cancelled
    error: str = ""
    task: Optional[asyncio.Task] = field(default=None, repr=False)
    after: Optional[Callable[[], None]] = field(default=None, repr=False)
    meter: Any = field(default_factory=download_meter.Meter, repr=False)      # the speed really measured: the time left comes from it
    pausing: bool = field(default=False, repr=False)                          # set by Pause so the stop is told apart from Cancel
    cancel_asked: bool = field(default=False, repr=False)                     # set when the person pressed Cancel: a stop without it (or Pause) is MultiProxy closing
    resume_args: Any = field(default=None, repr=False)                        # what Resume needs to start this same download again (the engine's kind and files)

    def to_json(self) -> dict:
        return {"state": self.state, "done": self.done, "total": self.total, "error": self.error,
                "percent": int(self.done * 100 / self.total) if self.total else 0,
                "left": self.meter.text(self.done, self.total) if self.state == "running" else "",
                "leftSeconds": self.meter.seconds_left(self.done, self.total) if self.state == "running" else None}


# Shown on the Local device tab when the models folder did not answer in time (the page has its own wording check in tests/test_slow_pages.py).
READ_FAILED_LINE = "Models folder unavailable · Still waiting for `{path}`. Check that the drive is connected."

def partial_bytes(files: list) -> int:
    """How much of these files is already on disk: complete files in full, a half-fetched one by its `.part`. What a paused download shows as "so far"."""
    n = 0
    for f in files:
        dest = Path(f["dest"])
        part = dest.with_name(dest.name + ".part")
        try:
            if dest.exists() and dest.stat().st_size == f["size"]:
                n += f["size"]
            elif part.exists():
                n += min(part.stat().st_size, f["size"])
        except OSError:
            pass
    return n


def _hash_existing(path: Path) -> "hashlib._Hash":
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(8 * 1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h


VERIFIED_SUFFIX = ".verified"
NOT_HTTPS = "Download stopped for safety · The site sent the download to an address that isn't secure. Try again later."
FAILED_SAFETY = "Download failed safety check · `{name}` was removed after failing its safety check. Press **Download** to get it again."


def _verified_note(path: Path) -> Path:
    return path.with_name(path.name + VERIFIED_SUFFIX)


def remember_verified(path: Path, sha256: str) -> None:
    """Note that this file, at this size and modification time, has the checksum the download promised (so it isn't hashed again on every start)."""
    try:
        st = path.stat()
        _verified_note(path).write_text(json.dumps({"size": st.st_size, "mtime_ns": st.st_mtime_ns, "sha256": sha256}), encoding="utf-8")
    except OSError:
        pass


def verify_file(path: Path, size: int, sha256: str) -> bool:
    """Is the file at `path` really the one expected: its size, and its SHA-256 (blocking: call it in a thread)? A note from an earlier check (same size, same modification
    time, same checksum) counts, so a big model is hashed once and not on every start; anything else is hashed now. A file that is the right size but the wrong bytes is not
    trusted (security review S10)."""
    try:
        st = path.stat()
        if st.st_size != size:
            return False
        try:
            note = json.loads(_verified_note(path).read_text(encoding="utf-8"))
            if note.get("size") == st.st_size and note.get("mtime_ns") == st.st_mtime_ns and note.get("sha256") == sha256:
                return True
        except (OSError, ValueError, AttributeError):
            pass
        if _hash_existing(path).hexdigest() != sha256:
            return False
    except OSError:
        return False
    remember_verified(path, sha256)
    return True


def file_state(path: Path, size: int, sha256: str) -> str:
    """What a pinned file looks like on disk, without hashing it again: `ok` (the pinned size, and no sign it is another version), `update` (a complete file that was checked
    when it was downloaded, and is another pinned version: another checksum, or another size), `none` (not there, or a wrong-sized file nothing vouches for: a partial or
    damaged one)."""
    try:
        st = path.stat()
    except OSError:
        return "none"
    note = None
    try:
        note = json.loads(_verified_note(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    vouched = isinstance(note, dict) and note.get("size") == st.st_size and note.get("mtime_ns") == st.st_mtime_ns
    if st.st_size == size:
        return "update" if vouched and note.get("sha256") != sha256 else "ok"
    return "update" if vouched else "none"


def _vouched_ok(path: Path, size: int, sha256: str) -> bool:
    """The file is there at the pinned size AND a checksum noted when it was downloaded vouches for exactly these bytes (same size, same modified time, same checksum). No hashing."""
    try:
        st = path.stat()
        note = json.loads(_verified_note(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(note, dict) and st.st_size == size and note.get("size") == size and note.get("mtime_ns") == st.st_mtime_ns and note.get("sha256") == sha256


def model_disk_state(folder: Optional[Path], spec: dict) -> str:
    """`ok`, `update` or `none` for a catalog model's files in the models folder: `ok` only when every file is there as pinned."""
    if not folder:
        return "none"
    d = folder / "models" / spec["id"]
    states = [file_state(d / f["file"], f["size"], f["sha256"]) for f in spec["files"]]
    if "none" in states:
        return "none"
    return "update" if "update" in states else "ok"


DOWNLOAD_ALLOWANCE = 64 * 1024        # bytes past the promised size a download may take in before it is stopped (the pinned size is exact; this is only slack)


async def download_file(session: aiohttp.ClientSession, url: str, dest: Path, size: int, sha256: str,
                        on_bytes: Callable[[int], None]) -> None:
    """Download `url` to `dest`, resuming a half-finished `.part` file, and only rename it into
    place once its size and checksum are right -- so a file sitting at its final name is always
    complete. `on_bytes(n)` is called with each chunk's size (real progress). A file already at its
    final name counts only when its checksum is right too (a wrong one is removed and fetched again);
    a redirect is followed only to https."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size == size:
        if await asyncio.to_thread(verify_file, dest, size, sha256):
            on_bytes(size)
            return
        dest.unlink(missing_ok=True)
        _verified_note(dest).unlink(missing_ok=True)
    part = dest.with_name(dest.name + ".part")
    have = part.stat().st_size if part.exists() else 0
    if have > size:
        part.unlink()
        have = 0
    h = await asyncio.to_thread(_hash_existing, part) if have else hashlib.sha256()
    headers = {"Range": f"bytes={have}-"} if have else {}
    if have:
        on_bytes(have)
    if have < size:
        async with https_only.get(session, url, headers) as resp:
            if resp.status == 200 and have:
                # The site ignored our resume request and is sending the whole file again.
                on_bytes(-have)
                have = 0
                h = hashlib.sha256()
                part.unlink()
            elif resp.status not in (200, 206):
                raise DownloadStatusError(resp.status, str(resp.url), download_retry.retry_after_seconds(resp.headers.get("Retry-After")))
            got, too_much = have, False
            with open(part, "ab") as f:
                async for chunk in resp.content.iter_chunked(1024 * 1024):
                    got += len(chunk)
                    if got > size + DOWNLOAD_ALLOWANCE:          # a server that sends far more than the file is (security review 4.3.0, S1): stop at once, keep nothing
                        too_much = True
                        break
                    f.write(chunk)
                    h.update(chunk)
                    on_bytes(len(chunk))
            if too_much:
                part.unlink(missing_ok=True)
                raise LocalModelError(502, f"Download size mismatch · `{dest.name}` came in larger than expected, so it was stopped. Press **Download** to try again.")
    if part.stat().st_size != size:
        raise LocalModelError(502, f"Download size mismatch · `{dest.name}` downloaded at the wrong size. Press **Download** to try again.")
    if h.hexdigest() != sha256:
        part.unlink(missing_ok=True)
        raise LocalModelError(502, f"Download failed safety check · `{dest.name}` was damaged during download. Press **Download** to start again.")
    os.replace(part, dest)
    remember_verified(dest, sha256)


# --------------------------------------------------------------------------------------------
# Running llama-server
# --------------------------------------------------------------------------------------------
@dataclass
class Installed:
    id: str
    name: str
    vision: bool
    path: Path
    mmproj: Optional[Path]
    size: int
    custom: bool = False

    @property
    def model_name(self) -> str:
        return f"{LOCAL_PREFIX}{self.id}"


@dataclass
class Server:
    model_id: str
    state: str = "stopped"               # stopped | starting | running | failed
    message: str = ""
    port: Optional[int] = None
    proc: Optional[asyncio.subprocess.Process] = None
    ready: asyncio.Event = field(default_factory=asyncio.Event)
    stopping: bool = False
    log_path: Optional[Path] = None
    task: Optional[asyncio.Task] = None
    engine_wait: bool = False            # starting, but first getting the engine (loading a model fetches it when it's missing)
    used_extras: bool = False            # the last launch included the player's own extra flags (so a failure may have come from them)
    cmd: list = field(default_factory=list)
    setup_fp: str = ""                   # fingerprint of the settings this engine STARTED with (speed numbers are only ever compared under one of these)
    setup_text: str = ""                 # the same setup in plain words ("Fastest replies · 32,768 memory · 1 at a time")
    started: Optional[dict] = None       # what the last start really did (command, engine build, layers on the card when known): reported to the screens
    setup_facts: dict = field(default_factory=dict)      # the same setup as readable facts (context size, how many at once, layers, flash attention, cache type, preset, quantisation name)
    others: Optional[dict] = None        # what our own other engines held on the card when this start began (others_on_card), used for its "memory to keep free"
    loaded_at: float = 0.0               # when it became ready (time.monotonic): "just loaded" for the overload watch
    basic_note: str = ""                 # running on the basic command because a newer engine wouldn't take the settings: the warning line that says so
    served: int = 0                      # replies answered since the engine started (the first one is slow: loading, warming up: it is marked cold in the history)


_OOM_HINTS = ("out of memory", "cudamalloc failed", "failed to allocate", "unable to allocate",
              "vk::", "erroroutofdevicememory", "cudaerrormemoryallocation", "not enough memory")


# Linux: the engine needs a few system libraries. A minimal server may not have them, and the only
# sign is "error while loading shared libraries: libgomp.so.1" in the engine's log.
_LIB_FIXES = {
    "libgomp.so.1": "sudo apt install libgomp1",
    "libvulkan.so.1": "sudo apt install libvulkan1",
    "libnuma.so.1": "sudo apt install libnuma1",
    "libcuda.so.1": "install NVIDIA's graphics driver (it provides libcuda)",
}


# What the engine itself says when a SETTING is wrong (a bad value, a combination it refuses, a crash it asserts on): its own words are shown, not a guess.
_SETTINGS_ERROR = re.compile(
    r"error while handling argument|invalid argument|unknown value|invalid value|unsupported cache type|quantized v cache requires|n_ctx_seq == 0|ggml_assert|"
    r"get_sub_batch|does not support split buffers|expected value for argument|invalid device|too large to process", re.I)
_CRASH_CODES = (3221226505, -1073740791, 134, 139, -6, -11)       # the engine's own assert (Windows 0xC0000409), SIGABRT, SIGSEGV
# The flag an engine names when it refuses one ("error: invalid argument: -fa", 'error while handling argument "-fa": ...').
_REFUSED_FLAG = re.compile(r"""(?:invalid argument:|error while handling argument|expected value for argument:?)\s*["']?(-[A-Za-z0-9_-]+)""", re.I)
LEFT_OUT_FLAG = "Settings left out · Refused `{flag}`, started with basic settings."
LEFT_OUT = "Settings left out · Started with basic settings."


def refused_settings(log_tail: str, exit_code: Optional[int], cmd: list) -> Optional[str]:
    """Did the engine stop because of a setting it was given? None when not (out of graphics memory, a missing file...: the basic command would not help). Otherwise the
    flag it named, "" when it named none of ours."""
    if any(h in (log_tail or "").lower() for h in _OOM_HINTS):
        return None
    if not any(_SETTINGS_ERROR.search(w) for w in engine_words(log_tail)) and exit_code not in _CRASH_CODES:
        return None
    m = _REFUSED_FLAG.search(log_tail or "")
    return m.group(1) if m and m.group(1) in [str(c) for c in cmd] else ""


def engine_words(log_tail: str, limit: int = 6) -> list:
    """The engine's own error lines from the end of its log (without the time stamp it starts each line with): the ones about a setting first, then any other
    error line, at most `limit`."""
    out = []
    for line in (log_tail or "").splitlines():
        t = re.sub(r"^\s*\d+\.\d+\.\d+\.\d+\s+[A-Z]\s+", "", line).strip()
        if t and (_SETTINGS_ERROR.search(t) or re.match(r"^error\b", t, re.I) or t.startswith("E ")):
            if t[:300] not in out:
                out.append(t[:300])
    specific = [t for t in out if _SETTINGS_ERROR.search(t)]
    return (specific + [t for t in out if t not in specific])[:limit]


def explain_failure(log_tail: str, exit_code: Optional[int]) -> str:
    """One plain sentence for why llama-server stopped, from the end of its own log."""
    lib = re.search(r"error while loading shared libraries: ([^\s:]+)", log_tail or "")
    if lib:
        name = lib.group(1)
        fix = _LIB_FIXES.get(name)
        how = f" On Ubuntu or Debian, run `{fix}`." if fix and fix.startswith("sudo") else (f" Fix: {fix}." if fix else " Install the package that provides it.")
        return f"Missing system file · Missing `{name}`.{how}"
    low = (log_tail or "").lower()
    if any(h in low for h in _OOM_HINTS):
        return "Out of graphics memory · Close other programs, or pick a smaller model."
    said = [w for w in engine_words(log_tail) if _SETTINGS_ERROR.search(w)]
    if said:
        return f"Settings refused by engine · The engine said: \u201c{' '.join(said[:2])[:240]}\u201d."
    if "failed to load model" in low or "error loading model" in low:
        return "Couldn't load model file · It may be damaged or not a model file. Try downloading it again."
    if "unknown model architecture" in low:
        return "Unsupported model type · The engine software doesn't recognize this kind of model yet."
    if exit_code in _CRASH_CODES:
        return f"Engine crashed · Exited with code `{exit_code}`—usually a setting that doesn't suit this model."
    code = f"Exited with code `{exit_code}`. " if exit_code not in (None, 0) else ""
    return f"Model stopped unexpectedly · {code}Check the log in the models folder."


def kill_tree_sync(pid: int) -> None:
    """Kill a process and everything it started, without waiting on asyncio."""
    try:
        if os.name == "nt":
            hidden_process.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, timeout=15)
        else:
            try:
                os.killpg(os.getpgid(pid), signal.SIGKILL)
            except Exception:
                os.kill(pid, signal.SIGKILL)
    except Exception:
        pass


def _pid_is_llama_server(pid: int) -> bool:
    """Is this PID really a llama-server right now? (A recorded PID can be reused by an unrelated
    program after a reboot, and we must never kill one of those.)"""
    try:
        if os.name == "nt":
            out = hidden_process.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                                 capture_output=True, text=True, timeout=10).stdout.lower()
            return "llama-server" in out
        out = hidden_process.run(["ps", "-p", str(pid), "-o", "comm="], capture_output=True, text=True, timeout=10).stdout.lower()
        return "llama-server" in out
    except Exception:
        return False


def _free_port(start: int = SERVER_PORT_START, end: int = SERVER_PORT_END) -> int:
    """A port nobody is listening on, starting at a random place in the range: a Courier and a MultiProxy on one device (or two test
    runs at once) that both look "now" would otherwise all pick the first free one, and one engine would then fail to bind."""
    span = end - start
    offset = random.randrange(span) if span > 0 else 0
    for port in [start + (offset + i) % span for i in range(span)] if span > 0 else []:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# Refused up front, nothing removed or stopped (2026-12-03). `<PC>` is filled in by the page (this PC, or the other device's name).
ENGINE_USED_LINE = "Engine still in use · The {user} on <PC> uses this engine. Shut it down on the **Decisions** tab first."          # (Shut down is that button's own name, 2026-12-03)

ENGINE_TIDY_SECONDS = 60.0          # an old engine something still runs from: looked at again this often until it can go


def programs_from(folder: Path, running) -> list:
    """Those of `running` ({"exe": program path, ...}) that were started from inside this engine folder."""
    try:
        folder = folder.resolve()
        return [p for p in running if folder in Path(p["exe"]).resolve().parents]
    except OSError:
        return []


def other_engine_programs(decision, launcher, current_exe) -> list:
    """The llama.cpp programs alive right now that are not chat models: the decision model and a benchmark's, as {"exe", "chat", "decisions"}."""
    out = []
    proc = getattr(decision, "proc", None)
    if proc is not None and proc.poll() is None and decision.last_command:
        out.append({"exe": str(decision.last_command[0]), "chat": None, "decisions": True})
    bench = getattr(launcher, "_last", None)
    exe = getattr(bench, "exe", None) or current_exe          # (the build it was started from: an engine update can happen while it runs)
    if bench is not None and bench.proc.returncode is None and exe:
        out.append({"exe": str(exe), "chat": None, "decisions": False})
    return out


class LocalModels:
    """Everything the dashboard and the request router need, behind one object. `load_cfg` /
    `save_cfg` read and write config.json (the `local_models` key); `pids_file` records running
    llama-server PIDs so a crash can't leave one eating graphics memory forever.

    The settings a model starts with are the DEVICE's (`engine_settings`, see local_engine_settings.py): `device_id` is `local` on this device. `HAS_GAME` says
    whether Skyrim runs on this device (a Courier device has none, which changes the default for "memory to keep free")."""

    HAS_GAME = True

    def __init__(self, load_cfg: Callable[[], dict], save_cfg: Callable[[dict], None], log,
                 pids_file: str, command_builder: Optional[Callable[..., list]] = None,
                 gpu_detector: Callable[[], Optional[GpuInfo]] = detect_gpu,
                 session_factory: Optional[Callable[[], aiohttp.ClientSession]] = None,
                 gpu_choice_fn: Callable[[str], Optional[dict]] = lambda model_id: None,
                 cards_fn: Callable[[], list] = gpu_choice.cached_cards,
                 devices_fn: Callable[[Any], list] = gpu_choice.list_devices):
        self._load_cfg = load_cfg
        self._save_cfg = save_cfg
        self.log = log
        self.pids_file = pids_file
        self._command_builder = command_builder or self._default_command
        self._gpu_detector = gpu_detector
        self._session_factory = session_factory or https_only.session
        self.servers: dict[str, Server] = {}
        self.jobs: dict[str, Job] = {}
        self._gpu: Optional[GpuInfo] = None
        self._gpu_read = False
        self._gpu_choice_fn = gpu_choice_fn      # model id -> the remembered card choice (None = Automatic)
        self._cards_fn = cards_fn
        self._devices_fn = devices_fn
        self.gpu_notes: dict[str, str] = {}      # model id -> why Automatic was used at its last start ("" = nothing to say)
        self.gpu_cards: dict[str, Optional[str]] = {}   # model id -> name of the card its last start was kept on (None = Automatic)
        self.gpu_note = ""                       # the note of the most recent start
        self.engine_notes: dict[str, str] = {}   # model id -> why the works-on-anything engine took over from a faster one ("" = nothing to say)
        self._start_lock = asyncio.Lock()     # models load one at a time, never all at once
        self.device_id = local_engine_settings.DEVICE_LOCAL
        self.engine_settings = local_engine_settings.EngineSettingsStore(load_cfg, save_cfg)
        self.engine_settings.default_fits = self._default_fits
        self._fits_seen: dict = {}            # (model id, card MB, settings) -> the answer: the estimate reads the model file, so it is asked once
        self.prompt_peaks = local_engine_settings.PromptPeaks(load_cfg, save_cfg)
        self._skip_extras: set = set()        # model ids whose next start leaves the player's extra flags out ("Start without the extra flags")
        self._basic: set = set()              # model ids whose start now being prepared uses the basic command (the second try on a newer engine)
        # A check every start must pass first: an async function giving None to go ahead or a plain sentence to refuse with. A Courier device sets it so that no
        # model starts before the settings its main device sent have arrived (local_engine_sync.DeviceReceiver.gate).
        self.start_gate: Optional[Callable[[], Any]] = None
        self.room_gate: Optional[Callable[[str], Any]] = None          # asked before a model loads BY ITSELF: True = no room, it waits (gpu_guard.GraphicsGuard.hold_if_no_room)
        self.hold_now = False                 # set by the overload watch's thread before the loop is back: nothing loads by itself meanwhile
        self.fit_gate: Optional[Callable[[str], Any]] = None           # asked before the PLAYER's Start: True = it cannot fit, refused (gpu_guard.OverloadWatch.cannot_fit)
        self.in_use_fn: Optional[Callable[[], list]] = None            # the model names a task or route is set to use (read once, `adopt_started`)
        # Our other engines that may hold graphics memory (the decision model, voice, speech to text): functions giving a list as `on_card` does. Set where they are made.
        self.neighbours: list = []
        self.engine_users: list = []                 # () -> a name or "": what else runs on this engine right now (the decision model); see engine_used_by
        self.engine_runners: list = []               # () -> [{"exe", ...}]: programs other than chat models alive from an engine folder (other_engine_programs); the tidy-up keeps theirs
        self._tidy_timer = None
        if self._cfg().get("engine_tidy"):          # an old engine was still in use when we last ran
            self._tidy_later()
        self._engine_memory: Callable[[list, Optional[int]], Optional[dict]] = gpu_counters.engines_mb     # tests replace this
        self.guard_repeat: set = set()           # model ids the guard stopped REPEAT_STOPS times lately: they no longer start by themselves
        self.guard_stops: dict[str, dict] = {}   # model id -> {"at", "name"} for a model the graphics memory guard stopped (gpu_guard.py); ends on Start or when the game closes
        self._build_of: dict = {}             # engine file -> its build number (read once from `--version`)
        self._engine_size = program_uninstall.SizeCache()      # the sizes the Uninstall question shows (the status is read often; a folder walk is not repeated each time)
        self._models_size = program_uninstall.SizeCache()

    # ---- config ------------------------------------------------------------------------
    def _cfg(self) -> dict:
        return dict(self._load_cfg().get("local_models") or {})

    def skipped(self) -> bool:
        return bool(self._load_cfg().get("local_models_skipped"))

    def set_skipped(self, on: bool) -> None:
        cfg = self._load_cfg()
        if on:
            cfg["local_models_skipped"] = True
        else:
            cfg.pop("local_models_skipped", None)
        self._save_cfg(cfg)

    def _update(self, **changes) -> None:
        cfg = self._load_cfg()
        lm = dict(cfg.get("local_models") or {})
        for k, v in changes.items():
            if v is None:
                lm.pop(k, None)
            else:
                lm[k] = v
        cfg["local_models"] = lm
        self._save_cfg(cfg)

    @property
    def folder(self) -> Optional[Path]:
        f = self._cfg().get("folder")
        return Path(f) if f else None

    def set_folder(self, path: str) -> Path:
        p = Path(path).expanduser()
        if not p.is_absolute():
            raise LocalModelError(400, "Full folder path needed · Pick a full folder path, like `D:\\AI Models`.")
        if not safe_paths.is_local_fixed(p):
            raise LocalModelError(400, safe_paths.NOT_LOCAL_SENTENCE)
        try:
            p.mkdir(parents=True, exist_ok=True)
            probe = p / ".write-test"
            probe.write_text("ok")
            probe.unlink()
        except OSError as e:
            raise LocalModelError(400, f"Can't save to folder · Couldn't save into that folder: {e.strerror or e}")
        self._update(folder=str(p))
        return p

    # ---- hardware ----------------------------------------------------------------------
    async def gpu(self, refresh: bool = False) -> Optional[GpuInfo]:
        if refresh or not self._gpu_read:
            self._gpu = await asyncio.to_thread(self._gpu_detector)
            self._gpu_read = True
        return self._gpu

    def _choice_for(self, model_id: str) -> Optional[dict]:
        try:
            c = self._gpu_choice_fn(model_id)
        except Exception:
            return None
        return c if isinstance(c, dict) and c.get("id") else None

    def _chosen_card(self, model_id: str):
        """The card remembered for this model if this device still has it, else None (Automatic). No choice stored: no card is read at all."""
        choice = self._choice_for(model_id)
        if not choice:
            return None
        try:
            return next((c for c in self._cards_fn() if c.id == choice["id"]), None)
        except Exception:
            return None

    async def gpu_for(self, model_id: str, refresh: bool = False) -> Optional[GpuInfo]:
        """The card a fit check for this model should talk about: its chosen card's memory, or the usual card (Automatic, or the chosen card is gone)."""
        if self._choice_for(model_id):
            card = await asyncio.to_thread(self._chosen_card, model_id)
            if card is not None:
                return GpuInfo(card.name, card.memory_mb, card.vendor)
        return await self.gpu(refresh)

    # ---- what's on disk ----------------------------------------------------------------
    def engine_dir(self) -> Optional[Path]:
        folder, eng = self.folder, self._cfg().get("engine") or {}
        if not folder or not eng.get("kind") or not eng.get("build"):
            return None
        return folder / "engine" / f"{eng['build']}-{eng['kind']}"

    def engine_builds(self) -> list:
        """Every runner build on disk under `<models folder>/engine`: [{dir, build, kind, path, bytes, current}]. The one the settings name is `current`; an older one left after
        an update is listed too."""
        folder = self.folder
        root = folder / "engine" if folder else None
        out = []
        if not root or not root.is_dir():
            return out
        cur = self.engine_dir()
        for d in sorted(root.iterdir()):
            if not d.is_dir() or "-" not in d.name:
                continue
            build, kind = d.name.split("-", 1)
            size = 0
            for p in d.rglob("*"):
                try:
                    if p.is_file() and not p.is_symlink():
                        size += p.stat().st_size
                except OSError:
                    pass
            out.append({"dir": d.name, "build": build, "kind": kind, "path": str(d), "bytes": size, "current": cur is not None and d.resolve() == cur.resolve()})
        return out

    def delete_engine_build(self, dir_name: str, running=()) -> int:
        """Delete one OLD runner build folder (never the current one, never while anything runs from it). Returns the bytes freed.
        `running`: every llama.cpp program alive right now, as the Models tab's status reads them ({"exe", "chat", "decisions"}): chat models, the decision model, a benchmark."""
        match = next((b for b in self.engine_builds() if b["dir"] == dir_name), None)
        if match is None:
            raise LocalModelError(404, "Engine not installed · That engine isn't installed on this PC.")
        user = self._model_using_build(Path(match["path"]))
        here = programs_from(Path(match["path"]), running)
        user = user or next((p["chat"] for p in here if p.get("chat")), "") or ("Quick decisions" if any(p.get("decisions") for p in here) else "")
        if user:
            raise LocalModelError(409, f"Engine still in use · {user} is using this version.")
        if here or match["current"]:
            raise LocalModelError(409, "Engine still in use · MultiProxy is using this engine right now, so it can't be deleted.")
        shutil.rmtree(match["path"], ignore_errors=True)
        return match["bytes"]

    def _model_using_build(self, build_dir: Path) -> str:
        """The name of a running (or starting) model started from THIS build folder, else "". Only the build asked about counts: a model running from another build never
        blocks it. A starting model that has not chosen its program yet will use the current build, so it never blocks an older one."""
        try:
            target = build_dir.resolve()
        except OSError:
            return ""
        for m in self.installed():
            s = self.servers.get(m.id)
            if not s or s.state not in ("running", "starting") or not s.cmd:
                continue
            try:
                exe = Path(s.cmd[0]).resolve()
            except (OSError, IndexError):
                continue
            if exe == target or target in exe.parents:
                return m.name
        return ""

    def engine_build_number(self) -> int:
        """The installed engine's build as a number ("b11303" is 11303); 0 when there is none or it can't be read."""
        m = re.match(r"^b(\d+)$", str((self._cfg().get("engine") or {}).get("build") or ""))
        return int(m.group(1)) if m else 0

    def engine_exe_current(self) -> Optional[Path]:
        """The installed engine, but only when it is new enough for llama.cpp's own decision API; an older one counts as "none" for the decision model."""
        return self.engine_exe() if self.engine_build_number() >= NATIVE_DECISION_MIN_BUILD else None

    def engine_exe(self) -> Optional[Path]:
        d = self.engine_dir()
        if not d or not d.is_dir():
            return None
        name = "llama-server.exe" if os.name == "nt" else "llama-server"
        direct = d / name
        if direct.exists():
            return direct
        found = next(d.rglob(name), None)
        return found

    def _model_dir(self, model_id: str) -> Optional[Path]:
        folder = self.folder
        return folder / "models" / model_id if folder else None

    def _default_fits(self, model_id: str, settings: dict) -> Optional[bool]:
        """Does `model_id` fit this device's graphics card with `settings`, leaving the game its share (2026-12-05)? The program's own memory estimate against the card
        LESS the memory kept free for the game (`resolve_fit_target_mb`, the number Suggested uses; 0 on a device with no game): `fits_beside_game`. None when it can't
        tell (no card read, the model not installed, no estimate), which keeps the default."""
        card_mb = self._gpu.memory_mb if self._gpu else None
        if not card_mb:
            return None
        keep_free = local_engine_settings.resolve_fit_target_mb(settings, has_game=True, skyrim_peak_mb=self.skyrim_peak_mb(), card_mb=card_mb)[0] if self.HAS_GAME else 0
        key = (model_id, int(card_mb), int(keep_free or 0), json.dumps(settings, sort_keys=True, default=str))
        if key not in self._fits_seen:
            import local_engine_memory as lem
            model = next((m for m in self.installed() if m.id == model_id), None)
            est = lem.estimate_memory(model.path, model.mmproj, settings, {}, card_mb) if model else None
            self._fits_seen[key] = local_engine_settings.fits_beside_game(est.total_mb, card_mb, keep_free) if est else None
        return self._fits_seen[key]

    def fully_on_card(self, model, settings: dict, override: Optional[dict], gpu_engine: bool = True, card_mb: Optional[int] = None) -> bool:
        """Is `model` going fully onto the graphics card with `settings`? It decides whether "Keep system memory free" adds `-lm none` (local_engine_flags.wants_load_none).
        Layers All: yes (every layer is asked for). Layers Automatic: yes only when the program's own memory estimate for the WHOLE model (every layer, the cache, the vision file) fits the
        card less the memory kept free for the game (`resolve_fit_target_mb`, the number the engine is given: `fits_beside_game`). No card read, no estimate, a layer count, None (processor
        only) or a device with no graphics card engine: no. Whether the player's flags keep part of the model on the processor is not asked here (`wants_load_none` reads those)."""
        layers = settings.get("layers", "all")
        if not gpu_engine or layers not in ("all", "auto"):
            return False
        if layers == "all":
            return True
        card_mb = card_mb or (self._gpu.memory_mb if self._gpu else None)
        if not card_mb or model is None:
            return False
        try:
            import local_engine_memory as lem
            keep_free = local_engine_settings.resolve_fit_target_mb(settings, has_game=self.HAS_GAME, skyrim_peak_mb=self.skyrim_peak_mb(), card_mb=card_mb)[0]
            est = lem.estimate_memory(model.path, model.mmproj, settings, override, card_mb)
            return local_engine_settings.fits_beside_game(est.total_mb, card_mb, keep_free) is True
        except Exception:
            return False

    @disk_reads.remembered
    def installed(self) -> list[Installed]:
        out = []
        removed = self._removed()
        for spec in CATALOG:
            d = self._model_dir(spec["id"])
            if not d or spec["id"] in removed:         # removed but its files kept: not in the list until it is added back
                continue
            main = next(f for f in spec["files"] if f["role"] == "model")
            mm = next((f for f in spec["files"] if f["role"] == "mmproj"), None)
            p = d / main["file"]
            mp = d / mm["file"] if mm else None
            if p.exists() and p.stat().st_size == main["size"] and (not mp or (mp.exists() and mp.stat().st_size == mm["size"])):
                out.append(Installed(spec["id"], spec["name"], spec["vision"], p, mp, model_total_bytes(spec["files"])))
        for c in self._cfg().get("custom") or []:
            p = Path(c.get("path", ""))
            mp = Path(c["mmproj"]) if c.get("mmproj") else None
            if p.exists():
                size = p.stat().st_size + (mp.stat().st_size if mp and mp.exists() else 0)
                out.append(Installed(c["id"], c.get("name") or p.stem, bool(mp), p, mp if mp and mp.exists() else None, size, custom=True))
        return out

    def _removed(self) -> list:
        """The catalog models the player removed but whose files are still in the models folder."""
        return [str(x) for x in (self._cfg().get("removed") or []) if str(x) in CATALOG_BY_ID]

    def kept_off(self) -> list:
        """The models the player shut down with the Shut down button (2026-12-05): they stay off, across restarts, until the player starts one again. Nothing else
        adds to this list (MultiProxy closing, a restart, the graphics memory guard, Remove, a failure)."""
        return [str(x) for x in (self._cfg().get("kept_off") or [])]

    def _keep_off(self, model_id: str, on: bool) -> None:
        now = self.kept_off()
        if on and model_id and model_id not in now:
            self._update(kept_off=now + [model_id])
        elif not on and model_id in now:
            self._update(kept_off=[x for x in now if x != model_id] or None)

    # ---- what was started (2026-12-09) ------------------------------------------------------------
    # MultiProxy loads by itself only what a person started and has not shut down; a download alone never loads. Only the person's own Start adds to `started`, and only
    # their Shut down (or Remove) takes from it: closing, a crash, the graphics memory guard and a failed load leave it alone.
    def started(self) -> list:
        return [str(x) for x in (self._cfg().get("started") or [])]

    def adopt_started(self) -> None:
        """Once, for a setup from before 5.1: it has no `started` list, so the models a task or route is set to use count as started and the rest stay off."""
        if self._cfg().get("started") is not None:
            return
        if self.folder and not Path(self.folder).is_dir():
            return                                        # (the models folder is on a drive that is not there right now: looked at when it is back)
        found = []
        if self.in_use_fn is not None:
            try:
                for name in self.in_use_fn():
                    m = self.find(str(name))
                    if m and m.id not in found and m.id not in self.kept_off():
                        found.append(m.id)
            except Exception:
                self.log.exception("Couldn't read which local models your tasks use; trying again next time")
                return
        self._update(started=found)                       # (an empty list is kept: it means "nothing was started", not "never looked")

    def mark_started(self, model_id: str, on: bool = True) -> None:
        self.adopt_started()
        now = self.started()
        if on and model_id and model_id not in now:
            self._update(started=now + [model_id])
        elif not on and model_id in now:
            self._update(started=[x for x in now if x != model_id])

    # ---- too many models (2026-12-09, gpu_guard.OverloadWatch) ------------------------------------
    def overload_notice(self) -> Optional[dict]:
        """{"id", "models": [names], "refused"} of the last time MultiProxy stopped models (or, `refused`, would not load one a person started) to protect the PC; the
        dashboard shows each `id` once. A Courier from before `refused` sends none: it is shown as a stop."""
        n = self._cfg().get("overload")
        return n if isinstance(n, dict) else None

    def held_after_overload(self) -> bool:
        return bool(self._cfg().get("held_after_overload"))

    def _note_overload(self, names: list, refused: bool = False) -> None:
        self._update(overload={"id": str(time.time_ns()), "models": names, "refused": refused})

    async def overload_stop(self) -> list:
        """Stop every model running or loading and load none by itself until the player presses Start -> the names stopped. Nothing stays "started", so none comes back
        by itself; the ones stopped are kept off like a Shut down, so a request cannot load them either. Written down first, in case the PC is past saving."""
        ids = [mid for mid, s in self.servers.items() if s.state in ("starting", "running")]
        names = {m.id: m.name for m in self.installed()}
        stopped = [names.get(mid, mid) for mid in ids]
        if stopped:                                       # (the pop-up says models were stopped: only when some were)
            self._note_overload(stopped)
        self._update(held_after_overload=True, started=[], kept_off=list(dict.fromkeys(self.kept_off() + ids)) or None)
        self.hold_now = False                             # (the saved flag above holds from here)
        self.guard_stops.clear()                          # nothing is waiting to come back
        self.guard_repeat.clear()
        await asyncio.gather(*(self.stop(mid) for mid in ids), return_exceptions=True)
        return stopped

    def kept(self) -> list[dict]:
        """Removed catalog models whose files are all on disk, complete, and vouched for by the checksum noted when they were downloaded. A half file, a file that changed
        since, or one copied in by hand (never checked) is not "kept": it is not offered as an instant Add."""
        folder = self.folder
        out = []
        if not folder:
            return out
        for mid in self._removed():
            spec = CATALOG_BY_ID[mid]
            d = folder / "models" / mid
            if all(_vouched_ok(d / f["file"], f["size"], f["sha256"]) for f in spec["files"]):
                out.append({"id": mid, "name": spec["name"], "vision": spec["vision"], "sizeBytes": model_total_bytes(spec["files"]), "sizeText": fmt_gb(model_total_bytes(spec["files"]))})
        return out

    async def add_kept(self, model_id: str) -> None:
        """Put a kept model back in the list without downloading anything. The files are checked in full first (size and checksum, the same check a download uses)."""
        spec = CATALOG_BY_ID.get(model_id)
        d = self._model_dir(model_id)
        if not spec or not d or model_id not in self._removed():
            raise LocalModelError(404, "Model not found · That model isn't saved on this PC.")
        for f in spec["files"]:
            if not await asyncio.to_thread(verify_file, d / f["file"], f["size"], f["sha256"]):
                raise LocalModelError(400, "Model files incomplete · The saved files are incomplete. Download the model again.")
        self._update(removed=[x for x in self._removed() if x != model_id] or None)

    async def delete_kept(self, model_id: str) -> None:
        """Delete the files of a kept (removed) catalog model. Only ever called after the player said so."""
        d = self._model_dir(model_id)
        if model_id not in self._removed() or not d:
            raise LocalModelError(404, "Model not found · That model isn't saved on this PC.")
        await asyncio.to_thread(shutil.rmtree, d, True)
        self._update(removed=[x for x in self._removed() if x != model_id] or None)

    def find(self, model: str) -> Optional[Installed]:
        """Match a `local/<id>` request name (case-insensitive) to an installed model. A name that
        matches a known model that isn't downloaded yet returns None too -- callers tell those
        apart with `known_model_id`."""
        mid = model[len(LOCAL_PREFIX):] if model.lower().startswith(LOCAL_PREFIX) else model
        mid = mid.lower()
        return next((m for m in self.installed() if m.id.lower() == mid), None)

    def any_installed(self) -> bool:
        return bool(self.installed())

    # ---- add / remove ------------------------------------------------------------------
    def add_custom(self, path: str, mmproj: str = "") -> Installed:
        p = Path(path.strip().strip('"'))
        if not p.is_file() or p.suffix.lower() != ".gguf":
            raise LocalModelError(400, "Unsupported model file · Pick a supported model file.")
        mp = None
        if mmproj.strip():
            mp = Path(mmproj.strip().strip('"'))
            if not mp.is_file() or mp.suffix.lower() != ".gguf":
                raise LocalModelError(400, "Invalid vision file · The vision file doesn't look right.")
        base = slugify(p.stem)
        ids = {m["id"] for m in CATALOG} | {c["id"] for c in self._cfg().get("custom") or []}
        mid, n = base, 2
        while mid in ids:
            mid, n = f"{base}-{n}", n + 1
        custom = list(self._cfg().get("custom") or [])
        custom.append({"id": mid, "name": p.stem, "path": str(p), "mmproj": str(mp) if mp else ""})
        self._update(custom=custom)
        return next(m for m in self.installed() if m.id == mid)

    def engine_removable(self) -> bool:
        """MultiProxy's own downloaded engine is on disk (the only kind an uninstall touches)."""
        folder = self.folder
        return bool(folder and self.engine_exe() and (folder / "engine").is_dir())

    def engine_disk_bytes(self) -> int:
        folder = self.folder
        return self._engine_size.get(folder / "engine") if folder and self.engine_removable() else 0

    def models_disk_bytes(self) -> int:
        """What the downloaded (catalog) models use: the `models` folder only holds those; a player's own file lives where they put it and never counts."""
        folder = self.folder
        return self._models_size.get(folder / "models") if folder else 0

    def engine_used_by(self) -> list:
        """What else runs on this engine right now, in plain words ("decision model"): each of `engine_users` answers a name or "". The engine is not removed while
        any does (its files are in use, and it would stop)."""
        out = []
        for f in getattr(self, "engine_users", []):
            try:
                name = f()
            except Exception:
                name = ""
            if name and name not in out:
                out.append(name)
        return out

    async def uninstall_engine(self, protected=(), delete_models: bool = False) -> int:
        """Remove the downloaded llama.cpp PROGRAM (the `engine` folder inside the models folder) and nothing else: no model, not the models folder, not an engine the
        player pointed at. Stops every running model first. `program_uninstall` does the deleting and refuses anything outside that folder. With `delete_models` (the player
        ticked the box) the downloaded catalog models go too, each folder on its own through the same refusal rules; a player's own file is never touched. Returns the bytes freed."""
        folder = self.folder
        if not folder:
            return 0
        users = self.engine_used_by()
        if users:
            raise program_uninstall.UninstallError(409, ENGINE_USED_LINE.format(user=users[0]))
        await self.stop_all()
        freed = await asyncio.to_thread(program_uninstall.remove_program, folder, folder / "engine", tuple(protected) + (folder / "models",))
        self._update(engine=None)
        if delete_models:
            for spec in CATALOG:
                d = folder / "models" / spec["id"]
                if d.is_dir():
                    freed += await asyncio.to_thread(program_uninstall.remove_program, folder, d, tuple(protected))
                    self.engine_settings.forget_model(self.device_id, spec["id"])
            self._update(removed=None)
        self._engine_size.forget()
        self._models_size.forget()
        return freed

    async def remove(self, model_id: str, delete_files: bool = False) -> None:
        """Take a model out of MultiProxy. A downloaded (catalog) model keeps its files unless the player said to delete them; a player's own file is never touched."""
        await self.stop(model_id)
        self._keep_off(model_id, False)                                    # a model added back later starts fresh
        self.mark_started(model_id, False)
        self.guard_stops.pop(model_id, None)
        self.engine_settings.forget_model(self.device_id, model_id)       # its own memory / requests-at-a-time overrides go with it
        custom = [c for c in (self._cfg().get("custom") or []) if c["id"] != model_id]
        if len(custom) != len(self._cfg().get("custom") or []):
            self._update(custom=custom)        # the player's own file stays where it is
            return
        d = self._model_dir(model_id)
        if d and model_id in CATALOG_BY_ID and d.is_dir():
            if delete_files:
                await asyncio.to_thread(shutil.rmtree, d, True)
                self._update(removed=[x for x in self._removed() if x != model_id] or None)
            elif model_id not in self._removed():
                self._update(removed=self._removed() + [model_id])

    # ---- downloads ---------------------------------------------------------------------
    def _start_job(self, job: Job) -> Job:
        live = self.jobs.get(job.key)
        if live and live.state == "running":
            return live
        self.jobs[job.key] = job
        resumed = job.key in self._paused_marks()
        self._set_paused(job.key, None)             # it is running again (or starting): it is no longer a paused one
        self._say_download(job, "resumed" if resumed else "started")
        job.task = asyncio.create_task(self._run_job(job))
        return job

    def _say_download(self, job: Job, what: str, why: str = "") -> None:
        """One plain line in the log for each step of a download (started, resumed, paused, finished, stopped and why), so the log can answer whether a download ever stops by itself.
        Only the download's own name (the engine, or a model's catalog name): no paths, no keys."""
        name = "the engine software" if job.key == "engine" else f"model {job.label}"
        size = f" ({fmt_gb(job.total)})" if job.total else ""
        try:
            if what in ("started", "resumed"):
                files = [Path(f["dest"]).name for f in job.files or []]
                detail = ", ".join(files[:3]) + (f" and {len(files) - 3} more" if len(files) > 3 else "")
                build = (job.resume_args or {}).get("build") if job.key == "engine" else None
                if build:
                    detail = f"llama.cpp {build}, {job.resume_args.get('kind')}" + (f", {detail}" if detail else "")
                self.log.info(f"Download {what}: {name}{size}" + (f" ({detail})" if detail else ""))
            elif what == "failed":
                self.log.warning(f"Download failed: {name}: {why}")
            else:
                self.log.info(f"Download {what}: {name}" + (f" ({why})" if why else ""))
        except Exception:
            pass

    # ---- Pause and Resume (2026-10-26) -------------------------------------------------
    # Pause stops fetching now and keeps the partial file; Resume is the ordinary download call, which carries on from the byte the file reached. A paused download is
    # remembered in the saved settings (not just in memory), so it still reads "Paused" after MultiProxy is closed and opened again, as long as its partial file is on disk.
    def _paused_marks(self) -> dict:
        return dict(self._cfg().get("paused") or {})

    def _set_paused(self, key: str, value) -> None:
        marks = self._paused_marks()
        if value is None:
            if key not in marks:
                return
            marks.pop(key)
        else:
            marks[key] = value
        self._update(paused=marks or None)

    async def pause(self, key: str) -> None:
        job = self.jobs.get(key)
        if not job or job.state != "running" or not job.task:
            return
        job.pausing = True
        job.task.cancel()
        await asyncio.gather(job.task, return_exceptions=True)
        self.jobs.pop(key, None)
        if partial_bytes(job.files) > 0:
            self._set_paused(key, job.resume_args or True)

    def _spec_parts(self, spec: dict) -> list:
        d = self._model_dir(spec["id"])
        return [{"dest": str(d / f["file"]), "size": f["size"]} for f in spec["files"]] if d else []

    def paused_engine_json(self) -> Optional[dict]:
        args = self._paused_marks().get("engine")
        parts = args.get("parts") if isinstance(args, dict) else None
        return self.paused_json("engine", parts, sum(p["size"] for p in parts)) if parts else None

    def paused_json(self, key: str, files: list, total: int) -> Optional[dict]:
        """The bar of a paused download, read from the disk: None when it is not paused or its partial file is gone."""
        if key not in self._paused_marks() or (self.jobs.get(key) and self.jobs[key].state == "running"):
            return None
        done = partial_bytes(files)
        if done <= 0:
            self._set_paused(key, None)
            return None
        return {"state": "paused", "done": done, "total": total, "error": "", "percent": int(done * 100 / total) if total else 0, "left": ""}

    def resume(self, key: str) -> Job:
        """Carry on a paused download from the byte it reached."""
        if key == "engine":
            args = self._paused_marks().get("engine")
            if not isinstance(args, dict) or not args.get("kind"):
                raise LocalModelError(404, "There are no paused downloads here.")
            files = [tuple(x) for x in args["files"]] if args.get("files") else None
            custom = bool(args.get("custom"))             # a pinned download paused before the pin moved starts on the new pin: its old build has no file by the new names
            return self.download_engine(args["kind"], (args.get("build") or "") if custom else "", files if custom else None)
        if key.startswith("model:"):
            return self.download_model(key[len("model:"):])
        raise LocalModelError(404, "There are no paused downloads here.")

    async def _run_job(self, job: Job) -> None:
        def on_bytes(n: int) -> None:
            job.meter.note(n)
            job.done = max(0, job.done + n)
        try:
            async with self._session_factory() as session:
                for f in job.files:
                    await download_retry.run(lambda f=f: download_file(session, f["url"], Path(f["dest"]), f["size"], f["sha256"], on_bytes), url=f["url"],
                                             what="the engine software" if job.key == "engine" else "the model's files", device="this device",
                                             file=Path(f["dest"]).name, log=self.log.warning)
            if job.after:
                await asyncio.to_thread(job.after)
            job.state = "done"
            self._say_download(job, "finished")
        except asyncio.CancelledError:
            job.state = "paused" if job.pausing else "cancelled"
            if job.pausing:
                self._say_download(job, "paused", "you pressed Pause")
            else:
                self._say_download(job, "stopped", "you pressed Cancel" if job.cancel_asked else "MultiProxy was closing or restarting")
            raise
        except LocalModelError as e:
            job.state, job.error = "error", e.message
        except download_retry.DownloadFailed as e:
            # a model download that lost its connection keeps its own words (it picks up where it left off); every other case says what really happened
            lost = download_retry.kind_of(e.cause) in ("connection", "timeout") and job.key != "engine"
            job.state, job.error = "error", NOT_HTTPS if isinstance(e.cause, https_only.RedirectRefused) else DOWNLOAD_INTERRUPTED if lost else e.message
        except https_only.RedirectRefused:
            job.state, job.error = "error", NOT_HTTPS
        except (aiohttp.ClientError, asyncio.TimeoutError):
            job.state, job.error = "error", DOWNLOAD_INTERRUPTED
        except OSError as e:
            job.state, job.error = "error", f"Can't write to folder · Couldn't write to the models folder: {e.strerror or e}"
        except Exception as e:  # never let a download task die silently
            self.log.exception("Local models download failed")
            job.state, job.error = "error", f"Something went wrong · {e}"
        if job.state == "error":
            self._say_download(job, "failed", job.error)

    def _check_space(self, need: int) -> None:
        folder = self.folder
        missing = LocalModelError(400, f"Models folder not found · Couldn't find `{folder}`. Pick another folder in the **Local device** tab.")
        try:
            folder.mkdir(parents=True, exist_ok=True)          # a folder that isn't there yet is made now, like every download does (a missing drive can't be made)
        except OSError:
            raise missing
        try:
            free = shutil.disk_usage(folder).free
        except OSError:
            probe = folder
            while not probe.exists() and probe.parent != probe:       # the nearest folder that exists
                probe = probe.parent
            try:
                free = shutil.disk_usage(probe).free
            except OSError:
                raise missing
        if free < need:
            raise LocalModelError(400, f"Not enough disk space · Needs about {fmt_gb(need)} free, but the drive you chose only has {fmt_gb(free)} left.")

    def _need_folder(self) -> Path:
        folder = self.folder
        if not folder:
            raise LocalModelError(400, "Models folder needed · Pick a folder to save models in first.")
        return folder

    def download_engine(self, kind: str, build: str = "", files: Optional[list] = None) -> Job:
        """Download and switch to the `kind` engine. By default the pinned, tested build with its own listed checksums. `build` + `files` ([(name, size, sha256)] from that
        release's own list, see `update_engine`) is how a newer one comes in; it only ever happens when the player pressed Update (or picked a faster version)."""
        table = engine_files_table()
        if not files and kind == CUDA13_KIND:
            if not self._gpu_read:
                self._gpu, self._gpu_read = self._gpu_detector(), True
            kind = kind_for_driver(kind, self._gpu)
        if kind not in table and not files:
            raise LocalModelError(400, "Unknown software version · MultiProxy doesn't recognize this software version.")
        build = build or LLAMA_CPP_BUILD
        files_arg = files
        listed = files if files else table[kind]
        folder = self._need_folder()
        self.set_skipped(False)                       # downloading anything ends "Skip local installation"
        if not platform_supported():
            raise LocalModelError(400, "Automatic download unavailable · Automatic downloads only work on Windows and Linux.")
        live = self.jobs.get("engine")
        if live and live.state == "running":
            return live
        self._check_space(sum(sz for _, sz, _ in listed) * 2)       # zips, plus what they unpack to
        dl = folder / "engine" / "_downloads"
        target = folder / "engine" / f"{build}-{kind}"
        files = [{"url": engine_url(build, n), "dest": str(dl / n), "size": sz, "sha256": h}
                 for n, sz, h in listed]

        def after() -> None:
            tmp = target.with_name(target.name + ".unpacking")
            shutil.rmtree(tmp, ignore_errors=True)
            for f in files:
                unpack_archive(Path(f["dest"]), tmp)
            shutil.rmtree(target, ignore_errors=True)
            os.replace(tmp, target)
            if os.name != "nt":
                for exe in target.rglob("llama-server*"):
                    if exe.is_file() and not exe.suffix:
                        exe.chmod(exe.stat().st_mode | 0o111)
            shutil.rmtree(dl, ignore_errors=True)
            self._update(engine={"kind": kind, "build": build})
            self._prune_old_engines(target)

        job = Job("engine", "Engine", files, total=sum(f["size"] for f in files), after=after)
        job.resume_args = {"kind": kind, "build": build, "custom": bool(files_arg), "files": [list(x) for x in listed] if files_arg else None,
                           "parts": [{"dest": f["dest"], "size": f["size"]} for f in files]}
        return self._start_job(job)

    # ---- the runner copied from another device (2026-10-23): the installed runner folder, zipped on one device and unpacked on another ------------------------------
    def pack_engine(self, dest_zip: Path) -> tuple:
        """Zip the installed runner folder (names relative to it) into `dest_zip` and return (build, kind), e.g. ("b11461", "cuda-13.4"). Windows only: a zip keeps no
        "can run" mark, so a Linux engine is downloaded instead. Raises LocalModelError when there is nothing usable to send."""
        if os.name != "nt":
            raise LocalModelError(400, "Windows required to copy · The engine can only be copied from a Windows device.")
        eng = self._cfg().get("engine") or {}
        d = self.engine_dir()
        if not d or not self.engine_exe_current() or not eng.get("kind"):
            raise LocalModelError(400, "No engine to copy · This device doesn't have an engine that can be copied.")
        dest_zip.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest_zip.with_name(dest_zip.name + ".packing")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            for f in sorted(d.rglob("*")):
                if f.is_file() and not f.is_symlink():
                    z.write(f, f.relative_to(d).as_posix())
        os.replace(tmp, dest_zip)
        return str(eng["build"]), str(eng["kind"])

    def install_engine_copy(self, zip_path: Path, build: str, kind: str) -> None:
        """Unpack a runner another device sent and switch to it. Every name is checked (nothing may land outside the folder, no links), and the folder must hold a
        llama-server; otherwise nothing is changed. Windows only."""
        if os.name != "nt":
            raise LocalModelError(400, "Windows required to unpack · A copied engine can only be unpacked on Windows.")
        n = int(re.match(r"^b(\d+)$", build).group(1)) if re.match(r"^b\d+$", build or "") else 0
        if n < NATIVE_DECISION_MIN_BUILD or kind not in engine_files_table():
            raise LocalModelError(400, "Engine not compatible · That engine isn't usable by this version.")
        folder = self._need_folder()
        target = folder / "engine" / f"{build}-{kind}"
        tmp = target.with_name(target.name + ".unpacking")
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        root = tmp.resolve()
        try:
            with zipfile.ZipFile(zip_path) as z:
                for info in z.infolist():
                    if (info.external_attr >> 16) & 0o170000 == 0o120000 or not (root / info.filename).resolve().is_relative_to(root):
                        raise LocalModelError(502, "Unsafe file in engine · The sent engine had an unsafe file, so it wasn't unpacked.")
                z.extractall(tmp)
            if not (tmp / "llama-server.exe").exists() and next(tmp.rglob("llama-server.exe"), None) is None:
                raise LocalModelError(502, "Engine file incomplete · The sent engine is missing `llama-server`, so it wasn't used.")
        except zipfile.BadZipFile:
            shutil.rmtree(tmp, ignore_errors=True)
            raise LocalModelError(502, "Engine file damaged · The sent engine is damaged, so it wasn't used.")
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
        shutil.rmtree(target, ignore_errors=True)
        os.replace(tmp, target)
        self._update(engine={"kind": kind, "build": build})
        self._prune_old_engines(target)

    def _prune_old_engines(self, keep: Path) -> None:
        """Remove the engine folders this one replaced (`b11361-vulkan` after an update): nothing else points at them. One that a chat model, the decision model or a benchmark
        runs from is kept and tried again later (`_tidy_later`), after a restart too (`engine_tidy` in the settings)."""
        chat = [s for s in list(self.servers.values()) if s.state in ("starting", "running")]
        try:
            running = [{"exe": s.cmd[0]} for s in chat if s.cmd] + [p for ask in self.engine_runners for p in ask()]
            unsure = any(not s.cmd for s in chat)          # a model on its way up has not said which program it uses
        except Exception:
            running, unsure = [], True
        kept = False
        for d in keep.parent.iterdir():
            if d.is_dir() and d != keep and re.match(r"^b\d+-", d.name) and not d.name.endswith(".unpacking"):
                if unsure or programs_from(d, running):
                    kept = True
                else:
                    shutil.rmtree(d, ignore_errors=True)
        if kept != bool(self._cfg().get("engine_tidy")):
            self._update(engine_tidy=True if kept else None)
        if kept:
            self._tidy_later()

    def _tidy_later(self) -> None:
        if self._tidy_timer is None:
            self._tidy_timer = threading.Timer(ENGINE_TIDY_SECONDS, self._tidy_now)
            self._tidy_timer.daemon = True
            self._tidy_timer.start()

    def _tidy_now(self) -> None:
        self._tidy_timer = None
        try:
            job = self.jobs.get("engine")
            if job and job.state == "running":          # an engine is on its way in: look again afterwards
                self._tidy_later()
                return
            current = self.engine_dir()
            if current and current.is_dir():          # with no current engine, nothing here is "the one it replaced"
                self._prune_old_engines(current)
        except Exception as e:
            self.log.warning(f"Could not tidy up old engines: {e}")

    # ---- updating the engine: only when the player presses Update ---------------------------
    @staticmethod
    def _system_key() -> str:
        if _platform().startswith("linux"):
            return "linux-arm64" if platform.machine().lower() in ("aarch64", "arm64") else "linux"
        return "win"

    async def _releases(self, force: bool = False) -> list:
        """llama.cpp's release list, kept for an hour. [] when it can't be read."""
        now = time.monotonic()
        cached = getattr(self, "_release_cache", None)
        if cached and not force and now - cached[0] < ENGINE_UPDATE_CHECK_SECONDS and cached[1]:
            return cached[1]
        async with self._session_factory() as session:
            releases = await llama_builds.fetch_releases(session)
        self._release_cache = (now, releases)
        return releases

    async def engine_update_info(self, force: bool = False) -> dict:
        """Is a newer numbered build available for the engine MultiProxy installed? Always the highest `bNNNNN` in the release list, never GitHub's "latest" (a stub).
        {"available": False} when there is nothing to offer, including when it can't be checked: a quiet check never complains."""
        none = {"available": False}
        eng = self._cfg().get("engine") or {}
        kind = str(eng.get("kind") or "")
        if not kind or not self.engine_exe() or not self.engine_build_number():
            return none
        release = llama_builds.newest_numbered(await self._releases(force))
        if not release or llama_builds.build_number(release.get("tag_name")) - self.engine_build_number() < ENGINE_UPDATE_MIN_AHEAD:
            return none
        try:
            kind, files = await self._release_files(release, kind)
        except llama_builds.BuildError as e:
            return {**none, "reason": str(e)}
        return {"available": True, "build": str(release["tag_name"]), "kind": kind, "sizeBytes": sum(sz for _, sz, _ in files), "files": files}

    async def _release_files(self, release: dict, kind: str) -> tuple:
        """(kind, files) to download from `release` for an engine of `kind`: the same kind, unless this device's driver is too old for it (`kind_for_driver`)."""
        files = llama_builds.files_for(release, kind, self._system_key())
        if kind != CUDA13_KIND:
            return kind, files
        use = kind_for_driver(kind, await self.gpu(), files)
        return use, (files if use == kind else llama_builds.files_for(release, use, self._system_key()))

    async def _release_by_tag(self, build: str) -> Optional[dict]:
        """One release by its tag, kept for an hour. None when it can't be read."""
        cache = self.__dict__.setdefault("_tag_cache", {})
        hit = cache.get(build)
        if hit and time.monotonic() - hit[0] < ENGINE_UPDATE_CHECK_SECONDS and hit[1]:
            return hit[1]
        async with self._session_factory() as session:
            release = await llama_builds.fetch_release_by_tag(session, build)
        cache[build] = (time.monotonic(), release)
        return release

    async def update_engine(self, build: str = "") -> Job:
        """Download the newest numbered build of the same kind of engine and switch to it. Only ever called by the Update button.
        `build` ("b11946") asks for that exact build instead (the one the main device's settings were made for), with the checksums from that release's own list."""
        if build:
            kind = str((self._cfg().get("engine") or {}).get("kind") or "")
            if not kind or not self.engine_exe():
                raise LocalModelError(400, "No engine to update · This device has no engine to update.")
            if build == LLAMA_CPP_BUILD and kind in engine_files_table():
                return self.download_engine(kind)             # the pinned build: its files and checksums are listed in this program, no GitHub list needed
            release = llama_builds.release_for(await self._releases(), build) or await self._release_by_tag(build)       # (a build older than the newest 30 releases is asked for by its tag)
            failed = LocalModelError(502, ENGINE_GET_FAILED.format(build=build))
            if not release:
                raise failed
            try:
                kind, files = await self._release_files(release, kind)
            except llama_builds.BuildError as e:
                logging.getLogger("local_models").warning("Engine %s for %s: %s", build, kind, e)
                raise failed
            return self.download_engine(kind, build=str(release["tag_name"]), files=files)
        info = await self.engine_update_info()
        if not info.get("available"):
            raise LocalModelError(400, info.get("reason") or "You already have the newest version.")
        return self.download_engine(info["kind"], build=info["build"], files=info["files"])

    def download_model(self, model_id: str) -> Job:
        spec = CATALOG_BY_ID.get(model_id)
        if not spec:
            raise LocalModelError(404, "Unknown model")
        folder = self._need_folder()
        self.set_skipped(False)                       # downloading anything ends "Skip local installation"
        d = folder / "models" / model_id
        total = model_total_bytes(spec["files"])
        live = self.jobs.get(f"model:{model_id}")
        if live and live.state == "running":
            return live
        have = sum(f["size"] for f in spec["files"] if file_state(d / f["file"], f["size"], f["sha256"]) == "ok")     # files already here (kept) are not downloaded again, so their room is not asked for again
        self._check_space(total - have + 256 * 1024 * 1024)
        if model_id in self._removed():
            self._update(removed=[x for x in self._removed() if x != model_id] or None)
        files = [{"url": file_url(spec, f), "dest": str(d / f["file"]),
                  "size": f["size"], "sha256": f["sha256"]} for f in spec["files"]]
        job = Job(f"model:{model_id}", spec["name"], files, total=total)
        return self._start_job(job)

    def model_file(self, model_id: str) -> Optional[Path]:
        """The model file of a catalog model when it is in the models folder at its pinned size (or vouched for), whether or not the model is in the Local device list and whether or
        not its companion (vision) file is there. The Benchmarks tab needs only this file."""
        spec = CATALOG_BY_ID.get(model_id)
        d = self._model_dir(model_id) if spec else None
        if not spec or not d:
            return None
        main = next(f for f in spec["files"] if f["role"] == "model")
        return d / main["file"] if file_state(d / main["file"], main["size"], main["sha256"]) != "none" else None

    def download_model_file(self, model_id: str) -> Job:
        """Download only the model file of a catalog model (not its vision file) and leave the Local device list alone. A file already here is checked, not fetched again."""
        spec = CATALOG_BY_ID.get(model_id)
        if not spec:
            raise LocalModelError(404, "Unknown model")
        folder = self._need_folder()
        d = folder / "models" / model_id
        main = next(f for f in spec["files"] if f["role"] == "model")
        live = self.jobs.get(f"model:{model_id}")
        if live and live.state == "running":
            return live
        have = main["size"] if file_state(d / main["file"], main["size"], main["sha256"]) == "ok" else 0
        self._check_space(main["size"] - have + 256 * 1024 * 1024)
        files = [{"url": file_url(spec, main), "dest": str(d / main["file"]), "size": main["size"], "sha256": main["sha256"]}]
        return self._start_job(Job(f"model:{model_id}", spec["name"], files, total=main["size"]))

    async def cancel(self, key: str) -> None:
        self._set_paused(key, None)
        job = self.jobs.get(key)
        if job and job.task and job.state == "running":
            job.cancel_asked = True
            job.task.cancel()
            await asyncio.gather(job.task, return_exceptions=True)
        self.jobs.pop(key, None)

    # ---- servers -----------------------------------------------------------------------
    def skyrim_peak_mb(self) -> Optional[int]:
        v = skyrim_peak.figure(self._load_cfg())[0]
        return int(v) if self.HAS_GAME and v else None

    def engine_build_of(self, exe) -> int:
        """The build number of the engine at `exe`: the saved one for the engine MultiProxy downloaded, else what its own `--version` says (0 when it can't tell)."""
        if self._is_downloaded(exe):
            return self.engine_build_number()
        key = str(exe)
        if key not in self._build_of:
            n = 0
            try:
                r = hidden_process.run([key, "--version"], capture_output=True, text=True, timeout=20, cwd=str(Path(key).parent))
                m = re.search(r"build\s+(\d+)", (r.stdout or "") + (r.stderr or ""))
                n = int(m.group(1)) if m else 0
            except Exception:
                n = 0
            self._build_of[key] = n
        return self._build_of[key]

    def engine_build_label(self, exe=None) -> str:
        """The build the settings are checked against: the engine in use (`b11361`), or the pinned build when none is installed yet."""
        n = self.engine_build_of(exe) if exe else self.engine_build_number()
        return f"b{n}" if n else LLAMA_CPP_BUILD

    def _is_downloaded(self, exe) -> bool:
        """Is `exe` the engine in MultiProxy's own engine folder: downloaded and checked by it (or copied from a device that did)? A llama-server the player named is not."""
        d = self.engine_dir()
        try:
            return bool(d and Path(exe).resolve().is_relative_to(d.resolve()))
        except (OSError, ValueError):
            return False

    def _spelling_known(self, exe) -> bool:
        """Does this engine get all the player's settings? From `SPELLING_SINCE_BUILD`: one MultiProxy downloaded, however new (a start it refuses falls back, `_launch`);
        any other only up to the pinned build. Everything else gets the three settings every build takes."""
        n = self.engine_build_of(exe)
        return n >= SPELLING_SINCE_BUILD and (n <= int(LLAMA_CPP_BUILD.lstrip("b")) or self._is_downloaded(exe))

    def _newer_download(self, exe) -> bool:
        """A downloaded engine newer than the pin: its flag spelling has not been checked by us."""
        return self._is_downloaded(exe) and self.engine_build_number() > int(LLAMA_CPP_BUILD.lstrip("b"))

    def _asks_more(self, model_id: str, skip_extras: bool = False) -> bool:
        """Do the saved settings put anything in the command beyond what every engine takes?"""
        settings, override = self.engine_settings.effective(self.device_id, model_id)
        gpu_engine = (self._cfg().get("engine") or {}).get("kind", "") != "cpu"
        full, basic = (local_engine_flags.build_chat_command("llama-server", "model", None, 0, model_id, settings, override, gpu_engine=gpu_engine, fit_target_mb=0,
                                                             skip_extras=skip_extras, spelling_known=known, log_level=CHAT_LOG_LEVEL).cmd for known in (True, False))
        return full != basic

    def _settings_as_run(self, model_id: str, exe, skip_extras: bool = False, basic: bool = False) -> tuple:
        """(settings, override) as a start really uses them: the saved ones, or, on the basic command (`basic`, or an engine that only gets that), what that command runs."""
        settings, override = self.engine_settings.effective(self.device_id, model_id)
        if exe and (basic or not self._spelling_known(exe)) and self._asks_more(model_id, skip_extras):
            settings = dict(settings, layers="all", fitTargetMb="auto", flashAttn="auto", cacheType="f16", loadMode="off", extraArgs=[], preset="basic")
        return settings, override

    def engine_note(self, model_id: str) -> str:
        """The warning line beside a model about its engine ("" when there is nothing to say)."""
        srv = self.servers.get(model_id)
        if srv and srv.state == "running" and srv.basic_note:
            return srv.basic_note
        return self.engine_notes.get(model_id, "")

    # ---- our own other engines on the card ------------------------------------------------
    def on_card(self, skip_model_id: str = "") -> list:
        """The chat engines running on a graphics card, as `others_on_card` takes them; `skip_model_id` (the one being started or restarted) is left out."""
        out = []
        for mid, srv in list(self.servers.items()):
            if mid == skip_model_id or srv.proc is None or srv.proc.returncode is not None:
                continue
            out.append({"name": mid, "pid": srv.proc.pid, "loading": srv.state == "starting", "card": (self._choice_for(mid) or {}).get("id"),
                        "estimate": lambda mid=mid, srv=srv: self._chat_estimate_mb(mid, srv)})
        return out

    def _chat_estimate_mb(self, model_id: str, srv: "Server") -> int:
        """Used only when a running chat engine's memory can't be read: the program's own estimate, at the layers its start put on the card when that is known."""
        model = next((m for m in self.installed() if m.id == model_id), None)
        if model is None:
            return 0
        settings, override = self.engine_settings.effective(self.device_id, model_id)
        on = ((srv.started or {}).get("layers") or {}).get("onCard")
        if isinstance(on, int):
            if on <= 0:
                return 0
            settings = dict(settings, layers=on)
        elif settings.get("layers") == "none":
            return 0
        import local_engine_memory as lem
        est = lem.estimate_memory(model.path, model.mmproj, settings, override)
        if est.total_mb is not None:
            return int(est.total_mb)
        try:
            return int(os.stat(str(model.path)).st_size / (1024 * 1024))
        except OSError:
            return 0

    def _engines_beside(self, model_id: str) -> list:
        found = self.on_card(model_id)
        for provider in self.neighbours:
            try:
                found += provider()
            except Exception:
                self.log.warning("Couldn't ask one of MultiProxy's other engines whether it is on the graphics card")
        seen, out = set(), []
        for e in found:
            if e.get("pid") and e["pid"] not in seen:              # one program is counted once
                seen.add(e["pid"])
                out.append(e)
        return out

    def others_on_card(self, model_id: str, settings: Optional[dict] = None) -> Optional[dict]:
        """What our OWN other engines hold on the card `model_id` would start on -> {"mb", "cardMb", "measuredMb", "estimatedMb"}, or None when nothing is to be added.

        Only where the llama.cpp engine is known not to see other programs in its "free" memory: Windows with an NVIDIA card (CUDA and Vulkan; TECHNICAL.md). Linux, AMD
        and Intel are left alone, where adding could count the same memory twice. Only when graphics card layers is Automatic (nothing else uses the number). With several
        NVIDIA cards, only when the model is kept on one that can be told apart: otherwise one number would apply to every card. Each engine is measured (Windows' per-program
        counter); an estimate stands in only for one that can't be read, and the higher of the two for one still loading. Blocking."""
        if settings is None:
            settings = self.engine_settings.effective(self.device_id, model_id)[0]
        if settings.get("layers") != "auto" or not _platform().startswith("win") or (self._cfg().get("engine") or {}).get("kind", "") == "cpu":
            return None
        try:
            engines = self._engines_beside(model_id)
            if not engines:
                return None
            choice = self._choice_for(model_id)
            card = self._chosen_card(model_id) if choice else None
            if card is not None:
                gpu = _with_luid(GpuInfo(card.name, card.memory_mb, card.vendor))
            else:
                if not self._gpu_read:
                    self._gpu, self._gpu_read = self._gpu_detector(), True
                gpu = self._gpu
            if gpu is None or gpu.vendor != "nvidia" or not gpu.memory_mb:
                return None
            several = len([c for c in self._cards_fn() if c.vendor == "nvidia"]) > 1
            if several and (card is None or gpu.luid is None):
                return None
            held = self._engine_memory([e["pid"] for e in engines], gpu.luid)
            measured = estimated = 0
            for e in engines:
                got = None if held is None else held.get(e["pid"])
                if got is not None and not e.get("loading"):
                    measured += int(got)
                    continue
                if got is None and several and e.get("card") != card.id:      # unreadable, and not known to be on this card
                    continue
                guess = int(e["estimate"]())
                if got is not None and (int(got) >= guess or (several and e.get("card") != card.id)):
                    measured += int(got)
                else:
                    estimated += guess
        except Exception:
            self.log.warning("Couldn't work out what MultiProxy's other engines hold on the graphics card")
            return None
        total = measured + estimated
        return {"mb": total, "cardMb": int(gpu.memory_mb), "measuredMb": measured, "estimatedMb": estimated} if total > 0 else None

    def launch_plan(self, exe: Path, model: Installed, port: int, gpu_engine: bool) -> "local_engine_flags.LaunchPlan":
        settings, override = self.engine_settings.effective(self.device_id, model.id)
        srv = self.servers.get(model.id)
        others = srv.others if srv is not None and srv.state == "starting" else self.others_on_card(model.id, settings)      # a start reads it once (_launch)
        fit, _ = local_engine_settings.resolve_fit_target_mb(settings, has_game=self.HAS_GAME, skyrim_peak_mb=self.skyrim_peak_mb(),
                                                            card_mb=self._gpu.memory_mb if self._gpu else None, others=others)
        return local_engine_flags.build_chat_command(
            exe, model.path, model.mmproj, port, model.id, settings, override, gpu_engine=gpu_engine, fit_target_mb=fit,
            skip_extras=model.id in self._skip_extras, spelling_known=model.id not in self._basic and self._spelling_known(exe), log_level=CHAT_LOG_LEVEL,
            fully_on_card=local_engine_flags.load_mode_of(settings, override) == "auto" and self.fully_on_card(model, settings, override, gpu_engine))

    def setup_of(self, model_id: str, exe=None, skip_extras: bool = False, basic: bool = False) -> tuple:
        """(fingerprint, plain words) of the setup `model_id` runs under: what a start would use right now (`_settings_as_run`)."""
        exe = exe or self.engine_exe()
        settings, override = self._settings_as_run(model_id, exe, skip_extras, basic)
        build = self.engine_build_label(exe)
        if exe and not basic and self._newer_download(exe) and self._asks_more(model_id, skip_extras):
            build += "+settings"          # until 2026-12-07 these ran the basic command but were saved under this build and these settings: don't average the two
        return local_engine_settings.setup_fingerprint(settings, override, build, skip_extras), local_engine_settings.setup_words(settings, override)

    def setup_facts_of(self, model, exe=None, basic: bool = False) -> dict:
        """The setup a start uses, as readable facts for the Speeds history (numbers and names only): the loaded context size, requests at a time, layers, flash attention, cache type, the
        preset's name, and the quantisation name read from the model file's name (None when it has none)."""
        try:
            settings, override = self._settings_as_run(model.id, exe, basic=basic)
            ov = local_engine_settings.normalise_override(override)
            ctx = ov.get("ctx") or settings.get("ctx") or local_engine_settings.DEFAULT_CTX
            par = ov.get("parallel") or settings.get("parallel") or local_engine_settings.DEFAULT_PARALLEL
            import re as _re
            q = _re.search(r"(?i)(?<![A-Za-z0-9])((?:IQ|Q)\d(?:_[A-Z0-9]+)*|F16|BF16|F32)(?![A-Za-z0-9])", Path(str(model.path)).name)
            return {"ctx": int(ctx), "parallel": int(par), "layers": settings.get("layers"), "flashAttn": settings.get("flashAttn"), "cacheType": settings.get("cacheType"),
                    "preset": settings.get("preset"), "quant": q.group(1).upper() if q else None}
        except Exception:
            return {}

    def facts_of_server(self, model_id: str) -> dict:
        """The readable setup of the engine now serving `model_id` ({} for a model this program did not start)."""
        srv = self.servers.get((model_id or "").lower()) or self.servers.get(model_id or "")
        return dict(getattr(srv, "setup_facts", None) or {}) if srv is not None else {}

    def current_setup(self, model_id: str) -> tuple:
        """The setup the model's speed is being measured under: the running engine's own (a save only counts after a restart), else what the next start would use."""
        srv = self.servers.get(model_id)
        if srv and srv.state in ("starting", "running") and srv.setup_fp:
            return srv.setup_fp, srv.setup_text
        try:
            return self.setup_of(model_id)
        except Exception:
            return "", ""

    def warming(self, model_id: str) -> bool:
        """True while a model this program started (or restarted) has not finished a reply since: starting, or running with no reply yet. Its first reply can be slow
        (loading, warming up), so Quick Test says to wait rather than restart. False for a model this program did not start, a stopped one, and once it has answered."""
        srv = self.servers.get((model_id or "").lower()) or self.servers.get(model_id or "")
        return bool(srv is not None and srv.setup_fp and srv.state in ("starting", "running") and srv.served == 0)

    def note_request(self, model_id: str, success: bool) -> dict:
        """What the Speeds history saves beside a local reply: the setup it ran under and whether it was the first reply since the engine started (`cold`: slow for
        reasons that have nothing to do with the setup, so it is never averaged). `{}` for a model this program did not start."""
        srv = self.servers.get((model_id or "").lower()) or self.servers.get(model_id or "")
        if srv is None or not srv.setup_fp:
            return {}
        cold = 1 if srv.served == 0 else 0
        if success:
            srv.served += 1
        return {"setup_fp": srv.setup_fp, "cold": cold}

    def _started_info(self, model: Installed, exe: Path, cmd: list, s: "Server") -> dict:
        """What a start really did, for the screens: the command, the engine build, the settings it ran under, and how many layers are on the card when that is
        known: exactly when the layers are All / None / a number, from the engine's own dry run (the same fit it runs at start) when they are Automatic. Never guessed."""
        info = {"command": [str(c) for c in cmd], "engineBuild": self.engine_build_label(exe), "setup": s.setup_fp, "setupWords": s.setup_text,
                "startedAt": time.time(), "layers": {"mode": "unknown", "onCard": None, "total": None}}
        try:
            settings, override = self._settings_as_run(model.id, exe, basic=model.id in self._basic)
            import gguf_header
            facts = gguf_header.read_model_facts(model.path)
            total = facts.offload_layers if facts else None
            mode = settings.get("layers", "all")
            kind = (self._cfg().get("engine") or {}).get("kind", "")
            if kind == "cpu":
                info["layers"] = {"mode": "none", "onCard": 0, "total": total}
            elif mode == "all":
                info["layers"] = {"mode": "all", "onCard": total, "total": total}
            elif mode == "none":
                info["layers"] = {"mode": "none", "onCard": 0, "total": total}
            elif isinstance(mode, int):
                info["layers"] = {"mode": "number", "onCard": min(mode, total) if total else mode, "total": total}
            elif mode == "auto" and self._command_builder == self._default_command:
                import local_engine_memory as lem
                fit, _ = local_engine_settings.resolve_fit_target_mb(settings, has_game=self.HAS_GAME, skyrim_peak_mb=self.skyrim_peak_mb(), card_mb=self._gpu.memory_mb if self._gpu else None,
                                                                    others=s.others)
                got = lem.check_with_engine(exe, model.path, settings, override, fit)
                info["layers"] = {"mode": "auto", "onCard": got.get("layersOnCard") if got else None, "total": total}
        except Exception:
            pass
        lay = info["layers"]
        info["onCardPercent"] = round(100 * lay["onCard"] / lay["total"]) if lay.get("onCard") is not None and lay.get("total") else None
        return info

    def _say_others(self, model: Installed, others: dict, cmd: list) -> None:
        how = ("measured" if not others["estimatedMb"] else "estimated" if not others["measuredMb"]
               else f"{others['measuredMb']:,} MB measured, {others['estimatedMb']:,} MB estimated")
        if "--fit-target" in cmd:
            self.log.info(f"Local model {model.model_name}: MultiProxy's other engines hold {others['mb']:,} MB of graphics memory ({how}). "
                          f"Memory to keep free for this start: {int(cmd[cmd.index('--fit-target') + 1]):,} MB.")

    def _default_command(self, exe: Path, model: Installed, port: int, gpu_engine: bool) -> list:
        return self.launch_plan(exe, model, port, gpu_engine).cmd

    def _revalidate_settings(self, exe: Path) -> None:
        """When the engine's build is not the one the saved settings were checked against, check them again (extra flags the new build no longer takes are
        dropped, anything else invalid goes back to its default) and keep the list of what was reset for the screen."""
        rec = self.engine_settings.get(self.device_id)
        build = self.engine_build_label(exe)
        if not rec.saved or rec.build == build:
            return
        known = None
        try:
            r = hidden_process.run([str(exe), "--help"], capture_output=True, text=True, timeout=30, cwd=str(Path(exe).parent))
            known = local_engine_flags.flags_in_help((r.stdout or "") + "\n" + (r.stderr or "")) or None
        except Exception:
            known = None
        rec = self.engine_settings.revalidate(self.device_id, build, known)
        if rec.reset:
            self.log.warning(f"Local model settings were checked against engine {build}: {len(rec.reset)} setting(s) went back to their defaults")

    def _server(self, model_id: str) -> Server:
        return self.servers.setdefault(model_id, Server(model_id))

    def guard_note(self, model_id: str, state: Optional[str] = None) -> str:
        """The one line for a model the graphics memory guard stopped ("" when it didn't, or the model has been started again since)."""
        stop = self.guard_stops.get(model_id)
        if not stop or (state or self.state_of(model_id)[0]) != "stopped":
            return ""
        return gpu_guard.notice(stop["name"], model_id in self.guard_repeat, stop.get("noRoom"), stop.get("game"))

    def guard_wait(self, model_id: str, state: Optional[str] = None) -> str:
        """The second line under the guard's note: that the model starts again by itself, or (after repeated stops) that it waits for the player's Start."""
        if not self.guard_note(model_id, state):
            return ""
        if model_id in self.guard_repeat:
            return gpu_guard.WORDS["repeat"]
        return gpu_guard.WORDS["noRoomWait" if self.guard_stops[model_id].get("noRoom") else "wait"]

    def state_of(self, model_id: str) -> tuple[str, str]:
        s = self.servers.get(model_id)
        return (s.state, s.message) if s else ("stopped", "")

    def _record_pids(self) -> None:
        pids = {s.model_id: s.proc.pid for s in self.servers.values() if s.proc and s.proc.returncode is None}
        try:
            if pids:
                Path(self.pids_file).write_text(json.dumps(pids), encoding="utf-8")
            else:
                Path(self.pids_file).unlink(missing_ok=True)
        except OSError:
            pass

    def cleanup_leftovers(self) -> int:
        """Crash-safe cleanup: a previous run that died without stopping its models left their PIDs
        in the pids file. Kill any that are STILL a llama-server. Returns how many were killed."""
        try:
            recorded = json.loads(Path(self.pids_file).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return 0
        killed = 0
        for pid in (recorded.values() if isinstance(recorded, dict) else []):
            if isinstance(pid, int) and _pid_is_llama_server(pid):
                kill_tree_sync(pid)
                killed += 1
                self.log.info(f"Stopped a leftover local model engine from a previous run (process ID {pid})")
        try:
            Path(self.pids_file).unlink(missing_ok=True)
        except OSError:
            pass
        return killed

    async def start(self, model_id: str, skip_extras: bool = False, by_player: bool = False, check_room: bool = True) -> Server:
        """Start one model's llama-server and wait until it's ready (or has honestly failed). `skip_extras` leaves the player's own extra flags out of this one start.
        `by_player`: the player's own Start (or Restart) button, which ends a Shut down they gave it and remembers the model as started; any other start of a model they
        shut down starts nothing, and (`check_room`) one with no room in graphics memory waits for room instead of loading."""
        s = self._server(model_id)
        if by_player:
            if s.state not in ("starting", "running") and self.fit_gate is not None and await self.fit_gate(model_id):
                name = next((m.name for m in self.installed() if m.id == model_id), model_id)
                self.log.warning(f"{name} was not started: it does not fit in the memory that is free")
                self._note_overload([name], refused=True)
                s.state, s.message = "stopped", ""
                s.ready.set()
                return s
            if self.held_after_overload():
                self._update(held_after_overload=None)
            self._keep_off(model_id, False)
            self.mark_started(model_id)
        elif (model_id in self.kept_off() or self.held_after_overload() or self.hold_now) and s.state not in ("starting", "running"):
            s.ready.set()
            return s                                 # stays stopped: a request gets the stopped 503 (ensure_ready), so a route's backup takes over
        self.guard_stops.pop(model_id, None)       # the player (or MultiProxy starting up) is starting it: the guard's "stopped to protect Skyrim" note is over
        if skip_extras and s.state not in ("starting", "running"):
            self._skip_extras.add(model_id)
        if s.state in ("starting", "running"):
            return s
        if not by_player and check_room and self.room_gate is not None and await self.room_gate(model_id):
            s.state, s.message = "stopped", ""
            s.ready.set()
            return s
        if self.start_gate is not None:
            refused = await self.start_gate()
            if refused:
                s.state, s.message = "failed", refused
                s.ready.set()
                return s
        model = next((m for m in self.installed() if m.id == model_id), None)
        if not model:
            s.state, s.message = "failed", "Model file missing · The model file is missing. Download it again."
            s.ready.set()
            return s
        exe = self.engine_exe()
        if not exe:
            return await self._start_after_engine(s, model)
        s.state, s.message, s.stopping = "starting", "", False
        s.ready = asyncio.Event()
        s.task = asyncio.create_task(self._launch(s, model, exe))
        return s

    async def default_engine_kind(self) -> str:
        """The engine build recommended for this device (what the Download button pre-picks)."""
        return engine_options(await self.gpu())[0]["kind"]

    async def _start_after_engine(self, s: Server, model: Installed) -> Server:
        """Loading a model is the same as installing it: when the engine isn't here yet, get it first (one time), then load the model,
        as one action. A reason the engine can't be fetched (no folder chosen, not enough room, an unsupported system) ends up on the
        model's own row."""
        try:
            job = self.download_engine(await self.default_engine_kind())
        except LocalModelError as e:
            s.state, s.message = "failed", e.message
            s.ready.set()
            return s
        s.state, s.message, s.stopping, s.engine_wait = "starting", "", False, True
        s.ready = asyncio.Event()
        s.task = asyncio.create_task(self._launch_after_engine(s, model, job))
        self.log.info(f"Getting the llama.cpp engine first (one time) so {model.model_name} can load")
        return s

    async def _launch_after_engine(self, s: Server, model: Installed, job: Job) -> None:
        if job.task:
            await asyncio.gather(job.task, return_exceptions=True)
        s.engine_wait = False
        exe = self.engine_exe()
        if s.stopping:
            s.ready.set()
            return
        if job.state != "done" or not exe:
            msg = job.error or "Software download incomplete · The software download didn't finish."
            # this message sits beside a model's Try again button, not a Download button
            s.state, s.message = "failed", ENGINE_FAILED_OFFLINE if msg == DOWNLOAD_INTERRUPTED else msg.replace("Press **Download** to", "Press **Try again** to").replace("Press **Download** to try again", "Press **Try again**")
            self.log.error(f"Local model {model.model_name} couldn't load: the engine download failed ({msg})")
            s.ready.set()
            return
        await self._launch(s, model, exe)

    async def _verify_catalog_files(self, model: Installed) -> str:
        """A model MultiProxy downloaded is started only when its files really are the ones it promised (checksum, noted after the first check so a big file isn't
        hashed on every start). A file that is the right size but the wrong bytes is removed. "" when all is well. A model the player pointed at by its own path has no
        promised checksum and is left alone."""
        spec = CATALOG_BY_ID.get(model.id)
        if not spec or model.custom:
            return ""
        for f in spec["files"]:
            p = model.path.parent / f["file"]
            if p.exists() and not await asyncio.to_thread(verify_file, p, f["size"], f["sha256"]):
                p.unlink(missing_ok=True)
                _verified_note(p).unlink(missing_ok=True)
                self.log.warning(f"{p.name} didn't match its checksum and was removed")
                return FAILED_SAFETY.format(name=p.name)
        return ""

    async def _launch(self, s: Server, model: Installed, exe: Path, left_out: Optional[str] = None) -> None:
        """`left_out`: this is the second try after a newer engine wouldn't take the settings: the basic command, and the flag it named ("" for none)."""
        basic = left_out is not None
        async with self._start_lock:
            s.basic_note = ""
            if s.stopping:
                return
            bad = await self._verify_catalog_files(model)
            if bad:
                s.state, s.message = "failed", bad
                s.ready.set()
                return
            kind = (self._cfg().get("engine") or {}).get("kind", "")
            s.port = _free_port()
            folder = self.folder
            logs = (folder / "logs") if folder else Path(self.pids_file).parent
            logs.mkdir(parents=True, exist_ok=True)
            s.log_path = logs / f"llama-server-{model.id}.log"
            if self._command_builder == self._default_command:
                await asyncio.to_thread(self._revalidate_settings, exe)
            # read once per start, off the event loop: the command and the "layers on the card" dry run use the same figure
            s.others = await asyncio.to_thread(self.others_on_card, model.id) if self._command_builder == self._default_command else None
            if basic:
                self._basic.add(model.id)             # read by launch_plan and _started_info, until this start has been described
            else:
                self._basic.discard(model.id)
            cmd = self._command_builder(exe, model, s.port, kind != "cpu")
            if s.others:
                self._say_others(model, s.others, cmd)
            skipped = model.id in self._skip_extras
            self._skip_extras.discard(model.id)
            s.used_extras = bool(self._settings_as_run(model.id, exe, skipped, basic)[0].get("extraArgs")) and not skipped
            s.setup_fp, s.setup_text = self.setup_of(model.id, exe, skipped, basic)
            s.setup_facts = self.setup_facts_of(model, exe, basic)
            s.served = 0
            plan = gpu_choice.Plan()
            if self._choice_for(model.id):
                try:
                    plan = await asyncio.to_thread(lambda: gpu_choice.plan_for(self._choice_for(model.id), self._cards_fn(), kind, exe, self._devices_fn))
                except Exception:
                    plan = gpu_choice.Plan()
            self.gpu_notes[model.id] = self.gpu_note = plan.note
            self.gpu_cards[model.id] = plan.card.name if plan.card else None
            if plan.note:
                self.log.info(f"Local model {model.model_name}: {plan.note}")
            cmd = list(cmd) + list(plan.args)
            s.cmd = cmd
            flags = 0
            kwargs: dict = {}
            # Every LLAMA_ARG_* variable is removed from the engine's environment: the engine reads them too, so one the player set once in Windows would
            # silently change every setting MultiProxy leaves out.
            if os.name == "nt":
                flags = 0x08000000 | 0x00000200        # no console window | its own process group
                kwargs["creationflags"] = flags
                kwargs["env"] = local_engine_flags.clean_environment(gpu_choice.merge_env(None, plan))
            else:
                kwargs["start_new_session"] = True
                kwargs["env"] = local_engine_flags.clean_environment(
                    gpu_choice.merge_env({**os.environ, "LD_LIBRARY_PATH": f"{exe.parent}:{os.environ.get('LD_LIBRARY_PATH', '')}".rstrip(":")}, plan))
            s.started = await asyncio.to_thread(self._started_info, model, exe, cmd, s)
            self._basic.discard(model.id)
            self.log.info(f"Starting local model {model.model_name} on port {s.port}")
            began = time.time()
            try:
                with open(s.log_path, "wb") as logf:
                    s.proc = await hidden_process.create_subprocess_exec(
                        *cmd, stdout=logf, stderr=asyncio.subprocess.STDOUT, stdin=asyncio.subprocess.DEVNULL,
                        cwd=str(exe.parent), **kwargs)
            except OSError as e:
                s.state, s.message = "failed", f"Model wouldn't start · {e.strerror or e}"
                s.ready.set()
                return
            self._record_pids()
            ready = await self._wait_healthy(s)
            if ready:
                s.state, s.message = "running", ""
                s.loaded_at = time.monotonic()
                if basic:
                    s.basic_note = LEFT_OUT_FLAG.format(flag=left_out) if left_out else LEFT_OUT
                self.log.info(f"Local model {model.model_name} is ready (took {time.time() - began:.0f} s)")
            failed = bool(not ready and not s.stopping and s.state == "failed")
            refused = None
            if failed and not basic and self._newer_download(exe) and self._asks_more(model.id, skipped):
                refused = refused_settings(self._log_tail(s), s.proc.returncode, cmd)
            if refused is not None:
                self.log.warning(f"Engine {self.engine_build_label(exe)} wouldn't start {model.model_name} with the saved settings; starting it with basic settings only. It said: {s.message}")
                s.state, s.message = "starting", ""
            retry_on_vulkan = bool(failed and refused is None and kind in FAST_KINDS)
            if not retry_on_vulkan and refused is None:
                s.ready.set()
        if refused is not None:
            await self._launch(s, model, exe, left_out=refused)
            return
        if retry_on_vulkan:
            await self._fall_back_to_vulkan(s, model, kind)
            return
        if ready:
            code = await s.proc.wait()
            if not s.stopping:
                s.state, s.message = "failed", explain_failure(self._log_tail(s), code)
                self.log.error(f"Local model {model.model_name} stopped on its own: {s.message}")
                self._record_pids()

    async def _fall_back_to_vulkan(self, s: Server, model: Installed, kind: str) -> None:
        """A faster build (AMD or Intel) that won't start is replaced by the works-on-anything build of the SAME release, once, and the model is started again.
        The one-line reason is kept in `engine_notes` (shown beside the model); the player can pick the faster build again in Advanced."""
        failed_message = s.message
        build = str((self._cfg().get("engine") or {}).get("build") or LLAMA_CPP_BUILD)
        self.log.warning(f"The {kind} engine ({build}) wouldn't start {model.model_name}; switching to the Vulkan one. It said: {failed_message}")
        try:
            files = None
            if build != LLAMA_CPP_BUILD:
                release = llama_builds.release_for(await self._releases(), build)
                files = llama_builds.files_for(release, "vulkan", self._system_key()) if release else None
                if not files:
                    raise LocalModelError(502, "We couldn't find the version of this download that works on any PC.")
            job = self.download_engine("vulkan", build=build, files=files)
            if job.task:
                await asyncio.gather(job.task, return_exceptions=True)
            exe = self.engine_exe()
            if job.state != "done" or not exe or s.stopping:
                raise LocalModelError(502, job.error or "The version that works on any PC didn't finish downloading.")
        except (LocalModelError, llama_builds.BuildError) as e:
            s.state, s.message = "failed", failed_message
            self.log.error(f"Couldn't switch {model.model_name} to the Vulkan engine: {getattr(e, 'message', e)}")
            s.ready.set()
            return
        self.engine_notes[model.id] = FALLBACK_NOTE
        await self._launch(s, model, exe)

    async def _wait_healthy(self, s: Server) -> bool:
        deadline = time.monotonic() + SERVER_LOAD_TIMEOUT
        url = f"http://127.0.0.1:{s.port}/health"
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session:
            while time.monotonic() < deadline and not s.stopping:
                if s.proc.returncode is not None:
                    s.state, s.message = "failed", explain_failure(self._log_tail(s), s.proc.returncode)
                    self.log.error(f"Local model {s.model_id} failed to start: {s.message}")
                    self._record_pids()
                    return False
                try:
                    async with session.get(url) as r:
                        if r.status == 200:
                            return True
                except (aiohttp.ClientError, asyncio.TimeoutError):
                    pass
                await asyncio.sleep(HEALTH_POLL_SECONDS)
        if not s.stopping:
            s.state, s.message = "failed", "Model timed out loading · The model took too long to load."
            await self._kill(s)
        return False

    def _log_tail(self, s: Server, n: int = 6000) -> str:
        try:
            with open(s.log_path, "rb") as f:
                f.seek(0, os.SEEK_END)
                f.seek(max(0, f.tell() - n))
                return f.read().decode("utf-8", "replace")
        except (OSError, TypeError):
            return ""

    async def _kill(self, s: Server) -> None:
        proc = s.proc
        if proc and proc.returncode is None:
            await asyncio.to_thread(kill_tree_sync, proc.pid)
            try:
                await asyncio.wait_for(proc.wait(), timeout=15)
            except asyncio.TimeoutError:
                pass
        self._record_pids()

    async def restart(self, model_id: str) -> Server:
        """Stop a model and start it again with the settings saved now ("Save and restart this model")."""
        await self.stop(model_id)
        return await self.start(model_id, by_player=True)

    async def restart_running(self) -> list:
        """Restart every model that is running or starting, one after another ("Save and restart running models") -> their ids."""
        ids = [mid for mid, srv in self.servers.items() if srv.state in ("starting", "running")]
        for mid in ids:
            await self.stop(mid)
        for mid in ids:
            await (await self.start(mid, check_room=False)).ready.wait()          # (the player's "restart": these were loaded a moment ago)
        return ids

    def failure_details(self, model_id: str) -> dict:
        """What the "engine did not start" message needs: the plain reason, the engine's own last error lines (in its own words), and whether the player's own
        extra flags were part of that start (so "Start without the extra flags" makes sense)."""
        srv = self.servers.get(model_id)
        if not srv or srv.state != "failed":
            return {"failed": False}
        tail = self._log_tail(srv)
        words = engine_words(tail)
        inst = next((m for m in self.installed() if m.id == model_id), None)
        said = any(_SETTINGS_ERROR.search(w) for w in words)
        return {"failed": True, "id": model_id, "name": inst.name if inst else model_id, "message": srv.message, "engineLines": words,
                "usedExtraFlags": srv.used_extras, "canStartWithoutExtras": srv.used_extras,
                "cameFromExtraFlags": bool(srv.used_extras and said)}      # the engine named a bad setting AND the player's own flags were in that start

    async def stop(self, model_id: str, by_player: bool = False) -> None:
        """Stop one model. `by_player`: the player's Shut down button, remembered so it stays off after a restart (`kept_off`); every other stop is not."""
        if by_player:
            self._keep_off(model_id, True)
            self.mark_started(model_id, False)
            self.guard_stops.pop(model_id, None)          # shut down: nothing is waiting any more
        s = self.servers.get(model_id)
        if not s or s.state == "stopped":
            return
        s.stopping = True
        if s.engine_wait and not any(o.engine_wait and o is not s for o in self.servers.values()):
            await self.cancel("engine")
        await self._kill(s)
        if s.task and not s.task.done():
            await asyncio.gather(s.task, return_exceptions=True)
        s.state, s.message, s.port, s.engine_wait = "stopped", "", None, False
        s.ready.set()
        self.log.info(f"Local model {model_id} stopped")

    async def stop_all(self) -> None:
        """Stop every model at once (not one after another): each stop waits for its engine to really exit, and an engine holding graphics memory can take many
        seconds to go, so one after another a quit took the sum of them."""
        await asyncio.gather(*(self.stop(mid) for mid in list(self.servers)), return_exceptions=True)
        self._record_pids()

    def stop_all_sync(self) -> None:
        """Last-ditch cleanup for interpreter exit, when no event loop is left to await."""
        for s in self.servers.values():
            if s.proc and s.proc.returncode is None:
                kill_tree_sync(s.proc.pid)
        try:
            Path(self.pids_file).unlink(missing_ok=True)
        except OSError:
            pass

    async def start_all(self) -> None:
        """Start the models that were started and not shut down (`started`), one after another so they don't all load at once. Called in the background when the proxy
        starts, so they're warm by the time the game asks. A downloaded model nobody started stays off."""
        self.adopt_started()
        if manual_start.is_on(self._load_cfg()):         # "Start this PC's models myself": they wait for a person's Start
            self.log.info(f"{manual_start.TITLE} is on: no local model is started automatically")
            return
        if not self.engine_exe():
            return
        for m in self.installed():
            if m.id in self.kept_off():
                self.log.info(f"Local model {m.id} stays off: you shut it down")
                continue
            if m.id not in self.started():
                continue
            s = await self.start(m.id)
            await s.ready.wait()

    # ---- the router's entry point --------------------------------------------------------
    async def ensure_ready(self, model: str) -> str:
        """Base URL (`http://127.0.0.1:PORT/v1`) for a `local/<id>` request, waiting for a model
        that's still loading. Raises LocalModelError with an honest reason otherwise."""
        inst = self.find(model)
        if not inst:
            raise LocalModelError(404, f"Model not found · `{model}` isn't one of your local models. Add it in the Local device tab.")
        s = self._server(inst.id)
        by_hand = manual_start.is_on(self._load_cfg())      # "Start this PC's models myself": a request never starts (or fetches the engine for) a stopped model
        if s.state in ("stopped", "failed") and not self.engine_exe() and not by_hand:
            s = await self.start(inst.id)                    # the engine is missing: start fetching it, then wait or answer "still loading" as usual
        if s.state == "stopped" and inst.id in self.guard_stops:
            raise ModelStopped(503, gpu_guard.WORDS["noRoomAnswer" if self.guard_stops[inst.id].get("noRoom") else "answer"])      # at once, the same 503 as any stopped model: a route's backup takes over, SkyrimNet is not left waiting
        if s.state == "stopped" and by_hand:
            raise ModelStopped(503, manual_start.WORDS["refused"])
        if s.state == "stopped":
            raise ModelStopped(503, f"Model stopped · `{inst.model_name}` is stopped. Start it in the Local device tab.")
        if s.state == "failed":
            raise LocalModelError(503, f"Model not running · `{inst.model_name}` isn't running: {s.message}.".replace("..", "."))
        if s.state == "starting":
            try:
                await asyncio.wait_for(s.ready.wait(), timeout=REQUEST_WAIT_TIMEOUT)
            except asyncio.TimeoutError:
                raise LocalModelError(503, f"Model still loading · `{inst.model_name}` is still loading. Try again in a moment.")
            if s.state == "failed":
                raise LocalModelError(503, f"Model not running · `{inst.model_name}` isn't running: {s.message}.".replace("..", "."))
            if s.state != "running":
                raise ModelStopped(503, f"Model stopped · `{inst.model_name}` is stopped.")
        if s.proc and s.proc.returncode is not None:
            s.state, s.message = "failed", explain_failure(self._log_tail(s), s.proc.returncode)
            raise LocalModelError(503, f"Model not running · `{inst.model_name}` isn't running: {s.message}.".replace("..", "."))
        return f"http://127.0.0.1:{s.port}/v1"

    # ---- what the dashboard shows ----------------------------------------------------------
    @property
    def model_server(self) -> bool:
        """This device is set up as a model server (no Skyrim on it)."""
        return bool(self._load_cfg().get("model_server"))

    async def snapshot(self) -> dict:
        gpu = await self.gpu()
        gpus = {spec["id"]: await self.gpu_for(spec["id"]) for spec in CATALOG} if any(self._choice_for(spec["id"]) for spec in CATALOG) else {}
        # Everything below looks at the models folder (a stat per file, the engine folder): on a drive that is not there or does not answer that waits for ever, so it
        # is done on a worker with a time limit and the card gets a plain line instead of an endless "loading" (read_limit.py, 2026-11-20).
        ok, snap = await read_limit.within("local-models-folder", lambda: self._snapshot_from_disk(gpu, gpus))
        if ok:
            return snap
        return self._snapshot_unreadable(gpu, gpus)

    def _snapshot_unreadable(self, gpu, gpus) -> dict:
        """The card without anything read from the models folder, and the line that says why (READ_FAILED_LINE)."""
        ms = self.model_server
        raw_peak, peak_day = skyrim_peak.figure(self._load_cfg())
        peak = int(raw_peak) if raw_peak and not ms else None
        catalog = []
        for spec in CATALOG:
            total = model_total_bytes(spec["files"])
            j = self.jobs.get(f"model:{spec['id']}")
            catalog.append({"id": spec["id"], "name": spec["name"], "blurb": spec["blurb"], "vision": spec["vision"], "sizeBytes": total, "sizeText": fmt_gb(total),
                            "fit": fit_check(total, gpus.get(spec["id"], gpu), reserve_skyrim=not ms, skyrim_peak_mb=peak),
                            "fitWhy": fit_why(total, gpus.get(spec["id"], gpu), peak) if not ms else "",
                            "installed": False, "kept": False, "download": j.to_json() if j else None, "update": False})
        folder = str(self.folder) if self.folder else None
        return {"supported": platform_supported(), "modelServer": ms, "hasGame": self.HAS_GAME, "skyrimPeakMb": peak, "skyrimPeakDay": peak_day if peak else None,
                "folder": folder, "skipped": self.skipped(), "gpu": gpu.to_json() if gpu else None, "gpuNote": self.gpu_note,
                "engine": {"installed": False, "kind": None, "build": None, "pinnedBuild": LLAMA_CPP_BUILD, "removable": False, "diskBytes": 0, "modelsBytes": 0,
                           "options": engine_options(gpu), "download": None},
                "catalog": catalog, "installed": [], "readFailed": READ_FAILED_LINE.format(path=folder or "the models folder")}

    def _snapshot_from_disk(self, gpu, gpus) -> dict:
        ms = self.model_server
        raw_peak, peak_day = skyrim_peak.figure(self._load_cfg())
        peak = int(raw_peak) if raw_peak and not ms else None
        eng_cfg = self._cfg().get("engine") or {}
        exe = self.engine_exe()
        job = self.jobs.get("engine")
        installed = {m.id: m for m in self.installed()}
        kept_ids = {k["id"] for k in self.kept()}
        catalog = []
        for spec in CATALOG:
            total = model_total_bytes(spec["files"])
            j = self.jobs.get(f"model:{spec['id']}")
            catalog.append({
                "id": spec["id"], "name": spec["name"], "blurb": spec["blurb"], "vision": spec["vision"],
                "sizeBytes": total, "sizeText": fmt_gb(total), "fit": fit_check(total, gpus.get(spec["id"], gpu), reserve_skyrim=not ms, skyrim_peak_mb=peak),
                "fitWhy": fit_why(total, gpus.get(spec["id"], gpu), peak) if not ms else "",
                "installed": spec["id"] in installed, "kept": spec["id"] in kept_ids,
                "download": j.to_json() if j else self.paused_json(f"model:{spec['id']}", self._spec_parts(spec), total),
                "update": model_disk_state(self.folder, spec) == "update",
            })
        ready = []
        for m in installed.values():
            state, message = self.state_of(m.id)
            ready.append({"id": m.id, "name": m.name, "vision": m.vision, "modelName": m.model_name,
                          "sizeText": fmt_gb(m.size), "state": state, "message": message, "custom": m.custom,
                          "engineWait": bool(self.servers.get(m.id) and self.servers[m.id].engine_wait),
                          "guardNote": self.guard_note(m.id, state), "guardWait": self.guard_wait(m.id, state),
                          "gpuNote": self.gpu_notes.get(m.id, ""), "engineNote": self.engine_note(m.id), "gpuCard": self.gpu_cards.get(m.id),
                          "started": (self.servers.get(m.id).started if self.servers.get(m.id) and state == "running" else None)})
        return {
            "supported": platform_supported(), "modelServer": ms, "hasGame": self.HAS_GAME, "skyrimPeakMb": peak, "skyrimPeakDay": peak_day if peak else None,
            "folder": str(self.folder) if self.folder else None,
            "skipped": self.skipped(),
            "gpu": gpu.to_json() if gpu else None,
            "gpuNote": self.gpu_note,
            "engine": {
                "installed": bool(exe), "kind": eng_cfg.get("kind") if exe else None,
                "build": eng_cfg.get("build") if exe else None, "pinnedBuild": LLAMA_CPP_BUILD,
                "removable": self.engine_removable(), "diskBytes": self.engine_disk_bytes(), "modelsBytes": self.models_disk_bytes() if exe else 0,
                "usedBy": self.engine_used_by(), "options": engine_options(gpu), "download": job.to_json() if job else self.paused_engine_json(),
            },
            "catalog": catalog,
            "installed": ready,
        }

    def provider_status(self) -> dict:
        """Compact state for the 'Local' provider pill / Quick Test list."""
        rows, running, idle = [], 0, []
        for m in self.installed():
            state, _ = self.state_of(m.id)
            if state == "running":
                running += 1
            elif state != "starting":
                idle.append(m.model_name)          # (downloaded, not running: Quick Test's lists leave it out, `chatModels`)
            rows.append([m.model_name, m.name, "Sees pictures" if m.vision else ""])
        if not rows:
            return {"state": "off", "status": "Nothing downloaded yet", "models": [], "testable": False}
        if running:
            return {"state": "ok", "status": f"{running} running", "models": rows, "testable": True, "idle": idle}
        return {"state": "warn", "status": "Downloaded, not running", "models": rows, "testable": False, "idle": idle}


def pick_folder_dialog(title: str = "Choose where to save local models") -> Optional[str]:
    """A real native folder picker, kept in front of every window so it can't open out of sight.
    Runs on the proxy's own device (the dashboard is local). Blocking -- call via asyncio.to_thread."""
    try:
        import tkinter
        from tkinter import filedialog
    except ImportError:
        return None
    try:
        root = tkinter.Tk()
    except Exception:       # no screen (a server with no desktop)
        return None
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        root.focus_force()
        chosen = filedialog.askdirectory(title=title, parent=root)
    finally:
        root.destroy()
    return chosen or None


def pick_file_dialog(title: str = "Choose a model file", filetypes: Optional[list] = None) -> Optional[str]:
    try:
        import tkinter
        from tkinter import filedialog
    except ImportError:
        return None
    try:
        root = tkinter.Tk()
    except Exception:
        return None
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        root.focus_force()
        chosen = filedialog.askopenfilename(title=title, parent=root, filetypes=filetypes or [("Model files", "*.gguf"), ("All files", "*.*")])
    finally:
        root.destroy()
    return chosen or None


def save_file_dialog(title: str, default_name: str, filetypes: Optional[list] = None, extension: str = "") -> Optional[str]:
    """A native Save dialog kept in front of every window, like the pickers above. The player always chooses where; None when they close it."""
    try:
        import tkinter
        from tkinter import filedialog
    except ImportError:
        return None
    try:
        root = tkinter.Tk()
    except Exception:
        return None
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        root.focus_force()
        chosen = filedialog.asksaveasfilename(title=title, parent=root, initialfile=default_name, defaultextension=extension, filetypes=filetypes or [("All files", "*.*")])
    finally:
        root.destroy()
    return chosen or None
