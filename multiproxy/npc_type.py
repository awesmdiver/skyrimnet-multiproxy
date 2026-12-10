"""The "Type" of a character on the Voice clips list (2026-12-09): ONE plain word for what the game flags them as, saved when their voice is made.

SkyrimNet's actor data lists the character's factions (`factions`: `[{"name", "rank"}]`, seen live, docs/SKYRIMNET-GUIDE.md). The game only answers for loaded characters, so the word is
worked out and saved at the moment the voice is made (npc_voice_swap writes it into the journal; Voices made keeps it) and never worked out later. A voice made before this existed has no
word and the list shows a dash; nothing is guessed.

ONE list, in order of importance, turns a game flag into a plain word: to add a word, add one line to TYPE_FLAGS. A flag that is not on the list is skipped, never shown raw.
The names are the editor ids in Skyrim.esm (read from the game's own data 2026-12-09: each exists). Whether SkyrimNet reports them on a loaded character is proven only for the ones
marked in docs/SKYRIMNET-GUIDE.md; the rest could not be read live (SkyrimNet was not running when this was built).
"""
from typing import Callable, Optional

GENERAL = "General"          # a character whose factions are known and none of them has a word of its own

# (the game's faction, the plain word), most telling first. `CurrentFollowerFaction` counts at rank 0 or more (a dismissed follower has -1).
TYPE_FLAGS = (
    ("CurrentFollowerFaction", "Follower"),
    ("PlayerMarriedFaction", "Spouse"),
    ("JobJarlFaction", "Jarl"),
    ("JobStewardFaction", "Steward"),
    ("IsGuardFaction", "Guard"),
    ("JobPriestFaction", "Priest"),
    ("JobBardFaction", "Bard"),
    ("JobBlacksmithFaction", "Blacksmith"),
    ("JobInnkeeperFaction", "Innkeeper"),
    ("JobMerchantFaction", "Merchant"),
    ("CompanionsFaction", "Companion"),
    ("CollegeofWinterholdFaction", "College"),
    ("ThievesGuildFaction", "Thieves Guild"),
)

# Who the Skyrim mod reports as the player's real followers right now (uuids), set by MultiProxy's start-up; a follower the mod reports is a Follower even when the game's own faction
# does not say so.
followers_fn: Callable[[], set] = lambda: set()


def type_word(factions=(), ranks: Optional[dict] = None, follower: bool = False) -> str:
    """The plain word for this character: "" when nothing is known (no factions and not reported as a follower), else the first TYPE_FLAGS word that fits, else General.
    `ranks`: {faction name: rank}, when SkyrimNet gave them (a rank below 0 does not count)."""
    names = set(factions or ())
    ranks = ranks or {}
    if not names and not follower:
        return ""
    for flag, word in TYPE_FLAGS:
        if flag == "CurrentFollowerFaction":
            if follower or (flag in names and ranks.get(flag, 0) >= 0):
                return word
        elif flag in names:
            return word
    return GENERAL


def type_of(dash, npc, key: Optional[str]) -> str:
    """The word for this character, asked of SkyrimNet now. "" when it cannot be said (SkyrimNet does not answer, or knows nothing of them). Never raises."""
    try:
        follower = bool(npc is not None and getattr(npc, "uuid", "") and getattr(npc, "uuid", "") in (followers_fn() or ()))
    except Exception:
        follower = False
    try:
        info = dash.actor_info(key) if key else None
    except Exception:
        info = None
    if info is None:
        return type_word((), None, follower)
    return type_word(info.factions, dict(getattr(info, "ranks", ()) or ()), follower)
