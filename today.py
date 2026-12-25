"""Turns a team into what the screens say. No network, no database."""

LIVE = ("queued", "calling", "processing")
CARDS = ("urgent", "stuck", "unclear")

# What each state is called on screen, the one that matters most first.
WORDS = {
    "urgent": "Call now", "stuck": "Stuck", "unclear": "Not clear",
    "processing": "Reading the answer", "calling": "Calling", "queued": "Next to call",
    "no_answer": "Did not pick up", "failed": "Call did not go through",
    "waiting": "Waiting for a yes", "none": "Not called yet",
    "sorted": "Sorted", "fine": "Fine",
}

# Headline numbers are words: the headline font's "1" looks like an "l".
NUMBERS = """zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen
sixteen seventeen eighteen nineteen twenty twenty-one twenty-two twenty-three twenty-four twenty-five
twenty-six twenty-seven twenty-eight twenty-nine thirty""".split()


def say(number, one="", many=""):
    """say(1, "person is", "people are") gives "One person is"."""
    word = NUMBERS[number].capitalize() if number < len(NUMBERS) else str(number)
    return f"{word} {one if number == 1 else many}".strip()


def build(people, time, sample, steps=(), flow=True):
    """Everything the Today and Process screens show.

    people: dicts with id, name, task, step, phone, state, status and sorted, plus card text.
    state is waiting, none, queued, calling, processing or done. status only counts once state is done.
    steps: the names of the steps, in order. flow: whether work passes from one step to the next.
    """
    people = [{**p, "look": look(p)} for p in people]
    people.sort(key=lambda p: CARDS.index(p["look"]) if p["look"] in CARDS else 9)
    count = {word: sum(p["look"] == word for p in people) for word in WORDS}
    line = by_step(steps, people)
    return {
        "sample": sample, "time": time, "people": people, "flow": flow, "steps": line,
        "running": any(p["look"] in LIVE for p in people),
        "heat": heat(count),
        "headline": headline(people, count),
        "where": where(line, count),
    }


def look(person):
    if person["state"] != "done":
        return person["state"]
    return "sorted" if person["sorted"] else person["status"]


def heat(count):
    """How much orange is in the sky: 0 is calm, 1 fills it."""
    if count["urgent"]:
        return 1
    return min(0.9, 0.35 + 0.2 * count["stuck"]) if count["stuck"] else 0


def not_started(people, count):
    """The headline before any call has gone out today, or None."""
    if not people:
        return ["Add your team to start."]
    if count["waiting"] == len(people):
        return ["Nobody can be called yet.", f"{say(len(people), 'person', 'people')} still need to say yes."
                if len(people) > 1 else "One person still needs to say yes."]
    if count["none"] + count["waiting"] == len(people):
        return ["No calls yet today."]


def headline(people, count):
    """The Today screen's headline: who needs a call."""
    if start := not_started(people, count):
        return start
    out = []
    if count["urgent"]:
        out.append(f"{say(count['urgent'], 'person needs', 'people need')} a call now.")
    if count["stuck"]:
        out.append(f"{say(count['stuck'], 'person is', 'people are')} stuck.")
    live = sum(count[state] for state in LIVE)
    if live:
        return [*out, f"Talking to {say(live, 'person', 'people').lower()}."]
    if count["unclear"]:
        out.append(f"{say(count['unclear'], 'is', 'are') if out else say(count['unclear'], 'person is', 'people are')} not clear.")
    if out:
        return [*out, f"{say(count['fine'], 'is', 'are')} fine."] if count["fine"] else out

    # Nobody is stuck, but "everyone is fine" is only true if everyone was reached.
    missed = count["no_answer"] + count["failed"]
    if missed:
        return ["Nobody is stuck so far.", f"{say(missed, 'person was', 'people were')} not reached."]
    return ["Everyone is fine.", "Nobody needs your help."]


def by_step(steps, people):
    """The steps in order, each with its people and the state that matters most there."""
    line = [{"name": name, "people": [p for p in people if p["step"] == name]} for name in steps]
    loose = [p for p in people if p["step"] not in steps]
    if loose:
        line.append({"name": "", "people": loose})
    rank = list(WORDS)
    for step in line:
        step["look"] = min((p["look"] for p in step["people"]), key=rank.index, default="empty")
    return line


def where(line, count):
    """The Process screen's headline: where the work is stuck."""
    if start := not_started([p for step in line for p in step["people"]], count):
        return start
    stuck = [(p, step["name"]) for step in line for p in step["people"] if p["look"] in ("urgent", "stuck")]
    out = []
    if len(stuck) == 1:
        person, place = stuck[0]
        out.append(f"{person['name']} needs a call now." if person["look"] == "urgent" else
                   f"{person['name']} is stuck at {place}." if place else f"{person['name']} is stuck.")
    elif stuck:
        out.append(f"{say(len(stuck))} people are stuck.")
    if any(count[state] for state in LIVE):
        return [*out, "Still asking the others." if out else "Asking everyone now."]
    if out:
        return out
    unsure = count["unclear"] + count["no_answer"] + count["failed"]
    if unsure:
        return ["Nobody is stuck so far.", f"{say(unsure, 'person', 'people')} gave no clear answer."]
    return ["Work is moving everywhere."]
