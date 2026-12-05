"""Estimated mouth shapes for the streaming voice door (`voice_inworld.py`, `LIPSYNC_MODE = "estimated"`).

Inworld works out its mouth shapes (OpenXR visemes, `sil` for silence) from the finished audio; Breeze gives no phonemes, so this is an ESTIMATE from two things we do have:
  * the words of the line: a small pure-Python English spelling-to-mouth-shape mapping (no download, no dictionary), one shape per sound with a weight (a vowel is held longer);
  * the audio of each chunk: its loudness in 10 ms steps says where the speech is and where it is quiet. Quiet stretches become `sil`; each stretch of speech is filled with the
    next shapes from the text (about `WEIGHT_PER_SECOND` of weight per second), cut where the sound dips, and a pause in the audio snaps the text position to the nearest
    comma / full stop so the estimate does not drift away over a long line.
The spans tile the chunk with no gaps and equal neighbours are merged, as Inworld's do (public API reference, "Lip-sync visemes"). Wrong shapes are possible (spelling is not sound);
the timing follows the real audio, which is what makes it look right.
"""
import re
from array import array
from typing import List, Tuple

VISEMES = ("sil", "PP", "FF", "TH", "DD", "kk", "CH", "SS", "nn", "RR", "aa", "E", "ih", "oh", "ou")   # the OpenXR set, in the order the engine knows it
VOWELS = {"aa", "E", "ih", "oh", "ou"}

FRAME_S = 0.010                  # loudness is looked at in steps this long
MIN_QUIET_S = 0.030              # a quiet stretch shorter than this inside speech is not a pause (the mouth stays on)
MIN_SPEECH_S = 0.020             # speech shorter than this is treated as quiet
WEIGHT_PER_SECOND = 17.0         # how much text weight one second of speech uses up (about 13 sounds a second; a vowel weighs 2, a consonant 1, a plosive 0.8)
PAUSE_S = 0.18                   # a quiet stretch this long is a real pause: the text position snaps to a punctuation mark near it
SNAP_WEIGHT = 8.0                # ... only when one is within this much text weight either side
SNAP_DIP_FRAMES = 3              # a cut between two shapes slides to the quietest step within this many steps
FLOOR = 120                      # loudness below this is never speech (16-bit sample units)
RELATIVE = 0.10                  # ... nor is anything below this share of the loudest step so far in the line
FALLBACK = ("aa", "DD", "E", "nn")   # shapes cycled when the audio keeps speaking after the text ran out

_DIGRAPHS = (  # (letters, shapes), tried longest first at each position
    ("tch", ("CH",)), ("sch", ("SS", "kk")), ("igh", ("aa", "ih")), ("ough", ("oh",)), ("augh", ("oh",)),
    ("th", ("TH",)), ("sh", ("SS",)), ("ch", ("CH",)), ("ph", ("FF",)), ("ng", ("nn", "kk")), ("ck", ("kk",)), ("wh", ("ou",)), ("qu", ("kk", "ou")),
    ("gh", ()), ("kn", ("nn",)), ("wr", ("RR",)), ("mb", ("PP",)),
    ("ee", ("ih",)), ("ea", ("ih",)), ("ie", ("ih",)), ("ei", ("E",)), ("ai", ("E",)), ("ay", ("E",)), ("oo", ("ou",)), ("ou", ("ou",)), ("ow", ("ou",)),
    ("oa", ("oh",)), ("oe", ("oh",)), ("au", ("oh",)), ("aw", ("oh",)), ("oi", ("oh", "ih")), ("oy", ("oh", "ih")), ("ui", ("ou",)), ("ue", ("ou",)), ("ew", ("ou",)),
    ("er", ("aa", "RR")), ("ir", ("aa", "RR")), ("ur", ("aa", "RR")), ("ar", ("aa", "RR")), ("or", ("oh", "RR")),
)
_SINGLE = {"a": "aa", "e": "E", "i": "ih", "o": "oh", "u": "aa", "y": "ih",
           "p": "PP", "b": "PP", "m": "PP", "f": "FF", "v": "FF", "t": "DD", "d": "DD", "l": "DD", "n": "nn",
           "k": "kk", "g": "kk", "c": "kk", "q": "kk", "x": "kk", "j": "CH", "s": "SS", "z": "SS", "r": "RR", "w": "ou"}
_PLOSIVE = {"PP", "DD", "kk", "CH"}
_BOUNDARY = ",.!?;:—–…"
_TOKEN = re.compile(r"[A-Za-z']+|\d+|[,.!?;:—–…]|-{2,}")


def word_shapes(word: str) -> List[str]:
    """The mouth shapes of one English word, from its spelling alone (an estimate: 'one' and 'won' are not told apart from how they look)."""
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return []
    if len(w) > 2 and w.endswith("e") and w[-2] not in "aeiouy" and re.search(r"[aeiouy]", w[:-1]):       # a silent final 'e' ("make", "bone")
        w = w[:-1]
    out: List[str] = []
    i = 0
    while i < len(w):
        for letters, shapes in _DIGRAPHS:
            if w.startswith(letters, i):
                out.extend(shapes)
                i += len(letters)
                break
        else:
            c = w[i]
            if c == "h":                                    # 'h' makes no shape of its own
                pass
            elif c == "y" and i == 0:
                out.append("ih")
            else:
                out.append(_SINGLE.get(c, "aa"))
            i += 1
    merged: List[str] = []
    for s in out:
        if not merged or merged[-1] != s:                               # the same shape twice in a row is one shape ("hello": DD DD)
            merged.append(s)
    return merged


def text_units(text: str) -> List[Tuple[str, float, bool]]:
    """(shape, weight, boundary) for the whole line. A boundary unit is a pause mark: shape `sil`, the place the audio is expected to pause."""
    units: List[Tuple[str, float, bool]] = []
    for tok in _TOKEN.findall(text or ""):
        if tok[0] in _BOUNDARY or tok.startswith("--"):
            if units and not units[-1][2]:
                units.append(("sil", 1.5 if tok[0] in ",;:" else 2.5, True))
        elif tok[0].isdigit():
            units.extend(("aa" if k % 2 == 0 else "DD", 1.5, False) for k in range(min(len(tok), 4) * 2))          # a number: about as many sounds as it has figures
        else:
            shapes = word_shapes(tok)
            units.extend((s, 2.0 if s in VOWELS else 0.8 if s in _PLOSIVE else 1.0, False) for s in shapes)
    return units


class MouthShaper:
    """Follows one line: `chunk(pcm, rate, start_s)` is called for each piece of audio in order and returns the `lipsyncAlignment` of that piece."""

    def __init__(self, text: str):
        self.units = text_units(text)
        self.pos = 0                         # next unit to speak
        self.peak = 0.0                      # loudest step so far
        self.quiet_s = 0.0                   # how long it has been quiet up to now (carried across pieces)
        self.snapped = False                 # this quiet stretch already snapped the text position
        self.cycle = 0

    # -- loudness --------------------------------------------------------------------------------------------------------------
    def _levels(self, pcm: bytes, rate: int) -> List[float]:
        samples = array("h")
        samples.frombytes(pcm[: len(pcm) // 2 * 2])
        n = max(1, int(rate * FRAME_S))
        stride = max(1, n // 40)                                  # about 40 samples a step are plenty to read a loudness
        out = []
        for a in range(0, len(samples), n):
            seg = samples[a: a + n: stride]
            out.append((sum(v * v for v in seg) / len(seg)) ** 0.5 if seg else 0.0)
        return out

    # -- text ------------------------------------------------------------------------------------------------------------------
    def _snap(self) -> None:
        """A real pause in the audio: if a pause mark in the text is close, the speaker is at that mark."""
        u, p = self.units, self.pos
        ahead = 0.0
        for j in range(p, len(u)):
            if u[j][2]:
                if ahead <= SNAP_WEIGHT:
                    self.pos = j + 1
                    return
                break
            ahead += u[j][1]
        back = 0.0
        for j in range(min(p, len(u)) - 1, -1, -1):
            if u[j][2]:
                if back <= SNAP_WEIGHT:
                    self.pos = j + 1
                return
            back += u[j][1]

    def _take(self, seconds: float) -> List[Tuple[str, float]]:
        """The next shapes for `seconds` of speech, as (shape, weight): about WEIGHT_PER_SECOND x seconds of weight, at least one shape. Pause marks inside are skipped (the audio's own pause shows there)."""
        want = seconds * WEIGHT_PER_SECOND
        got: List[Tuple[str, float]] = []
        total = 0.0
        while self.pos < len(self.units) and total < want:
            shape, weight, boundary = self.units[self.pos]
            self.pos += 1
            if boundary:
                continue
            if got and total + weight / 2 > want:               # stop on whichever side of the next shape is nearer
                self.pos -= 1
                break
            got.append((shape, weight))
            total += weight
        while total < want or not got:                           # the text ran out but the audio goes on: keep the mouth moving with neutral shapes
            got.append((FALLBACK[self.cycle % len(FALLBACK)], 1.5))
            self.cycle += 1
            total += 1.5
        return got

    # -- the piece -------------------------------------------------------------------------------------------------------------
    def chunk(self, pcm: bytes, rate: int, start_s: float) -> dict:
        levels = self._levels(pcm, rate)
        dur = len(pcm) / 2 / rate
        if not levels:
            return {"visemes": [], "visemeStartTimeSeconds": [], "visemeEndTimeSeconds": []}
        self.peak = max(self.peak, max(levels))
        thr = max(FLOOR, RELATIVE * self.peak)
        voiced = [v >= thr for v in levels]
        # short quiet gaps inside speech are speech; short bursts of speech between quiet are quiet
        runs = _runs(voiced)
        runs = [(a, b, v if (v or (b - a) * FRAME_S >= MIN_QUIET_S or a == 0 or b == len(voiced)) else True) for a, b, v in runs]
        runs = _merge(runs)
        runs = [(a, b, v and (b - a) * FRAME_S >= MIN_SPEECH_S) for a, b, v in runs]
        runs = _merge(runs)

        spans: List[Tuple[str, float, float]] = []                   # (shape, start s, end s) relative to the piece
        n = len(levels)
        for a, b, v in runs:
            t0, t1 = a * FRAME_S, min(b * FRAME_S, dur)
            if t1 <= t0:
                continue
            if not v:
                self.quiet_s += t1 - t0
                if self.quiet_s >= PAUSE_S and not self.snapped:
                    self.snapped = True
                    self._snap()
                spans.append(("sil", t0, t1))
                continue
            self.quiet_s, self.snapped = 0.0, False
            shapes = self._take(t1 - t0)
            weight = sum(w for _, w in shapes)
            cuts = [a]                                               # step numbers where each shape starts, slid to the nearest dip in loudness
            acc = 0.0
            for _, w in shapes[:-1]:
                acc += w
                f = a + (b - a) * acc / weight
                lo, hi = max(cuts[-1] + 1, int(f) - SNAP_DIP_FRAMES), min(b - 1, int(f) + SNAP_DIP_FRAMES)
                cuts.append(min(range(lo, hi + 1), key=lambda k: levels[min(k, n - 1)]) if lo <= hi else min(max(int(f), cuts[-1] + 1), b - 1))
            cuts.append(b)
            for (shape, _), c0, c1 in zip(shapes, cuts, cuts[1:]):
                if c1 > c0:
                    spans.append((shape, c0 * FRAME_S, min(c1 * FRAME_S, dur)))
        return _tile(spans, dur, start_s)


def _runs(flags: List[bool]) -> List[Tuple[int, int, bool]]:
    out: List[Tuple[int, int, bool]] = []
    a = 0
    for i in range(1, len(flags) + 1):
        if i == len(flags) or flags[i] != flags[a]:
            out.append((a, i, flags[a]))
            a = i
    return out


def _merge(runs: List[Tuple[int, int, bool]]) -> List[Tuple[int, int, bool]]:
    out: List[Tuple[int, int, bool]] = []
    for a, b, v in runs:
        if out and out[-1][2] == v:
            out[-1] = (out[-1][0], b, v)
        else:
            out.append((a, b, v))
    return out


def _tile(spans: List[Tuple[str, float, float]], dur: float, start_s: float) -> dict:
    """Spans tiling [start_s, start_s + dur] with no gaps and no equal neighbours (every shape name is one of VISEMES)."""
    shapes: List[str] = []
    ends: List[float] = []
    for shape, _s, e in spans:
        e = min(max(e, 0.0), dur)
        if shapes and shapes[-1] == shape:
            ends[-1] = max(ends[-1], e)
        elif not ends or e > ends[-1]:
            shapes.append(shape)
            ends.append(e)
    if not shapes:
        shapes, ends = ["sil"], [dur]
    ends[-1] = dur                                                    # the last span always reaches the end of the piece
    starts = [0.0] + ends[:-1]
    return {"visemes": shapes, "visemeStartTimeSeconds": [round(start_s + s, 4) for s in starts], "visemeEndTimeSeconds": [round(start_s + e, 4) for e in ends]}
