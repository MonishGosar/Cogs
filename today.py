"""Turns a list of people into what the home screen says. No network, no database."""

LIVE = ("queued", "calling", "processing")
CARDS = ("urgent", "stuck", "unclear")

# Spoken numbers: easier to say aloud, and the headline font's "1" looks like an "l".
NUMBERS = """zero ek do teen chaar paanch chhe saat aath nau das gyarah barah terah chaudah pandrah
solah satrah atharah unnis bees ikkees baees teis chaubees pachees chhabbees sattaees atthaees untees tees""".split()


def say(number):
    return NUMBERS[number].capitalize() if number < len(NUMBERS) else str(number)


def build(people, time, sample):
    """people: dicts with id, name, task, phone, state, status and sorted, plus card text.

    state is none, queued, calling, processing or done. status only counts once state is done.
    """
    finished = [p for p in people if p["state"] == "done" and not p["sorted"]]
    count = {s: sum(p["status"] == s for p in finished) for s in (*CARDS, "fine", "no_answer", "failed")}
    running = any(p["state"] in LIVE for p in people)

    # Most urgent first. Within a status, people keep the order they were given.
    rank = {s: i for i, s in enumerate(CARDS)}
    people = sorted(people, key=lambda p: rank.get(p["status"], 9) if p["state"] == "done" else 9)

    return {
        "sample": sample,
        "time": time,
        "running": running,
        "headline": headline(people, count, running),
        "heat": heat(count),
        "people": people,
    }


def heat(count):
    """How much saffron is in the sky: 0 is calm, 1 fills it."""
    if count["urgent"]:
        return 1
    return min(0.9, 0.35 + 0.2 * count["stuck"]) if count["stuck"] else 0


def headline(people, count, running):
    if not people:
        return ["Pehle apni team jodiye."]
    if all(p["state"] == "none" for p in people):
        return ["Aaj kisi se baat nahi hui."]

    found = []
    if count["urgent"]:
        found.append(f"{say(count['urgent'])} ko abhi call karo.")
    if count["stuck"]:
        found.append(f"{say(count['stuck'])} {'atka hai' if count['stuck'] == 1 else 'atke hain'}.")
    if running:
        left = sum(p["state"] in LIVE for p in people)
        return [*found, f"{say(left)} se baat chal rahi hai."]
    if count["unclear"]:
        found.append(f"{say(count['unclear'])} saaf nahi.")
    if found:
        fine = f"{say(count['fine'])} theek {'hai' if count['fine'] == 1 else 'hain'}."
        return [*found, fine] if count["fine"] else found

    # Nobody is stuck, but "sab theek" is only true if everybody was reached.
    missed = count["no_answer"] + count["failed"]
    if missed:
        return ["Koi atka nahi mila.", f"{say(missed)} se baat nahi hui."]
    return ["Sab theek.", "Aap apna kaam kijiye."]


# --- The process screen ---------------------------------------------------

def line(people):
    """The same people, in the order the work passes from one to the next."""
    return sorted(people, key=lambda p: p["step"])


def where(steps):
    """The process screen's headline: where the work has stopped."""
    if not steps:
        return ["Pehle apni team jodiye."]
    if all(p["state"] == "none" for p in steps):
        return ["Aaj kisi se baat nahi hui."]

    answered = [p for p in steps if p["state"] == "done" and not p["sorted"]]
    stopped = [p for p in answered if p["status"] in ("urgent", "stuck")]
    out = []
    if stopped:
        place = f"{stopped[0]['task']} par" if len(stopped) == 1 else f"{say(len(stopped)).lower()} jagah"
        out.append(f"Kaam {place} ruka hai.")
    if any(p["state"] in LIVE for p in steps):
        return [*out, "Baaki se pooch rahe hain." if out else "Sabse pooch rahe hain."]
    if out:
        return out

    unsure = sum(p["status"] != "fine" for p in answered)
    if unsure:
        return ["Kaam kahin ruka nahi mila.", f"{say(unsure)} jagah pakka nahi."]
    return ["Kaam chal raha hai."]
