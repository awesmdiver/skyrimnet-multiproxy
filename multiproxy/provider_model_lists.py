"""Check for models on a key provider: the provider's own model list, asked only when the person presses the button (2026-11-20).

Four key providers have a public model-list address and no live list of their own yet; this module holds what differs between them (address, how names are shown, what is not a
chat model) and the small remembered copy of the last good list. `multiproxy.py` does the asking (it owns the keys and the shared "was the key refused" classifier) and the Providers
card draws the same Check for models button, grouped list and "Key saved: N models available" line the Gemini card has.

Addresses (from each provider's public documentation, read 2026-11-20):
  * OpenAI    GET https://api.openai.com/v1/models           -> {"data": [{"id": ...}]}                     (platform.openai.com/docs/api-reference/models/list)
  * DeepSeek  GET https://api.deepseek.com/models            -> {"data": [{"id": ...}]}                     (api-docs.deepseek.com/api/list-models)
  * Nano-GPT  GET https://nano-gpt.com/api/v1/models?detailed=true -> {"data": [{"id": ..., "name": ...}]}   (docs.nano-gpt.com)
  * Kilo      GET https://api.kilo.ai/api/gateway/models     -> {"data": [{"id": "maker/model", "name": ...}]} (docs.kilo.ai/docs/gateway/models-and-providers)
Not here, with the reason: GLM (z.ai's own reference documents no models route), TypeSafe (the only mention of a list is a third party's; it is a decisions-only service), Perplexity
(no list route) and Cloudflare (key_sources.py: none on that route). Those keep their fixed rows and show no button.

A list answer is read in two shapes: an OpenAI-style object with `data` (a list of objects with `id`, or of plain strings) or a plain list. The key goes only to the provider's own address.
"""
import hashlib
import json
import os
import time
from dataclasses import dataclass
from typing import Optional

SHOW_FIRST = 12            # a long list shows this many rows; the filter box finds the rest
CHECK_TIMEOUT = 15.0       # seconds: a press of the button, never a timer (Nano-GPT's full list is large)


@dataclass(frozen=True)
class ListSpec:
    id: str
    label: str                 # the provider's name in "didn't accept this key"
    console: str               # where a key is made
    url: str                   # the model-list address (the key goes here and nowhere else)
    prefix: str                # the model-name prefix, `<id>/`
    skip_words: tuple = ()     # an id with one of these words (split on - _ / : .) is not a chat model
    any_hint: str = ""
    decisions_url: str = ""    # a second list asked in the same press: the provider's decision models, which its normal list leaves out (Nano-GPT)


SPECS = {
    "openai": ListSpec("openai", "OpenAI", "platform.openai.com", "https://api.openai.com/v1/models", "openai/",
                       skip_words=("embedding", "embeddings", "tts", "whisper", "dall", "image", "moderation", "transcribe", "audio", "realtime", "sora", "davinci", "babbage", "computer", "search")),
    "deepseek": ListSpec("deepseek", "DeepSeek", "platform.deepseek.com", "https://api.deepseek.com/models", "deepseek/", skip_words=("embedding", "embeddings", "tts", "whisper")),
    "nano": ListSpec("nano", "Nano-GPT", "nano-gpt.com", "https://nano-gpt.com/api/v1/models?detailed=true", "nano/",
                     skip_words=("embedding", "embeddings", "tts", "whisper", "image", "moderation", "transcribe", "rerank"),
                     decisions_url="https://api.nano-gpt.com/api/v1/decision-models"),
    "kilo": ListSpec("kilo", "Kilo Gateway", "kilo.ai", "https://api.kilo.ai/api/gateway/models", "kilo/",
                     skip_words=("embedding", "embeddings", "tts", "whisper", "moderation", "rerank")),
}


def decision_entries(raw) -> list:
    """From Nano-GPT's decision-models answer: [[id, name, included]] in the order given, no repeats. `included` is the entry's `subscription.included` (True / False), None when the
    entry does not say. An entry with no id is left out."""
    seen, out = set(), []
    for m in raw if isinstance(raw, list) else []:
        mid = m.get("id") if isinstance(m, dict) else (m if isinstance(m, str) else "")
        if not isinstance(mid, str) or not mid.strip() or mid.strip() in seen:
            continue
        mid = mid.strip()
        seen.add(mid)
        name = m.get("name") if isinstance(m, dict) and isinstance(m.get("name"), str) else ""
        sub = m.get("subscription") if isinstance(m, dict) else None
        inc = sub.get("included") if isinstance(sub, dict) and isinstance(sub.get("included"), bool) else None
        out.append([mid, (name.strip() or mid)[:120], inc])
    return out


def fingerprint(key: str) -> str:
    """A short fingerprint of a key, so a saved list knows which key it was read with (a changed key never shows the old list). The key itself is never stored."""
    return hashlib.sha256(("model-list|" + key).encode("utf-8")).hexdigest()[:16]


def _words(model_id: str) -> list:
    out, cur = [], ""
    for ch in model_id.lower():
        if ch in "-_/:. ":
            if cur:
                out.append(cur)
            cur = ""
        else:
            cur += ch
    if cur:
        out.append(cur)
    return out


def rows_from(spec: ListSpec, raw) -> list:
    """[[prefix + id, display name, ""], ...] sorted by id from a model-list answer's `data` (or a plain list). Non-chat ids are left out; no repeats."""
    seen, rows = set(), []
    for m in raw if isinstance(raw, list) else []:
        if isinstance(m, str):
            mid, name = m.strip(), ""
        elif isinstance(m, dict):
            mid = m.get("id") if isinstance(m.get("id"), str) else (m.get("model") if isinstance(m.get("model"), str) else "")
            mid = mid.strip()
            name = m.get("name") if isinstance(m.get("name"), str) else ""
        else:
            continue
        if not mid or mid in seen:
            continue
        if spec.skip_words and any(w in spec.skip_words for w in _words(mid)):
            continue
        seen.add(mid)
        rows.append([spec.prefix + mid, (name.strip() or mid)[:120], ""])
    return sorted(rows, key=lambda r: r[0])


class ListCache:
    """The last good list for each provider, kept in one small file with the time it was read and a fingerprint of the key. A damaged file is the same as no file."""

    def __init__(self, path_fn):
        self._path_fn = path_fn

    def _read(self) -> dict:
        try:
            with open(self._path_fn(), "r", encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) and isinstance(d.get("lists"), dict) else {"lists": {}}
        except (OSError, ValueError):
            return {"lists": {}}

    def get(self, pid: str, key: str) -> Optional[dict]:
        """{"at": time, "rows": [[id, name, ""], ...], "extra": {...}} when a list read with THIS key is kept, else None. `extra` is what the check also noted about the same answer
        (Nano-GPT: which models are for Decisions and which chat)."""
        item = self._read()["lists"].get(pid)
        if not isinstance(item, dict) or item.get("fp") != fingerprint(key) or not isinstance(item.get("rows"), list):
            return None
        rows = [[str(r[0]), str(r[1]), ""] for r in item["rows"] if isinstance(r, list) and len(r) >= 2]
        extra = item.get("extra") if isinstance(item.get("extra"), dict) else {}
        return {"at": float(item.get("at") or 0), "rows": rows, "extra": extra} if rows else None

    def put(self, pid: str, key: str, rows: list, extra: Optional[dict] = None) -> None:
        data = self._read()
        data["lists"][pid] = {"at": time.time(), "fp": fingerprint(key), "rows": [[r[0], r[1]] for r in rows], **({"extra": extra} if extra else {})}
        path = self._path_fn()
        tmp = path + ".tmp"
        try:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp, path)
        except OSError:
            pass

    def forget(self, pid: str) -> None:
        data = self._read()
        if data["lists"].pop(pid, None) is not None:
            try:
                with open(self._path_fn(), "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
            except OSError:
                pass
