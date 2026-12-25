"""The made-up factories that strangers see. It never reads the database or places a call.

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
    "steel": {
        "name": "Steel rolling mill",
        "steps": ["Billet yard", "Furnace", "Rolling", "Cooling bed", "Cutting", "Dispatch"],
        "flow": True,
        "team": [
            {"id": 1, "name": "Meena", "step": "Cutting", "task": "Shear 1", "language": "Marathi", "seconds": 5,
             "status": "fine", "text": "Cut 12 tonnes. 3 are left.", "before": "Finished the 8 mm order."},
            {"id": 2, "name": "Suresh", "step": "Rolling", "task": "Stand 3", "language": "Hindi", "seconds": 9,
             "status": "stuck", "text": "Stand 3 has been stopped since morning.", "need": "a fitter and a new bearing",
             "quote": "बेयरिंग जाम हो गया है साहब", "quote_lang": "hi", "quote_en": "The bearing has jammed, sir.",
             "before": "Rolled the 8 mm order.", "since": [("Morning", "Stand 3 stopped.")],
             "told": "Said everything was fine at first. After a second question, said the bearing had jammed."},
            {"id": 3, "name": "Imran", "step": "Dispatch", "task": "Trucks", "language": "Hindi", "seconds": 6,
             "status": "fine", "text": "Both trucks have left.", "before": "Loaded one truck."},
            {"id": 4, "name": "Farida", "step": "Cooling bed", "task": "Bundling", "language": "Hindi", "seconds": 7,
             "status": "fine", "text": "The bed is clear for the next batch.", "before": "Bundled the 8 mm order."},
            {"id": 5, "name": "Jignesh", "step": "Furnace", "task": "Reheating", "language": "Gujarati", "seconds": 8,
             "status": "unclear", "text": "Didn't say when the next batch will be ready.",
             "quote": "થઈ જશે, ચિંતા ના કરો", "quote_lang": "gu", "quote_en": "It will get done, don't worry.",
             "before": "Heated two batches.",
             "told": "Asked twice when it will be ready. Both answers were “it will get done”."},
            {"id": 6, "name": "Kavita", "step": "Billet yard", "task": "Stock count", "language": "Hindi", "seconds": 8,
             "status": "no_answer", "text": "", "before": "New billets came in.",
             "retry": {"status": "fine", "text": "The count is finished."}},
            {"id": 7, "name": "Ramesh", "step": "Rolling", "task": "Stand 1", "language": "Hindi", "seconds": 6,
             "status": "fine", "text": "The rolls on Stand 1 are changed.", "before": "Rolled the 8 mm order."},
        ],
    },
    "machine": {
        "name": "Machine shop",
        "steps": ["Raw material", "Turning", "Milling", "Grinding", "Inspection", "Dispatch"],
        "flow": True,
        "team": [
            {"id": 1, "name": "Vikram", "step": "Turning", "task": "Lathe 2", "language": "Hindi", "seconds": 5,
             "status": "fine", "text": "Turned 60 shafts. 15 are left.", "before": "Set up the lathe for the shaft order."},
            {"id": 2, "name": "Santosh", "step": "Milling", "task": "Milling machine 1", "language": "Marathi", "seconds": 9,
             "status": "stuck", "text": "The cutting tool broke and there is no spare.", "need": "a 12 mm end mill",
             "quote": "टूल तुटलंय, स्पेअर नाही", "quote_lang": "mr", "quote_en": "The tool has broken. There is no spare.",
             "before": "Started the shaft order."},
            {"id": 3, "name": "Anita", "step": "Inspection", "task": "Final check", "language": "Hindi", "seconds": 6,
             "status": "fine", "text": "The first lot has passed.", "before": "Checked the gauges."},
            {"id": 4, "name": "Harish", "step": "Grinding", "task": "Grinder", "language": "Gujarati", "seconds": 7,
             "status": "no_answer", "text": "", "before": "Dressed the grinding wheel.",
             "retry": {"status": "fine", "text": "The first lot is ground."}},
            {"id": 5, "name": "Deepak", "step": "Raw material", "task": "Steel bars", "language": "Hindi", "seconds": 10,
             "status": "stuck", "text": "The steel bars haven't arrived.", "need": "someone to call the supplier",
             "quote": "माल अभी तक नहीं आया", "quote_lang": "hi", "quote_en": "The material hasn't come yet.",
             "before": "Ordered steel bars."},
            {"id": 6, "name": "Salma", "step": "Dispatch", "task": "Packing", "language": "Hindi", "seconds": 7,
             "status": "fine", "text": "The first lot is packed.", "before": "Made the crates."},
        ],
    },
    "maintenance": {
        "name": "Plant maintenance",
        "steps": ["Electrical", "Cranes", "Mechanical"],
        "flow": False,
        "team": [
            {"id": 1, "name": "Rafiq", "step": "Electrical", "task": "Panels", "language": "Hindi", "seconds": 5,
             "status": "fine", "text": "Three panels are checked. One is left.", "before": "Planned the panel checks."},
            {"id": 2, "name": "Pooja", "step": "Electrical", "task": "Motors", "language": "Hindi", "seconds": 7,
             "status": "fine", "text": "The pump motor is running again.", "before": "Took out the pump motor."},
            {"id": 3, "name": "Nitin", "step": "Cranes", "task": "Bay 2 crane", "language": "Gujarati", "seconds": 9,
             "status": "urgent", "text": "The wire rope on the Bay 2 crane is worn out.",
             "need": "the crane contractor, before anyone lifts a load",
             "quote": "ક્રેનનો વાયર ઘસાઈ ગયો છે", "quote_lang": "gu", "quote_en": "The crane's wire rope has worn out.",
             "before": "Checked the Bay 1 crane."},
            {"id": 4, "name": "Lata", "step": "Mechanical", "task": "Pumps", "language": "Marathi", "seconds": 6,
             "status": "fine", "text": "One pump is greased. Two are left.", "before": "Collected the grease and seals."},
            {"id": 5, "name": "George", "step": "Mechanical", "task": "Compressor", "language": "English", "seconds": 8,
             "status": "fine", "text": "The new filter is in.", "before": "Ordered a filter."},
        ],
    },
}
FIRST = "steel"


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
    return [*before, *person.get("since", []), (clock, person.get("told") or person["text"] or "No answer.")]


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
