"""Whether SkyrimNet's speech and listening go to MultiProxy or to an engine of its own (2026-11-24). READ ONLY: nothing is ever written into SkyrimNet's folders.

What is certain (read from SkyrimNet's installed `config` folder, see docs/roadmap/ideas-from-skyrimnet-streaming-config.md):
  * `SkyrimNet.yaml` -> `tts.engine` names the speech engine SkyrimNet uses (for example `chatterbox`, `elevenlabs`, `higgs`).
  * That engine has its own file in the same folder (`Chatterbox.yaml`, `Higgs.yaml`, ...) with an `endpoint` (empty for an engine built into SkyrimNet).
  * `STT.yaml` -> `backend` (`whisper` and `parakeet` run inside SkyrimNet; `external_whisper` calls `external_whisper.api_endpoint`).
So: the answer is "MultiProxy" when the endpoint is this PC (or the address MultiProxy answers on) and MultiProxy's port; anything else is "its own".
What is a guess, so never used: the engine file names are matched by name (case and punctuation ignored); a folder that cannot be read, an engine with no file, or a
profile override this reader does not look at gives None, and the page then says nothing new. Keys are never read: only the engine, backend and endpoint fields are looked at."""
import os
import re
from typing import Optional
from urllib.parse import urlparse

OWN_HOSTS = ("127.0.0.1", "localhost", "::1", "0.0.0.0")
PRETTY = {"chatterbox": "Chatterbox", "elevenlabs": "ElevenLabs", "higgs": "Higgs", "xtts": "XTTS", "zonos": "Zonos", "pockettts": "PocketTTS", "inworld": "Inworld", "fatelesstts": "Fateless",
          "whisper": "Whisper", "parakeet": "Parakeet"}
MULTIPROXY, OWN = "multiproxy", "own"


def _yaml(path: str) -> Optional[dict]:
    try:
        import yaml
        with open(path, "r", encoding="utf-8") as f:
            doc = yaml.safe_load(f)
        return doc if isinstance(doc, dict) else None
    except Exception:
        return None


def _norm(s) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def _goes_to_us(endpoint, port: int, hosts=OWN_HOSTS) -> bool:
    try:
        u = urlparse(str(endpoint or "").strip())
        return bool(u.hostname) and u.hostname.lower() in hosts and (u.port or (443 if u.scheme == "https" else 80)) == port
    except ValueError:
        return False


def _engine_file(config_dir: str, engine: str) -> Optional[str]:
    want = _norm(engine)
    if not want:
        return None
    try:
        names = [n for n in os.listdir(config_dir) if n.lower().endswith(".yaml")]
    except OSError:
        return None
    for n in names:
        stem = _norm(n[:-5])
        if stem == want or stem == want + "tts" or stem.removesuffix("tts") == want or stem.removesuffix("tts") == want.removesuffix("tts"):
            return os.path.join(config_dir, n)
    return None


def _pretty(engine: str, file_path: Optional[str]) -> Optional[str]:
    n = _norm(engine)
    if n in PRETTY:
        return PRETTY[n]
    stem = _norm(os.path.basename(file_path)[:-5]) if file_path else ""
    return PRETTY.get(stem)


def read_voice(config_dir: str, port: int) -> dict:
    """{"use": "multiproxy" | "own" | None, "engine": a plain name or None}."""
    doc = _yaml(os.path.join(config_dir, "SkyrimNet.yaml"))
    engine = ((doc or {}).get("tts") or {}).get("engine") if isinstance((doc or {}).get("tts"), dict) else None
    if not engine:
        return {"use": None, "engine": None}
    path = _engine_file(config_dir, str(engine))
    got = _yaml(path) if path else None
    if got is None:
        return {"use": None, "engine": None}
    name = _pretty(str(engine), path)
    if _goes_to_us(got.get("endpoint"), port):
        return {"use": MULTIPROXY, "engine": name}
    return {"use": OWN, "engine": name}


def read_listening(config_dir: str, port: int) -> dict:
    doc = _yaml(os.path.join(config_dir, "STT.yaml"))
    backend = str((doc or {}).get("backend") or "").strip().lower()
    if not backend:
        return {"use": None, "engine": None}
    if backend == "external_whisper":
        ext = (doc or {}).get("external_whisper")
        endpoint = ext.get("api_endpoint") if isinstance(ext, dict) else None
        if not endpoint:
            return {"use": None, "engine": None}
        return {"use": MULTIPROXY if _goes_to_us(endpoint, port) else OWN, "engine": None}
    return {"use": OWN, "engine": PRETTY.get(_norm(backend))}


def _private_host(host: str) -> bool:
    """An address on a home network (192.168..., 10..., 172.16-31...) or a bare machine name: it could be this PC under another address, so it is never called "its own"."""
    h = (host or "").lower()
    if not h:
        return True
    if "." not in h:
        return True
    m = re.fullmatch(r"(\d+)\.(\d+)\.\d+\.\d+", h)
    return bool(m) and (m.group(1) in ("10", "127", "169") or (m.group(1) == "192" and m.group(2) == "168") or (m.group(1) == "172" and 16 <= int(m.group(2)) <= 31))


def _decisions_node(config_dir: str) -> Optional[tuple]:
    """(the Decisions variant, the job settings block it sits in) from whichever settings file holds SkyrimNet's jobs (found by its shape: a `variants` map with `decisions` in it)."""
    try:
        names = sorted(n for n in os.listdir(config_dir) if n.lower().endswith((".yaml", ".yml")) and n.lower() != "providers.yaml")
    except OSError:
        return None
    for n in names:
        doc = _yaml(os.path.join(config_dir, n))
        for v in (doc or {}).values():
            if isinstance(v, dict) and isinstance(v.get("variants"), dict) and isinstance(v["variants"].get("decisions"), dict):
                return v["variants"]["decisions"], v
    return None


def read_decisions(config_dir: str, port: int) -> dict:
    """{"use": "multiproxy" | "own" | None, "provider": the provider's name(s) or None} for SkyrimNet's Decisions job.
    CERTAIN: the provider id(s) the Decisions job lists (`model_params[].provider_id`, the job's own or the default's) and each one's `endpoint` and `name` in `Providers.yaml`. When any of them is
    this PC at MultiProxy's port the answer is "multiproxy". It is "own" only when every one has an address far from here (a name on the internet, or a program on this PC at another port).
    GUESS, so None (the page says nothing new): no job or no provider found, a provider id missing from Providers.yaml, an address on a home network or a bare machine name (could be this PC), or a
    provider named like MultiProxy. Only ids, names and addresses are read, never a key."""
    got = _decisions_node(config_dir)
    if not got:
        return {"use": None, "provider": None}
    variant, block = got
    params = variant.get("model_params") if "model_params" in variant else block.get("model_params")
    ids = [str(p.get("provider_id")).strip() for p in params if isinstance(p, dict) and p.get("provider_id")] if isinstance(params, list) else []
    if not ids:
        return {"use": None, "provider": None}
    prov = _yaml(os.path.join(config_dir, "Providers.yaml"))
    byid = {str(p.get("id")): p for p in ((prov or {}).get("providers") or []) if isinstance(p, dict) and p.get("id")}
    names, own = [], True
    for pid in dict.fromkeys(ids):
        p = byid.get(pid)
        if not p:
            return {"use": None, "provider": None}
        endpoint, name = str(p.get("endpoint") or ""), str(p.get("name") or pid).strip()
        if _goes_to_us(endpoint, port):
            return {"use": MULTIPROXY, "provider": name}
        try:
            host = (urlparse(endpoint.strip()).hostname or "").lower()
        except ValueError:
            host = ""
        loopback = host in OWN_HOSTS
        if "multiproxy" in _norm(name) + _norm(pid) or (not loopback and _private_host(host)) or not host:
            own = False
        names.append(name)
    return {"use": OWN, "provider": ", ".join(names)} if own else {"use": None, "provider": None}


def read(skyrimnet_folder: Optional[str], port: int) -> dict:
    """{"voice": {...}, "listening": {...}, "decisions": {...}} for the SkyrimNet folder (the one with `config` in it); all None when there is no folder."""
    blank = {"use": None, "engine": None}
    nodec = {"use": None, "provider": None}
    if not skyrimnet_folder:
        return {"voice": dict(blank), "listening": dict(blank), "decisions": dict(nodec)}
    cfg = os.path.join(skyrimnet_folder, "config")
    out = {"voice": dict(blank), "listening": dict(blank), "decisions": dict(nodec)}
    for key, fn in (("voice", read_voice), ("listening", read_listening), ("decisions", read_decisions)):
        try:
            out[key] = fn(cfg, port)
        except Exception:
            pass
    return out


STANDARD, STREAMING = "standard", "streaming"
ENGINE_MODES = {"openaicompatible": STANDARD, "inworld": STREAMING}          # SkyrimNet's own engine ids (`openai_compatible`, `inworld`, from its web page's engine list), normalised


def read_voice_mode(skyrimnet_folder: Optional[str], port: int) -> dict:
    """Which of MultiProxy's two ways SkyrimNet's speech uses, from its settings (2026-12-03): {"mode": "standard" | "streaming" | None, "changedAt": when SkyrimNet.yaml last changed}.
    CERTAIN: `tts.engine` is `openai_compatible` (Standard voice) or `inworld` (Streaming voice) AND that engine's file sends to MultiProxy. Anything else (another engine, an engine
    pointed elsewhere, a file that cannot be read) is None: the Voice tab and the Overview then say nothing about it."""
    out = {"mode": None, "changedAt": None}
    if not skyrimnet_folder:
        return out
    cfg = os.path.join(skyrimnet_folder, "config")
    try:
        out["changedAt"] = os.path.getmtime(os.path.join(cfg, "SkyrimNet.yaml"))
        doc = _yaml(os.path.join(cfg, "SkyrimNet.yaml"))
        tts = (doc or {}).get("tts")
        mode = ENGINE_MODES.get(_norm(tts.get("engine"))) if isinstance(tts, dict) else None
        if mode and read_voice(cfg, port).get("use") == MULTIPROXY:
            out["mode"] = mode
    except Exception:
        pass
    return out


OWN_VOICE_WORDS = "SkyrimNet voice active"          # (Gemini, 2026-12-04: a plain status, shown grey; the engine follows in brackets)


def own_voice_words(engine: Optional[str]) -> str:
    return f"{OWN_VOICE_WORDS} ({engine})" if engine else OWN_VOICE_WORDS


OWN_DECISIONS_WORDS = "SkyrimNet decisions active"          # (Gemini, 2026-12-04: a plain status, shown grey; the provider follows in brackets)


def own_decisions_words(provider: Optional[str]) -> str:
    return f"{OWN_DECISIONS_WORDS} ({provider})" if provider else OWN_DECISIONS_WORDS
