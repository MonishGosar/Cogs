"""The made-up businesses that strangers see. It never reads the database or places a call.

A visitor's round is worked out from the moment they pressed the button, which is kept
in their own cookie. So nothing is stored here, and visitors cannot affect each other.
"""
from datetime import datetime

import today
from db import IST

LINES = 4       # calls at once, the same limit as Sarvam pay as you go
THINKING = 3    # seconds between the call ending and the answer appearing

# Everyone here is made up. "seconds" is how long the pretend call lasts.
# "before" is yesterday, "since" is what they told us happened today, "told" is how the call went.
BUSINESSES = {
    "workshop": {
        "name": "Garment workshop",
        "steps": ["Stock", "Weaving", "Dyeing", "Stitching", "Packing", "Delivery"],
        "flow": True,
        "team": [
            {"id": 1, "name": "Meena", "step": "Packing", "task": "Boxes", "language": "Marathi", "seconds": 5,
             "status": "fine", "text": "Packed 80 boxes. 20 are left.",
             "before": "Boxes for the new order came in."},
            {"id": 2, "name": "Suresh", "step": "Weaving", "task": "Loom 2", "language": "Hindi", "seconds": 9,
             "status": "stuck", "text": "Loom 2 has been off since morning.", "need": "a mechanic",
             "quote": "बेल्ट टूट गया है साहब", "quote_lang": "hi", "quote_en": "The belt has broken, sir.",
             "before": "Loom 2 ran all day.", "since": [("Morning", "Loom 2 stopped.")],
             "told": "Said everything was fine at first. After a second question, said the belt had broken."},
            {"id": 3, "name": "Imran", "step": "Delivery", "task": "Van", "language": "Hindi", "seconds": 6,
             "status": "fine", "text": "Both deliveries are done.", "before": "The van left on time."},
            {"id": 4, "name": "Farida", "step": "Stitching", "task": "Kurtas", "language": "Hindi", "seconds": 7,
             "status": "fine", "text": "Stitched 40 kurtas. 10 are left.", "before": "Started the new order."},
            {"id": 5, "name": "Jignesh", "step": "Dyeing", "task": "Blue batch", "language": "Gujarati", "seconds": 8,
             "status": "unclear", "text": "Didn't say when the batch will be ready.",
             "quote": "થઈ જશે, ચિંતા ના કરો", "quote_lang": "gu", "quote_en": "It will get done, don't worry.",
             "before": "Mixed the blue dye.",
             "told": "Asked twice when it will be ready. Both answers were “it will get done”."},
            {"id": 6, "name": "Kavita", "step": "Stock", "task": "Thread count", "language": "Hindi", "seconds": 8,
             "status": "no_answer", "text": "", "before": "New thread came in.",
             "retry": {"status": "fine", "text": "The count is finished."}},
            {"id": 7, "name": "Ramesh", "step": "Weaving", "task": "Loom 1", "language": "Hindi", "seconds": 6,
             "status": "fine", "text": "Loom 1 is running.", "before": "Loom 1 ran all day."},
        ],
    },
    "construction": {
        "name": "Construction sites",
        "steps": ["Hill Road flats", "School repair", "Clinic interior"],
        "flow": False,
        "team": [
            {"id": 1, "name": "Vikram", "step": "Hill Road flats", "task": "Brickwork", "language": "Hindi", "seconds": 5,
             "status": "fine", "text": "The second floor walls are done.", "before": "Finished the first floor."},
            {"id": 2, "name": "Santosh", "step": "Hill Road flats", "task": "Plumbing", "language": "Marathi", "seconds": 9,
             "status": "stuck", "text": "Pipe testing has stopped. There is no water on site.", "need": "a water tanker",
             "quote": "पाणी आलं नाही, काम थांबलंय", "quote_lang": "mr", "quote_en": "The water hasn't come. Work has stopped.",
             "before": "Fitted the pipes."},
            {"id": 3, "name": "Anita", "step": "School repair", "task": "Painting", "language": "Hindi", "seconds": 6,
             "status": "fine", "text": "Four classrooms are painted. Two are left.", "before": "Primed the walls."},
            {"id": 4, "name": "Harish", "step": "School repair", "task": "Wiring", "language": "Gujarati", "seconds": 7,
             "status": "no_answer", "text": "", "before": "Wired the ground floor.",
             "retry": {"status": "fine", "text": "The wiring is finished in every room."}},
            {"id": 5, "name": "Deepak", "step": "Clinic interior", "task": "Carpentry", "language": "Hindi", "seconds": 10,
             "status": "stuck", "text": "The plywood hasn't arrived.", "need": "12 sheets of plywood",
             "quote": "प्लाईवुड अभी तक नहीं आया", "quote_lang": "hi", "quote_en": "The plywood hasn't come yet.",
             "before": "Built the reception desk."},
            {"id": 6, "name": "Salma", "step": "Clinic interior", "task": "Tiling", "language": "Hindi", "seconds": 7,
             "status": "fine", "text": "The waiting room floor is done.", "before": "Laid half the floor."},
        ],
    },
    "repair": {
        "name": "Repair team",
        "steps": ["North area", "South area", "Spare parts"],
        "flow": False,
        "team": [
            {"id": 1, "name": "Rafiq", "step": "North area", "task": "AC repair", "language": "Hindi", "seconds": 5,
             "status": "fine", "text": "Three visits are done. One is left.", "before": "Finished every visit."},
            {"id": 2, "name": "Pooja", "step": "North area", "task": "Fridge repair", "language": "Hindi", "seconds": 7,
             "status": "fine", "text": "Both visits are done.", "before": "Finished every visit."},
            {"id": 3, "name": "Nitin", "step": "South area", "task": "AC repair", "language": "Gujarati", "seconds": 9,
             "status": "urgent", "text": "A customer's wiring is giving off sparks.", "need": "an electrician, before anyone goes back",
             "quote": "વાયરમાંથી તણખા નીકળે છે", "quote_lang": "gu", "quote_en": "Sparks are coming out of the wire.",
             "before": "Finished every visit."},
            {"id": 4, "name": "Lata", "step": "South area", "task": "Washing machines", "language": "Marathi", "seconds": 6,
             "status": "fine", "text": "One visit is done. Two are left.", "before": "Finished every visit."},
            {"id": 5, "name": "George", "step": "Spare parts", "task": "Stock room", "language": "English", "seconds": 8,
             "status": "fine", "text": "The compressor parts came in.", "before": "Ordered compressor parts."},
        ],
    },
}
FIRST = "workshop"


def people(business=FIRST):
    """The sample team for the Team screen. Numbers starting with 00000 cannot ring anyone."""
    return [{**p, "phone": f"+91 00000 0000{p['id']}", "consent_at": "yes", "stopped_at": None}
            for p in BUSINESSES[business]["team"]]


def schedule(team):
    """Yields (person, start, end). The fifth call waits until a line is free."""
    free = [0] * LINES
    for person in team:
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
    """What happened, oldest first. Today's part is known only once they have answered."""
    before = [("Yesterday", person["before"])]
    if state != "done":
        return before
    return [*before, *person.get("since", []), (clock, person.get("told") or person["text"] or "Did not pick up.")]


def build(now, business=FIRST, started=None, sorted_ids=(), retried=None):
    """started and retried are seconds since the epoch, or None. With no round, show a finished one."""
    shop = BUSINESSES[business]
    moment = datetime.fromtimestamp(started, IST) if started else datetime(2026, 12, 25, 17, 42)
    clock = moment.strftime("%I:%M %p").lstrip("0").lower()
    team = []
    for person, start, end in schedule(shop["team"]):
        result = person
        state = state_at(now - started, start, end, person["status"]) if started else "done"
        if retried and "retry" in person:
            result = {**person, **person["retry"]}
            state = state_at(now - retried, 0, person["seconds"], result["status"])
        team.append({
            **{key: result.get(key) for key in
               ("id", "name", "step", "task", "status", "text", "need", "quote", "quote_lang", "quote_en")},
            "phone": None, "state": state, "story": story(result, state, clock),
            "can_retry": result["status"] == "no_answer", "sorted": person["id"] in sorted_ids,
        })
    return today.build(team, clock, sample=True, steps=shop["steps"], flow=shop["flow"])
