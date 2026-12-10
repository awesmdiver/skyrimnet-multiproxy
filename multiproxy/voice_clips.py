"""Your own voice clips (2026-10-02): a clip of the player's own for any voice, used instead of the one SkyrimNet sends.

Higgs copies a voice from a short reference clip. SkyrimNet uploads one for every line (a low-quality one, 24 kHz mono, named after the voice:
`femalenord.wav`). The clips folder lives on the device that runs Higgs, next to the engine (`<voice folder>/clips`), and is the same code on the main device and
on a Courier device (this file is shipped in the Courier package; nothing here imports MultiProxy):

    clips/                      the player's own clips: `femalenord.wav` is used for the voice SkyrimNet calls `femalenord` (case and file type ignored)
    clips/from-skyrimnet/       the FIRST clip SkyrimNet sent for each voice, kept so that voice stays the same from line to line
    clips/replaced/             a clip of the player's that was replaced or removed, moved here with a timestamp (never deleted)

What can be read: **WAV files** (any sample rate, mono or stereo, 8 to 32 bits per sample); that is what the standard library reads, so there is no extra program
to install. Any other kind of sound file in the folder is listed with "format not supported" and never reaches the engine. A file dropped into the folder is
found the next time anything looks (every line, every list), so no restart is needed. Clips never leave the player's own devices.
"""
import hashlib
import io
import json
import os
import re
import struct
import sys
import time
import wave
import array
from pathlib import Path
from typing import Callable, Optional

from voice_engine import REFERENCE_MAX_BYTES, VoiceEngineError

BAD_CLIP = "Format not supported · That voice clip's format isn't supported."
REFERENCE_MAX_SECONDS = 30            # longer clips are cut: the engine only needs a few seconds of a voice and encoding time grows with length
CLIP_MAX_BYTES = 24 * 1024 * 1024     # the biggest file taken as a clip (the engine gets at most 30 s of it)
SOUND_EXTENSIONS = (".wav", ".mp3", ".ogg", ".flac", ".m4a", ".aac", ".wma", ".opus", ".aif", ".aiff", ".mp4", ".webm")
READABLE_EXTENSIONS = (".wav",)
FORMATS_SAY = "WAV files"             # what the screen says can be used

class ClipFormatError(VoiceEngineError):
    def __init__(self, kind: str = ""):
        super().__init__(400, BAD_CLIP)
        self.kind = kind                  # what the file is, when it is not a WAV MultiProxy can read: "OGG", "MP3", "FLAC", "XWM", ... ("" when unknown)


def sniff_kind(data: bytes) -> str:
    """What kind of sound file this is, by its first bytes (for the log): the game's own sound formats and the usual others."""
    head = data[:16]
    if head[:4] == b"OggS":
        return "OGG"
    if head[:3] == b"ID3" or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0):
        return "MP3"
    if head[:4] == b"fLaC":
        return "FLAC"
    if head[:4] == b"RIFF" and head[8:12] == b"XWMA":
        return "XWM"
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "WAV"
    if head[4:8] == b"ftyp":
        return "M4A or MP4"
    if head[:4] == b"FORM":
        return "AIFF"
    return "unknown"


_FORMAT_NAMES = {1: "PCM", 3: "float", 0xFFFE: "extensible", 2: "ADPCM", 85: "MP3 in WAV", 0x11: "IMA ADPCM"}


# The facts line is built from a header that came from outside, so it is bounded: printable ASCII only, at most this many part names of at most 4 characters, and the walk stops
# after FACTS_MAX_WALK parts (security review 4.2.0, S1).
FACTS_MAX_PARTS = 8
FACTS_MAX_WALK = 64
FACTS_MAX_CHARS = 300


def _plain_tag(tag: bytes) -> str:
    """A part's four-byte name as printable ASCII: any other byte becomes `?`."""
    return "".join(chr(b) if 33 <= b < 127 else ("" if b == 32 else "?") for b in tag[:4]) or "?"


def clip_facts(data: bytes) -> str:
    """One short line about a clip's own header, for the log: format, channels, rate, bits, length of the sound and any extra parts before it. Never the sound."""
    if len(data) < 12 or data[:4] not in (b"RIFF", b"RF64") or data[8:12] != b"WAVE":
        return f"not a WAV file ({sniff_kind(data)}), {len(data)} bytes"
    pos, fmt, extra, dlen, note, walked = 12, None, [], None, "", 0
    while pos + 8 <= len(data) and walked < FACTS_MAX_WALK:
        walked += 1
        tag, size = data[pos:pos + 4], struct.unpack("<I", data[pos + 4:pos + 8])[0]
        body = pos + 8
        if tag == b"fmt " and size >= 16 and body + 16 <= len(data):
            fmt = struct.unpack("<HHIIHH", data[body:body + 16])
        elif tag == b"data":
            dlen = size
            if size in (0, 0xFFFFFFFF):
                note = f" (the header says {size}, the file holds {len(data) - body})"
            elif body + size > len(data):
                note = f" (cut short: the header says {size}, the file holds {len(data) - body})"
            break
        else:
            if len(extra) < FACTS_MAX_PARTS:
                extra.append(_plain_tag(tag))
        pos = _next_part(data, body, size)
    if fmt is None:
        return f"WAV with no readable format part, {len(data)} bytes"
    kind, ch, rate, _, _, bits = fmt
    out = f"{_FORMAT_NAMES.get(kind, 'format ' + str(kind))}, {ch} channel{'s' if ch != 1 else ''}, {rate} Hz, {bits}-bit, "
    out += f"{dlen} bytes of sound{note}" if dlen is not None else "no sound part"
    if extra:
        out += ", extra parts before the sound: " + " ".join(extra) + (" ..." if walked >= FACTS_MAX_WALK or len(extra) >= FACTS_MAX_PARTS else "")
    return out[:FACTS_MAX_CHARS]


def is_plain_wav(data: bytes) -> bool:
    """Exactly the file the engine reads without trouble: a 44-byte header (RIFF, a 'fmt ' part of 16 bytes for 16-bit mono PCM at 24 kHz, 'data' straight after it) and a
    sound part whose stated length is the real length. Anything else (extra parts, an 'extensible' header, a length left at 0 or 0xFFFFFFFF, a missing pad byte) is written afresh."""
    if len(data) < 46 or data[:4] != b"RIFF" or data[8:16] != b"WAVEfmt " or data[36:40] != b"data":
        return False
    fsize, kind, ch, rate, byte_rate, align, bits = struct.unpack("<IHHIIHH", data[16:36])
    dsize = struct.unpack("<I", data[40:44])[0]
    return (fsize == 16 and kind == 1 and ch == 1 and rate == _RATE_OUT and bits == 16 and align == 2 and byte_rate == 2 * _RATE_OUT
            and dsize == len(data) - 44 and dsize % 2 == 0 and struct.unpack("<I", data[4:8])[0] == len(data) - 8)


_RATE_OUT = 24000
_PREPARED: dict = {}                  # sha-256 of a clip -> its prepared WAV (SkyrimNet quotes the same sample for every line of a voice: it is worked out once)
_PREPARED_KEEP = 24


def _next_part(data: bytes, body: int, size: int) -> int:
    """Where the next part of a RIFF file starts. A part of odd size is followed by one pad byte, except in files by programs that forgot it: when 'data' or 'fmt ' starts
    right where the part ends, there is no pad byte."""
    if size & 1 and data[body + size:body + size + 4] in (b"data", b"fmt "):
        return body + size
    return body + size + (size & 1)


def _riff_parts(data: bytes) -> Optional[tuple]:
    """(channels, bits, rate, is_float, raw sample bytes) from a RIFF/WAVE file the standard library refuses (floating-point samples, the 'extensible' header
    some programs write, a data size left at 0 or 0xFFFFFFFF by a program that streamed it). None when it is no such file."""
    if len(data) < 44 or data[:4] not in (b"RIFF", b"RF64") or data[8:12] != b"WAVE":
        return None
    pos, fmt, raw = 12, None, None
    while pos + 8 <= len(data):
        tag, size = data[pos:pos + 4], struct.unpack("<I", data[pos + 4:pos + 8])[0]
        body = pos + 8
        if tag == b"fmt " and size >= 16:
            fmt = struct.unpack("<HHIIHH", data[body:body + 16])
            if fmt[0] == 0xFFFE and size >= 26:
                fmt = (struct.unpack("<H", data[body + 24:body + 26])[0],) + fmt[1:]       # the real kind is the first two bytes of the sub-format
        elif tag == b"data":
            end = body + size if size not in (0, 0xFFFFFFFF) and body + size <= len(data) else len(data)
            raw = data[body:end]
            break
        pos = _next_part(data, body, size)
    if not fmt or raw is None:
        return None
    kind, ch, rate, _, _, bits = fmt
    if kind not in (1, 3) or ch < 1 or bits not in (8, 16, 24, 32, 64) or (kind == 3 and bits not in (32, 64)):
        return None
    return ch, bits, rate, kind == 3, raw


def _read_wav(data: bytes) -> tuple:
    """(channels, bits, rate, is_float, raw sample bytes), reading at most REFERENCE_MAX_SECONDS of sound. Raises ClipFormatError."""
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            ch, width, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            if width in (1, 2, 3, 4) and ch >= 1 and rate >= 1 and n > 0:
                return ch, width * 8, rate, False, w.readframes(min(n, rate * REFERENCE_MAX_SECONDS))
    except (wave.Error, EOFError, struct.error, RuntimeError):
        pass
    parts = _riff_parts(data)
    if parts is None:
        raise ClipFormatError(sniff_kind(data))
    ch, bits, rate, is_float, raw = parts
    return ch, bits, rate, is_float, raw[: rate * ch * (bits // 8) * REFERENCE_MAX_SECONDS]


def _to_mono_16(ch: int, bits: int, is_float: bool, raw: bytes) -> list:
    """The samples as one channel of 16-bit numbers (several channels are averaged)."""
    width = bits // 8
    raw = raw[: len(raw) - len(raw) % (width * ch)]
    if is_float:
        arr = array.array("f" if bits == 32 else "d")
        arr.frombytes(raw)
        if sys.byteorder == "big":
            arr.byteswap()
        samples = [max(-32768, min(32767, int(v * 32767))) if v == v else 0 for v in arr]
    elif bits == 8:
        samples = [(b - 128) << 8 for b in raw]
    elif bits == 16:
        arr = array.array("h")
        arr.frombytes(raw)
        if sys.byteorder == "big":
            arr.byteswap()
        samples = list(arr)
    elif bits == 24:
        samples = [int.from_bytes(raw[i:i + 3], "little", signed=True) >> 8 for i in range(0, len(raw), 3)]
    else:
        arr = array.array("i")
        arr.frombytes(raw)
        if sys.byteorder == "big":
            arr.byteswap()
        samples = [v >> 16 for v in arr]
    if ch > 1:
        samples = [sum(samples[i:i + ch]) // ch for i in range(0, len(samples) - len(samples) % ch, ch)]
    return samples


def _resample(samples: list, rate: int, target: int = _RATE_OUT) -> list:
    """To 24 kHz. Coming down from a higher rate each new sample is the average of the old ones it covers (so the high sounds that would turn into noise are smoothed
    away); going up from a lower rate (SkyrimNet's 16 kHz) it is the straight line between the two old ones either side."""
    if rate == target or not samples:
        return samples
    ratio = rate / target
    count = int(len(samples) / ratio)
    if ratio > 1:
        total = [0]
        for v in samples:
            total.append(total[-1] + v)
        out = []
        for k in range(count):
            lo, hi = int(k * ratio), max(int(k * ratio) + 1, min(len(samples), int((k + 1) * ratio)))
            out.append((total[hi] - total[lo]) // (hi - lo))
        return out
    out = []
    last = len(samples) - 1
    for k in range(count):
        pos = k * ratio
        i0 = int(pos)
        i1 = min(i0 + 1, last)
        frac = pos - i0
        out.append(int(samples[i0] * (1 - frac) + samples[i1] * frac))
    return out


def prepare_reference(data: bytes) -> bytes:
    """A WAV the engine accepts: mono, 24 kHz, 16-bit, at most REFERENCE_MAX_SECONDS and 5 MiB. A file that is already so is returned as it is.
    Taken in: any sample rate from 4 kHz up (SkyrimNet's 16 kHz, 22.05, 24, 44.1 and 48 kHz), mono or any number of channels, 8, 16, 24, 32-bit whole-number or 32/64-bit
    floating-point samples. Anything that is not a WAV file raises ClipFormatError (the caller decides what to do about it). Done once per clip (remembered by checksum)."""
    key = hashlib.sha256(data).digest()
    if key in _PREPARED:
        return _PREPARED[key]
    out = _prepare(data)
    if len(_PREPARED) >= _PREPARED_KEEP:
        _PREPARED.pop(next(iter(_PREPARED)))
    _PREPARED[key] = out
    return out


def _prepare(data: bytes) -> bytes:
    ch, bits, rate, is_float, raw = _read_wav(data)
    if rate < 4000:
        raise ClipFormatError()
    if len(data) <= 2 * _RATE_OUT * REFERENCE_MAX_SECONDS + 1024 and len(data) <= REFERENCE_MAX_BYTES and is_plain_wav(data):
        return data                                               # already exactly what the engine wants (a plain 44-byte header): not written again
    samples = _resample(_to_mono_16(ch, bits, is_float, raw), rate)[: _RATE_OUT * REFERENCE_MAX_SECONDS]
    if not samples:
        raise ClipFormatError()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(_RATE_OUT)
        w.writeframes(struct.pack(f"<{len(samples)}h", *[max(-32768, min(32767, v)) for v in samples]))
    out = buf.getvalue()
    if len(out) > REFERENCE_MAX_BYTES:
        raise ClipFormatError()
    return out


ASR_RATE = 16000                      # the transcription model's own sample rate (the engine's docs use 16 kHz WAV for every example)


def asr_clip(data: bytes) -> bytes:
    """The clip as the transcription model wants it: mono, 16 kHz, 16-bit WAV (the same readable-WAV rules as `prepare_reference`). Raises ClipFormatError."""
    ch, bits, rate, is_float, raw = _read_wav(data)
    samples = _resample(_to_mono_16(ch, bits, is_float, raw), rate, ASR_RATE)
    if not samples:
        raise ClipFormatError()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(ASR_RATE)
        w.writeframes(struct.pack(f"<{len(samples)}h", *[max(-32768, min(32767, v)) for v in samples]))
    return buf.getvalue()


def _is_big_endian_machine() -> bool:
    return struct.pack("=h", 1) == struct.pack(">h", 1)


def voice_key(name: str) -> str:
    """The name a voice goes by: the file name without its type, lower case, anything odd turned into `_` (the same turn SkyrimNet's upload gets when it is
    saved), so `FemaleNord.WAV`, `femalenord.mp3` and the upload `femalenord.wav` are all the voice `femalenord`."""
    stem = Path(str(name or "").replace("\\", "/")).name
    stem = stem.rsplit(".", 1)[0] if "." in stem and stem.rsplit(".", 1)[1].lower() in tuple(e[1:] for e in SOUND_EXTENSIONS) else stem
    return re.sub(r"[^a-z0-9._-]", "_", stem.lower())[:80].strip(" ._") or ""


def seconds_of(data: bytes) -> Optional[float]:
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            return w.getnframes() / float(w.getframerate())
    except (wave.Error, EOFError, ZeroDivisionError, struct.error, RuntimeError):
        return None


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{os.getpid()}.part")
    tmp.write_bytes(data)
    os.replace(tmp, path)


class ClipStore:
    """The clips folder, read fresh every time (a dropped-in file counts at once). `folder_fn` gives the `clips` folder."""

    def __init__(self, folder_fn: Callable[[], Path], log: Callable[[str], None] = lambda m: None):
        self._folder_fn = folder_fn
        self.log = log
        self._checked: dict = {}           # (path, mtime_ns, size) -> (prepared bytes or None, seconds or None)
        self._told: set = set()            # a clip that can't be used is mentioned in the log once
        self._failed: dict = {}            # (voice, clip checksum) -> when its words last couldn't be worked out
        self._facts: dict = {}             # ("yours"|"kept", path, mtime_ns, size) -> what the list needs of that clip file (listing)
        self.look: Callable[[], None] = lambda: None          # the main device asks SkyrimNet's blocklist before a kept clip is used (voice_blocklist.py)
        self._revision: Optional[str] = None                  # the list's revision this store was last told (apply_blocklist)

    # ---- places ----
    @property
    def folder(self) -> Path:
        return Path(self._folder_fn())

    @property
    def kept_folder(self) -> Path:
        return self.folder / "from-skyrimnet"

    @property
    def replaced_folder(self) -> Path:
        return self.folder / "replaced"

    # ---- SkyrimNet's voice blocklist ----
    # SkyrimNet stops cloning a voice whose actor asked, and sends another voice instead. A clip kept here from before would still be copied, so when the list's
    # revision is new every kept SkyrimNet clip is set aside in `replaced/` (never read from there again) and each voice is learned from what SkyrimNet sends now.
    @property
    def blocklist_mark(self) -> Path:
        return self.folder / "skyrimnet-blocklist.json"

    def blocklist_state(self) -> Optional[dict]:
        """{"seen": [revisions dealt with], "current": the last one told}, or None when this clips folder was never looked over."""
        try:
            d = json.loads(self.blocklist_mark.read_text(encoding="utf-8"))
            seen = [str(x) for x in d.get("seen") or []]
            return {"seen": seen, "current": str(d.get("current") or "")}
        except (OSError, ValueError, AttributeError, TypeError):
            return None

    def _save_blocklist(self, seen: list, current: str) -> None:
        _write_atomic(self.blocklist_mark, json.dumps({"seen": seen[-50:], "current": current}).encode("utf-8"))

    def apply_blocklist(self, revision: str) -> Optional[set]:
        """Set the kept SkyrimNet clips aside when `revision` is new here, or when this folder was never looked over (the first run after upgrading; `revision` ""
        means the list couldn't be read). Returns the voices set aside, or None when there was nothing to do. A clip that can't be moved is tried again next time."""
        revision = str(revision or "")[:64]
        self._revision = revision
        state = self.blocklist_state()
        if state is not None and (not revision or revision in state["seen"]):
            if revision and state["current"] != revision:
                self._save_blocklist(state["seen"], revision)
            return None
        voices, stuck = self._set_aside_skyrimnet()
        if not stuck:
            seen = state["seen"] if state else []
            self._save_blocklist(seen + [revision] if revision else seen, revision)
        return voices

    def _set_aside_skyrimnet(self) -> tuple:
        """Move every kept SkyrimNet clip, its words and its cleaned copy into `replaced/`. The player's own clips and their words stay. (voices, any left behind)"""
        yours = self._yours()
        kept = sorted(p for p in self.kept_folder.iterdir() if p.is_file()) if self.kept_folder.is_dir() else []
        voices = {p.stem for p in kept}
        cleaned = self.folder / "cleaned"
        others = [p for v in sorted(voices) if v not in yours for p in (self.folder / f"{v}.txt", cleaned / f"{v}.wav") if p.is_file()]
        if cleaned.is_dir():
            others += [p for p in cleaned.glob("*.wav") if p.stem not in yours and p.stem not in voices]
        stuck = False
        for p in kept + others:
            try:
                self._move_aside(p)
            except OSError:
                stuck = True
        self._checked.clear()
        self._facts.clear()
        self._failed.clear()
        self._told.clear()
        _PREPARED.clear()
        return voices, stuck

    # ---- what is there ----
    def _yours(self) -> dict:
        """key -> the player's file (the newest when two files name the same voice). Only sound files, only in the folder itself."""
        found: dict = {}
        try:
            entries = [p for p in self.folder.iterdir() if p.is_file() and p.suffix.lower() in SOUND_EXTENSIONS and not p.name.startswith(".")]
        except OSError:
            return found
        for p in entries:
            key = voice_key(p.name)
            if not key:
                continue
            try:
                if key not in found or p.stat().st_mtime > found[key].stat().st_mtime:
                    found[key] = p
            except OSError:
                continue
        return found

    def _kept(self) -> dict:
        try:
            return {p.stem: p for p in self.kept_folder.iterdir() if p.is_file() and p.suffix == ".wav"}
        except OSError:
            return {}

    def _check(self, path: Path) -> tuple:
        """(prepared WAV the engine accepts or None, seconds or None) for a clip file. Cached until the file changes."""
        try:
            st = path.stat()
        except OSError:
            return None, None
        sig = (str(path), st.st_mtime_ns, st.st_size)
        hit = self._checked.get(sig)
        if hit is not None:
            return hit
        prepared, seconds = None, None
        if path.suffix.lower() in READABLE_EXTENSIONS and st.st_size <= CLIP_MAX_BYTES:
            try:
                raw = path.read_bytes()
                prepared, seconds = prepare_reference(raw), seconds_of(raw)
            except (ClipFormatError, OSError):
                prepared = None
        if len(self._checked) > 200:
            self._checked.clear()
        self._checked[sig] = (prepared, seconds)
        return prepared, seconds

    # ---- using them (called for every line) ----
    def resolve(self, voice: Optional[str], upload: Optional[bytes]) -> Optional[bytes]:
        """The reference clip to speak with. The player's clip for that voice when it can be used; otherwise the first clip SkyrimNet sent for the voice
        (kept the first time, so the voice stays the same). Without a voice name, or without anything kept or sent, whatever came."""
        self.look()
        key = voice_key(voice or "")
        if not key:
            return upload
        mine = self._yours().get(key)
        if mine is not None:
            prepared, _ = self._check(mine)
            if prepared is not None:
                self._keep_first(key, upload)
                return prepared
            if (key, mine.name) not in self._told:
                self._told.add((key, mine.name))
                self.log(f"The voice clip {mine.name} can't be used (format not supported), so SkyrimNet's clip is used for {key}.")
        kept = self._kept().get(key)
        if kept is not None:
            ready = self._kept_ready(key, kept)
            if ready is not None:
                return ready
        if upload is not None:
            self._keep_first(key, upload)
        elif ("none", key) not in self._told:          # a voice with no clip anywhere (a new creature voice, a shared voice): said once per voice, never once per line
            self._told.add(("none", key))
            self.log(f"No voice clip for {key} (SkyrimNet sent none and none is kept). The voice's own default is used where it has one.")
        return upload

    def _kept_ready(self, key: str, kept: Path) -> Optional[bytes]:
        """The kept SkyrimNet clip as a plain WAV. The kept file itself is never changed: the clean copy is made in memory (once per clip) and written to
        `clips/cleaned/<voice>.wav` beside it. None when the file can't be read at all (said once per voice); the line then uses the clip that came with it."""
        try:
            raw = kept.read_bytes()
        except OSError:
            return None
        try:
            clean = prepare_reference(raw)
        except ClipFormatError as e:
            if (key, "kept-bad") not in self._told:
                self._told.add((key, "kept-bad"))
                self.log(f"The clip kept for voice {key} is in a format MultiProxy cannot read ({e.kind or 'unknown'}: {clip_facts(raw)}), so the clip that comes with each line is used.")
            return None
        if clean is not raw and clean != raw and (key, hashlib.sha256(raw).hexdigest()) not in self._told:
            self._told.add((key, hashlib.sha256(raw).hexdigest()))
            try:
                _write_atomic(self.folder / "cleaned" / f"{key}.wav", clean)
                self.log(f"The clip kept for voice {key} ({clip_facts(raw)}) is sent as a plain WAV.")
            except OSError:
                pass
        return clean

    def reclean(self, voice: Optional[str]) -> bool:
        """The engine could not read the clip it was sent for this voice. Forget everything remembered about that voice's clips, so the next line works them out again from
        the files. False when the voice has no clip of its own here (nothing to clean)."""
        key = voice_key(voice or "")
        if not key:
            return False
        files = [p for p in (self._yours().get(key), self._kept().get(key)) if p is not None]
        if not files:
            return False
        for p in files:
            try:
                _PREPARED.pop(hashlib.sha256(p.read_bytes()).digest(), None)
            except OSError:
                pass
        self._checked.clear()
        self._facts.clear()
        self._told = {t for t in self._told if not (isinstance(t, tuple) and t[0] == key)}
        return True

    def facts(self, voice: Optional[str]) -> str:
        """Where the clip for this voice comes from and what its own header says, for the log: "your own clip x.wav: PCM, 1 channel, ..." or "kept from SkyrimNet: ...".
        "" when the voice has no clip here (the one that comes with the request is described by the caller). Never the sound."""
        key = voice_key(voice or "")
        if not key:
            return ""
        mine = self._yours().get(key)
        try:
            if mine is not None and self._check(mine)[0] is not None:
                return f"your own clip {mine.name}: {clip_facts(mine.read_bytes())}"
            kept = self._kept().get(key)
            if kept is not None:
                return f"kept from SkyrimNet: {clip_facts(kept.read_bytes())}"
        except OSError:
            pass
        return ""

    def _keep_first(self, key: str, upload: Optional[bytes]) -> None:
        if upload is None or key in self._kept():
            return
        try:
            _write_atomic(self.kept_folder / f"{key}.wav", upload)
        except OSError:
            pass

    # ---- the words spoken in a clip (Qwen3-TTS will not copy a voice without them) ----
    # `femalenord.txt` holds them. Typed by a person: just the words. Worked out by the voice itself (Qwen3-ASR): a first line `#auto sha256=<the clip's checksum>`
    # and then the words, so a changed clip's words are known to be stale and done again. A typed file always wins over an automatic one, and a typed file is never
    # overwritten by an automatic one.
    WORDS_MAX = 600
    AUTO_MARK = "#auto sha256="
    RETRY_AFTER_SECONDS = 600             # a clip whose words couldn't be worked out is not tried again at every line, only now and then

    @staticmethod
    def clip_hash(data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()

    def _words_files(self, key: str) -> list:
        """`femalenord.txt` beside the player's clip, else beside the kept SkyrimNet clip: the files that may hold the words that clip says (the first that has a usable one wins)."""
        return [p for p in (self.folder / f"{key}.txt", self.kept_folder / f"{key}.txt") if p.is_file()]

    def current_clip(self, key: str) -> Optional[bytes]:
        """The clip a line for this voice is spoken with right now (the player's, else the kept SkyrimNet one), as the engine gets it; None when there is none."""
        self.look()
        mine = self._yours().get(key)
        if mine is not None:
            prepared, _ = self._check(mine)
            if prepared is not None:
                return prepared
        kept = self._kept().get(key)
        if kept is None:
            return None
        ready = self._kept_ready(key, kept)          # (the cleaned copy, as `resolve` hands it to the engine: a kept clip with a streamed WAV header is cleaned, and its words were saved for the
        if ready is not None:                        #  cleaned bytes; comparing them with the raw file never matched, so the words were worked out again for every line, 2026-12-03)
            return ready
        try:
            return kept.read_bytes()
        except OSError:
            return None

    def _clip_hashes(self, key: str, clip: Optional[bytes]) -> set:
        """The checksums words for this voice's clip may have been saved under: the clip the engine gets now (cleaned) and, for a kept SkyrimNet clip, the file as it was kept
        (the very first line of a new voice is made with the clip just as it came, before it is cleaned)."""
        out = {self.clip_hash(clip)} if clip is not None else set()
        kept = self._kept().get(key) if key not in self._yours() else None
        if kept is not None:
            try:
                out.add(self.clip_hash(kept.read_bytes()))
            except OSError:
                pass
        return out

    def _read_words(self, p: Path) -> tuple:
        """(words, sha256 the automatic words were made for or "", typed?) from one words file."""
        try:
            raw = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return "", "", False
        first, _, rest = raw.partition("\n")
        if first.strip().startswith(self.AUTO_MARK):
            return " ".join(rest.split())[: self.WORDS_MAX], first.strip()[len(self.AUTO_MARK):].strip().lower(), False
        return " ".join(raw.split())[: self.WORDS_MAX], "", True

    def words_info(self, voice: Optional[str]) -> tuple:
        """(words, "typed" | "auto" | "") for the clip used for that voice. Typed words win; automatic words count only while they were made for this very clip."""
        self.look()
        key = voice_key(voice or "")
        if not key:
            return "", ""
        auto, clip = "", None
        for p in self._words_files(key):
            text, made_for, typed = self._read_words(p)
            if typed:
                if text:
                    return text, "typed"
                continue
            if clip is None:
                clip = self.current_clip(key)
                hashes = self._clip_hashes(key, clip)
            if not auto and text and made_for in hashes:
                auto = text
        return (auto, "auto") if auto else ("", "")

    def words_for(self, voice: Optional[str]) -> str:
        """The words spoken in the clip used for that voice, or "" when nobody has written them down and none were worked out."""
        return self.words_info(voice)[0]

    def set_words(self, voice: str, text: str) -> None:
        key = voice_key(voice)
        text = " ".join((text or "").split())
        if not key:
            return
        if text:
            _write_atomic(self.folder / f"{key}.txt", text[: self.WORDS_MAX].encode("utf-8"))
        else:
            (self.folder / f"{key}.txt").unlink(missing_ok=True)

    def set_words_row(self, voice: str, text: str) -> Optional[dict]:
        """Type (or clear) the words for a voice and give back its row for the list."""
        self.set_words(voice, text)
        return next((r for r in self.listing() if r["voice"] == voice_key(voice)), None)

    def save_auto_words(self, voice: str, clip: bytes, text: str) -> bool:
        """Keep words the voice worked out for this clip, beside the clip (the player's when there is one, else the kept SkyrimNet one). Never replaces words a person typed."""
        key = voice_key(voice)
        text = " ".join((text or "").split())[: self.WORDS_MAX]
        if not key or not text:
            return False
        if self.words_info(key)[1] == "typed":
            return False
        where = self.folder if key in self._yours() else self.kept_folder
        _write_atomic(where / f"{key}.txt", f"{self.AUTO_MARK}{self.clip_hash(clip)}\n{text}\n".encode("utf-8"))
        self._failed.pop((key, self.clip_hash(clip)), None)
        return True

    def note_words_failed(self, voice: str, clip: bytes) -> None:
        self._failed[(voice_key(voice), self.clip_hash(clip))] = time.monotonic()

    def words_failed(self, voice: str, clip: Optional[bytes] = None) -> bool:
        """True while the last try to work out this clip's words failed (and is not yet due to be tried again)."""
        key = voice_key(voice)
        clip = clip if clip is not None else self.current_clip(key)
        if clip is None:
            return False
        at = self._failed.get((key, self.clip_hash(clip)))
        return at is not None and time.monotonic() - at < self.RETRY_AFTER_SECONDS

    # ---- the list on the Voice tab ----
    # Making it used to cost the square of the number of voices (Courier 35, 2026-12-03): for each voice, both clip folders were listed again (words_info ->
    # current_clip -> _yours/_kept) and each kept clip read, cleaned and checksummed again, and _check's memory (200 entries) emptied itself on every list once a
    # device had more voices than that (8 to 11 s on a device with a few hundred voices). Now the folders are listed once per list, and what the list needs of
    # each clip file (can it be used, seconds, checksums) is remembered by path + size + modified time, so only a changed file is read again. Same rows as before.
    _FACTS_KEEP = 20000

    @staticmethod
    def _sig(path: Path) -> Optional[tuple]:
        try:
            st = path.stat()
        except OSError:
            return None
        return (str(path), st.st_mtime_ns, st.st_size)

    def _remember(self, sig: tuple, value: tuple) -> tuple:
        if len(self._facts) > self._FACTS_KEEP:
            self._facts.clear()
        self._facts[sig] = value
        return value

    def _yours_facts(self, path: Path) -> tuple:
        """(usable?, seconds, checksum of the clip as the engine gets it or None) for one of the player's files."""
        sig = self._sig(path)
        hit = self._facts.get(("yours",) + sig) if sig else None
        if hit is not None:
            return hit
        prepared, seconds = self._check(path)
        value = (prepared is not None, seconds, self.clip_hash(prepared) if prepared is not None else None)
        return self._remember(("yours",) + sig, value) if sig else value

    def _kept_facts(self, path: Path) -> tuple:
        """(seconds or None, checksum of the file as kept or None) for a kept SkyrimNet clip, worked out once per file."""
        sig = self._sig(path)
        hit = self._facts.get(("kept",) + sig) if sig else None
        if hit is not None:
            return hit
        try:
            raw = path.read_bytes()
        except OSError:
            return None, None
        value = (seconds_of(raw), self.clip_hash(raw))
        return self._remember(("kept",) + sig, value) if sig else value

    def _kept_clip_hash(self, key: str, path: Path) -> Optional[str]:
        """The checksum of the clip a line for this voice gets from a kept SkyrimNet clip (current_clip: the cleaned copy, else the file as kept). Cleaning takes the
        most time of anything in the list, so it is only done for a voice whose words or failed words need it, once per file."""
        sig = self._sig(path)
        hit = self._facts.get(("kept-clip",) + sig) if sig else None
        if hit is not None:
            return hit[0]
        ready = self._kept_ready(key, path)            # (the cleaned copy, written beside it once, as on a spoken line)
        if ready is None:
            try:
                ready = path.read_bytes()
            except OSError:
                return None
        value = (self.clip_hash(ready),)
        return (self._remember(("kept-clip",) + sig, value) if sig else value)[0]

    @staticmethod
    def _names(folder: Path) -> set:
        """The file names in a folder, as the system compares them (so `FemaleNord.txt` is found for `femalenord.txt` on Windows, as is_file() would)."""
        try:
            with os.scandir(folder) as it:
                return {os.path.normcase(e.name) for e in it if e.is_file()}
        except OSError:
            return set()

    def listing(self) -> list:
        """Every voice SkyrimNet has asked for, plus every voice the player has a file for, as dicts the screen shows."""
        self.look()
        yours, kept = self._yours(), self._kept()
        here, kept_here = self._names(self.folder), self._names(self.kept_folder)
        failed_keys = {k for k, _ in self._failed}
        out = []
        for key in sorted(set(yours) | set(kept)):
            mine = self._yours_facts(yours[key]) if key in yours else None
            theirs = self._kept_facts(kept[key]) if key in kept else None
            hashes = None

            def clip_hash() -> Optional[str]:                                                                           # current_clip, worked out only when needed
                if mine is not None and mine[0]:
                    return mine[2]
                return self._kept_clip_hash(key, kept[key]) if theirs is not None and theirs[1] is not None else None

            words, words_from, auto = "", "", ""
            files = [p for p, names in ((self.folder / f"{key}.txt", here), (self.kept_folder / f"{key}.txt", kept_here)) if os.path.normcase(p.name) in names]
            for p in files:                                                                                             # words_info
                text, made_for, typed = self._read_words(p)
                if typed:
                    if text:
                        words, words_from = text, "typed"
                        break
                    continue
                if hashes is None:                                                                                      # _clip_hashes
                    h = clip_hash()
                    hashes = {h} if h is not None else set()
                    if mine is None and theirs is not None and theirs[1] is not None:
                        hashes.add(theirs[1])
                if not auto and text and made_for in hashes:
                    auto = text
            if not words and auto:
                words, words_from = auto, "auto"
            failed = False
            if not words and key in failed_keys:                                                                        # words_failed
                h = clip_hash()
                at = self._failed.get((key, h)) if h is not None else None
                failed = at is not None and time.monotonic() - at < self.RETRY_AFTER_SECONDS
            row = {"voice": key, "source": "skyrimnet", "hasWords": bool(words), "words": words, "wordsFrom": words_from, "wordsFailed": failed, "file": None, "seconds": None, "supported": True, "hasSkyrimNet": key in kept, "skyrimnetSeconds": None}
            if theirs is not None:
                row["skyrimnetSeconds"] = theirs[0]
                row["seconds"] = row["skyrimnetSeconds"]
            if mine is not None:
                row.update(source="yours", file=yours[key].name, supported=mine[0], seconds=mine[1])
                if not mine[0]:
                    row["seconds"] = None
            out.append(row)
        return out

    def audio(self, voice: str, which: str = "") -> Optional[bytes]:
        """The clip to play: `yours` (the player's, as the engine would get it), `skyrimnet` (the kept one), or the one in use."""
        self.look()
        key = voice_key(voice)
        mine = self._yours().get(key)
        if which != "skyrimnet" and mine is not None:
            prepared, _ = self._check(mine)
            if prepared is not None:
                return prepared
            if which == "yours":
                return None
        kept = self._kept().get(key)
        try:
            return kept.read_bytes() if kept is not None else None
        except OSError:
            return None

    # ---- changing them ----
    def _move_aside(self, path: Path) -> Path:
        self.replaced_folder.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        dest = self.replaced_folder / f"{path.stem}.{stamp}{path.suffix}"
        n = 1
        while dest.exists():
            dest = self.replaced_folder / f"{path.stem}.{stamp}-{n}{path.suffix}"
            n += 1
        os.replace(path, dest)
        return dest

    def add(self, voice: str, data: bytes, words: Optional[str] = None) -> dict:
        """Use this clip (WAV bytes) for the voice. A clip of the player's that was already there is moved to `replaced` first. Refused with
        "format not supported" when the engine couldn't use it: nothing is changed then."""
        key = voice_key(voice)
        if not key:
            raise VoiceEngineError(400, "Voice needed · Choose which voice this clip is for.")
        if len(data) > CLIP_MAX_BYTES:
            raise VoiceEngineError(400, "Clip too large · That clip is too big. A short, clear recording is plenty.")
        prepare_reference(data)                                   # raises ClipFormatError (BAD_CLIP) when it can't be used
        old = self._yours().get(key)
        if old is not None:
            self._move_aside(old)
        _write_atomic(self.folder / f"{key}.wav", data)
        if words is not None:                                     # a new clip says new words: the old words never stay behind for it
            self.set_words(key, words)
        elif (self.folder / f"{key}.txt").is_file():              # no words came with it: the words typed for the old sound go aside with it, so the new sound's are worked out
            self._move_aside(self.folder / f"{key}.txt")          # (or typed) again, never spoken with the old ones (2026-12-04)
        self.log(f"A voice clip was added for {key}.")
        return next(r for r in self.listing() if r["voice"] == key)

    def remove(self, voice: str) -> bool:
        """Back to SkyrimNet's clip: the player's clip moves to `replaced`. False when there was none."""
        old = self._yours().get(voice_key(voice))
        if old is None:
            return False
        self._move_aside(old)
        (self.folder / f"{voice_key(voice)}.txt").unlink(missing_ok=True)
        self.log(f"The voice clip for {voice_key(voice)} was removed (kept in the replaced folder).")
        return True

    def delete(self, voice: str) -> None:
        """Throw a voice's files away for good, the earlier ones in `replaced` too (NPC voices > Delete, for a voice MultiProxy made itself)."""
        key = voice_key(voice)
        if not key:
            return
        mine = self._yours().get(key)
        old = list(self.replaced_folder.glob(f"{key}.*")) if self.replaced_folder.is_dir() else []
        for p in ([mine] if mine is not None else []) + [self.folder / f"{key}.txt"] + old:
            p.unlink(missing_ok=True)
        self.forget_enrolled(key)

    def enroll(self, voice: str, data: bytes, words: str = "") -> None:
        """A voice SkyrimNet's OpenAI-Compatible engine registered (`POST /v1/audio/voices`): its clip kept as the SkyrimNet clip for the voice (replacing an earlier one),
        with the words it said the clip speaks written beside it as typed words (so no Qwen3-ASR step is needed). Without words, an old words file for the old clip goes.
        Words for the SkyrimNet clip written beside the player's clips (how a device before Courier 40 was sent them) go too, unless the player has a clip of their own."""
        key = voice_key(voice)
        if not key:
            raise VoiceEngineError(400, "Voice needed · Choose which voice this clip is for.")
        prepare_reference(data)                                   # raises ClipFormatError (BAD_CLIP) when it can't be used
        words = " ".join((words or "").split())[: self.WORDS_MAX]
        self.look()
        if key not in self._yours():
            (self.folder / f"{key}.txt").unlink(missing_ok=True)
        _write_atomic(self.kept_folder / f"{key}.wav", data)
        if words:
            _write_atomic(self.kept_folder / f"{key}.txt", words.encode("utf-8"))
        else:
            (self.kept_folder / f"{key}.txt").unlink(missing_ok=True)

    def forget_enrolled(self, voice: str) -> None:
        key = voice_key(voice)
        if key:
            (self.kept_folder / f"{key}.wav").unlink(missing_ok=True)
            (self.kept_folder / f"{key}.txt").unlink(missing_ok=True)

    def describe(self, voice: Optional[str]) -> str:
        """Which clip a line for this voice is spoken with, in words for the log: the player's own file by name, or SkyrimNet's. Never the sound."""
        key = voice_key(voice or "")
        if not key:
            return "no named voice"
        mine = self._yours().get(key)
        if mine is not None and self._check(mine)[0] is not None:
            return f"your clip {mine.name}"
        if key in self._kept():
            return f"SkyrimNet's clip for {key}"
        return f"no clip for {key}"

    def keep_skyrimnet(self, voice: str, data: bytes) -> bool:
        """Put a kept SkyrimNet clip in place (moving Higgs to another device): only when this device has none for the voice yet."""
        self.look()
        key = voice_key(voice)
        if not key or key in self._kept():
            return False
        try:
            prepare_reference(data)
        except ClipFormatError:
            return False
        _write_atomic(self.kept_folder / f"{key}.wav", data)
        return True
