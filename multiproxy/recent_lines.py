"""Quick Test's "Recent lines" (2026-12-05; design/mockup-quick-test-last-lines.html Revision 2, words: design/gemini-quick-test-last-lines-review.md).

The last lines SkyrimNet sent through MultiProxy (LINES_KEPT, newest first), so the player can pause Skyrim and try it again in Quick Test: the Dialogue or Combat request (its messages, the model that
answered, the reply) and the voice request(s) that spoke it, with their sound. A voice request with no text request is a Voice only line. Decisions, memories and every other
job are never kept, and neither is Quick Test's own traffic.

MEMORY ONLY. Nothing here is written to disk or to the log, ever (the player's own game text and sound), and it is all gone when MultiProxy closes. The sound is capped
(AUDIO_MAX_BYTES a line, so the 10 lines hold at most about 60 MB); a line past the cap keeps its words and says it has no sound.

Pairing: SkyrimNet speaks a reply one sentence at a time, often while the reply is still streaming in, so a voice piece can come before or after its text. A voice piece whose
words (tags removed, case and punctuation ignored) are part of the newest text line's reply belongs to it. One that isn't waits as a Voice only line; when a reply then finishes
that contains its words, the reply takes it. Pieces of one reply stay together, in order, as one line.

Who spoke: the name SkyrimNet's own log gives for the words (VoiceService.speaker_of, the same as the voice's Speeds page), else the voice's name (no folder, no file ending),
else "Unknown speaker". The request itself carries no reliable NPC name.

Routes (the dashboard's own page):
  GET /quicktest/recent              {lines: [...]}: newest first, without the sound
  GET /quicktest/recent/audio?id=&n= one voice piece's sound (audio/wav), straight from memory
"""
import itertools
import re
import threading
import time
from collections import OrderedDict
from typing import Callable, Optional

from fastapi.responses import JSONResponse, Response

LINES_KEPT = 10                   # how many recent lines are offered, newest first (the director, 2026-12-05: 10; it was 1)
BEGUN_GRACE = 5                   # seconds: a voice piece said this long before its reply's request began still belongs to it (the clocks of the two requests are close, not exact)
AUDIO_MAX_BYTES = 6 * 1024 * 1024  # the sound kept for one line (about a minute of the game's voice); past it the pieces keep their words only
PIECES_MAX = 60                   # voice pieces kept for one line
PENDING_MAX = 32                  # text requests still being answered (a request that never finishes is dropped from here after this many newer ones)
GROUP_SECONDS = 45.0              # Voice only pieces in the same voice this close together are one line
TEXT_MAX = 400_000                # a request's text kept for one line (a prompt longer than this is cut, never kept whole)
UNKNOWN = "Unknown speaker"

_TAG = re.compile(r"<\|[^|>]*\|>|\[[a-z][a-z_!:]*-[a-z_!:\-]*\]", re.I)
_NOT_WORD = re.compile(r"[^\w]+", re.U)


def plain_words(text: str) -> str:
    """The words of a line for pairing: voice tags removed, lower case, punctuation and spacing ignored."""
    return " ".join(_NOT_WORD.sub(" ", _TAG.sub(" ", str(text or ""))).lower().split())


def voice_name(voice: Optional[str]) -> str:
    """A voice's name as a person reads it: no folder, no file ending ("voices/femaleeventoned.wav" -> "femaleeventoned")."""
    name = re.split(r"[\\/]", str(voice or "").strip())[-1]
    return re.sub(r"\.(wav|mp3|flac|ogg|m4a)$", "", name, flags=re.I).strip()


def text_of(content) -> str:
    """A message's content as text (a list of parts keeps only its text parts)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(p.get("text") or "") for p in content if isinstance(p, dict) and p.get("type", "text") == "text" and p.get("text"))
    return "" if content is None else str(content)


def map_messages(messages: list) -> dict:
    """SkyrimNet's messages as Quick Test's three boxes, without dropping a turn.
    Background: the system messages at the start. Prompt: the last player (user) message; when there is none (combat and NPC-to-NPC lines), the last message after the
    Background, or the last system message when there is nothing else. Additional context: every other message, in order, one "Role: text" block each."""
    msgs = [{"role": str(m.get("role") or "user"), "text": text_of(m.get("content"))} for m in messages if isinstance(m, dict)]
    lead = 0
    while lead < len(msgs) and msgs[lead]["role"] == "system":
        lead += 1
    head, rest = msgs[:lead], msgs[lead:]
    if not rest and len(head) > 1:
        head, rest = head[:-1], head[-1:]
    at = next((i for i in range(len(rest) - 1, -1, -1) if rest[i]["role"] == "user"), len(rest) - 1)
    prompt = rest[at]["text"] if rest else ""
    names = {"user": "Player", "assistant": "NPC", "system": "System"}
    context = "\n\n".join(f"{names.get(m['role'], m['role'].title())}: {m['text']}" for i, m in enumerate(rest) if i != at)
    return {"background": "\n\n".join(m["text"] for m in head), "prompt": prompt, "context": context}


class RecentLines:
    """The last lines, in memory only. Every method is safe to call from any thread and never raises into the request it was called from."""

    def __init__(self, who_fn: Optional[Callable[[str, float], Optional[str]]] = None, can_fix: Optional[Callable[[str], bool]] = None, clock: Callable[[], float] = time.time):
        self.who_fn = who_fn               # (words, when) -> the name SkyrimNet's log gives, or None
        self.can_fix = can_fix or (lambda who: False)
        self.clock = clock
        self._lock = threading.Lock()
        self._lines: list = []             # newest first
        self._pending: "OrderedDict[str, dict]" = OrderedDict()
        self._ids = itertools.count(1)

    # ---- the text side ----
    def begin(self, request_id: str, messages) -> None:
        """A Dialogue or Combat request from SkyrimNet is on its way to a model: its messages wait here until its reply is finished."""
        try:
            kept, size = [], 0
            for m in list(messages or []):
                m = m if isinstance(m, dict) else getattr(m, "model_dump", lambda: {})()
                text = text_of(m.get("content"))[: max(0, TEXT_MAX - size)]
                size += len(text)
                kept.append({"role": m.get("role"), "content": text})
            with self._lock:
                self._pending[request_id] = {"messages": kept, "model": "", "provider": "", "at": self.clock()}
                while len(self._pending) > PENDING_MAX:
                    self._pending.popitem(last=False)
        except Exception:
            pass

    def waiting(self, request_id: str) -> bool:
        with self._lock:
            return request_id in self._pending

    def answered_by(self, request_id: str, model: str, provider: Optional[str]) -> None:
        """The model (as it was chosen, with its provider's prefix: the id Quick Test's Model list uses) that is answering it now. A backup answering after a failure
        calls this again, so the last one is the one that answered."""
        with self._lock:
            p = self._pending.get(request_id)
            if p is not None:
                p["model"], p["provider"] = str(model or ""), str(provider or "")

    def drop(self, request_id: str) -> None:
        """The request is over (answered, failed or hung up): nothing more waits for it."""
        with self._lock:
            self._pending.pop(request_id, None)

    def finish(self, request_id: str, reply: str) -> None:
        """Its reply came back whole and was sent on: it becomes the newest line. A failed or empty reply never gets here (and is not kept)."""
        try:
            if not str(reply or "").strip():
                return
            with self._lock:
                p = self._pending.pop(request_id, None)
                if p is None:
                    return
                line = {"id": f"l{next(self._ids)}", "kind": "dialogue", "at": self.clock(), "reply": str(reply)[:TEXT_MAX], "model": p["model"], "provider": p["provider"],
                        **map_messages(p["messages"]), "pieces": [], "who": None, "whoChecked": False, "audioBytes": 0, "voice": ""}
                said = plain_words(reply)
                for old in list(self._lines):          # (voice pieces that came first, while the reply was still streaming in)
                    if old["kind"] != "voice":
                        continue
                    # (only pieces said after this request began: with 10 lines kept, an older line's same words, a repeated greeting say, stay where they are)
                    mine = [pc for pc in old["pieces"] if pc["plain"] and pc["plain"] in said and pc["at"] >= p.get("at", 0) - BEGUN_GRACE]
                    if not mine:
                        continue
                    for pc in mine:
                        old["pieces"].remove(pc)
                        old["audioBytes"] -= len(pc["wav"] or b"")
                        self._add_piece(line, pc)
                    if not old["pieces"]:
                        self._lines.remove(old)
                self._push(line)
        except Exception:
            pass

    # ---- the voice side ----
    def voice(self, words: str, voice: Optional[str], wav: Optional[bytes], who: Optional[str] = None) -> None:
        """A game voice line was made (any of SkyrimNet's voice doors): its words as SkyrimNet sent them, the voice and its sound. Quick Test's own lines never come here."""
        try:
            plain = plain_words(words)
            if not plain:
                return
            piece = {"words": str(words)[:TEXT_MAX], "plain": plain, "voice": str(voice or ""), "wav": bytes(wav) if wav else None, "who": who or None, "at": self.clock()}
            with self._lock:
                for line in self._lines[:1]:
                    if line["kind"] == "dialogue" and plain in plain_words(line["reply"]):
                        self._add_piece(line, piece)
                        return
                    if line["kind"] == "voice" and line["voice"] == piece["voice"] and piece["at"] - line["pieces"][-1]["at"] <= GROUP_SECONDS and len(line["pieces"]) < PIECES_MAX:
                        self._add_piece(line, piece)
                        return
                line = {"id": f"v{next(self._ids)}", "kind": "voice", "at": piece["at"], "reply": "", "model": "", "provider": "", "background": "", "prompt": "", "context": "",
                        "pieces": [], "who": None, "whoChecked": True, "audioBytes": 0, "voice": piece["voice"]}
                self._add_piece(line, piece)
                self._push(line)
        except Exception:
            pass

    def _add_piece(self, line: dict, piece: dict) -> None:
        if len(line["pieces"]) >= PIECES_MAX:
            return
        if piece["wav"] and line["audioBytes"] + len(piece["wav"]) > AUDIO_MAX_BYTES:
            piece = {**piece, "wav": None}           # (past the cap: the words stay, the sound doesn't)
        line["pieces"].append(piece)
        line["audioBytes"] += len(piece["wav"] or b"")
        if not line["voice"]:
            line["voice"] = piece["voice"]
        if piece["who"] and not line["who"]:
            line["who"], line["whoChecked"] = piece["who"], True

    def _push(self, line: dict) -> None:
        self._lines.insert(0, line)
        del self._lines[LINES_KEPT:]

    # ---- what the page gets ----
    def _speaker(self, line: dict) -> tuple:
        """(the name shown, is it a character's name from SkyrimNet's log)."""
        if not line["who"] and not line["whoChecked"] and self.who_fn is not None:
            line["whoChecked"] = True
            try:
                line["who"] = self.who_fn(line["reply"], line["at"]) or None
            except Exception:
                line["who"] = None
        if line["who"]:
            return line["who"], True
        return voice_name(line["voice"]) or UNKNOWN, False

    def lines(self) -> list:
        with self._lock:
            out = []
            for line in self._lines:
                who, named = self._speaker(line)
                try:
                    fix = bool(named and line["voice"] and self.can_fix(who))
                except Exception:
                    fix = False
                out.append({"id": line["id"], "kind": line["kind"], "who": who, "canFix": fix, "voice": voice_name(line["voice"]), "model": line["model"],
                            "age": max(0, int(self.clock() - line["at"])),          # seconds since it was said (the list shows "just now", "2 min ago")
                            "provider": line["provider"], "background": line["background"], "prompt": line["prompt"], "context": line["context"], "reply": line["reply"],
                            "words": " ".join(pc["words"] for pc in line["pieces"]), "sounds": sum(1 for pc in line["pieces"] if pc["wav"])})
            return out

    def audio(self, line_id: str, n: int) -> Optional[bytes]:
        """The n-th piece WITH sound of that line (0 first), or None."""
        with self._lock:
            for line in self._lines:
                if line["id"] == line_id:
                    sounds = [pc["wav"] for pc in line["pieces"] if pc["wav"]]
                    return sounds[n] if 0 <= n < len(sounds) else None
        return None

    def clear(self) -> None:
        with self._lock:
            self._lines.clear()
            self._pending.clear()


def setup(app, store: RecentLines) -> None:
    @app.get("/quicktest/recent")
    async def quicktest_recent():
        return JSONResponse({"lines": store.lines()}, headers={"Cache-Control": "no-store"})

    @app.get("/quicktest/recent/audio")
    async def quicktest_recent_audio(id: str = "", n: int = 0):
        wav = store.audio(id, n)
        if wav is None:
            return JSONResponse({"detail": "Sound gone · Sound isn't kept anymore."}, status_code=404)
        return Response(wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})
