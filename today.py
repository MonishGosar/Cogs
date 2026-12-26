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
MANAGER_HAS = timedelta(hours=2)      # to sort it out before the owner hears
DECIDED = timedelta(hours=2)          # after the owner decides, before we check on it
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
    if item.get("decided_at"):
        return call_time(item["decided_at"] + DECIDED)
    if item["look"] == "stuck":
        return call_time(item["promise"]["by"] + CHECK_AFTER)
    return call_time(item["at"] + ASK_AGAIN)


def why_owner(item, order, now, leads=None):
    """Why the owner has to step in, in one sentence. None while the AI can still chase it."""
    if item["look"] == "urgent":
        return "This can't wait."
    if item.get("decided_at"):
        if item.get("asked", 0) >= MOST_TRIES and now >= next_call(item):
            return f"You decided: {item['decision']}. Asked {item['name']} twice, and there is still no answer."
        if not item.get("asked") and now >= next_call(item) + ASK_AGAIN:
            return f"You decided: {item['decision']}. We couldn't reach {item['name']} to check."
        return None
    if item["look"] == "stuck":
        promise = item.get("promise") or {}
        who, by, was = promise.get("who"), promise.get("by"), promise.get("was")
        if not who or not by:
            return "Nobody has said when this will be fixed."
        if was and by.date() > was.date():
            return f"{who} said {when(was, now)}, and now says {when(by, now)}."
        if promise.get("moved", 0) >= 2:
            return f"{who} has changed the time twice. It is now {when(by, now)}."
        if order and by.date() > step_due(order, item["step"], leads):
            early = step_due(order, item["step"], leads) < order["due"]
            return f"{who} says {when(by, now)}, which is after {item['step'] if early else 'the order'} is due."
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
    if item.get("decided_at"):
        return {"title": item["text"], "text": f"You decided: {item['decision']}.", "next": f"Checking {at}"}
    if item["look"] == "stuck":
        promise = item["promise"]
        return {"title": promise["what"], "text": f"{promise['who']} said {when(promise['by'], now)}.", "next": f"Checking {at}"}
    if item["look"] == "unclear":
        return {"title": item["text"], "text": f"{item['name']}, {item['step']}", "next": f"Asking again {at}"}
    if item["look"] == "asked":
        return {"title": f"Waiting for {item['name']}.", "text": item["step"] or item.get("task", ""), "next": f"Asking again {at}"}
    return {"title": f"{item['name']} didn't answer.", "text": item["step"], "next": f"Calling again {at}"}


def with_manager(item, now):
    """When the owner hears, if a manager was told and still has time. None if it is the owner's now."""
    if item["look"] == "urgent" or not item.get("told_at"):
        return None
    until = call_time(item["told_at"] + MANAGER_HAS)
    return until if now < until else None


def dates_given(promise, now):
    """Every date given for one promise, in order, with the reason for each change. Empty if it never moved."""
    dates = (promise or {}).get("dates") or []
    if len(dates) < 2:
        return ""
    return "Dates given: " + ", then ".join(when(d["by"], now) + (f" ({d['why'].rstrip('.')})" if d["why"] else "") for d in dates) + "."


def date_note(promise, now):
    """What the owner's card adds. After one change it already names both dates, so only the reason is new."""
    dates = (promise or {}).get("dates") or []
    if len(dates) == 2:
        return f"Reason: {dates[1]['why'].rstrip('.')}." if dates[1]["why"] else ""
    return dates_given(promise, now)


def nudge(item, ask, boss):
    """What we write when we check again. It gets firmer the second time, says who hears next, and never blames."""
    if item.get("decided_at"):
        ask = f"The owner has decided: {item['decision'].rstrip('.')}. Is it done? If not, by when?"
    elif item["look"] == "stuck":
        ask = f"{sentence(item['promise']['what'])} Is it done? If not, by when?"
    if item.get("asked"):
        return f"I am asking a second time, because other people's work is waiting. {ask} Without a clear answer I will tell {boss}."
    return ask


def sentence(text):
    text = text.strip().rstrip(".")
    return f"{text[0].upper()}{text[1:]}." if text else ""


# --- Orders ---------------------------------------------------------------

def finish_day(done, target, since, at):
    """The day a step ends if work keeps its pace so far. None if it has not started or is complete."""
    if not 0 < done < target:
        return None
    days = (at.date() - since).days + 1
    return at.date() + timedelta(days=ceil((target - done) * days / done))


def step_due(order, step, leads):
    """The day this step must finish: some days before the order is due."""
    return order["due"] - timedelta(days=(leads or {}).get(step, 0))


def behind(step, done, order, due, ends, today):
    """Why one step is behind its date, in plain arithmetic. None if it looks fine."""
    if done >= order["target"]:
        return None
    if due < today:
        return f"{step} was due {on(due, today)}."
    if ends and ends > due:
        return f"At this pace, {step} finishes {on(ends, today)}. {'It' if due < order['due'] else 'The order'} is due {on(due, today)}."
    return None


def slipping(order, step, leads, now):
    """What does not fit with "all is fine" at this step. None if the numbers agree with it."""
    at_step, today = order["counts"].get(step) or {"done": 0}, now.date()
    done = at_step["done"]
    ends = finish_day(done, order["target"], at_step.get("since"), at_step.get("at"))
    due = step_due(order, step, leads)
    same = 0 < done < order["target"] and at_step["at"].date() == today and at_step["since"] < today and at_step.get("base") == done
    if same and due >= today:
        return f"The count is still {count(done)}, the same as before today."
    return behind(step, done, order, due, ends, today)


# --- The whole picture ----------------------------------------------------

JUMP = 3  # times the usual day's work, before we ask if a count is right


def names(step, said):
    """Whether these words speak about that step. "Mixing" is enough for "Material mixing"."""
    said = said.casefold()
    return any(len(word) > 4 and word in said for word in step.casefold().split())


def against(order, step, done, stuck, said, steps, flow, items, now):
    """What the rest of the factory says that doesn't fit with this answer, as (fact, question). None if it all fits.

    One person can be wrong, mistaken or misheard. The people before and after them, and their own past pace, know more.
    It only ever states what others reported. It never says that anyone lied.

    done: the new total, or None. stuck: whether they reported a problem. said: their words, in both languages.
    """
    if step not in steps:
        return None
    place, today = steps.index(step), now.date()
    before = steps[place - 1] if flow and place else None
    ahead, own = order["counts"].get(before), order["counts"].get(step)
    fresh = ahead and ahead["at"].date() == today  # an older count is out of date, not wrong
    if done is not None and fresh and done > ahead["done"]:
        return f"{before} has finished only {count(ahead['done'])}.", "Which count is right?"
    here = done if done is not None else own["done"] if own else 0
    if stuck and fresh and ahead["done"] > here and names(before, said):
        return f"{before} has finished {count(ahead['done'])}, and {count(here)} are done at {step}.", "What exactly is missing?"
    if not stuck:
        for item in items:
            if item.get("step") not in (step, "", None) and item.get("status") == "stuck" and not item.get("sorted") and names(step, item["text"]):
                return f"{item['step']} says: {sentence(item['text'])}", f"What is holding it up at {step}?"
    if done is not None and own and own["at"].date() < today:
        days, gap = (own["at"].date() - own["since"]).days + 1, (today - own["at"].date()).days
        usual, added = own["done"] / days, done - own["done"]
        if days > 1 and usual and added > JUMP * usual * gap:
            return f"That is {count(added)} more since the last count. Before, it was about {count(round(usual))} a day.", "Is that right?"
    return None


def question(step, order, leads, now, spoken=False):
    """What we ask. It starts with the last count and the date, so "it is fine" does not answer it.

    spoken: a call asks less at once, because nobody can read it again.
    """
    ask = f"How many {order['what'] if order else 'pieces'} are done at {step or 'your work'}, in total? Is anything stopping the work?" + ("" if spoken else " Who will fix it, and by when?")
    if not order:
        return ask
    done, due, today = (order["counts"].get(step) or {"done": 0})["done"], step_due(order, step, leads), now.date()
    last = f"the last count at {step} is {count(done)}" if done else f"there is no count from {step} yet"
    return f"{count(order['target'])} {order['what']}: {last}. {step} {'was due' if due < today else 'must finish'} {on(due, today)}. {ask}"


def order_view(order, items, steps, flow, now, leads=None):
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
            "due": step_due(order, name, leads), "due_text": f"Due {day(step_due(order, name, leads), today)}" if leads else "",
        })
    late_step, late_text = late(order, line, today)
    return {
        "id": order["id"], "title": f"{count(target)} {order['what']}", "due": f"due {day(order['due'], today)}",
        "value": rupees(order["value"]) if order.get("value") else "",
        "line": line, "late": late_text, "late_step": late_step, "clash": clash(line) if flow else None,
        "stopped": " and ".join(", ".join(step["name"] for step in line if step["look"] == "stopped").rsplit(", ", 1)),
        "finished": f"{line[-1]['count']} done at {line[-1]['name']}" if flow and line else "",
    }


def late(order, line, today):
    """The step that makes this order late, and why, in arithmetic the owner can check. Both None if it looks fine."""
    unfinished = line and line[-1]["done"] < order["target"]
    if unfinished and order["due"] < today:
        return None, f"This order was due {on(order['due'], today)}."
    for step in line:  # the first late step is the cause; the ones after it only wait
        why = behind(step["name"], step["done"], order, step["due"], step["ends"], today)
        if why:
            return step["name"], why
    return None, None


def clash(line):
    """Two neighbouring steps whose numbers cannot both be true. An older count may only be out of date."""
    for before, after in zip(line, line[1:]):
        if after["done"] > before["done"] and before["at"] and before["at"] >= after["at"]:
            return {"at": after["at"], "steps": (before["name"], after["name"]), "text": f"{after['name']} says {count(after['done'])}, but {before['name']} has finished only "
                                               f"{count(before['done'])}."}
    return None


# --- The screens ----------------------------------------------------------

def look(item):
    if item["state"] != "done":
        return item["state"]
    return "sorted" if item.get("sorted") else item["status"] if item.get("status") in ANSWERS else "unclear"


def build(orders, items, now, sample, steps=(), flow=True, leads=None):
    """Everything the Today and Orders screens show.

    orders: dicts with id, what, target, due, value and counts (step name to done, since, at).
    items: one per person asked, with id, name, step, order, state, status, text, at, tries, promise, since, story.
    leads: step name to how many days before the order is due it must finish.
    state is waiting, none, queued, calling, processing or done. status counts only once state is done.
    """
    items = [{**item, "look": look(item)} for item in items]
    by_id = {order["id"]: order for order in orders}
    cards = [order_view(order, items, steps, flow, now, leads) for order in orders]
    card_of = {card["id"]: card for card in cards}

    phones = {item["name"]: item.get("phone") for item in items}

    view = {"needs": [], "following": [], "live": [], "well": [], "idle": []}
    for item in items:
        order, card = by_id.get(item.get("order")), card_of.get(item.get("order"))
        reason = why_owner(item, order, now, leads)
        until = reason and with_manager(item, now)
        if item["look"] in LIVE:
            view["live"].append(item)
        elif item["look"] in ("none", "waiting"):
            view["idle"].append(item)
        elif until:
            view["following"].append({**item, "title": item["text"], "text": f"{reason} {item['manager']} was told at {clock(item['told_at'])}.",
                                      "next": f"You hear {at_time(until, now)} if it is still open", "next_at": until})
        elif reason:
            late_here = card and card["late_step"] and card["late_step"] == item["step"]
            promised = (item.get("promise") or {}).get("who") or item["name"]  # whoever holds the answer
            view["needs"].append({**item, "why": reason, "order_line": order_line(card), "late": card["late"] if late_here else None,
                                  "stopped": f"Stopped since {when(item['since'], now)}." if item.get("since") else "",
                                  "dates": date_note(item.get("promise"), now), "call": promised, "phone": phones.get(promised)})
        elif item["look"] in ("stuck", "unclear", "no_answer", "failed", "asked"):
            view["following"].append({**item, **follow_up(item, now), "next_at": next_call(item)})
        else:
            view["well"].append(item)
    for card in cards:
        if card["clash"]:
            again = call_time(card["clash"]["at"] + ASK_AGAIN)
            view["following"].append({"id": f"clash-{card['id']}", "title": "Two counts don't match", "text": card["clash"]["text"], "steps": card["clash"]["steps"],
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
    lines += [" ".join(filter(None, ["Needs you:", item["text"], item["stopped"], item["why"], item["dates"]])) for item in view["needs"]]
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


def chart(people):
    """Who reports to whom, as people inside people. Empty if nobody has a manager."""
    if not any(p.get("manager_id") for p in people):
        return []
    ids, shown = {p["id"] for p in people}, set()

    def under(manager):
        rows = [p for p in people if (p.get("manager_id") if p.get("manager_id") in ids else None) == manager and p["id"] not in shown]
        shown.update(p["id"] for p in rows)
        return [{**p, "people": under(p["id"])} for p in rows]

    top = under(None)
    # Two people who report to each other are under nobody. Show them at the top so that nobody disappears.
    return top + [{**p, "people": []} for p in people if p["id"] not in shown]


def by_step(steps, people):
    """The steps in order, each with its people. People without a step come last, under an empty name."""
    line = [{"name": name, "people": [p for p in people if p["step"] == name]} for name in steps]
    loose = [p for p in people if p["step"] not in steps]
    return [*line, {"name": "", "people": loose}] if loose else line
