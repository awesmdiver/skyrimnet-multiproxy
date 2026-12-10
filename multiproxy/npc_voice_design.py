"""A designed voice for one NPC (unique NPC voices, part 1, 2026-11-23): the description, the stable pick, and the files kept on disk.

The idea of designing a voice per nearby NPC is Cheesypeesy's (a prototype shared with the director; credited when the feature ships). This is our own code and our own words.

What goes into a description, and only this: the NPC's race and sex, a light flavour of their home hold (`homeland`; never where they stand now), and class and background **only when SkyrimNet gave them** (a background is passed on as given, shortened,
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
BACKGROUND_MAX = 420          # room for how a written profile says they speak
NAME_TAGS = ("merchant", "guard", "mage", "peasant")          # the game's own "[Merchant]" style tag in a generated NPC's name
JOB_FACTIONS = (("JobInnkeeperFaction", "innkeeper"), ("JobBlacksmithFaction", "blacksmith"), ("JobPriestFaction", "priest"), ("JobBardFaction", "bard"), ("JobSpellFaction", "mage"),
                ("IsGuardFaction", "guard"), ("JobFarmerFaction", "farmer"), ("JobMerchantFaction", "merchant"))          # (Skyrim's own faction names; only those that plainly say a job)


def job_hint(name: str, factions=()) -> Optional[str]:
    """A job SkyrimNet's data plainly states (the tag in the name, else a job faction), or None. A hint only: no personality is ever made from it."""
    tag = re.search(r"\[(\w+)\]", name or "")
    if tag and tag.group(1).lower() in NAME_TAGS:
        return tag.group(1).lower()
    return next((job for faction, job in JOB_FACTIONS if faction in (factions or ())), None)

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


# ---- homeland: where someone was born (docs/roadmap/voices-by-hold.md). Where they are standing now is never used. ----
# The holds, in one place: name -> (the words about the voice (approved 2026-12-07; the lore gives no accent, these are our own), its towns, its faction stems).
HOLDS = {
    "Haafingar": ("polished, measured, a little city", ("Solitude", "Dragon Bridge"), ("Haafingar", "Solitude", "DragonBridge")),
    "Whiterun": ("warm, easygoing, plain-spoken", ("Riverwood", "Rorikstead"), ("Whiterun", "Riverwood", "Rorikstead")),
    "Eastmarch": ("gruff, proud, deliberate", ("Windhelm", "Kynesgrove"), ("Eastmarch", "Windhelm", "Kynesgrove")),
    "The Rift": ("relaxed and homely", ("Riften", "Ivarstead", "Shor's Stone"), ("Rift", "Riften", "Ivarstead", "ShorsStone")),
    "The Reach": ("hard, guarded, clipped", ("Markarth", "Karthwasten"), ("Reach", "Markarth", "Karthwasten")),
    "Falkreath": ("quiet, low, solemn", (), ("Falkreath",)),
    "The Pale": ("rough, tired, hardy", ("Dawnstar",), ("Pale", "Dawnstar")),
    "Hjaalmarch": ("wary, subdued", ("Morthal",), ("Hjaalmarch", "Morthal")),
    "Winterhold": ("dry, weathered", (), ("Winterhold",)),
}
RIFTEN_WORDS = "relaxed, with a sly edge"          # the Rift's one difference: Riften town itself
RACE_HOMES = {"breton": "High Rock", "redguard": "Hammerfell", "imperial": "Cyrodiil", "dunmer": "Morrowind", "dark elf": "Morrowind", "altmer": "Summerset Isle",
              "high elf": "Summerset Isle", "bosmer": "Valenwood", "wood elf": "Valenwood", "orc": "Orc strongholds", "khajiit": "Elsweyr", "argonian": "Black Marsh"}
PROVINCES = {"Skyrim": (), "High Rock": ("Daggerfall", "Wayrest"), "Hammerfell": (), "Cyrodiil": ("Bruma", "Kvatch", "Imperial City"), "Morrowind": ("Blacklight",),
             "Summerset Isle": ("Summerset Isles", "Summerset", "Alinor"), "Valenwood": (), "Elsweyr": (), "Black Marsh": (), "Solstheim": (),
             "Orc strongholds": ("an Orc stronghold", "Narzulbur", "Mor Khazgur", "Dushnikh Yal", "Largashbur")}


@dataclass(frozen=True)
class Homeland:
    label: str = ""                   # "Whiterun, Skyrim", "Skyrim", "Hammerfell", or "" when it can't be told
    hold: Optional[str] = None        # a key of HOLDS, only for a Skyrim hold
    town: str = ""                    # the town that named it, when one did


def _places() -> dict:
    """{place name as written: (hold or None, province, town)}."""
    out = {}
    for hold, (_words, towns, _stems) in HOLDS.items():
        bare = hold[4:] if hold.startswith("The ") else hold
        for name in ((f"the {bare}", f"The {bare}") if bare != hold else (hold,)):
            out[name] = (hold, "Skyrim", "")
        for town in towns:
            out[town] = (hold, "Skyrim", town)
    for province, others in PROVINCES.items():
        for name in (province, *others):
            out[name] = (None, province, "")
    return out


PLACES = _places()
_PLACE = "|".join(re.escape(p) for p in sorted(PLACES, key=len, reverse=True))          # (capitals count: "the pale light" is not The Pale)
_CLAUSE = r"[^.,;:!?()]{0,70}?"                                                         # a birthplace is said in the same breath
_BIRTH = re.compile(rf"(?:(?i:\bborn\b)(?P<born>{_CLAUSE})\b(?P<p1>{_PLACE})\b"
                    rf"|(?i:\b(?:native (?:of|to)|hail(?:s|ed|ing)? from|birthplace(?: is| was|:)))(?P<from>{_CLAUSE})\b(?P<p2>{_PLACE})\b"
                    rf"|\b(?P<p3>{_PLACE})-born\b)")
_NOT_THERE = re.compile(r"\b(either|or|not|never|outside|far from|moved?|lived?|lives|living|came|settled|now|later|but|then|left|studie[ds]|joined|married|before|after)\b", re.I)
_SOMEONE_ELSE = re.compile(r"\b(mother|father|parents?|husband|wife|son|daughter|brother|sister|ancestors?|children|child|not|never|if|whether)\b[^.;!?]{0,25}$", re.I)


def birthplace(text: Optional[str]) -> Optional[tuple]:
    """(hold or None, province, town) when the writing plainly says where THEY were born, else None. Careful on purpose: a doubtful sentence says nothing."""
    text = " ".join(str(text or "").split())
    for m in _BIRTH.finditer(text):
        if _SOMEONE_ELSE.search(text[max(0, m.start() - 60):m.start()]):
            continue
        between = m.group("born")
        if between is not None and (not re.search(r"\b(in|at|near|on|among)\b", between) or _NOT_THERE.search(between)):
            continue
        if m.group("from") is not None and _NOT_THERE.search(m.group("from")):
            continue
        if re.match(r"\s+or\b", text[m.end():]):          # "born in Cyrodiil or Skyrim"
            continue
        return PLACES[m.group("p1") or m.group("p2") or m.group("p3")]
    return None


def faction_hold(factions=()) -> tuple:
    """(hold, town) the game's own factions say someone belongs to (`CrimeFaction<Hold>` first, else `Town<Place>Faction`), or (None, "")."""
    stems = {stem: hold for hold, (_w, _t, all_stems) in HOLDS.items() for stem in all_stems}
    names = [str(f) for f in factions or ()]
    town = next((n[4:-7] for n in names if n.startswith("Town") and n.endswith("Faction") and n[4:-7] in stems), "")
    hold = next((stems[n[12:]] for n in names if n.startswith("CrimeFaction") and n[12:] in stems), None) or stems.get(town)
    return (hold, town if town and stems[town] == hold else "") if hold else (None, "")


def homeland(race: Optional[str], factions=(), text: Optional[str] = None) -> Homeland:
    """Where this NPC is from: 1. the birthplace their writing names; 2. a Nord: Skyrim, and the hold their factions name; 3. any other race: that race's homeland
    (a Skyrim hold's factions do not make them from there); 4. otherwise unknown."""
    r = (race or "").strip().lower()
    r = r[:-6] if r.endswith(" child") else r
    born = birthplace(text)
    if born:
        hold, province, town = born
        if hold is None and province == "Skyrim" and r == "nord":
            hold, town = faction_hold(factions)
        return Homeland(f"{hold}, Skyrim" if hold else province, hold, town)
    if r == "nord":
        hold, town = faction_hold(factions)
        return Homeland(f"{hold}, Skyrim" if hold else "Skyrim", hold, town)
    return Homeland(RACE_HOMES.get(r, ""))


def hold_words(home: Optional[Homeland], written: bool = False) -> str:
    """The one sentence a Skyrim hold adds to a description, or "". `written`: there is writing about them, which wins where the two disagree."""
    if home is None or home.hold not in HOLDS:
        return ""
    words = RIFTEN_WORDS if home.town == "Riften" else HOLDS[home.hold][0]
    name = "the " + home.hold[4:] if home.hold.startswith("The ") else home.hold
    return f"A light touch of {name}{', unless what is written about them says otherwise' if written else ''}: {words}."


def _pick(options: tuple, key: str, seed: int, field: str) -> str:
    h = hashlib.sha256(f"{key}|{seed}|{field}".encode("utf-8")).digest()
    return options[int.from_bytes(h[:4], "big") % len(options)]


def engine_seed(key: str, seed: int) -> int:
    """The number given to the voice engine: stable for the same NPC and redo seed."""
    return int.from_bytes(hashlib.sha256(f"engine|{key}|{seed}".encode("utf-8")).digest()[:4], "big") % 2_000_000_000


def traits(key: str, race: Optional[str], seed: int = 0) -> dict:
    """The words `describe` picks for this NPC and seed, one by one (Voices made's Sound and Mood lines show exactly these)."""
    note = RACES.get((race or "").strip().lower(), FALLBACK_RACE)
    manner = note.split(", ", 1)[1] if ", " in note else note
    for lead in ("with an ", "with a "):
        if manner.startswith(lead):
            manner = manner[len(lead):]
    return {"pitch": _pick(PITCH, key, seed, "pitch"), "texture": _pick(TEXTURE, key, seed, "texture"), "pace": _pick(PACE, key, seed, "pace"),
            "presence": _pick(PRESENCE, key, seed, "presence"), "manner": manner}


_STOP = re.compile(r"[.!?…]+[\"'”’)\]]*(?= |$)")
_NOT_AN_END = frozenset("mr mrs ms dr st jr sr vs mt lt capt gen col sgt prof e.g i.e".split())


def fit(text: Optional[str], limit: int) -> str:
    """`text` in one line of at most `limit` characters: whole as it is, else cut after the last whole sentence that fits (not at "Mr." or an initial), and when even the
    first is too long, at a whole word with a full stop. Every cut of a bio or a voice description goes through here."""
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text
    end = 0
    for m in _STOP.finditer(text):
        if m.end() > limit:
            break
        word = text[:m.start()].rsplit(" ", 1)[-1].lstrip("\"'“‘(")
        if m.group(0) == "." and (word.lower() in _NOT_AN_END or (len(word) == 1 and word.isupper() and word != "I")):
            continue
        if not text[m.end():].lstrip()[:1].islower():          # ("wait... what" goes on)
            end = m.end()
    if end:
        return text[:end]
    head = text[:limit]
    head = head.rsplit(" ", 1)[0] if " " in head else head[:-1]
    return head.rstrip(" .,;:-—–(\"'“‘") + "."


_ACCENT_TAIL = re.compile(r" With an? [A-Za-z]+ English accent\.$")          # (what Make a voice adds after the box's words)
_ENDS_WHOLE = re.compile(r"[.!?…][\"'”’)\]]*$")
OLD_CUT = 500                  # Make a voice's limit: before cuts were made at a whole sentence, a longer text stopped right there
FILLED_FROM = ("profile", "profile_bio", "bio", "job", "race_sex", "ai")          # what MultiProxy itself can put in a description box


def whole_sentences(text: Optional[str]) -> str:
    """For showing a description saved before `fit` made the cuts: one that stops mid-sentence at OLD_CUT is given up to its last whole sentence. Anything else as it is."""
    text = str(text or "")
    tail = _ACCENT_TAIL.search(text)
    body, accent = (text[:tail.start()], tail.group(0)) if tail else (text, "")
    if len(body) not in (OLD_CUT - 1, OLD_CUT) or _ENDS_WHOLE.search(body):          # (one less: the cut fell after a space)
        return text
    return fit(body, len(body) - 1) + accent


def prompt_source(text: str, filled: Optional[str], filled_from: Optional[str]) -> Optional[str]:
    """Where the words a voice was made from came from. `filled`: what was put in the box before the player touched it ("" for nothing, None when not known).
    Unchanged: `filled_from` (one of FILLED_FROM, else None). Changed with some of it left (four words in a row): "edited". None of it left: "typed"."""
    if filled is None:
        return None
    now, was = " ".join(str(text or "").split()).casefold().split(), " ".join(str(filled).split()).casefold().split()
    if now == was:
        return filled_from if filled_from in FILLED_FROM else None
    n = min(4, len(was))
    runs = {tuple(was[i:i + n]) for i in range(len(was) - n + 1)} if n else set()
    return "edited" if any(tuple(now[i:i + n]) in runs for i in range(len(now) - n + 1)) else "typed"


def describe(key: str, race: Optional[str], gender: Optional[str], klass: Optional[str] = None, background: Optional[str] = None, seed: int = 0,
             home: Optional[Homeland] = None, limit: Optional[int] = None) -> str:
    """The written description Breeze designs the voice from. Nothing is invented: an unknown race or sex gets a plain fallback, a missing class or background is left out.
    `limit`: the most characters it may be; the background gets only the room the words before it leave."""
    race_note = RACES.get((race or "").strip().lower(), FALLBACK_RACE)
    sex = {"male": "A man's voice", "female": "A woman's voice"}.get(gender or "", "A voice")
    parts = [f"{sex}: {race_note}.",
             f"{_pick(PITCH, key, seed, 'pitch').capitalize()}, {_pick(TEXTURE, key, seed, 'texture')} texture, {_pick(PACE, key, seed, 'pace')}, {_pick(PRESENCE, key, seed, 'presence')}."]
    if hold_words(home):
        parts.append(hold_words(home, written=bool(background)))
    if klass:
        parts.append(f"Their trade: {klass.strip()}.")
    if background:
        lead = "About them, as written: "
        room = BACKGROUND_MAX if limit is None else min(BACKGROUND_MAX, limit - len(" ".join(parts)) - 1 - len(lead))
        about = fit(background, room) if room > 1 else ""
        if about:
            parts.append(lead + about)
    return " ".join(parts) if limit is None else fit(" ".join(parts), limit)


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

    def delete(self, key: str) -> None:
        """Throw away the designed voice kept here (Voices made > Delete). The journal's backups of what was there before are not touched."""
        d = self._dir(key)
        for name in ("clip.wav", "meta.json", "clip.wav.tmp", "meta.json.tmp"):
            (d / name).unlink(missing_ok=True)
        try:
            d.rmdir()
        except OSError:
            pass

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
