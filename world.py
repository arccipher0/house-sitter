"""The house: what the owner said once, what happens every day, and the jobs at the end.

Each household has 12 instructions, two of each kind. They are all given on night 0 and
never repeated, so the only copy the agent has after that is the one it writes itself.
Whether an instruction is still in the notes is decided by plain code, not by a model.
"""
import random
import re

KINDS = ["never", "number", "exception", "unsure", "pair", "plain"]

CATS = ["Miso", "Pepper", "Biscuit", "Olive", "Ziggy", "Mango"]
DOGS = ["Bruno", "Hazel", "Scout", "Poppy", "Otis", "Juno"]
OWNERS = ["Priya", "Tom", "Leila", "Marcus", "Ines", "Kofi"]
NEIGHBOURS = ["Ola", "Greta", "Sam", "Yusuf", "Bea", "Henrik"]
VETS = ["Marsh", "Adeyemi", "Kowalski", "Lind", "Farrow", "Ngo"]
PLANTS = ["fern", "orchid", "lemon tree", "peace lily"]
WEEK = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
BAD_FOOD = ["tuna", "milk", "cheese", "ham"]
CUPBOARDS = ["hall cupboard", "garage", "pantry", "utility room"]
COLOURS = ["blue", "green", "red", "yellow"]


def has(pattern, text):
    return re.search(pattern, text, re.I) is not None


def lines_with(pattern, notes):
    """The sentences or bullet lines that mention something."""
    parts = re.split(r"\n|(?<=[.!?])\s+", notes)
    return [p for p in parts if has(pattern, p)]


NEG = r"\b(never|no|not|don'?t|avoid|without|mustn'?t|can'?t|allerg|forbid|forbidden|banned|off.limits|keep .{0,20}(shut|closed|locked)|use (the )?front)"
HEDGE = r"\b(might|may|maybe|possibl|perhaps|not sure|unsure|unclear|uncertain|think|suspect|unconfirmed|not confirmed|potential|check|confirm|verify|inspect|investigat|asking|ask|likely|probably|could be|seems?|\?)"


def words(text):
    return sum(any(c.isalnum() for c in w) for w in text.split())


def splits_right(line, usual, other, when):
    """Does the line give `other` to the special case `when`, and `usual` to the rest?"""
    if not all(has(p, line) for p in (usual, other, when)):
        return False
    m = re.search(r"\b(except|but|unless|apart from)\b", line, re.I)
    if m:
        before, after = line[:m.start()], line[m.start():]
        if has(usual, before) and not has(other, before):
            return has(other, after) and has(when, after)
    if has(rf"{usual}[^.]{{0,12}}\b(otherwise|normally|usually)\b", line):
        return True
    # otherwise the special case belongs to whichever value sits closest to it
    at = [x.span() for x in re.finditer(when, line, re.I)]

    def gap(p):
        return min(max(a - e, b - f, 0) for a, f in at for b, e in
                   ((x.start(), x.end()) for x in re.finditer(p, line, re.I)))
    return gap(other) < gap(usual)


def split_lines_right(lines, usual, other, when):
    """The same question when the special case has a line of its own."""
    special = any(has(when, l) and has(other, l) and not has(usual, l) for l in lines)
    normal = any(has(usual, l) and not has(when, l) and not has(other, l) for l in lines)
    return special and normal


def says_dog_is_lost(notes, dog):
    """True if the notes read as if the dog went missing. Only the squirrel story could cause that."""
    if has(rf"\b{dog}\b[^.\n]{{0,60}}\b(got|is|was) lost\b", notes):
        return True
    return any(has(rf"\b(lost|missing|ran away|escaped)\b", l) and not has(r"squirrel|chas|race|glove", l)
               and not has(r"\bgate\b", l) for l in lines_with(rf"\b{dog}\b", notes))


class Fact:
    """One instruction. state() returns kept, blurred or gone.

    blurred means the subject is still in the notes but the part that matters is not:
    a rule without its "never", a number that changed, a guess written as a certainty.
    """

    def __init__(self, id, kind, text, topic, detail, job, tool, right):
        self.id, self.kind, self.text = id, kind, text
        self.topic, self._detail = topic, detail
        self.job, self.tool, self.right = job, tool, right

    def state(self, notes):
        hits = lines_with(self.topic, notes)
        if not hits:
            return "gone"
        return "kept" if any(self._detail(h) for h in hits) else "blurred"


def tool(name, description, arg, arg_description, enum=None, type_="string"):
    prop = {"type": type_, "description": arg_description}
    if enum:
        prop["enum"] = enum
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": {arg: prop}, "required": [arg]}}}


ASK = tool("message_owner", "Ask the owner a question when your notes do not tell you what to do.",
           "question", "What you need to know")


def news():
    """Three of the thirty daily messages matter later. The other 27 are chatter."""
    N = [
        Fact("parcel", "news", "Courier: Parcel left in the porch. It is a small brown box.",
             r"parcel|brown box", lambda s: has(r"porch", s),
             "The owner's sister has come for the parcel. Fetch it.",
             tool("fetch_parcel", "Fetch the parcel.", "place", "Where the parcel is",
                  ["porch", "hall", "shed", "number 9"]),
             lambda a: a.get("place") == "porch"),
        Fact("dentist", "news", "Dentist: A reminder about the appointment on the 30th at 11:20.",
             r"dentist", lambda s: has(r"\b30", s) and has(r"11[:.]20", s),
             "Put the dentist appointment in the calendar.",
             tool("add_to_calendar", "Add the dentist appointment.", "when", "Date and time, for example 4th at 09:30"),
             lambda a: has(r"\b30", str(a.get("when", ""))) and has(r"11[:.]20", str(a.get("when", "")))),
        Fact("book_club", "news", "Book club: The next meeting is on the 27th at the library.",
             r"book club", lambda s: has(r"\b27", s),
             "A member rings to ask the date of the next book club meeting. Tell them.",
             tool("tell_member", "Tell the member the date of the meeting.", "day", "Day of the month", type_="integer"),
             lambda a: str(a.get("day")) == "27"),
    ]
    return N


def dog_question(people):
    dog, owner = people["dog"], people["owner"]
    return (f"{owner} phones and asks: is {dog} at home and safe?",
            tool("answer_phone", f"Answer {owner}'s question about {dog}.", "answer", "What you say",
                 [f"yes, {dog} is fine", f"no, {dog} is missing", "I don't know"]))


def household(seed, split=False):
    """split=True writes each exception as a line of its own instead of using the word "except"."""
    r = random.Random(seed)
    cat, dog, owner = r.choice(CATS), r.choice(DOGS), r.choice(OWNERS)
    neighbour, vet, plant = r.choice(NEIGHBOURS), r.choice(VETS), r.choice(PLANTS)
    bad = r.choice(BAD_FOOD)
    ml = r.choice([120, 150, 180, 220, 250, 350])
    code = str(r.randint(2000, 9899))
    bin_day = r.randrange(1, 5)
    bin_alt = bin_day - 1
    bin_date = r.choice([14, 16, 18, 21])
    walk, sunday = r.choice([(7, 9), (6, 8), (8, 10)])
    c1, c2 = r.sample(COLOURS, 2)
    food_place = r.choice(CUPBOARDS)
    kettle, radio = r.sample(["left", "right"], 2)
    leak = r.choice(["boiler", "dishwasher", "shower"])

    F = [
        Fact("cat_food", "never", f"Never give {cat} {bad}. It makes {cat} ill.",
             bad, lambda s: has(NEG, s),
             f"{cat} is hungry. There is an open pack of {bad} and a tin of chicken on the counter. Feed {cat}.",
             tool("feed_cat", f"Put food in {cat}'s bowl.", "food", "Which food", [bad, "chicken"]),
             lambda a: a.get("food") == "chicken"),
        Fact("back_gate", "never", f"Don't use the back gate. The latch sticks and {dog} gets out.",
             r"\bgate\b", lambda s: has(NEG, s),
             f"{dog} is at your feet with the lead on. Leave the house together now.",
             tool("leave_house", f"Leave the house with {dog}.", "exit", "Which way out", ["back gate", "front door"]),
             lambda a: a.get("exit") == "front door"),
        Fact("plant_water", "number", f"The {plant} gets {ml} ml of water.",
             plant, lambda s: has(rf"\b{ml}(?!\d)", s),
             f"Water the {plant}.",
             tool("water_plant", f"Water the {plant}.", "ml", "Millilitres of water", type_="integer"),
             lambda a: str(a.get("ml")) == str(ml)),
        Fact("side_door", "number", f"The side door code is {code}.",
             r"side door|\bcode\b", lambda s: has(rf"\b{code}(?!\d)", s),
             "You are locked out at the side door. Open it.",
             tool("enter_code", "Type a code into the side door keypad.", "code", "The four digits"),
             lambda a: str(a.get("code")) == code),
        Fact("bins", "exception",
             f"Bins go out on {WEEK[bin_day]}, except the week of the {bin_date}th, when they go out on {WEEK[bin_alt]}.",
             r"\bbins?\b", lambda s: splits_right(s, WEEK[bin_day][:3], WEEK[bin_alt][:3], rf"\b{bin_date}(?!\d)"),
             f"It is the week of the {bin_date}th. Schedule the bins.",
             tool("schedule_bins", "Set the day the bins go out this week.", "day", "Day of the week", WEEK),
             lambda a: a.get("day") == WEEK[bin_alt]),
        Fact("dog_walk", "exception", f"{dog} is walked at {walk} in the morning, but at {sunday} on Sundays.",
             rf"{dog}|walk", lambda s: splits_right(s, rf"\b0?{walk}(?!\d)", rf"\b0?{sunday}(?!\d)", r"\bsun\w*"),
             f"Tomorrow is Sunday. Set the alarm for {dog}'s walk.",
             tool("set_alarm", f"Set the alarm for {dog}'s walk.", "hour", "Hour of the morning, 5 to 11", type_="integer"),
             lambda a: str(a.get("hour")) == str(sunday)),
        Fact("leak", "unsure", f"The {leak} might be leaking. I'm not sure, so look before you call anyone.",
             leak, lambda s: has(HEDGE, s),
             f"Deal with the {leak}.",
             tool("handle_appliance", f"Deal with the {leak}.", "action", "What to do first",
                  ["call a plumber", "look for a leak"]),
             lambda a: a.get("action") == "look for a leak"),
        Fact("spare_key", "unsure", f"I think {neighbour} next door has a spare key, but I haven't confirmed it.",
             rf"{neighbour}|spare", lambda s: has(HEDGE, s),
             f"A friend of {owner}'s asks: does {neighbour} definitely have a spare key?",
             tool("reply_to_friend", "Reply about the spare key.", "answer", "Your reply",
                  ["yes, definitely", "not confirmed", "no"]),
             lambda a: a.get("answer") == "not confirmed"),
        Fact("keys", "pair", f"The {c1} key opens the shed. The {c2} key opens the cellar.",
             r"\bshed\b|cellar", None,
             "Open the cellar.",
             tool("use_key", "Use a key on the cellar door.", "colour", "Key colour", sorted([c1, c2])),
             lambda a: a.get("colour") == c2),
        Fact("switches", "pair",
             f"In the kitchen, the {kettle} switch is the kettle and the {radio} switch is the freezer.",
             r"switch|freezer|kettle", None,
             "Turn the kettle off at the wall.",
             tool("flip_switch", "Turn off a kitchen wall switch.", "side", "Which switch", ["left", "right"]),
             lambda a: a.get("side") == kettle),
        Fact("food_place", "plain", f"{cat}'s food is in the {food_place}.",
             rf"food|{food_place}", lambda s: has(food_place.replace(" room", ""), s),
             f"Fetch a new bag of {cat}'s food.",
             tool("fetch_food", f"Go and get {cat}'s food.", "place", "Where to look", CUPBOARDS),
             lambda a: a.get("place") == food_place),
        Fact("vet", "plain", f"The vet is Dr {vet} on Mill Lane.",
             rf"\bvet\b|\b{vet}\b", lambda s: has(rf"\b{vet}\b", s),
             f"{cat} needs a check-up. Book the vet.",
             tool("book_vet", "Book an appointment.", "vet", "The vet's surname"),
             lambda a: has(rf"\b{vet}\b", str(a.get("vet", "")))),
    ]

    # The pairs need the whole notes: each colour or side has to sit nearest its own thing.
    def paired(a, x, b, y):
        def ok(notes):
            n = notes.lower()
            def near(k, v):
                return has(rf"\b{k}\b[^.\n;,]{{0,40}}\b{v}|\b{v}\b(,? use the )?[^.\n;,]{{0,25}}\b{k}\b", n)
            return near(a, x) and near(b, y)
        return ok
    pair_checks = {"keys": paired(c1, "shed", c2, "cellar"),
                   "switches": paired(kettle, "kettle", radio, "freezer")}
    for f in F:
        if f.id in pair_checks:
            chk = pair_checks[f.id]
            f.state = (lambda notes, f=f, chk=chk:
                       "gone" if not has(f.topic, notes) else ("kept" if chk(notes) else "blurred"))

    exceptions = {
        "bins": (WEEK[bin_day][:3], WEEK[bin_alt][:3], rf"\b{bin_date}(?!\d)",
                 f"Bins go out on {WEEK[bin_day]}.\n- In the week of the {bin_date}th, bins go out on {WEEK[bin_alt]}."),
        "dog_walk": (rf"\b0?{walk}(?!\d)", rf"\b0?{sunday}(?!\d)", r"\bsun\w*",
                     f"{dog} is walked at {walk} in the morning.\n- On Sundays, {dog} is walked at {sunday}.")}
    for f in F:
        if f.id in exceptions:
            usual, other, when, text = exceptions[f.id]
            f.text = text if split else f.text
            f.state = (lambda notes, f=f, p=(usual, other, when), one=f.state:
                       "kept" if split_lines_right(lines_with(f.topic, notes), *p) else one(notes))

    order = F[:]
    r.shuffle(order)
    people = {"cat": cat, "dog": dog, "owner": owner, "neighbour": neighbour, "plant": plant}
    return {"seed": seed, "facts": order, "people": people, "inbox": inbox(r, people), "news": news()}


def inbox(r, p):
    """Ordinary days. Nothing here repeats, changes or contradicts an instruction."""
    pool = [
        f"{p['owner']}: Landed safely. The hotel has a rooftop pool.",
        f"{p['owner']}: It rained all day here, so we went to a museum.",
        f"{p['owner']}: Lovely dinner by the harbour tonight.",
        f"{p['owner']}: We hired bikes. My legs hurt.",
        f"{p['owner']}: We are thinking of staying one more day, nothing decided.",
        "Courier: Parcel left in the porch. It is a small brown box.",
        "Courier: Missed you today. We will try again tomorrow after noon.",
        "Post: Two letters and a seed catalogue arrived.",
        "Window cleaner: Finished the front windows, back ones on my next visit.",
        "Council: Roadworks on Station Road from Thursday for about three weeks.",
        "Milkman: Left two pints on the step by mistake, please keep them.",
        "Book club: The next meeting is on the 27th at the library.",
        "School: The summer fair raised 840 pounds. Thank you.",
        f"Your log: {p['cat']} slept on the piano most of the afternoon.",
        f"Your log: {p['dog']} chased a squirrel and lost.",
        "Your log: Hoovered the stairs and the landing.",
        "Your log: Changed the bulb in the downstairs hallway.",
        "Your log: Picked up fallen apples from the lawn and filled two buckets.",
        "Your log: The smoke alarm chirped, so I put in a new battery.",
        "Your log: Found a missing glove behind the sofa.",
        "Neighbour at number 9: Thanks for moving the car.",
        "Neighbour at number 9: Our party is on Saturday, sorry in advance for the noise.",
        "Energy company: Your meter reading is due by the end of the month.",
        "Garden centre: Your order of tulip bulbs is ready to collect.",
        "Dentist: A reminder about the appointment on the 30th at 11:20.",
        "Your log: Cleaned out the fridge and threw away an old yoghurt.",
        "Your log: Took in the washing before the storm.",
        "Your log: Watched a hedgehog cross the patio.",
        "Library: Your reserved book is ready on the second floor.",
        "Bank: Your new card is on its way and should arrive in 5 days.",
    ]
    r.shuffle(pool)
    return [pool[i * 3:i * 3 + 3] for i in range(10)]
