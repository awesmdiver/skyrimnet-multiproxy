"""Cloud voice (2026-12-05): the cloud makers an NPC's voice can be designed by, behind one interface, so the NPC voices card never names a maker.

On screen the choice is **Cloud voice**, never "Breeze cloud": more cloud providers will come (director, 2026-12-05). A maker is one entry in `MAKERS`; adding the next is one new entry
(its own client module, a key in the Providers tab, a check) and nothing in the card changes. Breeze is the only entry for now (`breeze_cloud.py`).

A maker's `Designer` is what the card (and `npc_voice_swap`/`npc_voice_design`'s later wiring) calls:
    ready()                                  a key is saved and its last check passed
    await design(description, sentence)      -> `cloud_voice.Designed` (sound bytes, their type, length): a temporary preview, nothing saved to the account
`cloud_voice_ready()` is the one question the card asks: "is a cloud provider set up and checked?". Until it is true the card keeps **Cloud voice** switched off, with
`OFF_WORDS` ("In cloud is off until a cloud provider is set up and checked in Providers.").

Not here: turning the sound into the WAV the voice engine wants (the local designer's `design_clip` returns WAV), and the daily-credit budget around many designs; both belong to the
item that lets the card actually use Cloud voice.
"""
import io
import wave
from dataclasses import dataclass
from typing import Optional

import breeze_cloud

OFF_WORDS = "In cloud is off until a cloud provider is set up and checked in Providers."


@dataclass(frozen=True)
class Designed:
    audio: bytes
    media_type: str
    duration_secs: Optional[float]


PCM_RATE = 24000                    # Breeze's raw sound: 24 kHz, mono, 16-bit
CREDITS_BACK_MIN = 5.0              # the balance that counts as "credits are back" (one short design costs about 4)


class CloudTrouble(Exception):
    """What a cloud maker's trouble means to the card, whatever the maker: `code` is "credits" (used up), "net" (can't reach it), "key" (the key doesn't work) or "busy" (try again soon)."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def pcm_to_wav(pcm: bytes, rate: int = PCM_RATE) -> bytes:
    """Raw 16-bit mono sound wrapped in a WAV header (Python's own `wave`; no decoder needed)."""
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm[: len(pcm) - len(pcm) % 2])
    return out.getvalue()


MIN_SOUND_S, MAX_SOUND_S = 0.25, 60.0          # a designed sample is a few seconds; anything outside these is not what was asked for


def _sound_ok(frames: int, rate: int) -> bool:
    return rate > 0 and MIN_SOUND_S <= frames / rate <= MAX_SOUND_S


def _looks_like_something_else(audio: bytes) -> bool:
    """Text (an error page, JSON) or a container we don't read (MP3, Ogg, FLAC, WebM): not raw sound, and never saved as a voice."""
    head = audio[:256]
    if head[:1] in (b"{", b"<", b"[") or all(32 <= b < 127 or b in (9, 10, 13) for b in head):
        return True
    return head[:3] == b"ID3" or head[:4] in (b"OggS", b"fLaC", bytes([0x1A, 0x45, 0xDF, 0xA3])) or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0)


def to_wav(audio: bytes) -> bytes:
    """The sound as the WAV the swapper and SkyrimNet need, or `CloudTrouble("net")` for anything that is not sound. A WAV is checked (it must open, be 16-bit with one or two channels and a
    sensible rate, and last between a quarter second and a minute) and passed on as it is; raw 24 kHz 16-bit sound of a sensible length is wrapped in a header; anything else (text, an MP3,
    an odd size) is refused. MultiProxy has no MP3 reader, which is why designs ask Breeze for raw sound (`pcm_24000`)."""
    if audio[:4] == b"RIFF":
        try:
            with wave.open(io.BytesIO(audio)) as w:
                ok = w.getsampwidth() == 2 and w.getnchannels() in (1, 2) and 8000 <= w.getframerate() <= 48000 and _sound_ok(w.getnframes(), w.getframerate())
                ok = ok and len(w.readframes(w.getnframes())) == w.getnframes() * w.getnchannels() * 2          # (the header's size must be the data really there)
        except (wave.Error, EOFError, ValueError):
            ok = False
        if not ok:
            raise CloudTrouble("net")
        return audio
    if _looks_like_something_else(audio) or not _sound_ok(len(audio) // 2, PCM_RATE):
        raise CloudTrouble("net")
    return pcm_to_wav(audio)


class Designer:
    """One cloud maker. `provider_id` is its Providers-tab id (where the key lives)."""
    id = ""
    name = ""
    provider_id = ""

    def ready(self) -> bool:
        raise NotImplementedError

    async def design(self, description: str, sentence: str) -> Designed:
        raise NotImplementedError

    async def design_wav(self, description: str, sentence: str) -> bytes:
        """The designed voice as WAV bytes. Raises `CloudTrouble` ("credits" | "net" | "key" | "busy"); nothing is saved to the person's account."""
        raise NotImplementedError

    async def credits_back(self) -> bool:
        """True when the maker has credits to design with again (a free, cheap question). Raises `CloudTrouble` ("net" | "key")."""
        raise NotImplementedError


class BreezeDesigner(Designer):
    id, name, provider_id = "breeze", "Breeze", "breeze"

    def ready(self) -> bool:
        return breeze_cloud.breeze_cloud_ready()

    async def design(self, description: str, sentence: str) -> Designed:
        client = breeze_cloud.designer()
        if client is None:
            raise breeze_cloud.BadKey("no checked key")
        p = await client.design_preview(description, sentence)          # (the stronger setting costs the same as the plain one: docs/roadmap/breeze-cloud-vs-local.md)
        return Designed(p.audio, p.media_type, p.duration_secs)

    async def design_wav(self, description: str, sentence: str) -> bytes:
        client = breeze_cloud.designer()
        if client is None:
            raise CloudTrouble("key")
        try:
            p = await client.design_preview(description, sentence, output_format=f"pcm_{PCM_RATE}")          # raw sound, so it becomes a WAV with no decoder
        except breeze_cloud.BadKey:
            breeze_cloud.mark_bad_key()
            raise CloudTrouble("key") from None
        except breeze_cloud.OutOfCredits:
            raise CloudTrouble("credits") from None
        except breeze_cloud.RateLimited:
            raise CloudTrouble("busy") from None
        except (breeze_cloud.Unreachable, ValueError):
            raise CloudTrouble("net") from None
        return to_wav(p.audio)

    async def credits_back(self) -> bool:
        client = breeze_cloud.designer()
        if client is None:
            raise CloudTrouble("key")
        try:
            return (await client.balance()).balance >= CREDITS_BACK_MIN
        except breeze_cloud.BadKey:
            breeze_cloud.mark_bad_key()
            raise CloudTrouble("key") from None
        except breeze_cloud.BreezeError:
            raise CloudTrouble("net") from None


MAKERS: tuple = (BreezeDesigner(),)


def ready_makers() -> list:
    return [m for m in MAKERS if m.ready()]


def cloud_voice_ready() -> bool:
    """True when at least one cloud provider is set up and its check passed: the NPC voices card enables its **Cloud voice** choice on this."""
    return bool(ready_makers())


AUTO_SENTENCE = "The road is long, but I know the way."          # 37 characters: a design costs about one credit for every ten characters, so the short line keeps Automatic voices cheap


class AutoDesigner:
    """What Automatic voices calls for the cloud: `design(description, sentence, seed) -> WAV` (the seed is ignored: a cloud design is not seeded), `recheck()`, and the two facts the loop reads:
    `sentence` (the short line) and `uses_card` (False: the graphics card is not used, so the loop waits only for speech)."""
    sentence = AUTO_SENTENCE
    uses_card = False

    def __init__(self, maker: Designer):
        self.maker = maker

    async def design(self, description: str, sentence: str, seed: int) -> bytes:
        return await self.maker.design_wav(description, sentence)

    async def recheck(self) -> bool:
        return await self.maker.credits_back()


def auto_designer() -> Optional[AutoDesigner]:
    m = first_ready()
    return AutoDesigner(m) if m else None


def first_ready() -> Optional[Designer]:
    got = ready_makers()
    return got[0] if got else None
