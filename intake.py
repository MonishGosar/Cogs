"""From what someone said to what it changes. WhatsApp uses it now; phone calls will use the same path.

Sarvam reads the words. Plain code decides what they change, and every reply is built from what was saved.
"""
import db
import judge
import sarvam
import today

QUESTION = "How many are done at {step}, in total? Is anything stopping the work? Who will fix it, and by when?"
STRANGER = "Someone else answered."
WORST_FIRST = ("urgent", "stuck", "unclear", "fine")


def read(client, step, words, english, now, asked=None, talk=None, name=""):
    """The status, the count and the promise in one message, or in a whole call.

    name: who we asked, so that a stranger who answers can be told apart.
    asked: our last question, if it was a special one.
    talk: every turn of a call, each with role (agent or worker), text and english.
    """
    asked, enough = f"Hello {name}. ".replace("Hello . ", "") + (asked or QUESTION.format(step=step or "your work")), judge.ENOUGH_TURNS if talk else 1
    if not talk:
        talk = [{"role": "agent", "text": asked, "english": asked}, {"role": "worker", "text": words, "english": english}]
    said = lambda key: [{"speaker": "worker" if t["role"] == "worker" else "assistant", "text": t[key]} for t in talk]

    # Judged twice, on their own words and on the English. If the two differ, the more worrying one counts.
    versions = [said("text")] + ([said("english")] if said("english") != said("text") else [])
    spoken = lambda turns: any(t["speaker"] == "worker" and t["text"].strip() for t in turns)

    form = []
    for turn in talk:
        form.append({"speaker": "worker" if turn["role"] == "worker" else "assistant", "text": turn["text" if turn["role"] == "worker" else "english"]})
        if turn["role"] == "worker" and turn["english"] != turn["text"]:
            form.append({"speaker": "worker, in English", "text": turn["english"]})
    details, *judged = sarvam.together(lambda: sarvam.details(client, form, now),
                                       *[lambda turns=turns: sarvam.answers(client, turns) if spoken(turns) else None for turns in versions])
    statuses = [judge.decide(found, [{"role": t["speaker"], "text": t["text"]} for t in turns], enough=enough) for found, turns in zip(judged, versions)]
    return {"status": min(statuses, key=WORST_FIRST.index), "stop": any(map(judge.wants_no_calls, judged)),
            "wrong_person": any(map(judge.is_wrong_person, judged)), **details}


def boss(person):
    """Who hears next when this person can't settle it."""
    return f"{person['manager']} or the owner" if person.get("manager") else "the owner"  # a manager may be out of reach


def ask(person, now, spoken=False):
    """The question for this person today, with the last count and the date in it."""
    return today.question(person["step"], pick_order(person["step"], ""), db.get_process()["leads"], now, spoken)


def behind(order, step, counted, now):
    """What does not fit with "all is fine", once this count is in."""
    old = order["counts"].get(step) or {"done": 0, "base": 0, "since": now.date()}
    new = old if counted is None else {**old, "done": counted, "at": now}
    return today.slipping({**order, "counts": {**order["counts"], step: new}}, step, db.get_process()["leads"], now)


def take(client, person, words, english, now, outside_id=None, talk=None, spoken=False):
    """Saves what this person said, updates the order, and returns our reply in short English sentences.

    spoken: the reply is read aloud, so it repeats less.
    talk: every turn, when this was a whole call. Nobody hears the reply then.
    """
    mine = [a for a in db.answers() if a["person_id"] == person["id"] and a["status"] != "asked"]
    before = mine[-1] if mine and mine[-1]["status"] == "stuck" and not mine[-1]["sorted_at"] else None  # their problem, if it is still open
    found = read(client, person["step"], words, english, now, f"You said: {before['text']} Is it fixed? If not, who will fix it, and by when?" if before else None, talk, person["name"])
    if found["stop"]:
        db.stop_person(person["id"])
    if found["status"] != "urgent" and (found["stop"] or found["wrong_person"]):
        # Nothing about the order is said to someone who may be a stranger, or who wants to be left alone.
        fact = "Asked us not to call again." if found["stop"] else STRANGER
        saved = db.add_answer(person["id"], "unclear", fact, outside_id, words=words, english=english)
        return [] if not saved else ["You won't get any more calls or messages from us."] if found["stop"] else ["Sorry, I have the wrong person. Thank you."]
    if before and found["by"] and found["status"] in ("unclear", "fine"):
        found["status"] = "stuck"  # "Suresh, by 2" answers our question; the problem is still there until then
    if before and found["status"] == "unclear":
        found["status"] = "stuck"  # a problem stays open until someone clearly says it is solved
    if before and found["status"] == "stuck" and not found["problem"]:
        found["problem"] = before["what"] or before["text"]
    lines, held = settle(person, found, now)
    if held and found["status"] != "urgent":
        found["status"] = "fine"  # they spoke about someone else's problem, which has just been updated
    order = pick_order(person["step"], f"{words} {english}")
    counted, wrong = None, ""
    if found["done"] is not None and order:
        counted = new_count(order, person["step"], found["done"], found["counted"])
        if counted > order["target"]:
            wrong, counted = f"The order is for {today.count(order['target'])} {order['what']}. What is the right total?", None

    # One answer is checked against everyone else's, and against this person's own pace.
    process = db.get_process()
    doubt = today.against(order, person["step"], counted, found["status"] == "stuck", f"{words} {english} {found['problem']}", process["steps"],
                          process["flow"], db.items(now), now) if order and not held and found["status"] != "urgent" else None
    if doubt and found["status"] == "fine":
        found["status"] = "unclear"

    # "It is fine" is not taken as an answer while the numbers say the step is late or has not moved.
    slip = behind(order, person["step"], counted, now) if found["status"] == "fine" and order and not held else None
    if slip and found["by"]:
        found["status"], found["problem"] = "stuck", found["problem"] or f"Finishing {person['step']}"
    elif slip:
        found["status"] = "unclear"
    promise = {"what": found["problem"] or "This", "who": found["who"] or person["name"], "by": found["by"]} if found["by"] else None
    old = before and before["promise"]
    if promise and old and promise["who"].casefold() == old["who"].casefold() and promise["by"] != old["by"]:
        promise.update(was=old["was"] or old["by"], moved=old["moved"] + 1, dates=[*old["dates"], {"by": promise["by"], "why": found["cause"]}])

    since = (found["since"] or (before and before["since"])) if found["status"] == "stuck" else None
    if wrong:
        lines.append(wrong)
    fact = " ".join(filter(None, [sentence(found["problem"]), f"{today.count(counted)} are done." if counted is not None else "",
                                  doubt[0] if doubt and doubt[0] not in found["problem"] else "", "No reason given for the delay." if slip and found["status"] == "unclear" else ""])) or english[:200] or "No words were heard."
    if not db.add_answer(person["id"], found["status"], fact, outside_id, order and order["id"], words, english, promise if found["status"] == "stuck" else None, since=since):
        return []  # this message was already saved
    if counted is not None:
        db.set_count(order["id"], person["step"], counted)
        lines.append(f"Noted. {today.count(counted)} of {today.count(order['target'])} {order['what']} are done at {person['step']}, in total. "
                     "If this is wrong, tell me the right total.")

    if found["status"] == "urgent":
        lines.insert(0, "If anyone is hurt or in danger, get help from people nearby and call 112 now. Phone the owner yourself too.")
    elif found["status"] == "stuck":
        if promise and promise.get("was") and promise["by"].date() > promise["was"].date():
            lines.append(f"The first date was {today.when(promise['was'], now)}. I will tell {boss(person)} that the date has changed.")
        if doubt and not (before and doubt[0] in before["text"]):  # said once is enough
            lines.append(" ".join(doubt))
        lines.append(f"{promise['who']} will fix it by {today.when(promise['by'], now)}. We will check then." if promise else
                     f"I still don't know who will fix it, so I will tell {boss(person)}." if before and not old else "Who will fix this, and by when?" + ("" if since else " When did it stop?"))
    elif found["status"] == "unclear" and mine and mine[-1]["status"] == "unclear" and mine[-1]["at"].date() == now.date():
        lines.append(f"{doubt[0]} The two don't match, so I will tell {boss(person)}." if doubt else
                     f"I still don't have a clear answer, so I will tell {boss(person)}. If anything is stopping the work, tell me at any time.")
    elif doubt:
        lines.append(" ".join(doubt))
    elif slip:
        lines.append(f"{slip} What is the reason for the delay, and by when will it finish?")
    elif found["status"] == "unclear":
        lines.append(f"I need the number to write it down. How many {order['what']} are done at {person['step']}, in total? Is anything stopping the work?"
                     if spoken and order else ask(person, now))
    if not mine:
        lines.insert(0, "I am an AI assistant for your factory. The owner reads these answers. If work stops, tell me straight away. Send STOP to end these messages.")
    return lines or ["Thank you. Noted."]


sentence = today.sentence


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
    team = {p["id"]: p["manager_id"] for p in db.list_people()}
    for answer in db.answers():
        promise = answer["promise"]
        waiting = promise and answer["status"] == "stuck" and not answer["sorted_at"] and answer["person_id"] != person["id"]
        # A manager we told may give the new date too. One with a step of their own may only mean that step.
        manages = waiting and answer["told_at"] and not person["step"] and team.get(answer["person_id"]) == person["id"]
        if not waiting or (promise["who"].casefold() != person["name"].casefold() and not manages):
            continue
        if found["by"] and found["by"] != promise["by"]:
            db.move_promise(answer["id"], found["by"], found["cause"])
            lines.append(f"Noted. {sentence(promise['what'])[:-1]}: {today.when(found['by'], now)}. We will check then.")
            held = True
        elif found["status"] == "fine":
            db.sort_answer(answer["id"])
            lines.append(f"Good. {sentence(promise['what'])[:-1]} is marked as sorted.")
            held = True
    return lines, held
