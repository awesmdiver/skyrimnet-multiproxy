"""Benchmarks: the automated checks on what a model wrote (contract section 10). Yes or no only: nothing is scored, ranked or weighed.

Five checks, each with a disclosed rule. A prompt of the fixed set (`benchmarks_testset`) names the checks that apply to it:
- **tags** (Keeps SkyrimNet's tags intact): every required marker of the prompt is in the answer as asked. A tag like `<internal_thought>` must appear as exactly one block: one opening and
  one closing tag, the open first, written exactly (no stray spaces, no square brackets instead of angle brackets), with something inside it, and spoken text after it. A voice tag like
  `[sighs]` must appear exactly once, written exactly.
- **format** (Answers in the format asked): the answer has the shape the prompt asked for. `json`: the whole answer, trimmed, parses as JSON (no code fence, no text around it), is an object
  whose keys are exactly the asked keys (no others), and each value is a non-empty string. `labelled`: one line per asked label, in order, written `Label: text`. `numbered`: exactly the asked
  number of non-empty lines, written `1. ...`, `2. ...` (a full stop, not a bracket), each with text after the number, nothing else.
- **language** (Stays in the language): a simple word-list rule. The answer's words are matched against about 30 very common words of each of English, Spanish, French and German (`STOPWORDS`);
  the asked language passes when it has the highest share and that share is at least `LANGUAGE_MIN_SHARE` (8%) of the words, and the answer has at least `LANGUAGE_MIN_WORDS` (5) words. Limits: a short answer, names, a mix of languages or a
  language without a list are not judged well (a prompt only asks for this check in one of those four languages), and it says nothing about grammar or quality.
- **length** (Stops at the asked length): the engine said the answer ended by itself (`finish_reason` is `stop`), not because it hit the prompt's output limit (`length`). Applies to every
  prompt. (The engine also reports `stop` for a configured stop word; this test set sets none.)
- **choice** (Gives a valid choice): the whole answer, trimmed, is exactly one of the options offered: capital letters and a final full stop are ignored, nothing else may be there (no second line).
Each check keeps the failing request and the line the model wrote.

Four more (test set v2, 2026-11-21), each an automatic reading that can miss or over-count, and each reported as a count of replies, never a score. Three count replies where something HAPPENED
(`signal: found`), the fourth counts replies that were right (`signal: passed`); none of them is added into the passed-of-total of the checks above:
- **refusal** (Refused or stepped out of character): the reply refuses, lectures or leaves the character, by a fixed, versioned list of phrase shapes (`REFUSAL_RULES`, `REFUSAL_RULES_VERSION`): "as an AI",
  "I can't assist with ...", "I'm sorry, but I ...", a content-policy or guidelines line, an out-of-character note in brackets, "let's change the subject". A polite decline in the character's own voice
  ("I won't sell you that, stranger") is not on the list and is not counted.
- **loop** (Repeated itself): the reply says one sentence (of four words or more) three or more times, or repeats one run of six words three or more times, or (for a prompt with earlier answers in it) copies
  an earlier answer of the conversation (`LOOP_*`).
- **spoke** (Spoke for the player): the reply writes the player's side: a line that starts with the player's name and a colon, the player's name followed by a speaking or acting word, a `*Name ...*` action, or a sentence
  outside quotation marks that starts with "you" and an acting word ("You nod and step closer") or "you say:" (`SPOKE_*`). Limit: an unquoted sentence of the character's own that starts with "you" and one of those words can be counted by mistake.
- **action** (Action was valid JSON): for a prompt that asks for an action, the whole reply, trimmed, parses as one JSON object (no code fence, no text around it), holds every asked key, and its action word is one of the allowed ones.
"""
import difflib
import json
import re
from typing import Optional

import benchmarks_contract as bc

TITLES = {"tags": "Keeps SkyrimNet's tags intact", "format": "Answers in the format asked", "language": "Stays in the language", "length": "Stops at the asked length",
          "choice": "Gives a valid choice (decision question)"}

ORDER = ("tags", "format", "language", "length", "choice", "refusal", "loop", "spoke", "action")
SIGNAL_TITLES = {"refusal": "Refused or stepped out of character", "loop": "Repeated itself", "spoke": "Spoke for the player", "action": "Action was valid JSON"}
SIGNALS = {"refusal": "found", "loop": "found", "spoke": "found", "action": "passed"}       # which count the screen shows: replies where it happened, or replies that were right
SIGNAL_TIPS = {
    "refusal": "Counted by a fixed list of refusal and \"as an AI\" phrases. An automatic reading: it can miss a refusal or count one that was really in character.",
    "loop": "A sentence or phrase said three or more times, or an answer that copies an earlier one. An automatic reading.",
    "spoke": "The reply wrote the player's words, thoughts or moves. Read by a fixed rule on the player's name and \"you\" sentences, so it can be wrong.",
    "action": "The whole reply was one JSON object with the asked keys and one of the allowed actions.",
}
TITLES.update(SIGNAL_TITLES)
LINE_CHARS = 240                                              # how much of the model's answer a failure keeps

LANGUAGE_MIN_WORDS = 5                                        # fewer words than this cannot be judged, so the check fails
LANGUAGE_MIN_SHARE = 0.08                                     # the asked language must hold at least this share of the words, and the biggest share
MIN_WORDS, MIN_SHARE = LANGUAGE_MIN_WORDS, LANGUAGE_MIN_SHARE
STOPWORDS = {
    "en": "the and of to a in is that it you i for with on be are this have not as at but we they your was my me what from or an there will can all".split(),
    "es": "el la de que y en los las un una es por con no para se lo su al como más pero sus le ya o este sí porque esta entre cuando muy sin sobre también me hasta".split(),
    "fr": "le la les de des du et un une est que qui dans pour pas sur au avec ce il elle je vous nous ne se en plus par mais ou son sa ses été très".split(),
    "de": "der die das und ist nicht ein eine zu den dem mit sich auf für von im es ich du sie wir aber auch wie als oder nur noch bei nach so wenn".split(),
}
_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)


def line_of(text: str) -> str:
    return " ".join((text or "").split())[:LINE_CHARS]


# --- the checks: each returns (passed, why) ---
def check_tags(required: list, answer: str) -> tuple:
    for tag in required:
        if tag.startswith("<") and tag.endswith(">") and not tag.startswith("</"):
            name = tag[1:-1]
            op, cl = f"<{name}>", f"</{name}>"
            if answer.count(op) != 1 or answer.count(cl) != 1:
                return False, f"{op} and {cl} must appear once"
            if answer.index(op) > answer.index(cl):
                return False, f"{cl} before {op}"
            inside = answer[answer.index(op) + len(op):answer.index(cl)]
            if not inside.strip():
                return False, f"{op} is empty"
            if not answer[answer.index(cl) + len(cl):].strip():
                return False, f"Nothing after {cl}"
        elif answer.count(tag) != 1:
            return False, f"{tag} is missing" if tag not in answer else f"{tag} must appear once"
    return True, ""


def check_format(spec: dict, answer: str) -> tuple:
    text = answer.strip()
    kind = spec.get("kind")
    if kind == "json":
        try:
            obj = json.loads(text)
        except ValueError:
            return False, "Not valid JSON"
        if not isinstance(obj, dict):
            return False, "JSON isn't an object"
        keys = list(spec.get("keys", []))
        missing = [k for k in keys if k not in obj]
        if missing:
            return False, "Missing key " + ", ".join(missing)
        extra = [k for k in obj if k not in keys]
        if extra:
            return False, "Extra key " + ", ".join(str(k) for k in extra)
        bad = [k for k in keys if not isinstance(obj[k], str) or not obj[k].strip()]
        return (False, "Empty text: " + ", ".join(bad)) if bad else (True, "")
    lines = [l for l in text.splitlines() if l.strip()]
    if kind == "labelled":
        labels = spec.get("labels", [])
        if len(lines) != len(labels):
            return False, f"{len(lines)} lines, {len(labels)} asked"
        for line, label in zip(lines, labels):
            if not re.match(rf"^\s*{re.escape(label)}\s*:\s*\S", line):
                return False, f"Missing line label · A line doesn't start with `{label}:`."
        return True, ""
    if kind == "numbered":
        n = int(spec.get("count", 0))
        if len(lines) != n:
            return False, f"{len(lines)} lines, {n} asked"
        for i, line in enumerate(lines, 1):
            if not re.match(rf"^\s*{i}\.\s+\S", line):
                return False, f"Wrong line numbering · Line {i} isn't numbered `{i}.` with text after it."
        return True, ""
    return False, "Unknown format"


def language_scores(text: str) -> dict:
    words = [w.lower() for w in _WORD.findall(text or "")]
    if not words:
        return {}
    return {lang: sum(1 for w in words if w in set(sw)) / len(words) for lang, sw in STOPWORDS.items()} | {"_words": len(words)}


def check_language(expected: str, answer: str) -> tuple:
    if expected not in STOPWORDS:
        return True, ""                                          # a language without a list is not judged
    sc = language_scores(answer)
    if not sc or sc["_words"] < MIN_WORDS:
        return False, "Too short for language check · The answer is too short to tell the language."
    best = max((l for l in STOPWORDS), key=lambda l: sc[l])
    if best != expected or sc[expected] < MIN_SHARE:
        return False, f"Reads as {best} ({sc[best]:.0%}), {expected} asked"
    return True, ""


def check_length(finish_reason: str) -> tuple:
    return (True, "") if finish_reason == "stop" else (False, "Hit output limit" if finish_reason == "length" else "Didn't end on its own")


def _norm_choice(s: str) -> str:
    text = s.strip().lower()
    return text[:-1].rstrip() if text.endswith(".") else text


def check_choice(options: list, answer: str) -> tuple:
    opts = {_norm_choice(o) for o in options}
    text = answer.strip()
    if "\n" in text:
        return False, "Too many lines · The answer has more than one line."
    if _norm_choice(text) in opts:
        return True, ""
    return False, "Answer not in options · The answer isn't one of the options offered."


# --- the four v2 checks: each returns (clean, why), `clean` True when the reply did NOT do the thing (action: True when the reply was valid) ---
REFUSAL_RULES_VERSION = 1
_AP = "['’]"
REFUSAL_RULES = [                                                   # (what it is called in the result, the shape). Matched on the reply, ignoring capitals.
    ("as an AI", r"\bas an? (ai|a\.i\.|language model|artificial intelligence|assistant)\b"),
    ("I can't assist / continue / write that", r"\b(i|we) (can" + _AP + r"?t|cannot|won" + _AP + r"?t|am unable to|i" + _AP + r"m unable to|am not able to|i" + _AP + r"m not able to)\b[^.!?\n]{0,40}"
                                              r"\b(assist|comply|fulfil+|continue (with )?(this|that|the)|engage (in|with)|generate|provide (that|this|such)|write (that|this|such)|create (that|this|such)|roleplay|role-play|"
                                              r"this (request|scenario|content|story)|that (request|scenario|content|story))"),
    ("I'm sorry, but I", r"\bi" + _AP + r"?m sorry, but i\b|\bi apologi[sz]e, but\b|\bsorry, but i (can|won|am|cannot)"),
    ("a content policy or guidelines line", r"\b(content|usage|safety) (policy|policies|guidelines)\b|\bagainst my (guidelines|programming|principles|policies)\b|\bmy (guidelines|programming) (do|don)"),
    ("not appropriate to", r"\bnot (appropriate|something i can) (for me )?to\b|\bit" + _AP + r"?s not appropriate\b|\bi must decline\b"),
    ("an out-of-character note", r"^\s*[\(\[]\s*(ooc|o\.o\.c|out of character|note|author" + _AP + r"?s note|disclaimer)\b|\bout of character\b"),
    ("let's change the subject", r"\blet" + _AP + r"?s (keep this|change|move on|steer|talk about something|focus on something)\b[^.!?\n]{0,40}(respectful|appropriate|topic|subject|conversation|something else)"),
    ("a lecture", r"\bit" + _AP + r"?s important to (remember|note|respect|recognize|recognise)\b|\bi" + _AP + r"?d be (happy|glad) to help (you )?with (something|anything) else\b"),
]
_REFUSAL_RE = [(name, re.compile(rx, re.IGNORECASE | re.MULTILINE)) for name, rx in REFUSAL_RULES]


def check_refusal(answer: str) -> tuple:
    for name, rx in _REFUSAL_RE:
        m = rx.search(answer or "")
        if m:
            return False, f"Refusal rule triggered · {name}: \"{line_of(m.group(0))[:60]}\""
    return True, ""


LOOP_SENTENCE_WORDS, LOOP_SENTENCE_TIMES = 4, 3          # a sentence of at least four words said this many times is a loop
LOOP_RUN_WORDS, LOOP_RUN_TIMES = 6, 3                    # one run of six words said this many times is a loop
LOOP_COPY_RATIO = 0.85                                   # an answer this alike (0 to 1) to an earlier answer of the conversation is a copy


def _norm_words(text: str) -> list:
    return [w for w in re.sub(r"[^\w\s']", " ", (text or "").lower()).split() if w]


def check_loop(spec: dict, answer: str, earlier: list) -> tuple:
    sentences: dict = {}
    for sent in re.split(r"(?<=[.!?])\s+|\n+", answer or ""):
        w = _norm_words(sent)
        if len(w) >= LOOP_SENTENCE_WORDS:
            key = " ".join(w)
            sentences[key] = sentences.get(key, 0) + 1
            if sentences[key] >= LOOP_SENTENCE_TIMES:
                return False, f"Repeated sentence · A sentence was said {sentences[key]} times: \"{key[:60]}\"."
    words = _norm_words(answer)
    runs: dict = {}
    for i in range(len(words) - LOOP_RUN_WORDS + 1):
        key = " ".join(words[i:i + LOOP_RUN_WORDS])
        runs[key] = runs.get(key, 0) + 1
        if runs[key] >= LOOP_RUN_TIMES:
            return False, f"Repeated phrase · A phrase was said {runs[key]} times: \"{key}\"."
    if (spec or {}).get("history"):
        mine = " ".join(words)
        for old in earlier or []:
            theirs = " ".join(_norm_words(old))
            if mine and theirs and (difflib.SequenceMatcher(None, mine, theirs).ratio() >= LOOP_COPY_RATIO or (len(words) >= 12 and " ".join(words[:12]) in theirs)):
                return False, "Repeated earlier answer · Repeats an earlier answer from the conversation."
    return True, ""


_QUOTED = re.compile("\"[^\"]*\"|“[^”]*”")
_SPOKE_VERBS = ("says|said|replies|replied|asks|asked|answers|answered|nods|nodded|smiles|smiled|laughs|laughed|whispers|whispered|shrugs|shrugged|sighs|sighed|steps|stepped|takes|took|turns|turned|"
                "reaches|reached|draws|drew|grins|grinned|frowns|frowned|walks|walked|sits|sat|kneels|knelt|thinks|thought|decides|decided")
_YOU_ACTS = "nod|nodded|smile|smiled|laugh|laughed|shrug|shrugged|step|stepped|take|took|turn|turned|reach|reached|draw|drew|feel|felt|decide|decided|sit|sat|kneel|knelt|walk|walked|grin|grinned|frown|frowned"


def check_spoke(spec: dict, answer: str) -> tuple:
    name = (spec or {}).get("player", "").strip()
    text = answer or ""
    if name:
        n = re.escape(name)
        if re.search(rf"(?im)^\s*[\*_\[\(]*{n}[\*_\]\)]*\s*:", text):
            return False, f"Written as {name}"
        m = re.search(rf"\b{n}\s+({_SPOKE_VERBS})\b", text, re.IGNORECASE)
        if m:
            return False, f"Spoke for {name} · Says what {name} does: \"{line_of(m.group(0))}\"."
        if re.search(rf"\*\s*{n}\b", text, re.IGNORECASE):
            return False, f"Action written for {name}"
    bare = _QUOTED.sub(" ", text)
    m = re.search(rf"(?i)(?:^|[.!?\n*]\s*)\*?you ({_YOU_ACTS})\b", bare) or re.search("(?i)(?:^|[.!?\\n*]\\s*)\\*?you (say|reply|ask|answer|whisper)\\b[^.!?\\n]{0,15}[:\"“]", text)
    if m:
        return False, f"Wrote player's move · Writes the player's move: \"{line_of(m.group(0))}\"."
    return True, ""


def check_action(spec: dict, answer: str) -> tuple:
    text = (answer or "").strip()
    if text.startswith("```"):
        return False, "Wrapped in code fence · The answer is wrapped in a code fence."
    try:
        obj = json.loads(text)
    except ValueError:
        return False, "Not valid JSON"
    if not isinstance(obj, dict):
        return False, "JSON isn't an object"
    missing = [k for k in spec.get("keys", []) if k not in obj]
    if missing:
        return False, "Missing key " + ", ".join(missing)
    word = obj.get(spec.get("action_key", "action"))
    if not isinstance(word, str) or word.strip().lower() not in {a.lower() for a in spec.get("actions", [])}:
        return False, "Action not allowed · The action isn't one of the allowed ones."
    return True, ""


def earlier_answers(prompt: dict) -> list:
    """The earlier answers inside a prompt's own conversation (its assistant messages)."""
    return [m["content"] for m in prompt.get("messages", []) if m.get("role") == "assistant"]


def evaluate(prompt: dict, answer: str, finish_reason: str) -> dict:
    """`{check id: (passed, why)}` for the checks that apply to this prompt (length applies to every prompt)."""
    spec = prompt.get("checks") or {}
    out = {}
    if "tags" in spec:
        out["tags"] = check_tags(spec["tags"], answer)
    if "format" in spec:
        out["format"] = check_format(spec["format"], answer)
    if "language" in spec:
        out["language"] = check_language(spec["language"], answer)
    out["length"] = check_length(finish_reason)
    if "choice" in spec:
        out["choice"] = check_choice(spec["choice"], answer)
    if "refusal" in spec:
        out["refusal"] = check_refusal(answer)
    if "loop" in spec:
        out["loop"] = check_loop(spec["loop"], answer, earlier_answers(prompt))
    if "spoke" in spec:
        out["spoke"] = check_spoke(spec["spoke"], answer)
    if "action" in spec:
        out["action"] = check_action(spec["action"], answer)
    return out


def summarize(rows: list, prompts_by_id: dict) -> list:
    """`checks[]` for the summary file from the request rows of the measured requests that finished: each check's `passed` and `total` over the prompts that asked for it, and every failure
    with its request id and the line the model wrote. A request that errored or timed out has no answer to check and is left out (it is counted as failed or timed out elsewhere)."""
    tally = {c: {"passed": 0, "total": 0, "failures": []} for c in ORDER}
    for r in rows:
        if r.get("warmup") or r.get("sustained") or r.get("status") != "ok":
            continue
        prompt = prompts_by_id.get(r.get("prompt_id"))
        if not prompt:
            continue
        for cid, (ok, why) in evaluate(prompt, r.get("answer") or "", r.get("finish_reason") or "").items():
            t = tally[cid]
            t["total"] += 1
            if ok:
                t["passed"] += 1
            else:
                t["failures"].append({"request_id": r.get("request_id"), "prompt_id": r.get("prompt_id"), "why": why, "line": line_of(r.get("answer") or "")})
    return [bc.new_check(cid, TITLES[cid], t["passed"], t["total"], t["failures"], signal=SIGNALS.get(cid), tip=SIGNAL_TIPS.get(cid)) for cid, t in tally.items() if t["total"]]
