"""The "does it work on my card" check kit (tools/card-check.py, card-check.bat, card-check-table.py, the --card-check option of linux-check.sh).

Stand-ins only: canned answers for the card lookups (AMD, Intel Arc, Intel integrated, NVIDIA), local files for the downloads. The real run on this PC is in the handoff."""
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def load(name, fname):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / fname)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


cc = load("card_check", "card-check.py")
table = load("card_check_table", "card-check-table.py")
builder = load("card_check_builder", "build-card-check-data.py")
DATA = cc.load_data()


# ---- the downloads list cannot drift from MultiProxy's own tables --------------------------------------------------------------------------------------
def test_the_data_file_is_what_multiproxys_tables_say_now():
    assert json.loads((ROOT / "tools" / "card-check-data.json").read_text(encoding="utf-8")) == json.loads(json.dumps(builder.build())), "run: py tools/build-card-check-data.py"


def test_every_pinned_file_has_a_size_a_checksum_and_an_https_address():
    seen = []

    def walk(o):
        if isinstance(o, dict):
            if {"name", "url", "size", "sha256"} <= set(o):
                seen.append(o)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(DATA)
    assert len(seen) > 20
    for f in seen:
        assert f["url"].startswith("https://") and re.fullmatch(r"[0-9a-f]{64}", f["sha256"]) and f["size"] > 1000, f["name"]


# ---- what MultiProxy would choose: the kit's mirror against the real functions -------------------------------------------------------------------------
CARDS = [None,
         {"vendor": "nvidia", "name": "RTX 5090", "driver": "621.14", "cuda": (13, 5)}, {"vendor": "nvidia", "name": "RTX 3060", "driver": "552.22", "cuda": (12, 4)},
         {"vendor": "nvidia", "name": "GTX 1650", "driver": "528.49", "cuda": (12, 0)}, {"vendor": "nvidia", "name": "GTX 970", "driver": "471.11", "cuda": (11, 4)},
         {"vendor": "amd", "name": "AMD Radeon RX 7800 XT", "driver": "31.0.24027.1012"}, {"vendor": "intel", "name": "Intel Arc A770", "driver": "31.0.101.5333"}]


@pytest.mark.parametrize("system", ["windows", "linux"])
@pytest.mark.parametrize("card", CARDS)
def test_the_voice_build_choice_matches_multiproxys_own(card, system):
    import voice_engine as ve
    from local_models import GpuInfo
    gpu = GpuInfo(card["name"], 16384, card["vendor"]) if card else None
    drv = float(card["driver"]) if card and card["vendor"] == "nvidia" else None
    real, _ = ve.choose_build(ve.Hardware(system=system, gpu=gpu, driver=drv, cuda_missing=[] if system == "linux" else None), "x")
    mine, _why = cc.choose_voice_build(system, dict(card, memory_mb=16384) if card else None, DATA["rules"])
    assert mine == real


@pytest.mark.parametrize("system", ["windows", "linux"])
@pytest.mark.parametrize("card", CARDS)
def test_the_chat_engine_choice_matches_multiproxys_own(card, system, monkeypatch):
    import local_models as lm
    monkeypatch.setattr(lm, "_platform", lambda: "win32" if system == "windows" else "linux")
    gpu = lm.GpuInfo(card["name"], 16384, card["vendor"], cuda=card.get("cuda")) if card else None
    real = next((o["kind"] for o in lm.engine_options(gpu) if o["recommended"]), None)
    mine = cc.choose_llama_kind(system, card, DATA["rules"], list(DATA["llama"][system]))
    assert mine == real


# ---- finding the card (canned answers; no real card is needed) ---------------------------------------------------------------------------------------
PS_CARDS = json.dumps([{"Name": "AMD Radeon RX 7800 XT", "DriverVersion": "31.0.24027.1012", "PNPDeviceID": "PCI\\VEN_1002&DEV_747E"},
                       {"Name": "Intel(R) Arc(TM) A770 Graphics", "DriverVersion": "31.0.101.5333", "PNPDeviceID": "PCI\\VEN_8086&DEV_56A0"},
                       {"Name": "Intel(R) UHD Graphics 770", "DriverVersion": "31.0.101.4502", "PNPDeviceID": "PCI\\VEN_8086&DEV_4680"}])
PS_MEM = json.dumps([{"DriverDesc": "AMD Radeon RX 7800 XT", "mem": 17163091968}, {"DriverDesc": "Intel(R) Arc(TM) A770 Graphics", "mem": 17163091968}, {"DriverDesc": "Intel(R) UHD Graphics 770", "mem": 134217728}])


def fake_windows(monkeypatch, cards=PS_CARDS, mem=PS_MEM, smi=""):
    def run(cmd, timeout=30):
        if cmd[0] == "powershell":
            return cards if "Win32_VideoController" in cmd[-1] else mem
        return smi if cmd[0] == "nvidia-smi" else ""
    monkeypatch.setattr(cc, "IS_WIN", True)
    monkeypatch.setattr(cc, "run_text", run)
    monkeypatch.setattr(cc, "which", lambda n: "nvidia-smi.exe" if smi and n == "nvidia-smi" else None)


def test_windows_cards_are_told_apart_by_maker_memory_and_integrated(monkeypatch):
    fake_windows(monkeypatch)
    cards = cc.detect_cards()
    by = {c["name"]: c for c in cards}
    amd, arc, uhd = by["AMD Radeon RX 7800 XT"], by["Intel(R) Arc(TM) A770 Graphics"], by["Intel(R) UHD Graphics 770"]
    assert (amd["vendor"], amd["memory_mb"], amd["integrated"]) == ("amd", 16368, False)
    assert (arc["vendor"], arc["memory_mb"], arc["integrated"]) == ("intel", 16368, False)
    assert (uhd["vendor"], uhd["integrated"]) == ("intel", True)
    assert cc.main_card(cards)["name"] in ("AMD Radeon RX 7800 XT", "Intel(R) Arc(TM) A770 Graphics"), "a real card is chosen before an integrated one"


def test_an_nvidia_card_gets_its_memory_driver_and_cuda_from_the_driver(monkeypatch):
    smi = "NVIDIA GeForce RTX 3060, 12288, 552.22\n"
    fake_windows(monkeypatch, cards=json.dumps([{"Name": "NVIDIA GeForce RTX 3060", "DriverVersion": "32.0.15.5222", "PNPDeviceID": "PCI\\VEN_10DE&DEV_2504"}]), mem="[]", smi=smi)
    monkeypatch.setattr(cc, "run_text", lambda cmd, timeout=30: smi if "--query-gpu=name,memory.total,driver_version" in " ".join(cmd) else ("CUDA UMD Version: 12.4\n" if cmd == ["nvidia-smi"] else json.dumps([{"Name": "NVIDIA GeForce RTX 3060", "DriverVersion": "32", "PNPDeviceID": "PCI\\VEN_10DE"}]) if cmd[0] == "powershell" and "Win32_VideoController" in cmd[-1] else "[]"))
    c = cc.main_card(cc.detect_cards())
    assert (c["vendor"], c["memory_mb"], c["driver"], c["cuda"]) == ("nvidia", 12288, "552.22", (12, 4))


def test_linux_cards_come_from_lspci_and_amd_memory_from_sysfs(monkeypatch, tmp_path):
    lspci = ("03:00.0 VGA compatible controller [0300]: Advanced Micro Devices, Inc. [AMD/ATI] Navi 32 [Radeon RX 7800 XT] [1002:747e] (rev c8)\n"
             "00:02.0 VGA compatible controller [0300]: Intel Corporation Raptor Lake-S GT1 [UHD Graphics 770] [8086:a780] (rev 04)\n")
    monkeypatch.setattr(cc, "IS_WIN", False)
    monkeypatch.setattr(cc, "run_text", lambda cmd, timeout=30: lspci if cmd[0] == "lspci" else "")
    monkeypatch.setattr(cc, "which", lambda n: None)
    cards = cc.detect_cards()
    assert [c["vendor"] for c in cards] == ["amd", "intel"] and cards[0]["name"].endswith("Radeon RX 7800 XT]") and cards[1]["integrated"] is True


@pytest.mark.parametrize("vendor, name, mem, integrated", [("intel", "Intel Arc A770", 16368, False), ("intel", "Intel(R) Arc(TM) Graphics", None, True), ("intel", "Intel(R) UHD Graphics 770", 128, True),
                                                            ("amd", "AMD Radeon RX 6800", 16384, False), ("amd", "AMD Radeon(TM) Graphics", 512, True), ("nvidia", "NVIDIA GeForce GTX 1650", 4096, False)])
def test_integrated_and_arc_are_not_mixed_up(vendor, name, mem, integrated):
    assert cc.is_integrated(vendor, name, mem) is integrated


# ---- the plan, the question and the download list ------------------------------------------------------------------------------------------------------
def kit(path="auto", system="windows", **kw):
    args = SimpleNamespace(path=path, skip=kw.get("skip", ""), scratch=None, cache=None, yes=True, dry_run=False, keep=False, out="x", send_to="x", fake_card=None)
    k = cc.Kit(args, DATA)
    k.system = system
    shutil.rmtree(k.scratch, ignore_errors=True)
    return k


AMD = {"vendor": "amd", "name": "AMD Radeon RX 7800 XT", "driver": "31.0", "memory_mb": 16384, "integrated": False}
NV = {"vendor": "nvidia", "name": "NVIDIA GeForce RTX 3060", "driver": "552.22", "memory_mb": 12288, "cuda": (12, 4), "integrated": False}


def test_an_amd_card_gets_the_vulkan_voice_build_and_a_small_download():
    p = cc.plan(kit(), AMD)
    assert p["voice_build"] == "win-vulkan" and p["audio_backend"] == "vulkan" and p["llama_kind_run"] == "vulkan" and 1000 < p["download_mb"] < 1400


def test_the_processor_path_needs_an_nvidia_pc_for_the_voices_and_says_so_elsewhere():
    assert "audio_skip" in cc.plan(kit("cpu"), AMD)
    p = cc.plan(kit("cpu"), NV)
    assert "audio_skip" not in p and p["audio_backend"] == "cpu" and p["llama_kind_run"] == "cpu" and "cuda" in p["audio_key"]


def test_skipping_a_check_takes_its_files_out_of_the_download():
    full = cc.plan(kit(), AMD)["download_mb"]
    assert cc.plan(kit(skip="chat"), AMD)["download_mb"] < full and cc.plan(kit(skip="voice,stt"), AMD)["download_mb"] < full / 2


def test_the_question_names_the_size_and_a_no_downloads_nothing(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("builtins.input", lambda prompt="": print(prompt) or "n")
    monkeypatch.setattr(cc, "detect_cards", lambda: [AMD])
    assert cc.main(["--scratch", str(tmp_path / "s")]) == 0
    out = capsys.readouterr().out
    assert "This downloads about 1" in out and "MB of test files into a temporary folder and deletes them when finished" in out and "Okay. Nothing was downloaded." in out
    assert not list((tmp_path / "s").parent.glob("s/*")), "nothing was written"


def test_a_dry_run_changes_nothing(monkeypatch, capsys):
    monkeypatch.setattr(cc, "detect_cards", lambda: [AMD])
    assert cc.main(["--dry-run"]) == 0 and "Would download about" in capsys.readouterr().out


# ---- a checked download -------------------------------------------------------------------------------------------------------------------------------
def test_a_download_must_pass_its_checksum_and_a_good_cached_copy_is_used(tmp_path):
    src = tmp_path / "a.bin"
    src.write_bytes(b"hello" * 100)
    f = {"name": "a.bin", "url": src.as_uri(), "size": 500, "sha256": hashlib.sha256(b"hello" * 100).hexdigest()}
    k = kit()
    try:
        assert k.fetch(f, tmp_path / "out" / "a.bin").read_bytes() == b"hello" * 100
        with pytest.raises(RuntimeError, match="safety check"):
            k.fetch(dict(f, sha256="0" * 64), tmp_path / "out2" / "a.bin")
        assert not (tmp_path / "out2" / "a.bin").exists()
        k.cache = tmp_path
        gone = dict(f, url=(tmp_path / "missing.bin").as_uri())
        assert k.fetch(gone, tmp_path / "out3" / "a.bin").is_file(), "the cached copy was used, nothing was fetched"
    finally:
        shutil.rmtree(k.scratch, ignore_errors=True)


# ---- the result file --------------------------------------------------------------------------------------------------------------------------------
def test_nothing_private_gets_into_the_result_file(monkeypatch, tmp_path):
    import getpass
    import socket
    monkeypatch.setattr(getpass, "getuser", lambda: "Alice Q Player")
    monkeypatch.setattr(socket, "gethostname", lambda: "JANES-DESKTOP")
    k = kit()
    k.rec("Small decision model starts and answers", "fail", r"the engine stopped: could not open C:\Users\Alice Q Player\AppData\Local\Temp\x\llama.gguf on JANES-DESKTOP at 192.168.1.20")
    k.speed["MOSS-TTS Nano"] = {"per_line": [{"made_s": 1.0, "speech_s": 4.0, "speed": 0.25, "short": False}], "median_speed": 0.25, "worst_speed": 0.3, "load_s": 1.0, "proc_mb": 500, "card_rise_mb": 600}
    p = cc.plan(k, AMD)
    text = cc.build_report(k, [AMD], AMD, p, True)
    for private in ("Alice", "JANES-DESKTOP", "192.168.1.20", "AppData", str(k.scratch)):
        assert private not in text, private
    assert "[STAND-IN, for testing]" in text and cc.WHAT in text and "== SPEED" in text and "AMD Radeon RX 7800 XT" in text
    shutil.rmtree(k.scratch, ignore_errors=True)


def test_the_report_names_what_is_in_it_and_has_no_audio_or_keys_section():
    k = kit()
    text = cc.build_report(k, [NV], NV, cc.plan(k, NV), False)
    assert "no keys" in text and "no audio" in text and "no computer name" in text
    assert not re.search(r"(?i)api[_ ]?key|token|password:", text.replace("It has no keys, no passwords", ""))
    shutil.rmtree(k.scratch, ignore_errors=True)


def test_the_screen_words_carry_no_speed_figures():
    """The workspace rule: no times or speeds in player-facing text unless measured live on their PC (the results file is that) - the fixed words have none."""
    for k, w in cc.WORDS.items():
        assert not re.search(r"\d+(\.\d+)?\s*(s|sec|seconds|minutes|x)\b", w.replace("{mb} MB", "")), (k, w)
    assert "{mb} MB" in cc.WORDS["ask"]


# ---- the table builder ----------------------------------------------------------------------------------------------------------------------------
def report(card="AMD Radeon RX 7800 XT", os_="Windows", moss=0.31, pocket=0.22, decision=0.9, stt=0.4, fail=""):
    return (f"MULTIPROXY CARD CHECK (kit version 1)\nSystem: {os_} 11 (AMD64)\nProcessor: AMD Ryzen 7 5700X (16 threads), memory 32.0 GB\nHow the test programs were run: auto\n\n== CARD ==\n"
            f"Card: {card}\nMaker: amd\nMemory: 16368 MB\nDriver: 31.0.24027.1012\nVoice build MultiProxy would choose: win-vulkan\nChat engine MultiProxy would choose: vulkan\n\n== CHECKS ==\n"
            f"[pass] Graphics card found - {card}\n[pass] Card memory read - 16368 MB (windows)\n" + (f"[fail] Small voice speaks (Pocket TTS) - {fail}\n" if fail else "[pass] Small voice speaks (Pocket TTS) - ok\n") +
            "[skipped] Something - no\n\n== SPEED (measured on this PC just now) ==\n"
            f"Decision model answer: {decision} s (loaded in 2.0 s; graphics card; the program used 800 MB of memory)\nMOSS-TTS Nano: median {moss}x, worst line 0.4x of its own length (under 1.0 keeps up); loaded in 1.0 s\n"
            f"Pocket TTS: median {pocket}x, worst line 0.3x of its own length (under 1.0 keeps up); loaded in 1.0 s\nSpeech to text: a 5.0 s clip in {stt} s\n")


def test_the_table_has_one_row_per_card_with_ranges_and_report_counts(tmp_path):
    (tmp_path / "a.txt").write_text(report(), encoding="utf-8")
    (tmp_path / "b.txt").write_text(report(moss=0.45, decision=1.2, fail="the voice program stopped"), encoding="utf-8")
    (tmp_path / "c.txt").write_text(report(card="Intel Arc A770", os_="Linux"), encoding="utf-8")
    out = table.table([table.parse(p.read_text(encoding="utf-8")) for p in sorted(tmp_path.glob("*.txt"))])
    rows = [l for l in out.splitlines() if l.startswith("| ") and "Card" not in l and ":--" not in l]
    assert len(rows) == 2
    amd = next(r for r in rows if "7800" in r)
    assert "| 2 |" in amd and "0.31 to 0.45" in amd and "0.90 to 1.20" in amd and "Small voice speaks (Pocket TTS)" in amd and "win-vulkan" in amd and "vulkan" in amd
    assert "| Linux |" in next(r for r in rows if "Arc" in r)
    assert "range over the reports" in out


def test_the_table_builder_reads_a_real_result_file_from_this_kit():
    k = kit()
    text = cc.build_report(k, [NV], NV, cc.plan(k, NV), False)
    r = table.parse(text)
    assert r["card"] == "NVIDIA GeForce RTX 3060" and r["memory_mb"] == 12288 and r["driver"] == "552.22" and r["voice_build"] == "win-cuda12.4" and r["os"]
    shutil.rmtree(k.scratch, ignore_errors=True)


# ---- the launchers ---------------------------------------------------------------------------------------------------------------------------------
def test_the_bat_uses_the_pinned_python_and_checks_it():
    bat = (ROOT / "tools" / "card-check.bat").read_bytes()
    assert b"\r\n" in bat and b"\n" not in bat.replace(b"\r\n", b"")
    text = bat.decode("ascii")
    import re as _re
    build = (ROOT / "installer" / "build.py").read_text(encoding="utf-8")
    sha = _re.search(r'EMBED_SHA256 = "([0-9a-f]{64})"', build).group(1)
    ver = _re.search(r'PY_VERSION = "([\d.]+)"', build).group(1)
    assert sha in text and f"python-{ver}-embed-amd64.zip" in text and "Get-FileHash" in text and "card-check.py" in text


def _bash():
    for cand in ("C:/Program Files/Git/bin/bash.exe", shutil.which("bash")):
        if cand and Path(cand).exists() and subprocess.run([cand, "-c", "true"], capture_output=True).returncode == 0:
            return cand
    return None


def test_the_linux_kit_has_the_card_check_option_and_still_parses():
    if _bash():
        assert subprocess.run([_bash(), "-n", str(ROOT / "tools" / "linux-check.sh")]).returncode == 0
    t = (ROOT / "tools" / "linux-check.sh").read_text(encoding="utf-8")
    assert "--card-check" in t and "--card-path" in t and "card-check.py" in t and "multiproxy-card-check.txt" in t


def test_the_kit_zip_has_the_four_files_and_the_readme_is_numbered_short_lines(tmp_path):
    zb = load("card_check_zip", "build-card-check-zip.py")
    assert zb.main(["--out", str(tmp_path)]) == 0
    import zipfile
    names = zipfile.ZipFile(tmp_path / "MultiProxy-card-check.zip").namelist()
    assert sorted(n.split("/")[-1] for n in names) == sorted(["card-check.bat", "card-check.py", "card-check-data.json", "card-check-README.txt"])
    readme = (ROOT / "tools" / "card-check-README.txt").read_text(encoding="utf-8")
    steps = [l for l in readme.splitlines() if re.match(r"^\d\. ", l)]
    assert len(steps) == 6 and all(len(l) < 110 for l in steps)
    assert not re.search(r"\d+(\.\d+)?\s*(seconds|minutes)\b", readme), "no speed figures in the player's text"


def test_the_bat_runs_a_dry_run_on_windows():
    if sys.platform != "win32":
        pytest.skip("Windows only")
    r = subprocess.run(["cmd", "/c", str(ROOT / "tools" / "card-check.bat"), "--dry-run"], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
    assert "Would download about" in r.stdout, r.stdout + r.stderr
