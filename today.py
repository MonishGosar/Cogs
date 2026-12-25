"""Decides what the owner sees. Orders and answers go in, screens come out. No network, no database.

An order moves through the steps. At each step one person says how much is done and what is in the way.
When something is in the way, the AI gets a promise: who will fix it, and by when. It checks at that time.
The owner is brought in only when the AI cannot settle it.
"""
from datetime import timedelta
from math import ceil

LIVE = ("queued", "calling", "processing")
ANSWERS = ("urgent", "stuck", "unclear", "no_answer", "failed", "asked", "fine")

# What each state is called on screen, the one that matters most first.
WORDS = {
    "urgent": "Call now", "stuck": "Stuck", "unclear": "Not clear",
    "processing": "Reading the answer", "calling": "Calling", "queued": "Next to call",
    "no_answer": "No answer", "failed": "Call did not go through",
    "asked": "Waiting for an answer",
    "waiting": "Waiting for a yes", "none": "Not asked yet",
    "sorted": "Sorted", "fine": "Says it's on track",
}

CHECK_AFTER = timedelta(minutes=15)  # after a promised time
ASK_AGAIN = timedelta(minutes=45)    # after no answer, or an unclear one
OPENS, CLOSES = 9, 20                # calls go out only between these hours
MOST_TRIES = 2                       # calls to one person in a round, before the owner hears about it


# --- Words ----------------------------------------------------------------

# Headline numbers are words: the headline font's "1" looks like an "l".
NUMBERS = """zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen
sixteen seventeen eighteen nineteen twenty twenty-one twenty-two twenty-three twenty-four twenty-five
twenty-six twenty-seven twenty-eight twenty-nine thirty""".split()


def say(number, one="", many=""):
    """say(1, "person is", "people are") gives "One person is"."""
    word = NUMBERS[number].capitalize() if number < len(NUMBERS) else str(number)
    return f"{word} {one if number == 1 else many}".strip()


def count(number):
    """1234567 becomes 12,34,567, the way it is written in India."""
    head, tail = str(number)[:-3], str(number)[-3:]
    pairs = [head[max(i - 2, 0):i] for i in range(len(head), 0, -2)][::-1]
    return ",".join([*pairs, tail])


def rupees(value):
    for size, name in ((10_000_000, "crore"), (100_000, "lakh")):
        if value >= size:
            return f"₹{value / size:.1f}".removesuffix(".0") + f" {name}"
    return f"₹{count(value)}"


def clock(moment):
    return moment.strftime("%I:%M %p").lstrip("0").replace(":00", "").lower()


def day(date, today):
    away = (date - today).days
    names = {-1: "yesterday", 0: "today", 1: "tomorrow"}
    return names.get(away) or (date.strftime("%A") if 1 < away < 7 else f"{date.day} {date:%B}")


def on(date, today):
    return day(date, today) if abs((date - today).days) <= 1 else f"on {day(date, today)}"


def when(moment, now):
    return clock(moment) if moment.date() == now.date() else f"{day(moment.date(), now.date())}, {clock(moment)}"


def at_time(moment, now):
    """"at 2 pm" today, "tomorrow, 9 am" after that."""
    return f"at {clock(moment)}" if moment.date() == now.date() else when(moment, now)


# --- Following up ---------------------------------------------------------

def call_time(moment):
    """The first allowed moment to call, at or after this one."""
    if moment.hour < OPENS:
        return moment.replace(hour=OPENS, minute=0)
    if moment.hour >= CLOSES:
        return (moment + timedelta(days=1)).replace(hour=OPENS, minute=0)
    return moment


def next_call(item):
    """When the AI calls about this again."""
    if item.get("asked_at"):
        return call_time(item["asked_at"] + ASK_AGAIN)
    if item["look"] == "stuck":
        return call_time(item["promise"]["by"] + CHECK_AFTER)
    return call_time(item["at"] + ASK_AGAIN)


def why_owner(item, order, now):
    """Why the owner has to step in, in one sentence. None while the AI can still chase it."""
    if item["look"] == "urgent":
        return "This can't wait."
    if item["look"] == "stuck":
        promise = item.get("promise") or {}
        who, by, was = promise.get("who"), promise.get("by"), promise.get("was")
        if not who or not by:
            return "Nobody has said when this will be fixed."
        if was and by.date() > was.date():
            return f"{who} said {when(was, now)}, and now says {when(by, now)}."
        if promise.get("moved", 0) >= 2:
            return f"{who} has changed the time twice. It is now {when(by, now)}."
        if order and by.date() > order["due"]:
            return f"{who} says {when(by, now)}, which is after the order is due."
        if item.get("asked", 0) >= MOST_TRIES and now >= next_call(item):
            return f"Asked {who} twice, and there is still no answer."
        if not item.get("asked") and now >= next_call(item) + ASK_AGAIN:
            return f"{who} said {when(by, now)}, and we couldn't reach them to check."
    if item["look"] == "asked" and item.get("asked", 0) >= MOST_TRIES and now >= next_call(item):
        return f"Asked {item['name']} twice, and there is no answer yet."
    if item["look"] in ("unclear", "no_answer", "failed") and (item.get("tries", 1) >= MOST_TRIES or (item.get("asked") and now >= next_call(item))):
        return f"Asked {item['name']} twice, and there is still no clear answer."
    return None


def follow_up(item, now):
    """What the AI is chasing, and when it calls next."""
    at = at_time(next_call(item), now)
    if item["look"] == "stuck":
        promise = item["promise"]
        return {"title": promise["what"], "text": f"{promise['who']} said {when(promise['by'], now)}.", "next": f"Checking {at}"}
    if item["look"] == "unclear":
        return {"title": item["text"], "text": f"{item['name']}, {item['step']}", "next": f"Asking again {at}"}
    if item["look"] == "asked":
        return {"title": f"Waiting for {item['name']}.", "text": item["step"] or item.get("task", ""), "next": f"Asking again {at}"}
    return {"title": f"{item['name']} didn't answer.", "text": item["step"], "next": f"Calling again {at}"}


# --- Orders ---------------------------------------------------------------

def finish_day(done, target, since, at):
    """The day a step ends if work keeps its pace so far. None if it has not started or is complete."""
    if not 0 < done < target:
        return None
    days = (at.date() - since).days + 1
    return at.date() + timedelta(days=ceil((target - done) * days / done))


def order_view(order, items, steps, flow, now):
    today, target = now.date(), order["target"]
    line = []
    for name in steps:
        at_step = order["counts"].get(name) or {"done": 0}
        people = [i for i in items if i["step"] == name and i.get("order") in (order["id"], None)]
        done = at_step["done"]
        stopped = any(p["look"] in ("urgent", "stuck") for p in people)
        line.append({
            "name": name, "done": done, "count": f"{count(done)} of {count(target)}", "people": people,
            "percent": min(100, round(100 * done / target)),
            "look": "stopped" if stopped else "complete" if done >= target else "moving" if done else "ahead",
            "ends": finish_day(done, target, at_step.get("since"), at_step.get("at")), "at": at_step.get("at"),
        })
    return {
        "id": order["id"], "title": f"{count(target)} {order['what']}", "due": f"due {day(order['due'], today)}",
        "value": rupees(order["value"]) if order.get("value") else "",
        "line": line, "late": late(order, line, today), "clash": clash(line) if flow else None,
        "stopped": " and ".join(", ".join(step["name"] for step in line if step["look"] == "stopped").rsplit(", ", 1)),
        "finished": f"{line[-1]['count']} done at {line[-1]['name']}" if flow and line else "",
    }


def late(order, line, today):
    """Why this order may miss its date, in plain arithmetic the owner can check. None if it looks fine."""
    unfinished = line and line[-1]["done"] < order["target"]
    if unfinished and order["due"] < today:
        return f"This order was due {on(order['due'], today)}."
    for step in line:  # the first late step is the cause; the ones after it only wait
        if step["ends"] and step["ends"] > order["due"]:
            return f"At this pace, {step['name']} finishes {on(step['ends'], today)}. The order is due {on(order['due'], today)}."
    return None


def clash(line):
    """Two neighbouring steps whose numbers cannot both be true. An older count may only be out of date."""
    for before, after in zip(line, line[1:]):
        if after["done"] > before["done"] and before["at"] and before["at"] >= after["at"]:
            return {"at": after["at"], "text": f"{after['name']} says {count(after['done'])}, but {before['name']} has finished only "
                                               f"{count(before['done'])}."}
    return None


# --- The screens ----------------------------------------------------------

def look(item):
    if item["state"] != "done":
        return item["state"]
    return "sorted" if item.get("sorted") else item["status"] if item.get("status") in ANSWERS else "unclear"


def build(orders, items, now, sample, steps=(), flow=True):
    """Everything the Today and Orders screens show.

    orders: dicts with id, what, target, due, value and counts (step name to done, since, at).
    items: one per person asked, with id, name, step, order, state, status, text, at, tries, promise, story.
    state is waiting, none, queued, calling, processing or done. status counts only once state is done.
    """
    items = [{**item, "look": look(item)} for item in items]
    by_id = {order["id"]: order for order in orders}
    cards = [order_view(order, items, steps, flow, now) for order in orders]
    card_of = {card["id"]: card for card in cards}

    phones = {item["name"]: item.get("phone") for item in items}

    view = {"needs": [], "following": [], "live": [], "well": [], "idle": []}
    for item in items:
        order, card = by_id.get(item.get("order")), card_of.get(item.get("order"))
        reason = why_owner(item, order, now)
        if item["look"] in LIVE:
            view["live"].append(item)
        elif item["look"] in ("none", "waiting"):
            view["idle"].append(item)
        elif reason:
            late_here = card and card["late"] and f" {item['step']} " in card["late"]
            promised = (item.get("promise") or {}).get("who") or item["name"]  # whoever holds the answer
            view["needs"].append({**item, "why": reason, "order_line": order_line(card), "late": card["late"] if late_here else None,
                                  "call": promised, "phone": phones.get(promised)})
        elif item["look"] in ("stuck", "unclear", "no_answer", "failed", "asked"):
            view["following"].append({**item, **follow_up(item, now), "next_at": next_call(item)})
        else:
            view["well"].append(item)
    for card in cards:
        if card["clash"]:
            again = call_time(card["clash"]["at"] + ASK_AGAIN)
            view["following"].append({"id": f"clash-{card['id']}", "title": "Two counts don't match", "text": card["clash"]["text"],
                                      "next": f"Asking both again {at_time(again, now)}", "next_at": again})
    view["needs"].sort(key=lambda item: item["look"] != "urgent")
    view["following"].sort(key=lambda item: item["next_at"])

    view.update(sample=sample, time=clock(now), flow=flow, orders=cards, running=bool(view["live"]),
                next_check=clock(view["following"][0]["next_at"]) if view["following"] else None)
    view["heat"] = 1 if any(i["look"] == "urgent" for i in view["needs"]) else min(0.9, 0.35 + 0.2 * len(view["needs"])) if view["needs"] else 0
    view["headline"] = headline(view)
    view["orders_headline"] = orders_headline(cards)
    view["counts"] = counts(view, items)
    return view


def counts(view, items):
    """The dashboard's four numbers, each with the screen that explains it."""
    # Someone called only to confirm another person's answer is not one more person to hear from.
    asked = [item for item in items if not item.get("extra")]
    answered = sum(item["state"] == "done" and item.get("status") not in ("no_answer", "failed", "asked") for item in asked)
    orders = len(view["orders"])
    return [
        {"name": "Needs you", "number": len(view["needs"]), "of": "", "link": "/today"},
        {"name": "Being followed up", "number": len(view["following"]), "of": "", "link": "/today"},
        {"name": "May be late", "number": sum(bool(o["late"]) for o in view["orders"]), "of": f"of {orders} {'order' if orders == 1 else 'orders'}", "link": "/orders"},
        {"name": "Have answered", "number": answered, "of": f"of {len(asked)} {'person' if len(asked) == 1 else 'people'}", "link": "/today"},
    ]


def setting_up(steps, people, orders):
    """What a new owner still has to do, in order. Empty once all of it is done."""
    todo = [
        {"name": "Set your steps", "text": "The stages every order goes through.", "link": "/steps", "done": bool(steps)},
        {"name": "Add your team", "text": "One person for each step is enough.", "link": "/team", "done": bool(people)},
        {"name": "Add your first order", "text": "How many, and when it is due.", "link": "/orders", "done": bool(orders)},
    ]
    return [] if all(item["done"] for item in todo) else todo


def order_line(card):
    return ", ".join(filter(None, [card["title"], card["due"], card["value"]])) if card else ""


def headline(view):
    """The Today screen's headline: does anything need the owner?"""
    busy = [*view["needs"], *view["following"], *view["live"], *view["well"]]
    if not busy:
        waiting = sum(item["look"] == "waiting" for item in view["idle"])
        if not view["idle"]:
            return ["Add your team to start."]
        if waiting == len(view["idle"]):
            return ["Nobody can be called yet.", say(waiting, "person still needs to say yes.", "people still need to say yes.")]
        return ["Nobody has been asked yet today."]
    out = [say(len(view["needs"]), "thing needs you.", "things need you.")] if view["needs"] else []
    if view["live"]:
        calling = sum(item["look"] == "calling" for item in view["live"])
        return [*out, f"Calling {say(calling, 'person', 'people').lower()}." if calling else "Reading the answers."]
    if view["following"]:
        out = out or ["Nothing needs you right now."]
        return [*out, say(len(view["following"]), "thing is being followed up.", "things are being followed up.")]
    if out:
        return out
    if any(o["late"] or o["clash"] for o in view["orders"]):
        return [orders_headline(view["orders"])[0]]
    # A call tells us what people said, not what is true. And nobody speaks for those we never called.
    if view["idle"]:
        return ["Nobody reported a problem so far.", say(len(view["idle"]), "person was not asked.", "people were not asked.")]
    return ["Nobody reported a problem."]


def summary(view):
    """Today in a few plain sentences, for a message or a page."""
    lines = [" ".join(view["headline"])]
    lines += [f"Needs you: {item['text']} {item['why']}" for item in view["needs"]]
    lines += [f"Being followed up: {item['title']} {item['text']} {item['next']}." for item in view["following"]]
    for order in view["orders"]:
        done = ", ".join(f"{step['name']} {step['count']}" for step in order["line"])
        lines.append(f"{order['title']}, {order['due']}. {order['late'] or ''} {done}".replace("  ", " ").strip())
    return lines


def orders_headline(cards):
    if not cards:
        return ["Add your first order."]
    slow, wrong = sum(bool(c["late"]) for c in cards), sum(bool(c["clash"]) for c in cards)
    out = [say(slow, "order may be late.", "orders may be late.")] if slow else []
    if wrong:
        out.append(f"The counts don't match on {say(wrong, 'order', 'orders').lower()}.")
    if out:
        return out
    if not any(step["done"] for c in cards for step in c["line"]):
        return ["No counts yet."]
    return ["No order looks late."]


def by_step(steps, people):
    """The steps in order, each with its people. People without a step come last, under an empty name."""
    line = [{"name": name, "people": [p for p in people if p["step"] == name]} for name in steps]
    loose = [p for p in people if p["step"] not in steps]
    return [*line, {"name": "", "people": loose}] if loose else line
