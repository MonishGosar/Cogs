"""From what someone said to what it changes. WhatsApp uses it now; phone calls will use the same path.

Sarvam reads the words. Plain code decides what they change, and every reply is built from what was saved.
"""
import db
import judge
import sarvam
import today

QUESTION = "How many are done at {step}, in total? Is anything in the way? Who will fix it, and by when?"
WORST_FIRST = ("urgent", "stuck", "unclear", "fine")


def read(client, step, words, english, now, asked=None):
    """The status, the count and the promise in one message. asked: our last question, if it was a special one."""
    asked = {"speaker": "assistant", "text": asked or QUESTION.format(step=step or "your work")}
    # Judged twice, on their own words and on the English. If the two differ, the more worrying one counts.
    statuses = []
    for text in dict.fromkeys((words, english)):
        found = sarvam.answers(client, [asked, {"speaker": "worker", "text": text}]) if text.strip() else None
        statuses.append(judge.decide(found, [{"role": "worker", "text": text}], enough=1))
    status = min(statuses, key=WORST_FIRST.index)

    turns = [asked, {"speaker": "worker", "text": words}]
    if english != words:
        turns.append({"speaker": "worker, in English", "text": english})
    return {"status": status, **sarvam.details(client, turns, now)}


def take(client, person, words, english, now, outside_id=None):
    """Saves what this person said, updates the order, and returns our reply in short English sentences."""
    mine = [a for a in db.answers() if a["person_id"] == person["id"] and a["status"] != "asked"]
    before = mine[-1] if mine and mine[-1]["status"] == "stuck" and not mine[-1]["sorted_at"] else None  # their problem, if it is still open
    found = read(client, person["step"], words, english, now, f"You said: {before['text']} Is it fixed? If not, who will fix it, and by when?" if before else None)
    order = pick_order(person["step"], f"{words} {english}")
    if before and found["by"] and found["status"] in ("unclear", "fine"):
        found["status"] = "stuck"  # "Suresh, by 2" answers our question; the problem is still there until then
    if before and found["status"] == "stuck" and not found["problem"]:
        found["problem"] = before["what"] or before["text"]
    lines, held = settle(person, found, now)
    if held and found["status"] != "urgent":
        found["status"] = "fine"  # they spoke about someone else's problem, which has just been updated
    promise = {"what": found["problem"] or "This", "who": found["who"] or person["name"], "by": found["by"]} if found["by"] else None
    old = before and before["promise"]
    if promise and old and promise["who"].casefold() == old["who"].casefold() and promise["by"] != old["by"]:
        promise.update(was=old["was"] or old["by"], moved=old["moved"] + 1)

    counted = None
    if found["done"] is not None and order:
        counted = new_count(order, person["step"], found["done"], found["counted"])
        if counted > order["target"]:
            lines.append(f"The order is for {today.count(order['target'])} {order['what']}. Please send the total number again.")
            counted = None
    fact = " ".join(filter(None, [sentence(found["problem"]), f"{today.count(counted)} are done." if counted is not None else ""])) or english[:200] or "No words were heard."
    if not db.add_answer(person["id"], found["status"], fact, outside_id, order and order["id"], words, english, promise if found["status"] == "stuck" else None):
        return []  # this message was already saved
    if counted is not None:
        db.set_count(order["id"], person["step"], counted)
        lines.append(f"Noted. {today.count(counted)} of {today.count(order['target'])} {order['what']} are done at {person['step']}, in total. "
                     "If this is wrong, send the right total.")

    if found["status"] == "urgent":
        lines.insert(0, "If anyone is hurt or in danger, get help from people nearby and call 112 now. Phone the owner yourself too.")
    elif found["status"] == "stuck":
        lines.append(f"{promise['who']} will fix it by {today.when(promise['by'], now)}. We will check then." if promise else "Who will fix this, and by when?")
    elif found["status"] == "unclear":
        lines.append(QUESTION.format(step=person["step"] or "your work"))
    if not mine:
        lines.insert(0, "I am an AI assistant for your factory. The owner reads these answers. Send STOP to end them.")
    return lines or ["Thank you. Noted."]


def sentence(text):
    text = text.strip().rstrip(".")
    return f"{text[0].upper()}{text[1:]}." if text else ""


def pick_order(step, said):
    """The order they named, or else the one due first that is not finished at their step."""
    open_ = [o for o in db.list_orders() if step and (o["counts"].get(step) or {"done": 0})["done"] < o["target"]]
    named = [o for o in open_ if any(len(word) > 3 and word.rstrip("s") in said.casefold() for word in o["what"].casefold().split())]
    return (named or open_ or [None])[0]


def new_count(order, step, number, counted):
    """The new total. "350 today" is added to yesterday's count. A bare number below the count we have must be today's."""
    before = order["counts"].get(step) or {"done": 0, "base": 0}
    if counted == "today" or (counted == "unknown" and number < before["done"]):
        return before["base"] + number
    return number


def settle(person, found, now):
    """When this person had promised something for someone else, their answer changes that promise. Says if it did."""
    lines, held = [], False
    for answer in db.answers():
        promise = answer["promise"]
        waiting = promise and answer["status"] == "stuck" and not answer["sorted_at"] and answer["person_id"] != person["id"]
        if not waiting or promise["who"].casefold() != person["name"].casefold():
            continue
        if found["by"] and found["by"] != promise["by"]:
            db.move_promise(answer["id"], found["by"])
            lines.append(f"Noted. {sentence(promise['what'])[:-1]}: {today.when(found['by'], now)}. We will check then.")
            held = True
        elif found["status"] == "fine":
            db.sort_answer(answer["id"])
            lines.append(f"Good. {sentence(promise['what'])[:-1]} is marked as sorted.")
            held = True
    return lines, held
