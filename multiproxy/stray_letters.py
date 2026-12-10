"""Stray foreign letters in English NPC lines are dropped (5.1, the "Drop stray foreign letters" switch, off by default).

Some models now and then slip one Chinese, Japanese or Korean character into an English line ("a convenient sort of靶 for their suspicions", Qwen 4, SkyrimNet
Discord 2026-12-05), which the voice then tries to say. When the reply is mostly Latin letters, every character from the CJK, Hangul, Hiragana and Katakana ranges
is removed from its spoken text, and a doubled space left behind is tidied. A reply mostly in one of those scripts (a player who plays in that language) is left alone.

Only spoken text changes: anything inside a bracket tag such as [emotion-amusement] or an angle tag such as <internal_thought> stays exactly as it is.

One Cleaner per reply. A streamed reply is fed chunk by chunk and nothing is held back: "mostly Latin" is judged on the letters seen so far (this chunk included),
and a tag or a doubled space that straddles two chunks is followed across them.
"""
import json
import re

# CJK symbols and punctuation, Hiragana, Katakana, Hangul compatibility jamo, Katakana phonetic extensions, CJK extension A, CJK unified ideographs,
# Hangul syllables, CJK compatibility ideographs, Hangul jamo, and the CJK extensions past the basic plane.
_RANGES = ("　-〿぀-ゟ゠-ヿ㄰-㆏ㇰ-ㇿ㐀-䶿一-鿿가-힯豈-﫿ᄀ-ᇿ"
           "\U00020000-\U0002fa1f")
_FOREIGN = re.compile("[" + _RANGES + "]")
_LATIN = re.compile(r"[A-Za-zÀ-ɏ]")
_OPENS = {"[": "]", "<": ">"}
_TAG_LIMIT = 64          # an open bracket with no close within this many characters was not a tag (the same length fancy_dashes.py allows)

CHANGED = 0          # replies changed since MultiProxy started; shown nowhere (a success is silence), kept so it can be checked


def has_foreign(text) -> bool:
    return bool(text) and bool(_FOREIGN.search(text))


class Cleaner:
    """Feed it a reply's text, in one piece or chunk by chunk; `removed` holds every character it took out."""

    def __init__(self):
        self.latin = 0
        self.foreign = 0
        self.closer = ""          # inside a tag: the character that closes it
        self.tag_len = 0
        self.last = ""            # the last character sent on
        self.just_dropped = False          # a letter was just dropped (a space after it may be one too many, even in the next chunk)
        self.removed = []

    def _count(self, text: str) -> None:
        closer, tag_len = self.closer, self.tag_len
        for c in text:
            if closer:
                tag_len += 1
                if c == closer or tag_len > _TAG_LIMIT or c == "\n":
                    closer, tag_len = "", 0
                continue
            if c in _OPENS:
                closer, tag_len = _OPENS[c], 0
            elif _LATIN.match(c):
                self.latin += 1
            elif _FOREIGN.match(c):
                self.foreign += 1

    def feed(self, text: str) -> str:
        if not text:
            return text
        self._count(text)
        drop = bool(_FOREIGN.search(text)) and self.latin > self.foreign          # something to drop, and mostly Latin (so far)
        if not drop and not self.just_dropped:
            self._walk(text, drop=False)          # sent on as written; the walk only follows tags and the last character
            return text
        return self._walk(text, drop=drop)          # (not dropping, but the last chunk ended on a dropped letter: a space here may be one too many)

    def _walk(self, text: str, drop: bool) -> str:
        out = []
        for c in text:
            if self.closer:
                self.tag_len += 1
                if c == self.closer or self.tag_len > _TAG_LIMIT or c == "\n":
                    self.closer, self.tag_len = "", 0
            elif c in _OPENS:
                self.closer, self.tag_len = _OPENS[c], 0
            elif drop and _FOREIGN.match(c):
                self.removed.append(c)
                self.just_dropped = True
                continue
            if self.just_dropped and c == " " and self.last in ("", " ", "\n"):          # "of 靶 for" -> "of for", not "of  for"; nor a space to open a line
                self.just_dropped = False
                continue
            self.just_dropped = False
            out.append(c)
            self.last = c
        return "".join(out)


def fix_event(event: str, cleaner: Cleaner) -> str:
    """One streamed server-sent event, through this reply's Cleaner: only the reply's text (choices[].delta.content) changes. Every event with text is fed,
    letters or not, so the cleaner's counts, tags and spaces follow the whole reply."""
    if not event or '"content"' not in event:
        return event
    stripped = event.strip()
    if not stripped.startswith("data: ") or "\n" in stripped:
        return event
    try:
        obj = json.loads(stripped[6:])
    except ValueError:
        return event
    changed = False
    for ch in (obj.get("choices") or []) if isinstance(obj, dict) else []:
        delta = ch.get("delta") if isinstance(ch, dict) else None
        content = delta.get("content") if isinstance(delta, dict) else None
        if isinstance(content, str) and content:
            fixed = cleaner.feed(content)
            if fixed != content:
                delta["content"] = fixed
                changed = True
    return f"data: {json.dumps(obj)}\n\n" if changed else event


def note(request_id: str, removed: str, log) -> None:
    """One reply changed: counted, and one log line with the characters taken out, so it can be checked."""
    global CHANGED
    if not removed:
        return
    CHANGED += 1
    log.warning(f"[{request_id}] dropped {len(removed)} stray foreign letter(s) from the reply: {removed}")


def clean(text: str) -> tuple:
    """(text, the removed characters). Text with nothing removed comes back as the very same string."""
    if not has_foreign(text):
        return text, ""
    c = Cleaner()
    out = c.feed(text)
    return (out, "".join(c.removed)) if c.removed else (text, "")
