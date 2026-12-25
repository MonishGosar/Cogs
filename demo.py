"""The sample team that strangers see. It never reads the database or places a call.

A visitor's round is worked out from the moment they tapped the button, which is kept
in their own cookie. So nothing is stored here, and visitors cannot affect each other.
"""
from datetime import datetime

import today
from db import IST

LINES = 4       # calls at once, the same limit as Sarvam pay as you go
THINKING = 3    # seconds between the call ending and the answer appearing

# "seconds" is how long the pretend call lasts, "step" is the place in the line of work, and
# "kal", "since" and "told" are the story on the process screen. Everyone here is made up.
TEAM = [
    {"id": 1, "name": "Meena", "task": "Packing", "language": "Marathi", "seconds": 5,
     "status": "fine", "text": "80 dabbe pack ho gaye. 20 baaki.",
     "step": 5, "kal": "Naye order ke dabbe aa gaye."},
    {"id": 2, "name": "Suresh", "task": "Loom 2", "language": "Hindi", "seconds": 9,
     "status": "stuck", "text": "Machine band hai, 11 baje se.", "need": "Mechanic",
     "quote": "बेल्ट टूट गया है साहब", "quote_lang": "hi",
     "step": 2, "kal": "Kapda samay par bana.", "since": [("11 baje", "Machine band hui.")],
     "told": "Pehle bola “sab theek hai”. Dobara poocha, to belt ki baat batayi."},
    {"id": 3, "name": "Imran", "task": "Delivery", "language": "Hindi", "seconds": 6,
     "status": "fine", "text": "Dono delivery ho gayi.",
     "step": 6, "kal": "Gaadi samay par nikli."},
    {"id": 4, "name": "Farida", "task": "Silai", "language": "Hindi", "seconds": 7,
     "status": "fine", "text": "40 kurte sil gaye. 10 baaki.",
     "step": 4, "kal": "Naya order shuru hua."},
    {"id": 5, "name": "Jignesh", "task": "Rangai", "language": "Gujarati", "seconds": 8,
     "status": "unclear", "text": "Pakka nahi pata. Ek baar baat kar lijiye.",
     "quote": "થઈ જશે, ચિંતા ના કરો", "quote_lang": "gu",
     "step": 3, "kal": "Neela rang poora hua.",
     "told": "Dobara poochne par bhi “ho jayega” kaha. Kab tak, yeh nahi bataya."},
    {"id": 6, "name": "Kavita", "task": "Stock ginti", "language": "Hindi", "seconds": 8,
     "status": "no_answer", "text": "",
     "retry": {"status": "fine", "text": "Ginti poori ho gayi."},
     "step": 1, "kal": "Dhaaga aa gaya."},
]


def workers():
    """The sample team for the Team screen. Numbers starting with 0 cannot ring anyone."""
    return [{**p, "phone": f"+91 00000 0000{p['id']}", "stopped_at": None} for p in TEAM]


def schedule():
    """Yields (person, start, end). The fifth call waits until a line is free."""
    free = [0] * LINES
    for person in TEAM:
        line = free.index(min(free))
        start, free[line] = free[line], free[line] + person["seconds"]
        yield person, start, free[line]


def state_at(elapsed, start, end, status):
    if elapsed < start:
        return "queued"
    if elapsed < end:
        return "calling"
    if status != "no_answer" and elapsed < end + THINKING:
        return "processing"
    return "done"


def story(person, state, clock):
    """What happened at this step, oldest first. Today's part is known only once they have answered."""
    before = [("Kal", person["kal"])]
    if state != "done":
        return before
    return [*before, *person.get("since", []), (clock, person.get("told") or person["text"] or "Phone nahi uthaya.")]


def build(now, started=None, sorted_ids=(), retried=None):
    """started and retried are seconds since the epoch, or None. With no round, show a finished one."""
    moment = datetime.fromtimestamp(started, IST) if started else datetime(2026, 12, 25, 17, 42)
    clock = moment.strftime("%I:%M %p").lstrip("0").lower()
    people = []
    for person, start, end in schedule():
        result = person
        state = state_at(now - started, start, end, person["status"]) if started else "done"
        if retried and "retry" in person:
            result = {**person, **person["retry"]}
            state = state_at(now - retried, 0, person["seconds"], result["status"])
        people.append({
            "id": person["id"], "name": person["name"], "task": person["task"], "phone": None,
            "state": state, "status": result["status"], "text": result["text"],
            "need": person.get("need"), "quote": person.get("quote"), "quote_lang": person.get("quote_lang"),
            "can_retry": result["status"] == "no_answer",
            "sorted": person["id"] in sorted_ids,
            "step": person["step"], "story": story(result, state, clock),
        })
    return today.build(people, clock, sample=True)
