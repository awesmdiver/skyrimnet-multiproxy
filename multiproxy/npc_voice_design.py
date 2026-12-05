"""A designed voice for one NPC (unique NPC voices, part 1, 2026-11-23): the description, the stable pick, and the files kept on disk.

The idea of designing a voice per nearby NPC is Cheesypeesy's (a prototype shared with the director; credited when the feature ships). This is our own code and our own words.

What goes into a description, and only this: the NPC's race and sex, and class and background **only when SkyrimNet gave them** (a background is passed on as given, shortened,
never invented or filled in). A small table of our own gives each race a manner of speaking; a stable pick of pitch, texture, pace and presence is seeded from the NPC's canonical
character key and the redo seed, so the same NPC and seed always give the same description and the same voice, and a new seed gives another.

Kept on disk for every designed voice (`<folder>/voices/<safe key>/`): `clip.wav`, `meta.json` (key, name, uuid, description, seed, sentence, the words in the clip, the id it was
registered under, its clip hash, when). Never regenerated silently: a voice that is on disk is reused.
"""
import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional
import readable_json

SENTENCE = "I have walked this road for thirty years, and I have never seen the sky look quite like this."          # the words in every designed clip (also the clip's words for the engine)
BACKGROUND_MAX = 240

RACES = {          # a manner of speaking for each race, our own wording
    "nord": "a Nord, plain-spoken and sturdy, with a northern lilt",
    "breton": "a Breton, with a soft, well-bred way of speaking",
    "imperial": "an Imperial, measured and formal, with a clear city accent",
    "redguard": "a Redguard, confident and rhythmic, with a warm desert accent",
    "altmer": "an Altmer, precise and a little haughty, with crisp vowels",
    "high elf": "an Altmer, precise and a little haughty, with crisp vowels",
    "bosmer": "a Bosmer, quick and light, with a lively, playful edge",
    "wood elf": "a Bosmer, quick and light, with a lively, playful edge",
    "dunmer": "a Dunmer, dry and guarded, with a low rasp",
    "dark elf": "a Dunmer, dry and guarded, with a low rasp",
    "orc": "an Orc, blunt and gravelly, with a heavy, slow strength",
    "khajiit": "a Khajiit, purring and flowing, with a soft growl in the throat",
    "argonian": "an Argonian, hissing slightly, with an even, unhurried tone",
    "dremora": "a Dremora, cold and commanding, with a deep, echoing menace",
}
PITCH = ("low pitch", "mid-low pitch", "mid pitch", "mid-high pitch", "high pitch")
TEXTURE = ("smooth", "warm", "husky", "rough", "clear", "breathy", "reedy")
PACE = ("slow pace", "steady pace", "brisk pace")
PRESENCE = ("quiet presence", "calm presence", "strong presence", "commanding presence")
FALLBACK_RACE = "a person of Skyrim, with an everyday way of speaking"


def _pick(options: tuple, key: str, seed: int, field: str) -> str:
    h = hashlib.sha256(f"{key}|{seed}|{field}".encode("utf-8")).digest()
    return options[int.from_bytes(h[:4], "big") % len(options)]


def engine_seed(key: str, seed: int) -> int:
    """The number given to the voice engine: stable for the same NPC and redo seed."""
    return int.from_bytes(hashlib.sha256(f"engine|{key}|{seed}".encode("utf-8")).digest()[:4], "big") % 2_000_000_000


def describe(key: str, race: Optional[str], gender: Optional[str], klass: Optional[str] = None, background: Optional[str] = None, seed: int = 0) -> str:
    """The written description Breeze designs the voice from. Nothing is invented: an unknown race or sex gets a plain fallback, a missing class or background is left out."""
    race_note = RACES.get((race or "").strip().lower(), FALLBACK_RACE)
    sex = {"male": "A man's voice", "female": "A woman's voice"}.get(gender or "", "A voice")
    parts = [f"{sex}: {race_note}.",
             f"{_pick(PITCH, key, seed, 'pitch').capitalize()}, {_pick(TEXTURE, key, seed, 'texture')} texture, {_pick(PACE, key, seed, 'pace')}, {_pick(PRESENCE, key, seed, 'presence')}."]
    if klass:
        parts.append(f"Their trade: {klass.strip()}.")
    if background:
        b = " ".join(background.split())
        parts.append("About them, as written: " + (b if len(b) <= BACKGROUND_MAX else b[:BACKGROUND_MAX].rsplit(" ", 1)[0] + "..."))
    return " ".join(parts)


def safe_name(key: str) -> str:
    stem = re.sub(r"[^a-z0-9_-]+", "_", key.lower()).strip("_")[:60] or "npc"
    return f"{stem}-{hashlib.sha256(key.encode('utf-8')).hexdigest()[:8]}"


@dataclass
class DesignedVoice:
    key: str
    name: str
    uuid: str
    description: str
    seed: int
    sentence: str
    words: str
    registered_id: Optional[str]
    clip_sha256: str
    made_at: float


class VoiceStore:
    """The designed voices on disk: one folder each, `clip.wav` and `meta.json`, written atomically."""

    def __init__(self, folder):
        self.folder = Path(folder)

    def _dir(self, key: str) -> Path:
        return self.folder / "voices" / safe_name(key)

    def save(self, voice: DesignedVoice, wav: bytes) -> None:
        d = self._dir(voice.key)
        d.mkdir(parents=True, exist_ok=True)
        for name, data in (("clip.wav", wav), ("meta.json", readable_json.text(asdict(voice)).encode("utf-8"))):
            tmp = d / (name + ".tmp")
            tmp.write_bytes(data)
            os.replace(tmp, d / name)

    def load(self, key: str) -> Optional[tuple]:
        d = self._dir(key)
        try:
            meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
            wav = (d / "clip.wav").read_bytes()
            voice = DesignedVoice(**meta)
        except (OSError, ValueError, TypeError):
            return None
        if hashlib.sha256(wav).hexdigest() != voice.clip_sha256:
            return None
        return voice, wav

    def set_registered(self, key: str, registered_id: str) -> None:
        got = self.load(key)
        if got:
            voice, wav = got
            voice.registered_id = registered_id
            self.save(voice, wav)


async def design(store: VoiceStore, engine, npc, key: str, seed: int = 0, now=time.time, redo: bool = False) -> tuple:
    """The designed voice for this NPC: the one already on disk when there is one, otherwise a new one made by the voice engine (`engine.design_clip(description, sentence, seed)`).
    Returns (DesignedVoice, wav). A voice on disk is never replaced silently: only `redo=True` (a person asked for another) makes a new one."""
    got = store.load(key)
    if got and not redo:
        return got
    description = describe(key, npc.race, npc.gender, npc.klass, npc.background, seed)
    wav = await engine.design_clip(description, SENTENCE, engine_seed(key, seed))
    voice = DesignedVoice(key, npc.name, npc.uuid, description, seed, SENTENCE, SENTENCE, None, hashlib.sha256(wav).hexdigest(), now())
    store.save(voice, wav)
    return voice, wav
