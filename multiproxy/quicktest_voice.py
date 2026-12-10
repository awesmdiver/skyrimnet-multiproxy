"""Quick Test's "Show and speak" (5.0; design/mockup-quick-test-speaks.html revision 4, words: design/mockup-quick-test-speaks-words.html).

Three routes, all for the dashboard's own page. The page's half is in `quicktest_ui.py`.

  GET  /quicktest/voice/options   is a voice set up (no: the card is as before), which program on which device, can it be started, the voices that can be used right now
                                  (2026-12-04: waited for at most VOICES_WAIT_SECONDS; a list that takes longer, the first one from another device, comes as
                                  `voicesLoading` with the last list this program on this device had, and the page asks /voices for it),
                                  the extra instruction that asks the AI to mark moods ("" for a voice that ignores them), and `streamWhy`: why the lines are made whole
                                  although the Voice tab says Streaming voice ("" when they stream, or Standard voice is chosen)
  GET  /quicktest/voice/voices    {voices, voicesProblem, voicesLoading: false}: the voice list, however long it takes (the same question /options started)
  POST /quicktest/voice/hears     {"text", "moods"?}: exactly what the voice engine would be given for that reply (the same two steps a game line goes through: `convert_tags` here,
                                  then `spoken_parts` on the device whose engine speaks). `moods` ({mood key: words}, 2026-12-05): this test's own mood words over the saved
                                  ones, never saved (Quick Test's "How these moods sound"; Use in the game saves them through /config/voice/mood-words)
  POST /quicktest/voice/speak     {"text", "voice"} or {"voice", "exact": {"words", "how"}}, with "who" and "strength" (2026-12-05): the speaker's emotion strength as the game
                                  would use it (`strength_for(who)`), or this test's own number (1 to 10, never saved). The sound, the way the Voice tab's Standard | Streaming switch says the
                                  game gets it. Standard voice: whole, JSON with a WAV (SkyrimNet's OpenAI-Compatible engine). Streaming voice, where the streaming voice
                                  door could do it now: one JSON object per line (`audio`, then `done` or `error`), as SkyrimNet's Inworld engine gets it,
                                  the first sound held back by the same start cushion (`voice_inworld.StartCushion`, 2026-12-07)
  POST /quicktest/voice/pieces    {"texts"}: each text as the short lines it is spoken in (`reply_pieces`). The page asks /speak once per piece, the next while the one before
                                  plays, the way the game sends one line at a time (2026-12-02): the first words come fast and a long reply never meets the time limit.

A test line never goes ahead of a game line (`VoiceService.quick_turn`), is never saved in Speeds or counted in a card's figures, never pushes a game voice out of the
voice program's prepared places (`quick_places_problem`), never copies a voice to Inworld, never works out or saves a clip's words, and sends no model name. Nothing
here starts, changes or chooses a voice: the page's Start voice button calls the Voice tab's own start routes. The reply's text is never written to a log.
"""
import asyncio
import clips_cache
import base64
import contextlib
import json
import re
import time
from contextlib import asynccontextmanager
from typing import Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

import voice_inworld_cloud
from voice_clips import voice_key
from voice_engine import BRACKET_WORDS, DIRECTIONS, LINE_MOODS, STREAMING_VOICES, VOICE_MODELS, EngineBusy, VoiceEngineError, clean_mood_words, clean_strength
from voice_inworld import StartCushion, engine_pieces
from voice_service import ALLOWED_TAGS, STALE, TAG_SHAPED, convert_for, nothing_to_say, quiet_wav
from voice_wiring import TEST_FAILED, plain_test_failure

TEXT_MAX = 8000
VOICES_WAIT_SECONDS = 0.4          # /options waits this long for the voice list, then answers without it (a Courier with a few hundred voices took 8 to 11 s to list them)
STREAM_TIMEOUT_SECONDS = 120.0
POLL_SECONDS = 0.25
STARTING = ("starting", "getting_ready")

# What a person can be told (quoted in the handoff; the design side sends them through a Gemini pass).
# Gemini's words (2026-12-04), "Lead-in · details" (quicktest_voice_ui.py draws them with steps_ui.py's warning line)
NOT_RUNNING = "Voice not running · The voice program isn't running."
NOTHING_TO_SAY = "Nothing to speak · There's nothing to say in that line."
TOO_LONG = "Reply too long · That reply is too long to speak here."
NEEDS_WORDS = "Clip words needed · Type the exact words spoken in the voice clip."
NO_VOICE_READY = "Voice not ready · No voice is ready yet. Add a voice clip, with its words if asked, in the **Voice** tab."
# Two of the Voice tab's and the game's own lines, as Quick Test words them (they keep theirs).
BUSY = "Voice is busy · {program} was too busy to speak this line."
SEE_WHY = ("Click **Log** to see why.", "Open the **Voice** tab and click **Log** to see why.")

_MOOD = re.compile(r"<\|(?:emotion|style):([a-z_]+)\|>", re.I)

# The extra instruction. Our own words; the shape of the tags and the list are the ones SkyrimNet asks for with the Higgs voice, which is also the form
# MultiProxy's tag conversion reads.
_PROMPT_HEAD = ("Your reply will be spoken aloud. Mark its mood with voice tags written as [category-name] in square brackets, joined to the next word with no space. "
                "Use only the tags listed here, because anything else may be read out loud.")
_PROMPT_PLACE = ("Put an emotion, style or prosody tag at the very start of the sentence it colors. Use at most one tag from each group on a sentence, "
                 "and never two from the same group.")
_PROMPT_SFX = " Put a sound tag exactly where the sound happens, joined to a short written sound, like [sfx-sigh]Haah."
_PROMPT_TAIL = " Tag only where it fits the words, and never mention or explain the tags."
_GROUPS = (("emotion", "Emotions"), ("style", "Styles"), ("prosody", "Prosody"), ("sfx", "Sounds"))


def mood_prompt(model_key: str, tags) -> str:
    """The instruction for the voice program `model_key`, using only the tags in `tags` ("category-name") that program can act on. "" when it ignores moods."""
    vm = VOICE_MODELS.get(model_key or "")
    if vm is None or not (vm.uses_tags or vm.directions or vm.brackets):
        return ""
    usable = []
    for tag in tags:
        cat, _, name = str(tag).strip().lower().partition("-")
        key = f"{cat}:{name}"
        if key in ALLOWED_TAGS and (vm.uses_tags or key in DIRECTIONS or (vm.brackets and key in BRACKET_WORDS)):          # (the conversion passes it, and this program does something with it)
            usable.append((cat, name))
    if not usable:
        return ""
    lines = [_PROMPT_HEAD]
    for cat, title in _GROUPS:
        row = [f"[{cat}-{n}]" for c, n in usable if c == cat]
        if row:
            lines.append(f"{title}: " + ", ".join(row))
    lines.append(_PROMPT_PLACE + (_PROMPT_SFX if any(c == "sfx" for c, _ in usable) else "") + _PROMPT_TAIL)
    return "\n".join(lines)


def moods_in(converted: str) -> list:
    """The moods (emotions and styles) marked in a converted line, in the order they came, each once."""
    out: list = []
    for name in _MOOD.findall(converted or ""):
        word = name.lower().replace("_", " ")
        if word not in out:
            out.append(word)
    return out


# A reply is spoken the way the game sends it: one short line at a time (2026-12-02). In the game SkyrimNet sends each sentence as its own line, so the voice answers in a few
# seconds; a whole reply in one request waited for all of it and a long one ran into the per-line time limit. MultiProxy had no sentence rule for voice text before this one.
PIECE_MIN = 24          # a shorter sentence ("Hm." "Yes!") goes with the next one: no request for a breath
PIECE_MAX = 280         # a longer one is cut at a comma or a dash, else at a space, so no piece is near the time limit
_SENTENCE_END = re.compile(r"(?<=[.!?…])[\"'”’)\]*_]*[ \t]+|[ \t]*\n+[ \t]*")
_CLAUSE_END = re.compile(r"(?<=[,;:—–])[ \t]+")
_WORD = re.compile(r"\w")
_TAGS_ONLY = re.compile(r"<\|[^|>]*\|>|\[\s*(?:emotion|prosody|style|sfx)\s*-\s*[a-z_]+\s*\]|(?-i:" + TAG_SHAPED.pattern + ")", re.I)          # (a garbled tag is no words either)


def _cut_long(piece: str) -> list:
    """`piece` in parts of at most PIECE_MAX characters: at a comma, semicolon, colon or dash where it can, else at a space."""
    if len(piece) <= PIECE_MAX:
        return [piece]
    out, cur = [], ""
    for bit in _CLAUSE_END.split(piece):
        for word in ([bit] if len(bit) <= PIECE_MAX else bit.split(" ")):
            if cur and len(cur) + 1 + len(word) > PIECE_MAX:
                out.append(cur)
                cur = word
            else:
                cur = f"{cur} {word}" if cur else word
    if cur:
        out.append(cur)
    return out


def reply_pieces(text: str) -> list:
    """A reply as the short lines it is spoken in, in order: one sentence each (a line break also ends one), a very short one joined to the next, a very long one cut.
    Voice tags stay with the words after them, and a piece that would be only tags is joined to the next. Joined back with spaces they are the whole reply."""
    raw = [p.strip() for p in _SENTENCE_END.split(str(text or "")) if p and p.strip()]
    out: list = []
    pending = ""
    for piece in raw:
        pending = f"{pending} {piece}" if pending else piece
        words = _TAGS_ONLY.sub("", pending)
        if len(words.strip()) < PIECE_MIN or not _WORD.search(words):
            continue
        out.extend(_cut_long(pending))
        pending = ""
    if pending:
        if out and _WORD.search(_TAGS_ONLY.sub("", pending)) and len(out[-1]) + 1 + len(pending) <= PIECE_MAX:
            out[-1] = f"{out[-1]} {pending}"          # (a short last sentence goes with the one before it)
        elif out and not _WORD.search(_TAGS_ONLY.sub("", pending)):
            out[-1] = f"{out[-1]} {pending}"          # (tags at the very end: kept, never a piece of their own)
        else:
            out.extend(_cut_long(pending))
    return out


# ---- "Edit by sentence (experiment)": one sentence each, with its own mood (2026-12-06) ----
# Quick Test only; the game's own speech path never uses this. Where the tags sit: the instruction above (_PROMPT_PLACE) asks the AI for a tag "at the very start of the sentence it
# colors", so a tag belongs to the sentence it stands in (or, glued to the end of a sentence, to the next one). A sentence with no mood tag of its own carries the one before it.
_SENT_STOP = re.compile(r"([.!?…]+)([\"'”’)\]*_]*)([ \t]+)")
_MOOD_TAG = re.compile(r"<\|\s*(?:emotion|style|prosody)\s*:\s*[a-z_]+\s*\|>|\[\s*(?:emotion|style|prosody)\s*-\s*[a-z_]+\s*\]", re.I)
_ABBREVIATIONS = frozenset("mr mrs ms dr st jr sr vs mt lt capt gen col sgt prof fig e.g i.e approx dept inc ltd".split())
_SENT_MAX = 40          # sentences kept per turn (a longer reply is cut off here; the page only offers the switch up to a dozen)


def _sentence_ends_here(text: str, m: "re.Match") -> bool:
    """Does the stop `m` (found in `text`) end a sentence? Not after "Mr." or an initial ("J. Smith"), and not when what follows starts in lowercase ("wait... what")."""
    marks = m.group(1)
    word = re.search(r"([A-Za-z][A-Za-z.]*)$", text[:m.start()])
    if marks == "." and word:
        w = word.group(1)
        if w.lower().rstrip(".") in _ABBREVIATIONS or (len(w) == 1 and w.isupper() and w not in ("I", "A")):
            return False
    after = _TAGS_ONLY.sub("", text[m.end():]).lstrip(" \t\"'“‘([*_")
    return not (after and after[0].islower() and marks != "?" and marks != "!")


def sentences_of(text: str) -> list:
    """`text` as its sentences in order, each exactly as written (tags included). A tag with no words of its own goes with the sentence after it (or, at the very end, the one before)."""
    out: list = []
    for line in re.split(r"[ \t]*\n+[ \t]*", str(text or "")):
        line = line.strip()
        start = 0
        for m in _SENT_STOP.finditer(line):
            if _sentence_ends_here(line, m):
                out.append(line[start:m.end(2)].strip())
                start = m.end()
        if line[start:].strip():
            out.append(line[start:].strip())
    merged: list = []
    pending = ""
    for piece in out:
        pending = f"{pending} {piece}" if pending else piece
        if _WORD.search(_TAGS_ONLY.sub("", pending)):
            merged.append(pending)
            pending = ""
    if pending:
        if merged:
            merged[-1] = f"{merged[-1]} {pending}"
        else:
            merged.append(pending)
    return merged


def reply_sentences(text: str) -> list:
    """[{"text": the sentence as written, "own": it has a mood tag of its own, "send": what the voice is given for it}] for one speaker's turn. `send` is `text`, or, when the sentence has
    no mood tag, the previous sentence's mood tags in front of it, so a sentence with no tag of its own carries the previous mood. A sound tag ([sfx-...]) never carries."""
    out: list = []
    carried = ""
    for s in sentences_of(text)[:_SENT_MAX]:
        mine = "".join(_MOOD_TAG.findall(s))
        if mine:
            carried = mine
        out.append({"text": s, "own": bool(mine), "send": s if mine else carried + s})
    return out


def setup(app: FastAPI, handles, tags_fn: Callable[[], list]) -> None:
    """`handles`: voice_wiring's `VoiceHandles`. `tags_fn`: the voice tags SkyrimNet is allowed to ask for ("category-name")."""
    engine, service, routed, cloud = handles.engine, handles.service, handles.routed, handles.cloud

    def here() -> bool:
        return routed.location == "this"

    def courier():
        return routed.remote._remote()

    def device_label() -> str:
        r = courier()
        return getattr(r, "label", None) or routed.location

    def is_set_up() -> bool:
        """A voice is set up (this device, another device, or the cloud voice), running or not."""
        if routed.cloud_on():
            return True
        if here():
            return bool(engine.installed())
        v = routed.remote._voice()
        return bool(v.get("installed")) or not routed.remote._reachable()          # (a device that is off is still where the voice was set up)

    def model_of(st: dict) -> str:
        return str(st.get("model") or (engine.model_key if here() else ""))

    def program_of(model: str, cloud_on: bool) -> str:
        vm = VOICE_MODELS.get(model)
        return "Inworld" if cloud_on else (vm.label if vm else "Voice")

    def failure(message: str) -> str:
        """`plain_test_failure`, in Quick Test's words."""
        if message == STALE:
            st = routed.status()
            return BUSY.format(program=program_of(model_of(st), routed.cloud_on()))
        out = plain_test_failure(message)
        return out.replace(*SEE_WHY)                 # TEST_FAILED already leads with "Voice test failed · " (Voice warnings item)

    def state_now() -> dict:
        st = routed.status()
        cloud_on = routed.cloud_on()
        ready = bool(st.get("ready"))
        starting = not ready and st.get("state") in STARTING
        unreachable = st.get("state") == "unreachable"
        stopped = not ready and not cloud_on and not unreachable
        problem = ""
        if not ready:
            problem = (routed.not_ready_message() or NOT_RUNNING) if (cloud_on or unreachable) else NOT_RUNNING
        can_start, start = False, None
        if stopped and st.get("state") != "installing":
            if here():
                can_start, start = bool(engine.installed()), {"path": "/config/voice/start", "body": {}}
            else:
                v = routed.remote._voice()
                can_start = routed.remote._reachable() and bool(v.get("installed")) and bool(v.get("licenseAccepted"))
                start = {"path": "/config/voice/pc/start", "body": {"id": routed.location}}
        held = handles.held_by_switch() if stopped and problem == NOT_RUNNING else ""          # (the hover on that line: a Settings switch holds the voice back)
        return {"st": st, "cloud": cloud_on, "ready": ready, "starting": starting, "stopped": stopped, "problem": problem, "canStart": can_start, "start": start if can_start else None, "held": held}

    def can_stream(st: dict) -> bool:
        """Can sound really arrive in pieces right now? The same conditions as the streaming voice door, read without its side effects (it restarts a voice by itself)."""
        if routed.cloud_on():
            return bool(st.get("ready")) and bool(engine.inworld_door)
        if not st.get("ready") or st.get("model") not in STREAMING_VOICES or not engine.inworld_door:
            return False
        if here():
            return bool(engine.streaming_entry) or bool(engine.second.active())
        rem = routed.remote
        return rem.can_relay_stream() and rem.inworld_door and rem.streaming_entry

    def stream_why(s: dict) -> str:
        """Why a line is spoken the Standard way although the Voice tab says Streaming voice: the Voice tab's own reason (`voice`, `old`, `offline`, `elsewhere`) or
        `restarting` (the voice was not restarted as a streaming voice yet). "" when Standard voice is chosen (each piece is asked for whole, as SkyrimNet's
        OpenAI-Compatible engine does) or when the pieces really stream. Reading it changes nothing: a Quick Test click never starts, restarts or switches a voice."""
        choice = getattr(handles, "streaming", None)
        if s["cloud"] or not s["ready"] or not engine.inworld_door or can_stream(s["st"]):
            return ""
        return (choice.why_not() if choice is not None else "") or "restarting"

    async def clip_rows() -> list:
        if routed.cloud_on() or here():
            return clips_cache.local_rows(engine, with_transcribe=not routed.cloud_on())          # (made again only when a clip file changed: clips_cache.py)
        if handles.remote is None:
            return []
        return await handles.remote.clips_list(routed.location)

    async def voices(model: str, program: str) -> tuple:
        """([{id, label}], a plain reason when the list can't be read). Only voices a line can be spoken in without anything being made, copied or saved first."""
        vm = VOICE_MODELS.get(model)
        cloud_on = routed.cloud_on()
        try:
            rows = await clip_rows()
        except Exception as e:
            return [], str(getattr(e, "message", "") or f"Can't reach {device_label()} · `{device_label()}` didn't answer.")
        out = []
        if cloud_on:
            await cloud.look()          # (the account's own voices count as copies)
        for row in sorted((r for r in rows if r.get("supported")), key=lambda r: (r.get("source") != "yours", r.get("voice") or "")):
            key = str(row.get("voice") or "")
            if vm is not None and vm.needs_words and not row.get("hasWords"):
                continue                                          # (speaking it would work the words out and save them beside the clip)
            if cloud_on:
                clip = engine.clips.resolve(key, None)
                if not clip or not cloud.has_copy(key, clip):
                    continue                                      # (speaking it would copy the voice into the player's Inworld account)
            out.append({"id": key, "label": f"{program}: {key}" + (" (your clip)" if row.get("source") == "yours" else "")})
        if cloud_on:
            out.append({"id": "", "label": f"{program}: {voice_inworld_cloud.DEFAULT_VOICE}"})
        elif vm is not None and not vm.needs_clip:
            out.append({"id": "", "label": f"{program}: built-in voice"})
        return out, ""

    # The voice list, asked once per program and device at a time, and the last one each had (2026-12-04: Quick Test's switch and Voice row no longer wait for it).
    asking: dict = {}
    last: dict = {}

    def list_task(model: str, program: str) -> tuple:
        key = (routed.cloud_on(), routed.location, model)
        task = asking.get(key)
        if task is None or task.done():
            async def run():
                got = await voices(model, program)
                last[key] = got
                return got
            task = asyncio.ensure_future(run())
            asking[key] = task
            task.add_done_callback(lambda t: t.cancelled() or t.exception())          # (a failure is read by whoever waits; never "exception was never retrieved")
        return key, task

    def list_fields(rows: list, why: str, loading: bool = False) -> dict:
        return {"voices": rows, "voicesProblem": "" if loading else (why or ("" if rows else NO_VOICE_READY)), "voicesLoading": loading}

    @app.get("/quicktest/voice/options")
    async def quicktest_voice_options():
        if not is_set_up():
            return {"setUp": False}
        s = state_now()
        model = model_of(s["st"])
        program = program_of(model, s["cloud"])
        key, task = list_task(model, program)
        done, _ = await asyncio.wait({task}, timeout=VOICES_WAIT_SECONDS)
        if done:
            rows, why = task.result()
            got = list_fields(rows, why)
        else:
            rows, why = last.get(key, (None, ""))
            got = list_fields(rows, why, loading=True)          # (the switch and the Voice row show now; the page asks /voices for the list)
        device = None if s["cloud"] else ("this device" if here() else device_label())
        return {"setUp": True, "ready": s["ready"], "starting": s["starting"], "stopped": s["stopped"], "canStart": s["canStart"], "start": s["start"], "problem": s["problem"], "held": s["held"],
                "detail": str(s["st"].get("detail") or ""), "state": str(s["st"].get("state") or ""), "program": program, "device": device, **got,
                "moodPrompt": "" if s["cloud"] else mood_prompt(model, tags_fn()), "streamWhy": stream_why(s)}

    @app.get("/quicktest/voice/voices")
    async def quicktest_voice_voices():
        if not is_set_up():
            return list_fields([], "")
        s = state_now()
        model = model_of(s["st"])
        _, task = list_task(model, program_of(model, s["cloud"]))
        rows, why = await asyncio.shield(task)
        return list_fields(rows, why)

    async def body_of(request: Request) -> dict:
        try:
            data = await request.json()
        except Exception:
            return {}
        return data if isinstance(data, dict) else {}

    def test_moods(raw) -> dict:
        """The saved mood words with this test's own over them ({key: words}; an empty or built-in entry is the built-in words). Unknown moods are left out."""
        merged = dict(getattr(engine, "mood_words", {}) or {})
        for k, w in (raw.items() if isinstance(raw, dict) else []):
            if k not in DIRECTIONS:
                continue
            w = clean_mood_words(w)
            if not w or w == DIRECTIONS[k]:
                merged.pop(k, None)
            else:
                merged[k] = w
        return merged

    def test_strength(data: dict):
        """The emotion strength for a test line: this test's own number when one was sent, else the speaker's as the game would use it, else None (Everyone's)."""
        if data.get("strength") is not None:
            return clean_strength(data.get("strength"))
        who = str(data.get("who") or "").strip()
        try:
            return engine.strength_for(who) if who else None
        except Exception:
            return None

    def converted_for(st: dict, text: str) -> tuple:
        """(the line as a game line is converted for this voice, the tags removed)."""
        return convert_for(st.get("model"), text)

    @app.post("/quicktest/voice/hears")
    async def quicktest_voice_hears(request: Request):
        """{ok, words, how, takesHow, moods} or {ok: false, why}."""
        data = await body_of(request)
        text = str(data.get("text") or "")
        edits = data.get("moods") if isinstance(data.get("moods"), dict) else None
        if len(text) > TEXT_MAX:
            return {"ok": False, "why": TOO_LONG}
        st = routed.status()
        model = model_of(st)
        vm = VOICE_MODELS.get(model)
        converted, dropped = converted_for(st, text)
        moods = moods_in(converted) if not routed.cloud_on() and vm is not None and (vm.uses_tags or vm.directions or vm.brackets) else []
        if routed.cloud_on():
            return {"ok": True, "words": cloud.hears(converted), "how": "", "takesHow": False, "moods": moods}
        if nothing_to_say(model, converted, dropped):          # (the same rule as a game line: nothing but sounds is answered with silence)
            return {"ok": True, "words": "", "how": "", "takesHow": bool(vm and vm.directions), "moods": moods}
        try:
            if here():
                token = LINE_MOODS.set(test_moods(edits)) if edits is not None else None          # (this test's own mood words, for this answer only)
                try:
                    words, how = engine.spoken_parts(converted)
                finally:
                    if token is not None:
                        LINE_MOODS.reset(token)
                takes = bool(engine.vmodel.directions)
            else:
                got = await routed.remote.hears(converted, test_moods(edits) if edits is not None else None)          # (that device's engine says it: its voice may differ from this device's)
                words, how, takes = str(got.get("words") or ""), str(got.get("how") or ""), bool(got.get("takesHow"))
        except VoiceEngineError as e:
            return {"ok": False, "why": e.message}
        return {"ok": True, "words": words, "how": how, "takesHow": takes, "moods": moods}

    @app.post("/quicktest/voice/pieces")
    async def quicktest_voice_pieces(request: Request):
        """{"texts": [...]} (a speaker's turn each, or the whole reply) -> {"pieces": [[...], ...]}: the short lines each is spoken in (`reply_pieces`).
        `exact`: the texts are the words of "Speak changes"."""
        data = await body_of(request)
        texts = data.get("texts")
        texts = [str(t or "")[:TEXT_MAX] for t in texts] if isinstance(texts, list) else []
        if data.get("exact") and routed.cloud_on():          # (Inworld: each piece is its own request, so each needs the instruction)
            return {"pieces": [voice_inworld_cloud.exact_pieces(t, reply_pieces) for t in texts[:50]]}
        return {"pieces": [reply_pieces(t) for t in texts[:50]]}

    @app.post("/quicktest/voice/sentences")
    async def quicktest_voice_sentences(request: Request):
        """{"texts": [...]} (a speaker's turn each, or the whole reply) -> {"turns": [[{text, own, send}, ...], ...]}: each turn as its sentences (`reply_sentences`). Only for the
        "Edit by sentence (experiment)" switch; nothing is spoken or saved here."""
        texts = (await body_of(request)).get("texts")
        texts = [str(t or "")[:TEXT_MAX] for t in texts] if isinstance(texts, list) else []
        return {"turns": [reply_sentences(t) for t in texts[:50]]}

    def refuse(message: str, status: int = 409, stopped: bool = False) -> JSONResponse:
        return JSONResponse({"detail": message, "stopped": stopped}, status_code=status)

    def failed(e: Exception) -> JSONResponse:
        status = getattr(e, "status", 502)
        status = status if isinstance(status, int) and 400 <= status < 600 else 502
        s = state_now()
        if s["stopped"] and not s["starting"]:
            return refuse(NOT_RUNNING, status, True)
        return refuse(failure(getattr(e, "message", "")), status)

    async def gone(request: Request) -> bool:
        try:
            return await request.is_disconnected()
        except Exception:
            return False

    async def unless_hung_up(request: Request, task: asyncio.Future) -> bool:
        """Wait for `task`; False when the page stopped listening first (Stop, a newer reply): the line is then given up on."""
        while True:
            done, _ = await asyncio.wait({task}, timeout=POLL_SECONDS)
            if done:
                return True
            if await gone(request):
                return False

    async def whole(request: Request, text: str, voice, exact, strength=None):
        async def make():
            async with service.quick_turn():
                return await service.quick_line(text, voice, exact, guidance_scale=strength)
        task = asyncio.ensure_future(make())
        try:
            if not await unless_hung_up(request, task):
                return Response(status_code=499)
        finally:
            if not task.done():
                task.cancel()
        try:
            wav, spoken, cut = task.result()
        except VoiceEngineError as e:
            return failed(e)
        except Exception as e:
            service.log(f"Quick Test voice line failed: {e.__class__.__name__}")
            return refuse(failure(""), 502)
        stripped = spoken != text
        return {"wav": base64.b64encode(wav).decode("ascii"), "stripped": stripped, "words": spoken if stripped else "", "cut": cut}

    async def streamed(request: Request, text: str, voice, exact, strength=None):
        """Pieces as they are made. None: the engine would not stream this line (nothing was heard yet), so it is asked for whole."""
        q: asyncio.Queue = asyncio.Queue()
        in_cloud = routed.cloud_on()
        runner = engine if here() else routed.remote
        extra = {**({"exact": exact} if exact is not None else {}), **({} if here() else {"test": True}), **({"guidance_scale": strength} if strength is not None else {})}

        @asynccontextmanager
        async def sound():
            """The line's (PCM, rate) pieces, or None when this engine would not stream it."""
            if in_cloud:
                async with contextlib.aclosing(routed.cloud.stream(text, voice=voice, exact=exact, test=True, timeout=STREAM_TIMEOUT_SECONDS)) as pieces:
                    yield pieces
                return
            async with runner.open_speech(text, None, voice=voice, busy_timeout_ms=int(service.stale_after * 1000), timeout=STREAM_TIMEOUT_SECONDS, stream=True, **extra) as r:
                kind = r.headers.get("Content-Type") or ""
                yield engine_pieces(r) if r.headers.get("X-Sample-Rate") or "event-stream" in kind else None

        took = {"start": 0.0, "first": None, "speech": 0.0}

        def log(error: str = "", outcome: str = "") -> None:
            """The same voice line a Standard line writes (`VoiceService.log_line`), mode Streaming, with the time to the first sound."""
            total = time.time() - took["start"]
            took["logged"] = True
            if error:
                service.log_line("Quick Test", voice, None, total, error, None, mode="Streaming")
            else:
                service.log_line("Quick Test", voice, None, total, "", took["speech"], mode="Streaming", first_sound=took["first"], outcome=outcome)

        held: list = []                      # sound made but held back by the start cushion, so a late next piece leaves no gap (the game's own rule)

        def let_go() -> None:
            """Hand the page everything held so far. The first time is when the line can first be heard."""
            if held and took["first"] is None:
                took["first"] = time.time() - took["start"]
            for item in held:
                q.put_nowait(("audio", item))
            held.clear()

        async def make():
            sent = False
            cushion = StartCushion(len(text))
            try:
                async with service.quick_turn():
                    took["start"] = time.time()                 # (from its turn, as the whole Quick Test line is timed)
                    try:
                        async with sound() as pieces:
                            if pieces is None:
                                q.put_nowait(("fallback", None))
                                return
                            odd = b""
                            async for pcm, rate in pieces:
                                pcm = odd + pcm
                                odd, pcm = pcm[len(pcm) // 2 * 2:], pcm[: len(pcm) // 2 * 2]
                                if pcm:
                                    sent = True
                                    dur = len(pcm) / 2 / max(1, int(rate or 1))
                                    took["speech"] += dur
                                    held.append((pcm, rate))
                                    if cushion.arrived(time.time(), dur):
                                        let_go()
                        let_go()                                    # (a line that ended inside the cushion: all of it now)
                        if sent:
                            log()
                        q.put_nowait(("done", None) if sent else ("fallback", None))
                    except VoiceEngineError as e:
                        let_go()                                    # (failed inside the cushion: what was made is still heard)
                        if isinstance(e, EngineBusy):
                            log(e.message or "the voice was busy")
                            q.put_nowait(("error", e))
                        else:
                            if sent:
                                log(f"stopped after {took['speech']:.1f} s of speech: {e.message or 'the line could not be finished'}")
                            q.put_nowait(("error", e) if sent or in_cloud else ("fallback", None))          # (a paid line is never asked of Inworld twice)
            except VoiceEngineError as e:                       # (no turn: the game kept the voice busy)
                q.put_nowait(("error", e))
            except asyncio.CancelledError:
                if sent and not took.get("logged"):
                    log(outcome="stopped on the page before the end")
                raise
            except Exception as e:
                service.log(f"Quick Test voice line failed: {e.__class__.__name__}")
                let_go()
                q.put_nowait(("error", VoiceEngineError(502, "")))

        task = asyncio.ensure_future(make())
        getter = asyncio.ensure_future(q.get())
        keep = False
        try:
            if not await unless_hung_up(request, getter):
                return Response(status_code=499)
            kind, value = getter.result()
            if kind == "fallback":
                await asyncio.wait({task})                      # (its turn is given back before the whole line asks for one)
                return None
            if kind == "error":
                return failed(value)
            keep = True
        finally:
            if not getter.done():
                getter.cancel()
            if not keep and not task.done():
                task.cancel()

        async def lines():
            item = (kind, value)
            try:
                while True:
                    what, got = item
                    if what == "audio":
                        yield (json.dumps({"type": "audio", "pcm": base64.b64encode(got[0]).decode("ascii"), "rate": got[1]}) + "\n").encode()
                    elif what == "done":
                        yield b'{"type": "done"}\n'
                        return
                    else:
                        yield (json.dumps({"type": "error", "message": failure(getattr(got, "message", ""))}) + "\n").encode()
                        return
                    item = await q.get()
            finally:
                if not task.done():
                    task.cancel()                               # (Stop, a newer reply or the end: nothing keeps running for a line nobody listens to)
        return StreamingResponse(lines(), media_type="application/x-ndjson")

    @app.post("/quicktest/voice/speak")
    async def quicktest_voice_speak(request: Request):
        data = await body_of(request)
        raw = data.get("exact") if isinstance(data.get("exact"), dict) else None
        exact = {"words": str(raw.get("words") or ""), "how": str(raw.get("how") or "")} if raw is not None else None
        text = exact["words"] if exact is not None else str(data.get("text") or "")
        if not text.strip():
            return refuse(NOTHING_TO_SAY, 400)
        if len(text) > TEXT_MAX or (exact is not None and len(exact["how"]) > TEXT_MAX):
            return refuse(TOO_LONG, 413)
        voice = voice_key(str(data.get("voice") or "")) or None
        if not is_set_up():
            return refuse(NOT_RUNNING, 409)
        s = state_now()
        if not s["ready"]:
            return refuse(s["problem"], 409, s["stopped"])
        st = s["st"]
        vm = VOICE_MODELS.get(str(st.get("model") or ""))
        if not s["cloud"] and here() and vm is not None and vm.needs_words and voice and not engine.clips.words_for(voice):
            return refuse(NEEDS_WORDS)
        problem = service.quick_places_problem(voice)
        if problem:
            return refuse(problem)
        if exact is None:
            converted, dropped = converted_for(st, text)
            if nothing_to_say(st.get("model"), converted, dropped):
                return {"wav": base64.b64encode(quiet_wav()).decode("ascii"), "stripped": False, "words": "", "cut": False}
            text = converted
        strength = None if s["cloud"] else test_strength(data)          # (Breeze's emotion strength: the speaker's, or this test's own number)
        if can_stream(st):
            answer = await streamed(request, text, voice, exact, strength)
            if answer is not None:
                return answer
        return await whole(request, text, voice, exact, strength)
