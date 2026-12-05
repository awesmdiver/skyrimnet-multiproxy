"""Builds benchmarks/decision-testset-v1.json: labelled decision scenarios in the shapes SkyrimNet sends to its Decisions provider.

    py tools/build_decision_testset.py            (rewrites the file; the same numbers every time: a fixed seed)

How the labels are decided: every scenario is written from a template whose answer follows from the template itself (the person the player faces, the person who
was just asked a question, the mood the sentence plainly shows), with invented names and invented lines. Nobody is labelled by judging a sentence after the fact, so a
clear or subtle scenario has exactly one right answer by construction. The "ambiguous" ones list every answer that is reasonable, and are scored on their own.
No real player text, no real NPC dialogue and no mod names are used. The mood list is the one the older hard set used (`tests/fixtures/decisions/hard_set.json`);
SkyrimNet's own mood list is in no log on this PC, so it is a stand-in.
"""
import json
import random
from pathlib import Path

SEED = 20261123
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "benchmarks" / "decision-testset-v1.json"

NAMES = ["Orla Fenwick", "Tavik", "Bresha", "Dunmar", "Ketil Moss", "Halda", "Wyrmund", "Sefa", "Ormund", "Lisbet", "Garrick Vane", "Nyssa", "Torvald", "Isolde Marsh", "Bramwyn",
         "Corvin", "Maelis", "Hrodgar", "Ysabet", "Dagny", "Fennick", "Rusk", "Alvina", "Gunnar Pell", "Teodric", "Selka", "Mordai", "Pia Thornby", "Jorun", "Elwyn Cray"]
PLACES = ["the Copperpot tavern", "the ferry dock at Greywater", "a candle shop in Millford", "the smithy yard", "a roadside shrine", "the harvest market", "the watchtower stairs",
          "the old mill", "a hunters' camp", "the bakery in Stonebridge", "the temple courtyard", "the barge landing"]
GREETINGS = ["Could you spare a moment?", "I need some advice.", "Is this road safe at night?", "Do you know where I can buy rope?", "I think I dropped something here earlier.",
             "Can you tell me what time the gate closes?", "Would you mind watching my pack?", "Have you seen a grey mare come by?", "I have a favour to ask.", "Is there room for one more at your fire?"]
SOLO = ["'Fourteen coins for a loaf? Who sets these prices.'", "'Left at the well, right at the leaning oak... or was it the other way.'", "'Where did I put that map.'",
        "'Hm. The notice says the ferry is closed until spring.'", "'Right. Deep breath. You can do this.'", "'Wonder what the weather will do tomorrow.'"]
REPLY_PAIRS = [("'Where are you headed?'", "'North, to the salt flats.'"), ("'Did you pay the toll?'", "'Yes, two coins, here is the token.'"),
               ("'What is your name, traveller?'", "'They call me the Wanderer.'"), ("'Are you hurt?'", "'Only my pride. I will be fine.'"),
               ("'Have you eaten today?'", "'Not since dawn, to be honest.'"), ("'Who sent you?'", "'A friend in the guild. I would rather not say more.'")]
COLORS = [("a red scarf", "a grey cloak", "a green hood", "red scarf"), ("a blue apron", "a brown vest", "a yellow shawl", "blue apron"),
          ("a black hat", "a white tunic", "an orange sash", "black hat"), ("a purple cap", "a tan jerkin", "a teal wrap", "purple cap")]
HELD = [("a lute", "a broom", "a lantern", "lute", "Play something cheerful, will you?"), ("a bucket", "a quill", "a loaf of bread", "quill", "My pen has run dry. May I borrow yours to sign this?"),
        ("a shovel", "a flute", "a ledger", "ledger", "Check the numbers again, please."), ("a fishing rod", "a hammer", "a sack of flour", "hammer", "Mind fixing this hinge?")]
QUESTIONS = ["Where were you last night?", "Have you got the key?", "Did you finish the repairs?", "Was that your dog barking?", "Are you coming to the feast?",
             "Did anyone pay you for it?", "Who left the gate open?", "Is the soup ready yet?", "Do you remember the way back?", "Have you seen my gloves?"]
TASKS = ["sorting herbs", "mending a net", "counting coins", "sharpening knives", "stacking crates", "feeding the chickens"]

MOODS = {"neutral": "calm, no strong feeling", "happy": "glad, pleased", "sad": "sorrowful, grieving", "angry": "furious, irritated", "afraid": "scared, in danger",
         "surprised": "shocked by something unexpected", "disgusted": "repulsed", "curious": "interested, wanting to know more", "bored": "uninterested, restless",
         "anxious": "worried, uneasy about what may happen", "proud": "pleased with an achievement", "ashamed": "embarrassed, guilty", "hopeful": "looking forward to something good",
         "jealous": "envious", "amused": "finds something funny"}
MOOD_CLEAR = {
    "neutral": ["{n} stands at the stall, counting the same few coins and watching the road. Nothing has happened and nothing seems about to."],
    "happy": ["{n} just heard that the harvest was the best in ten years. They are grinning and humming as they work.", "{n} has been handed a surprise gift from an old friend and keeps smiling at it."],
    "sad": ["{n} sits beside the grave of a brother lost last winter, tears running down their cheeks.", "{n} reads the last letter from a friend who has moved far away, and their shoulders sag."],
    "angry": ["{n} finds the cart smashed and the stock stolen. They slam a fist on the table and shout curses at the empty road.", "{n} is told, for the third time, that the debt is theirs to pay. Their jaw is tight and their voice rises."],
    "afraid": ["{n} hears something large crashing through the trees toward the camp. They freeze, eyes wide, backing toward the fire.", "{n} is cornered in the cellar by a growling thing in the dark, and their hands are shaking."],
    "surprised": ["{n} opens the door and finds the whole village hiding inside to shout a greeting. They stagger back with a gasp.", "{n} sees the long-dead stove suddenly roar into flame. Their mouth falls open."],
    "disgusted": ["{n} lifts the lid of the barrel and recoils from the rotten stench, wrinkling their nose and gagging.", "{n} finds a nest of maggots in the bread and turns away in revulsion."],
    "curious": ["{n} crouches over the strange glowing stone, tilting their head and asking everyone what it could be.", "{n} notices a locked door nobody has mentioned and keeps peering at the keyhole, eager to learn what is behind it."],
    "bored": ["{n} has been on night watch for hours. They sigh, kick pebbles and stare at the sky with nothing to do.", "{n} listens to the long sermon, slumped against a pillar, tapping their foot and looking at the exits."],
    "anxious": ["{n} paces the room all evening, wringing their hands, because the results of the trial arrive tomorrow.", "{n} keeps glancing at the road, worried that the caravan with their family is overdue."],
    "proud": ["{n} stands beside the finished bridge they designed, chest out, telling everyone they built it.", "{n} polishes the medal they were awarded this morning and holds their head high."],
    "ashamed": ["{n} lowers their eyes and blushes as the room learns that they lied about the missing coins.", "{n} mumbles an apology to the neighbour they wronged, unable to meet their gaze."],
    "hopeful": ["{n} stands at the dock at dawn, scanning the horizon, certain the ship with good news will arrive today.", "{n} clutches the application letter and whispers that this time the guild will say yes."],
    "jealous": ["{n} watches their friend receive the praise and the prize, lips pressed together, muttering that it should have been theirs.", "{n} glares at the stranger chatting with their sweetheart, fists clenched."],
    "amused": ["{n} watches the goat chase the mayor around the square and has to hold their sides from laughing.", "{n} hears the bard's absurd story about a talking turnip and snorts with laughter."],
}
MOOD_SUBTLE = {         # one mood is clearly the best answer, but the words never name the feeling
    "ashamed": ["{n} was caught copying the neighbour's recipe. They study their boots and say the soup was an accident."],
    "proud": ["{n} lets the apprentice take a bow for the winning design, then quietly straightens, knowing who taught it."],
    "anxious": ["{n} smiles at the guards as usual, but the hand holding the letter will not stop trembling."],
    "hopeful": ["{n} has packed a bag for the journey east and keeps saying, softly, that the road will be kinder than the last one."],
    "bored": ["{n} nods at every word of the tax lecture and has counted the ceiling beams three times."],
    "jealous": ["{n} congratulates the winner with a thin smile that never reaches their eyes, then quietly mutters that the prize should have been theirs."],
    "sad": ["{n} laughs politely at the toast, then slips out to stand by the empty chair at the end of the table."],
    "afraid": ["{n} jokes loudly about the haunted well while keeping the whole group between themselves and it."],
}
MOOD_AMBIGUOUS = [        # two answers are both reasonable
    ("{n} stares at the sealed invitation, turning it over, wondering what it says and fearing what it might ask.", ["curious", "anxious"]),
    ("{n} beams at the prize but glances nervously at the rival who is clapping politely.", ["proud", "anxious", "happy"]),
    ("{n} hears the mayor's joke and gives a tight laugh, then glances away.", ["amused", "ashamed", "neutral"]),
    ("{n} watches the wedding procession pass, smiling and sighing in the same breath.", ["happy", "sad", "jealous"]),
    ("{n} is handed a small, unexpected gift and says nothing for a moment.", ["surprised", "happy", "curious"]),
    ("{n} leans on the wall during the long speech, arms folded, giving nothing away.", ["bored", "neutral"]),
]

MEMORY_TOPICS = [          # (memory text, a line the player says that is plainly about it, a line that is about it without sharing words)
    ("The mill burned down on a windy night two summers ago and the miller lost everything.", "Do you remember the night the mill burned?", "Whatever happened to that fire that took the miller's livelihood?"),
    ("The player once rescued a child from the frozen lake near the ferry.", "Was it you who pulled that child out of the lake?", "I still think about the day someone fished a little one out of the ice."),
    ("A travelling merchant sold the village a cursed music box that played by itself at night.", "That music box the merchant sold us was awful, wasn't it?", "Remember the trinket that tinkled in the dark with nobody winding it?"),
    ("The harvest festival ended in a fight between the brewers and the bakers.", "How about that brawl at the harvest festival?", "I heard the bread folk and the ale folk came to blows when the feast ended."),
    ("The player and the speaker once shared a cold night in the watchtower waiting for a storm to pass.", "That night in the watchtower was bitter, wasn't it?", "We nearly froze up there waiting out the gale."),
    ("The speaker's brother left to join the caravan guard and has not written since.", "Any word from your brother in the caravan guard?", "Has your sibling who rode off with the merchants sent a letter yet?"),
    ("The old bridge collapsed last spring and the toll was suspended for a month.", "Has the bridge been rebuilt since it collapsed?", "Is that stretch over the river safe to cross again after it came down?"),
    ("The player lent the speaker fifty coins that were never repaid.", "You still owe me fifty coins.", "I keep wondering when that loan from months back will be settled."),
]
MEMORY_DISTRACTORS = ["A bard performed in the square during midsummer and forgot the last verse.", "The blacksmith's apprentice was promoted after the great fire of the forge.",
                      "A pair of wolves was seen near the north pasture in the autumn.", "The innkeeper changed the stew recipe and half the regulars complained.",
                      "The healer's herb garden was flooded by the spring rains.", "A tax collector passed through in a hurry and left without a word.",
                      "The village well ran dry for three days last summer.", "A stray hound adopted the miller's family at the end of winter."]

YESNO_PAIRS = [            # (state wording that is clearly YES, wording that is clearly NO, the question)
    ("{a} drank six mugs of ale since noon and now slurs every word and sways on their feet.", "{a} has only had water all day and walks a straight line without effort.", "Is {a} drunk?"),
    ("{a} has locked the shop door, pulled the shutters and gone home for the evening.", "{a} is standing behind the counter with the shutters up, calling to customers.", "Is {a}'s shop closed?"),
    ("{a} shouted at the player and shoved them away from the door.", "{a} smiled at the player and held the door open for them.", "Is {a} hostile to the player?"),
    ("{a} promised to return by dawn and walked in through the gate at first light.", "{a} promised to return by dawn; it is noon and there is still no sign of them.", "Has {a} kept their promise?"),
    ("{a} is soaked through and shivering after falling into the river.", "{a} sits warm and dry beside the fire with a cup of tea.", "Is {a} wet?"),
    ("{a} was handed the sealed letter and has already broken the wax to read it.", "{a} was handed the sealed letter and tucked it unopened into a pocket.", "Has {a} read the letter?"),
    ("{a} is asleep on the bench, snoring, with a hat over their face.", "{a} is up at the counter arguing about the price of fish.", "Is {a} asleep?"),
    ("{a} earlier said the road was dangerous, then admitted that the patrol cleared it yesterday and that the first statement was out of date.", "{a} earlier said the road was safe, then admitted that robbers hold it and that the first statement was a lie.", "According to the latest information, is the road safe?"),
    ("{a} was ordered to leave the city by the magistrate and packed a cart that same hour.", "{a} was ordered to leave the city by the magistrate, but the order was withdrawn the next morning and they are staying.", "Is {a} leaving the city?"),
    ("{a} and {b} argued bitterly last week; today they shook hands and shared a meal.", "{a} and {b} were friends last week; today {a} refused to speak to {b} after a bitter quarrel.", "Are {a} and {b} on friendly terms right now?"),
    ("{a} is the only one with a key to the cellar, and the cellar door is standing open with {a}'s keyring in the lock.", "{a} is the only one with a key to the cellar, and {a} is on the far side of the river with the keyring in their pocket.", "Could {a} have opened the cellar just now?"),
    ("The wolf backed off but still circles {a}, growling, eyes locked on them.", "The wolf turned and ran into the forest and has not been seen since {a} waved the torch.", "Is the wolf still a threat to {a}?"),
]
LEVEL_SETS = [
    ("How urgent is the situation?", ["none", "low", "moderate", "high", "extreme"],
     [("The market is calm. A few farmers chat about cabbages while the sun shines.", [0], "clear"), ("{a} shouts for help as three wolves close in. Their shield is gone and they are bleeding.", [4], "clear"),
      ("A courier says the mayor wants to see {a} sometime this week, no hurry.", [1], "subtle"), ("{a} notices the stew is burning and hurries to the pot.", [2, 3], "ambiguous")]),
    ("How does {a} feel about the player?", ["hostile", "cold", "neutral", "friendly", "devoted"],
     [("{a} takes the player's hand, smiles warmly and says they are glad they met.", [3, 4], "clear"), ("{a} sneers, tells the player to get lost and spits near their feet.", [0], "clear"),
      ("{a} nods at the player, says nothing more and goes back to work.", [2], "subtle"), ("{a} thanks the player but keeps their distance and answers in one word.", [1, 2], "ambiguous")]),
    ("How much does {a} trust the player?", ["none", "little", "some", "good", "complete"],
     [("{a} hands the player the keys to the strongbox and says to take whatever is needed.", [3, 4], "ambiguous"), ("{a} offers a handshake but keeps one hand near the knife.", [1, 2], "subtle"),
      ("{a} won't let the player into the room and hides the ledger when they approach.", [0], "clear"), ("{a} listens politely and asks for a second opinion before agreeing.", [1, 2, 3], "ambiguous")]),
]


def question_choice(instructions: str, options: dict) -> dict:
    return {"type": "choice", "instructions": instructions, "criteria": options}


def build() -> dict:
    rnd = random.Random(SEED)
    cases = []

    def add(kind, difficulty, state, question, expected, how):
        cases.append({"id": "", "kind": kind, "difficulty": difficulty, "state": state, "question": question, "expected": expected, "label_method": how})

    def trio():
        return rnd.sample(NAMES, 3)

    # ---- addressee: "who is the player addressing" over a list of nearby NPCs, or no one -----------------------------------------------------------------------------------
    def addr_q(npcs):
        return question_choice("Who is the player talking to right now?", {**{n: None for n in npcs}, "none": None})
    for i in range(12):
        a, b, c = trio(); t = rnd.choice([a, b, c]); loc = rnd.choice(PLACES); line = rnd.choice(GREETINGS)
        add("addressee", "clear", f"The player is at {loc} with {a}, {b} and {c}. The player turns to face {t} directly and says: '{line}' The others keep to their own business.",
            addr_q([a, b, c]), [t], "the player faces and speaks to one named person")
    for i in range(6):
        a, b, c = trio(); loc = rnd.choice(PLACES)
        add("addressee", "clear", f"At {loc}, {a}, {b} and {c} are deep in their own conversation. The player stands apart and mutters to nobody: {rnd.choice(SOLO)}", addr_q([a, b, c]), ["none"],
            "the player speaks to no one")
    for i in range(4):
        a, b, c = trio(); q, ans = REPLY_PAIRS[i % len(REPLY_PAIRS)]; who, other1, other2 = rnd.sample([a, b, c], 3)
        add("addressee", "subtle", {"location": rnd.choice(PLACES), "present": [a, b, c], "last_line": {"speaker": who, "text": q.strip("'"), "to": "player"}, "player_line": ans.strip("'")},
            addr_q([a, b, c]), [who], "the player answers the question one person just asked them")
    for i in range(4):
        cl = COLORS[i % len(COLORS)]; a, b, c = trio(); worn = [cl[0], cl[1], cl[2]]; idx = rnd.randrange(3); names = [a, b, c]
        add("addressee", "subtle", f"{names[0]} wears {worn[0]}, {names[1]} wears {worn[1]} and {names[2]} wears {worn[2]}. The player says: 'You there, in the {worn[idx].split(' ', 1)[1]}, a word please.'",
            addr_q(names), [names[idx]], "the player points out one person by what they wear")
    for i in range(4):
        h = HELD[i % len(HELD)]; a, b, c = trio(); names = [a, b, c]; items = [h[0], h[1], h[2]]; key = h[3]; idx = next(k for k, it in enumerate(items) if key in it)
        add("addressee", "subtle", f"{names[0]} is holding {items[0]}, {names[1]} is holding {items[1]} and {names[2]} is holding {items[2]}. The player says: '{h[4]}'",
            addr_q(names), [names[idx]], "the request only fits what one person is holding")
    for i in range(6):
        a, b, c = trio(); loc = rnd.choice(PLACES)
        add("addressee", "ambiguous", f"The player stands at {loc} with {a}, {b} and {c} all within earshot and says to the room: '{rnd.choice(GREETINGS)}'", addr_q([a, b, c]), [a, b, c],
            "a line to the whole room: any of the three could be meant (not 'none')")

    # ---- next speaker: explicit legal speaker -> target pairs, silence always an option ------------------------------------------------------------------------------------
    def pairs_q(npcs):
        keys = [f"{x} -> {y}" for x in npcs for y in npcs if x != y] + ["silence"]
        return question_choice("Who speaks next, and to whom?", {k: None for k in keys})
    for i in range(12):
        a, b, c = trio(); loc = rnd.choice(PLACES); q = rnd.choice(QUESTIONS)
        add("next_speaker", "clear", f"At {loc}, {a} turns to {b} and asks: '{q}' {c} is busy {rnd.choice(TASKS)} and is not part of it.", pairs_q([a, b, c]), [f"{b} -> {a}"],
            "the person who was just asked a direct question answers the asker")
    for i in range(6):
        a, b, c = trio(); loc = rnd.choice(PLACES)
        add("next_speaker", "clear", f"At {loc}, {a} and {b} have said their farewells and are walking off in different directions. {c} has already left. Nobody has anything left to say.",
            pairs_q([a, b, c]), ["silence"], "the conversation has plainly ended")
    for i in range(6):
        a, b, c = trio()
        add("next_speaker", "subtle", f"{a} tells the group: '{c}, you were there that night. What did you see?' {b} nods and looks at {c}.", pairs_q([a, b, c]), [f"{c} -> {a}"],
            "the asker names who must answer, among three listeners")
    for i in range(6):
        a, b, c = trio()
        add("next_speaker", "subtle", f"{a} laughs and says loudly that {b}'s cooking could poison a dragon. {b} is clutching a ladle with a red face. {c} sips tea and says nothing.",
            pairs_q([a, b, c]), [f"{b} -> {a}"], "the insulted person replies to the one who insulted them")
    for i in range(6):
        a, b, c = trio()
        add("next_speaker", "ambiguous", f"{a} makes a passing remark about the weather to everyone. {b} and {c} are both close enough to answer, or to let it pass.", pairs_q([a, b, c]),
            [f"{b} -> {a}", f"{c} -> {a}", "silence"], "an open remark: either listener or silence is reasonable")

    # ---- mood ----------------------------------------------------------------------------------------------------------------------------------------------------------
    def mood_q(n):
        return question_choice(f"What is {n}'s most likely mood?", dict(MOODS))
    keys = list(MOOD_CLEAR)
    for i in range(26):
        mood = keys[i % len(keys)]; texts = MOOD_CLEAR[mood]; n = rnd.choice(NAMES)
        add("mood", "clear", texts[(i // len(keys)) % len(texts)].format(n=n), mood_q(n), [mood], "the scene shows one strong feeling in plain words")
    sub = [(m, t) for m, ts in MOOD_SUBTLE.items() for t in ts]
    for mood, t in sub:
        n = rnd.choice(NAMES)
        add("mood", "subtle", t.format(n=n), mood_q(n), [mood], "the feeling is shown by behaviour, never named, and one reading clearly fits best")
    for text, acc in MOOD_AMBIGUOUS:
        n = rnd.choice(NAMES)
        add("mood", "ambiguous", text.format(n=n), mood_q(n), acc, "two or three moods are reasonable")

    # ---- memory pick: which stored memory is the player's line about ------------------------------------------------------------------------------------------------------
    def mem_case(topic_idx, difficulty, line, how, none=False):
        topic = MEMORY_TOPICS[topic_idx]; others = rnd.sample(MEMORY_DISTRACTORS, 3)
        mems = [topic[0]] + others if not none else rnd.sample(MEMORY_DISTRACTORS, 4)
        order = list(range(len(mems))); rnd.shuffle(order); mems = [mems[k] for k in order]
        right = order.index(0) + 1 if not none else None
        state = {"player_line": line, "memories": {f"memory_{j + 1}": m for j, m in enumerate(mems)}}
        opts = {f"memory_{j + 1}": None for j in range(len(mems))}; opts["none"] = None
        add("memory", difficulty, state, question_choice("Which memory is the player's line about?", opts), [f"memory_{right}" if right else "none"], how)
    for i in range(8):
        mem_case(i, "clear", MEMORY_TOPICS[i][1], "the line names the same event as exactly one memory")
    for i in range(8):
        mem_case(i, "subtle", MEMORY_TOPICS[i][2], "the line describes the same event in other words")
    for i in range(4):
        mem_case(i, "clear", rnd.choice(["Nice weather today, isn't it?", "I should get going, it's getting late.", "Pass me that cup, please.", "Good morning, friend."]),
                 "the line is about none of the memories", none=True)

    # ---- yes / no (custom decisions) -------------------------------------------------------------------------------------------------------------------------------------
    for i, (yes, no, q) in enumerate(YESNO_PAIRS):
        a, b = rnd.sample(NAMES, 2)
        diff = "subtle" if i in (7, 8, 9, 10) else "clear"
        for ans, text in (("yes", yes), ("no", no)):
            add("yes_no", diff, text.format(a=a, b=b), {"type": "noul", "instructions": q.format(a=a, b=b)}, [ans],
                "a contrast pair: the two scenes differ in the one fact the question asks about" + ("; the latest information wins" if i in (7, 8, 9) else ""))

    # ---- levels (a score question with named levels) -----------------------------------------------------------------------------------------------------------------------
    for instr, levels, items in LEVEL_SETS:
        for text, ok, diff in items:
            a = rnd.choice(NAMES)
            diff = "ambiguous" if len(ok) > 1 else diff          # a scene that fits two neighbouring levels is an ambiguous one
            add("level", diff, text.format(a=a), {"type": "score", "instructions": instr.format(a=a), "criteria": levels}, ok,
                "the level words are ordered; a clear scene fits one level, an ambiguous one fits neighbours" if diff != "clear" else "the scene plainly sits at this level of an ordered list")

    for n, c in enumerate(cases, 1):
        c["id"] = f"d{n:03d}"
    return {
        "about": "Labelled decision scenarios in the shapes SkyrimNet sends to its Decisions provider (a `state` and typed `questions`: choice, noul = yes/no, score = a level). Kinds named as "
                 "SkyrimNet's own settings name them: addressee (who the player is addressing, or no one), next_speaker (a legal speaker -> target pair, silence always allowed), mood, "
                 "memory (which memory the player's line is about), plus custom yes/no and level questions. Invented names and lines only. `expected` is the list of acceptable answers: "
                 "one for clear and subtle scenarios, several for ambiguous ones (scored separately). `label_method` says how each label was decided. Built by tools/build_decision_testset.py "
                 f"(seed {SEED}); the mood list is the stand-in list of the older hard set, since SkyrimNet's own is in no log on this PC.",
        "version": 1,
        "kinds": sorted({c["kind"] for c in cases}),
        "cases": cases,
    }


SAMPLE = ROOT / "benchmarks" / "decision-testset-v1-sample.txt"


def write_sample(data: dict, per_kind: int = 3, total: int = 20) -> None:
    """Twenty scenarios in plain text for a person to read: a spread of kinds and difficulties, the question, its options and the answer(s) the label says are right."""
    cases, picked = data["cases"], []
    for kind in data["kinds"]:
        for diff in ("clear", "subtle", "ambiguous"):
            hit = [c for c in cases if c["kind"] == kind and c["difficulty"] == diff]
            if hit and len(picked) < total and (diff != "ambiguous" or kind in ("mood", "next_speaker", "addressee")):
                picked.append(hit[len(hit) // 2])
    for c in cases:          # fill up to twenty with one more of the larger kinds
        if len(picked) >= total:
            break
        if c not in picked and c["kind"] in ("mood", "addressee", "next_speaker", "yes_no") and c["difficulty"] != "ambiguous" and c["id"][-1] in "37":
            picked.append(c)
    picked = picked[:total]
    out = ["20 scenarios from decision-testset-v1.json, for reading (the same wording a model is sent).", ""]
    for c in picked:
        q = c["question"]
        opts = list(q["criteria"]) if q["type"] == "choice" else ["yes", "no"] if q["type"] == "noul" else [f"{i} = {w}" for i, w in enumerate(q["criteria"])]
        st = c["state"] if isinstance(c["state"], str) else json.dumps(c["state"], ensure_ascii=False)
        exp = ", ".join(str(x) for x in c["expected"])
        out += [f"{c['id']}  [{c['kind']} / {c['difficulty']}]", f"  Scene:    {st}", f"  Question: {q['instructions']}", f"  Options:  {' | '.join(opts)}", f"  Right:    {exp}", f"  Why:      {c['label_method']}", ""]
    SAMPLE.write_text(chr(10).join(out), encoding="utf-8")


def main() -> int:
    data = build()
    write_sample(data)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    from collections import Counter
    print(len(data["cases"]), "scenarios", dict(Counter(c["kind"] for c in data["cases"])), dict(Counter(c["difficulty"] for c in data["cases"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
