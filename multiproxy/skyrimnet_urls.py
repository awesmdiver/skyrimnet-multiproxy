"""The four addresses a player pastes into SkyrimNet, and whether SkyrimNet's saved settings hold the right one for each (2026-12-01, design/mockup-skyrimnet-address-check.html v4).

ONE documented way to send work to MultiProxy: every place in the program that shows a SkyrimNet address takes it from `addresses()` here (which takes each from the helper its own card
uses), so the Overview card, the Voice tab, the Decisions steps, Settings and the welcome steps can never disagree.

The check is READ ONLY (nothing is ever written into SkyrimNet's folders) and reads only names, ids and addresses, never a key:
  * Chat           Providers.yaml: the provider(s) that point at this MultiProxy (host and port) or are named `MultiProxy`, leaving out the Decisions one.
  * Decisions      Providers.yaml: the provider named `MultiProxy Decisions` (or with the id `multiproxy-decisions`).
  * Voice          SkyrimNet.yaml `tts.engine` must be the OpenAI-Compatible engine; its address is `endpoint` in `OpenAICompatibleTTS.yaml` (found by name, like skyrimnet_voice_use).
  * Speech to text STT.yaml `backend` must be `external_whisper`; its address is `external_whisper.api_endpoint`.
Each row is "ok" (green), "bad" (red, with the address SkyrimNet has) or "off" (grey: not pointed at MultiProxy, or nothing could be read). A folder that cannot be found gives four greys:
never a guess, never a warning. A path compare ignores a trailing slash, and localhost / ::1 count as 127.0.0.1."""
import os
from typing import Optional
from urllib.parse import urlparse

import decision_wiring
import skyrimnet_voice_use as svu
import voice_wiring

KEYS = ("chat", "decisions", "voice", "stt")
LOOPBACK = ("127.0.0.1", "localhost", "::1")
CHAT_PATH, DEC_PATH, VOICE_PATH, STT_PATH = "/v1/chat/completions", "/v1/systemone", "/voice", "/v1/audio/transcriptions"


def chat_address(port: int) -> str:
    return f"http://127.0.0.1:{port}{CHAT_PATH}"


def addresses(port: int) -> dict:
    """{"chat", "decisions", "voice", "stt"}: the address to paste for each, the same everywhere."""
    return {"chat": chat_address(port), "decisions": decision_wiring.endpoint_address(port), "voice": voice_wiring.endpoint_address(port), "stt": voice_wiring.stt_address(port)}


def _parts(endpoint) -> tuple:
    """(host, port, path without a trailing slash) or ("", 0, "") for something that is not an address."""
    try:
        u = urlparse(str(endpoint or "").strip())
        return (u.hostname or "").lower(), u.port or (443 if u.scheme == "https" else 80), (u.path or "").rstrip("/")
    except ValueError:
        return "", 0, ""


def _here(endpoint, port: int) -> bool:
    host, prt, _ = _parts(endpoint)
    return host in LOOPBACK and prt == port


def _row(state: str, has: str = "") -> dict:
    return {"state": state, "has": has}


def _judge(endpoint: str, port: int, good_paths: tuple, named: bool = False) -> dict:
    """green when the address is this MultiProxy with one of `good_paths`; red when it is this MultiProxy with another path (or, for a provider named for MultiProxy, anywhere else);
    grey when it does not point here at all."""
    if _here(endpoint, port):
        return _row("ok") if _parts(endpoint)[2] in good_paths else _row("bad", str(endpoint).strip())
    return _row("bad", str(endpoint).strip()) if named else _row("off")


def _norm(s) -> str:
    return svu._norm(s)


def _is_decisions(p: dict) -> bool:
    label = _norm(p.get("name")) + "|" + _norm(p.get("id"))
    style = str(p.get("api_style") or "").strip().lower()
    return "decision" in label or style in ("systemone", "decisions") or _parts(p.get("endpoint"))[2].endswith(DEC_PATH)


def _providers(config_dir: str) -> Optional[list]:
    doc = svu._yaml(os.path.join(config_dir, "Providers.yaml"))
    if doc is None:
        return None
    return [{"id": str(p.get("id") or ""), "name": str(p.get("name") or ""), "endpoint": str(p.get("endpoint") or ""), "api_style": str(p.get("api_style") or "")}
            for p in (doc.get("providers") or []) if isinstance(p, dict)]          # (only these four fields are kept: a key never leaves this line)


def check_chat(providers: list, port: int) -> dict:
    found = []
    for p in providers:
        if _is_decisions(p):
            continue
        named = _norm(p["name"]) == "multiproxy" or _norm(p["id"]) == "multiproxy"
        if named or _here(p["endpoint"], port):
            found.append(_judge(p["endpoint"], port, (CHAT_PATH,), named))
    bad = [r for r in found if r["state"] == "bad"]
    if bad:
        return bad[0]
    return _row("ok") if found else _row("off")


def check_decisions(providers: list, port: int) -> dict:
    for p in providers:
        if _norm(p["name"]) == "multiproxydecisions" or p["id"].strip().lower() == "multiproxy-decisions":
            return _judge(p["endpoint"], port, (DEC_PATH,), named=True)
    return _row("off")


def check_voice(config_dir: str, port: int) -> dict:
    doc = svu._yaml(os.path.join(config_dir, "SkyrimNet.yaml"))
    tts = (doc or {}).get("tts")
    engine = tts.get("engine") if isinstance(tts, dict) else None
    if not engine or _norm(engine) not in ("openaicompatible", "openaicompatibletts"):
        return _row("off")
    path = svu._engine_file(config_dir, "openai_compatible")
    got = svu._yaml(path) if path else None
    if not got:
        return _row("off")
    return _judge(str(got.get("endpoint") or ""), port, ("", VOICE_PATH))


def check_stt(config_dir: str, port: int) -> dict:
    doc = svu._yaml(os.path.join(config_dir, "STT.yaml"))
    if str((doc or {}).get("backend") or "").strip().lower() != "external_whisper":
        return _row("off")
    ext = doc.get("external_whisper")
    endpoint = ext.get("api_endpoint") if isinstance(ext, dict) else None
    return _judge(str(endpoint or ""), port, ("", STT_PATH))


def check(skyrimnet_folder: Optional[str], port: int) -> dict:
    """{"chat"|"decisions"|"voice"|"stt": {"state": "ok"|"bad"|"off", "has": the address SkyrimNet has saved (only for "bad")}} for the SkyrimNet folder (the one with `config` in it)."""
    out = {k: _row("off") for k in KEYS}
    if not skyrimnet_folder:
        return out
    cfg = os.path.join(skyrimnet_folder, "config")
    if not os.path.isdir(cfg):
        return out
    provs = _providers(cfg)
    for key, fn in (("chat", lambda: check_chat(provs, port) if provs is not None else _row("off")),
                    ("decisions", lambda: check_decisions(provs, port) if provs is not None else _row("off")),
                    ("voice", lambda: check_voice(cfg, port)), ("stt", lambda: check_stt(cfg, port))):
        try:
            out[key] = fn()
        except Exception:
            pass
    return out


def card(skyrimnet_folder: Optional[str], port: int) -> dict:
    """What the Overview card draws: each row's address and its dot."""
    addr, dots = addresses(port), check(skyrimnet_folder, port)
    return {k: {"address": addr[k], **dots[k]} for k in KEYS}
