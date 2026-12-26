"""The made-up factories that strangers see. It never reads the database or places a call.

A visitor's round is worked out from the moment they pressed the button, which is kept
in their own cookie. So nothing is stored here, and visitors cannot affect each other.
Every sample day is Thursday, 12:30 pm, so the story reads the same whenever it is opened.
"""
from datetime import date, datetime

import today
from db import IST

LINES = 4       # calls at once, the same limit as Sarvam pay as you go
THINKING = 3    # seconds between the call ending and the answer appearing


def at(hour, minute=0, day=24):
    return datetime(2026, 12, day, hour, minute, tzinfo=IST)


def since(done, day=21):
    """A count as it stood on Wednesday evening."""
    return {"done": done, "since": date(2026, 12, day), "at": at(18, day=23)}


NOW, LATER = at(12, 30), at(13, 15)

# Everyone here is made up. "seconds" is how long the pretend call lasts. "done" is the new count.
# A call with "after" is one the AI decides to make because of an earlier answer; it changes that answer.
# "later" is what the AI hears when it checks again at 1:15 pm.
BUSINESSES = {
    "moulding": {
        "name": "Blow moulding plant",
        "steps": ["Material mixing", "Blow moulding", "Trimming", "Leak testing", "Labelling", "Dispatch"],
        "flow": True,
        "leads": {"Material mixing": 3, "Blow moulding": 2, "Trimming": 1, "Leak testing": 1},
        "orders": [
            {"id": 1, "what": "five-litre cans", "target": 10000, "due": date(2026, 12, 28), "value": 450000, "counts": {
                "Material mixing": since(6500), "Blow moulding": since(4700), "Trimming": since(4500),
                "Leak testing": since(4400), "Labelling": since(4200), "Dispatch": since(3000, 22)}},
            {"id": 2, "what": "one-litre bottles", "target": 2000, "due": date(2026, 12, 31), "value": None, "counts": {
                "Material mixing": since(2000, 23)}},
        ],
        "others": [{"id": 7, "name": "Prakash", "task": "Tool room", "language": "Hindi"}],
        "calls": [
            {"id": 1, "name": "Dinesh", "step": "Material mixing", "language": "Hindi", "seconds": 5,
             "status": "fine", "text": "Material for 8,000 cans is mixed.", "done": 8000},
            {"id": 2, "name": "Rafiq", "step": "Blow moulding", "language": "Hindi", "seconds": 8, "done": 5200,
             "status": "stuck", "text": "The cooling water to Mould 2 is blocked.", "since": at(10),
             "promise": {"what": "Cooling water to Mould 2", "who": "Prakash", "by": at(14)},
             "quote": "5,200 बने हैं, मोल्ड 2 का पानी बंद है", "quote_lang": "hi", "quote_en": "5,200 are made. The water to Mould 2 has stopped.",
             "told": ["5,200 are moulded. The cooling water to Mould 2 stopped at 10 am.", "Prakash is fixing it by 2 pm."]},
            {"id": 3, "name": "Sunita", "step": "Trimming", "language": "Marathi", "seconds": 6,
             "status": "fine", "text": "5,000 are trimmed.", "done": 5000},
            {"id": 4, "name": "Joseph", "step": "Leak testing", "language": "English", "seconds": 7, "done": 4700,
             "status": "stuck", "text": "Some cans leak at the bottom seam.",
             "promise": {"what": "Leaks at the bottom seam", "who": "Joseph", "by": at(13)},
             "told": ["4,700 have passed. Some cans leak at the bottom seam.", "Joseph is getting the machine set again by 1 pm."]},
            {"id": 5, "name": "Hetal", "step": "Labelling", "language": "Gujarati", "seconds": 7, "status": "no_answer"},
            {"id": 6, "name": "Imtiaz", "step": "Dispatch", "language": "Hindi", "seconds": 5,
             "status": "fine", "text": "4,000 have gone.", "done": 4000},
            {"id": 7, "name": "Prakash", "after": 2, "language": "Hindi", "seconds": 7, "changes": {
                "promise": {"what": "Cooling water to Mould 2", "who": "Prakash", "by": at(11, day=25), "was": at(14), "moved": 1,
                            "dates": [{"by": at(14), "why": ""}, {"by": at(11, day=25), "why": "a new pipe has to come"}]},
                "quote": "नया पाइप मँगाया है, कल सुबह ग्यारह बजे तक हो जाएगा", "quote_lang": "hi", "quote_en": "I have ordered a new pipe. It will be done by 11 tomorrow morning.",
                "told": ["Called Prakash to confirm. A new pipe has to come, so he now says tomorrow, 11 am."]}},
        ],
        "later": [
            {"id": 4, "seconds": 5, "status": "fine", "text": "The leaks have stopped. 4,850 have passed.", "done": 4850,
             "told": ["Checked again. The machine is set, the leaks have stopped, and 4,850 have passed."]},
            {"id": 5, "seconds": 7, "status": "fine", "text": "4,600 are labelled.", "done": 4600,
             "told": ["Called again. 4,600 are labelled."]},
        ],
    },
    "jewellery": {
        "name": "Jewellery workshop",
        "steps": ["Casting", "Polishing", "Plating", "Stone setting", "Packing"],
        "flow": True,
        "leads": {"Casting": 3, "Polishing": 2, "Plating": 1, "Stone setting": 1},
        "orders": [
            {"id": 1, "what": "necklaces", "target": 5000, "due": date(2026, 12, 26), "value": 180000, "counts": {
                "Casting": since(5000), "Polishing": since(4000), "Plating": since(2650),
                "Stone setting": since(2500), "Packing": since(2500)}},
            {"id": 2, "what": "bangle sets", "target": 800, "due": date(2026, 12, 30), "value": None, "counts": {
                "Casting": since(800, 22), "Polishing": since(300, 23)}},
        ],
        "others": [{"id": 6, "name": "Suresh", "task": "Buys material", "language": "Hindi"}],
        "calls": [
            {"id": 1, "name": "Mahesh", "step": "Casting", "language": "Hindi", "seconds": 5,
             "status": "fine", "text": "All 5,000 are cast.", "done": 5000},
            {"id": 2, "name": "Kavita", "step": "Polishing", "language": "Marathi", "seconds": 7, "status": "no_answer"},
            {"id": 3, "name": "Ramesh", "step": "Plating", "language": "Hindi", "seconds": 8, "done": 3000,
             "status": "stuck", "text": "The plating chemical has run out.", "since": at(11),
             "promise": {"what": "Plating chemical", "who": "Suresh", "by": at(14)},
             "quote": "350 हुए हैं, केमिकल खत्म हो गया है", "quote_lang": "hi", "quote_en": "350 are done. The chemical has run out.",
             "told": ["350 are done today. The chemical ran out at 11 am.", "Suresh is bringing it by 2 pm."]},
            {"id": 4, "name": "Farida", "step": "Stone setting", "language": "Hindi", "seconds": 6,
             "status": "fine", "text": "2,900 are set.", "done": 2900},
            {"id": 5, "name": "Imran", "step": "Packing", "language": "Hindi", "seconds": 7, "done": 2700,
             "status": "stuck", "text": "The boxes have run out.",
             "promise": {"what": "Packing boxes", "who": "Imran", "by": at(13)},
             "told": ["2,700 are packed. More boxes come by 1 pm."]},
            {"id": 6, "name": "Suresh", "after": 3, "language": "Hindi", "seconds": 7, "changes": {
                "promise": {"what": "Plating chemical", "who": "Suresh", "by": at(9, day=25), "was": at(14), "moved": 1},
                "quote": "सप्लायर बोल रहा है कल सुबह मिलेगा", "quote_lang": "hi", "quote_en": "The supplier says we'll get it tomorrow morning.",
                "told": ["Called Suresh to confirm. The supplier now says tomorrow morning."]}},
        ],
        "later": [
            {"id": 5, "seconds": 5, "status": "fine", "text": "The boxes came. 2,850 are packed.", "done": 2850,
             "told": ["Checked again. The boxes came, and 2,850 are packed."]},
            {"id": 2, "seconds": 7, "status": "fine", "text": "4,600 are polished.", "done": 4600,
             "told": ["Called again. 4,600 are polished."]},
        ],
    },
    "steel": {
        "name": "Steel rolling mill",
        "steps": ["Furnace", "Rolling", "Cutting", "Dispatch"],
        "flow": True,
        "orders": [
            {"id": 1, "what": "tonnes of 10 mm bars", "target": 40, "due": date(2026, 12, 26), "value": 2200000, "counts": {
                "Furnace": since(26, 22), "Rolling": since(22, 22), "Cutting": since(20, 22), "Dispatch": since(10, 23)}},
        ],
        "others": [{"id": 5, "name": "Prakash", "task": "Maintenance", "language": "Hindi"}],
        "calls": [
            {"id": 1, "name": "Jignesh", "step": "Furnace", "language": "Gujarati", "seconds": 6,
             "status": "unclear", "text": "No clear time for the next batch.",
             "quote": "થઈ જશે, ચિંતા ના કરો", "quote_lang": "gu", "quote_en": "It will get done, don't worry.",
             "told": ["26 tonnes are heated. We couldn't get a time for the next batch."]},
            {"id": 2, "name": "Vikram", "step": "Rolling", "language": "Hindi", "seconds": 7, "done": 24,
             "status": "stuck", "text": "A bearing on Stand 3 has jammed.",
             "promise": {"what": "New bearing for Stand 3", "who": "Prakash", "by": at(13)},
             "told": ["24 tonnes are rolled. A bearing on Stand 3 has jammed.", "Prakash is fitting a new one by 1 pm."]},
            {"id": 3, "name": "Meena", "step": "Cutting", "language": "Marathi", "seconds": 5,
             "status": "fine", "text": "24 tonnes are cut.", "done": 24},
            {"id": 4, "name": "Harish", "step": "Dispatch", "language": "Hindi", "seconds": 8, "done": 26,
             "status": "stuck", "text": "There is no truck for the next load.",
             "quote": "ट्रक का कुछ पता नहीं है", "quote_lang": "hi", "quote_en": "There is no news about the truck.",
             "told": ["26 tonnes have gone. Nobody has booked the next truck."]},
            {"id": 5, "name": "Prakash", "after": 2, "language": "Hindi", "seconds": 6, "changes": {
                "told": ["Called Prakash to confirm. The bearing will be in by 1 pm."]}},
        ],
        "later": [
            {"id": 2, "seconds": 6, "status": "fine", "text": "Stand 3 is running again.", "done": 25,
             "told": ["Checked again. The bearing is in and Stand 3 is running."]},
            {"id": 1, "seconds": 5, "status": "fine", "text": "The next batch is ready at 3 pm.", "done": 30,
             "told": ["Asked again. The next batch is ready at 3 pm."]},
            {"id": 4, "seconds": 7, "done": 22,
             "told": ["Asked again, because Cutting had finished only 24. Counted again: 22 have gone."]},
        ],
    },
}
FIRST = "moulding"


def people(business=FIRST):
    """The sample team for the Team screen. Numbers starting with 00000 cannot ring anyone."""
    shop = BUSINESSES[business]
    team = [{"id": c["id"], "name": c["name"], "step": c["step"], "task": "", "language": c["language"]}
            for c in shop["calls"] if "step" in c] + [{**p, "step": ""} for p in shop["others"]]
    return [{"manager": "", **p, "phone": f"+91 00000 0000{p['id']}", "consent_at": "yes", "stopped_at": None} for p in team]


def play(calls, elapsed):
    """The state of each call this many seconds in. A call caused by another is unknown until that one is read."""
    free, read, states = [0] * LINES, {}, {}
    for call in calls:
        ready = read[call["after"]] if "after" in call else 0
        line = free.index(min(free))
        start = max(free[line], ready)
        end = free[line] = start + call["seconds"]
        read[call["id"]] = end + (0 if call.get("status") == "no_answer" else THINKING)
        if elapsed >= read[call["id"]]:
            states[call["id"]] = "done"
        elif elapsed >= end:
            states[call["id"]] = "processing"
        elif elapsed >= start:
            states[call["id"]] = "calling"
        elif elapsed >= ready:
            states[call["id"]] = "queued"
    return states


def build(now, business=FIRST, started=None, later=None, sorted_ids=()):
    """started and later are seconds since the epoch, or None. With no round, show a finished one."""
    shop = BUSINESSES[business]
    first = play(shop["calls"], now - started if started and not later else float("inf"))
    second = play(shop["later"], now - later) if later else {}
    clock = LATER if later else NOW

    items, extra = {}, []
    for call in shop["calls"]:
        state = first.get(call["id"])
        if "after" not in call:
            items[call["id"]] = {**call, "phone": None, "order": 1, "state": state, "at": NOW, "tries": 1,
                                 "story": [(today.clock(NOW), line) for line in told(call)] if state == "done" else []}
        elif state == "done":
            asked = items[call["after"]]
            asked.update({**call["changes"], "story": [*asked["story"], *[(today.clock(NOW), line) for line in told(call["changes"])]]})
        elif state:
            extra.append({"id": 90 + call["id"], "name": call["name"], "step": "", "state": state, "extra": True})
    for call in shop["later"]:
        item, state = items[call["id"]], second.get(call["id"])
        if state == "done":
            story = [*item["story"], *[(today.clock(LATER), line) for line in told(call)]]
            item.update({**call, "at": LATER, "tries": 2, "story": story})
        elif state:
            item["state"] = state

    orders = [{**order, "counts": dict(order["counts"])} for order in shop["orders"]]
    for item in items.values():
        item["sorted"] = item["id"] in sorted_ids
        if item["state"] == "done" and "done" in item:
            before = orders[0]["counts"].get(item["step"]) or {"since": NOW.date()}
            orders[0]["counts"][item["step"]] = {**before, "done": item["done"], "at": item["at"]}
    return today.build(orders, [*items.values(), *extra], clock, sample=True, steps=shop["steps"], flow=shop["flow"], leads=shop.get("leads"))


def told(call):
    return call.get("told") or [call.get("text") or "No answer."]
