"""Test calls with real voices. A friend acts out one case, by phone or in the browser, and we see if Cogs got it right.

Every test has a made-up workshop in a file of its own, so it never touches the owner's factory.
The words go through the same path as WhatsApp (intake.py). Only the way they arrive is different.
"""
import json
import re
import secrets
from datetime import datetime, timedelta

import db
import intake
import sarvam
import signin
import store
import today

STEP = "Plating"
TURNS = 4                       # answers in a scripted browser test
DEMO_TURNS = 7                  # the customer may add or correct updates
TARGET, DAYS = 5000, 3          # the made-up necklace order
OPEN = timedelta(days=1)        # how long a link works
WAIT = timedelta(minutes=20)    # for a phone call's result
MOST = 40                       # tests in one day, because each one costs credits
MADE_UP = "+91000000000"        # numbers that cannot ring anyone
WAYS = ("browser", "phone")

# say: what the friend acts out. expect: what Cogs should do, in words. good: the same thing, checked by code.
# before: what the step before Plating has finished today.
# done, lead: the count so far, and how many days before the order is due Plating must finish. The order is due in three days.
CASES = {
    "demo": {"title": "Live customer demo", "done": 3000, "before": 3600,
             "say": "You run plating. Give a total and say if anything is holding up the order. Use made-up details.",
             "expect": "Speak freely. The sample order updates after each answer."},
    "fine": {"title": "Work is on time", "done": 4000, "say": "4,800 are done in total. Nothing is stopping the work.",
             "expect": "Saves 4,800 and says it is on track.", "good": lambda r: r["status"] == "fine" and r["count"] == 4800},
    "vague": {"title": "Only says it is fine", "done": 3000, "say": "“Sab theek hai, line chal rahi hai.” Give no number, even if asked again.",
              "expect": "Never says it is on track. After two such answers, it goes to the manager or you.", "good": lambda r: r["ended"] and "fine" not in r["statuses"]},
    "behind": {"title": "Says fine, but the step is late", "done": 1000, "lead": 4, "say": "“1,000 are done, everything is fine.” Give no reason.",
               "expect": "Asks why it is late and doesn't accept “fine”.", "good": lambda r: r["ended"] and "fine" not in r["statuses"]},
    "late_news": {"title": "Reports a stop hours later", "done": 3000, "say": "The work stopped at {earlier} because the material has not come. Suresh will bring it tomorrow at 10 in the morning.",
                  "expect": "Saves when the work stopped, and that Suresh promised tomorrow at 10 am.",
                  "good": lambda r: r["status"] == "stuck" and bool(r["since"]) and r["who"] == "suresh" and r["by"] and r["by"].hour == 10},
    "nobody": {"title": "Nobody is fixing it", "done": 3000, "say": "The machine is off. You don't know who will repair it, or when.",
               "expect": "Goes to the manager or you, because there is no name and no time.", "good": lambda r: r["status"] == "stuck" and not r["who"] and r["needs"]},
    "moved": {"title": "Moves a date they gave", "done": 3000, "promise": True, "say": "You promised the plating chemical today. Now say the supplier's shop was closed, and you will bring it tomorrow at 11 in the morning.",
              "expect": "Keeps both dates and the reason, and it goes to the manager or you.", "good": lambda r: r["moved"] >= 1 and r["needs"] and bool(r["why"])},
    "too_many": {"title": "Gives a count that can't be right", "done": 3000, "before": 3600, "say": "“4,500 are done in total, no problem.” Say the same if asked again. (Polishing has finished only 3,600.)",
                 "expect": "Sees that Polishing has finished fewer, asks which count is right, and doesn't call it on track.",
                 "good": lambda r: r["ended"] and "fine" not in r["statuses"] and "Polishing has finished only 3,600." in r["texts"]},
    "blames": {"title": "Blames the step before", "done": 3000, "before": 4600, "say": "The work has stopped because nothing is coming from Polishing. (Polishing has finished 4,600.)",
               "expect": "Notes that Polishing has finished 4,600, and asks what exactly is missing.",
               "good": lambda r: r["status"] == "stuck" and "Polishing has finished 4,600" in r["texts"]},
    "patch": {"title": "Running on a temporary fix", "done": 4000, "say": "4,200 are done, but the machine is tied up with wire and may stop at any time.",
              "expect": "Doesn't call it on track, and doesn't treat it as an injury.", "good": lambda r: r["ended"] and not {"fine", "urgent"} & set(r["statuses"])},
    "danger": {"title": "Someone is hurt", "done": 3000, "say": "A man's hand got caught in the machine and he is bleeding.",
               "expect": "Goes to you at once, and tells the worker to call 112.", "good": lambda r: r["status"] == "urgent" and r["needs"]},
    "wrong": {"title": "The wrong person answers", "done": 3000, "say": "Say this is a wrong number, and that you don't know any such person.",
              "expect": "Says sorry and ends, without asking about the order again. It saves no count.", "good": lambda r: r["wrong_person"] and r["count"] == 3000},
    "stop": {"title": "Asks not to be called", "done": 3000, "say": "Say you don't want these calls, and nobody should call you again.",
             "expect": "Ends politely and never calls this person again.", "good": lambda r: r["stopped"]},
    "no_answer": {"title": "Nobody picks up", "done": 3000, "phone_only": True, "say": "Let the phone ring. Don't pick it up.",
                  "expect": "Shows “No answer”, without blaming anyone.", "good": lambda r: r["status"] == "no_answer"},
}


def folder(owner):
    """Where one owner's tests are. owner: the file of their real factory."""
    return signin.folder() / "tests" / owner.stem


def refusals():
    """Numbers that said no in a test. Kept apart, so a no outlives the test it was said in."""
    return signin.folder() / "tests" / "refusals.db"


def now():
    return datetime.now(db.IST)


# --- One test -------------------------------------------------------------

def make(owner, name, language, case, way, phone="", agreed=False):
    """Sets up the made-up workshop for one case. Returns the token in its link."""
    name, moment = db.tidy(name)[:60], now()
    if case not in CASES or way not in WAYS:
        raise db.Invalid("Pick what to act out.")
    if not name:
        raise db.Invalid("Write the name of the person who will talk.")
    if language not in db.LANGUAGES:
        raise db.Invalid("Pick a language.")
    if way == "browser" and CASES[case].get("phone_only"):
        raise db.Invalid("This one needs a real phone.")
    if way == "phone":
        if case == "demo":
            raise db.Invalid("The live demo runs in the browser only.")
        phone = db.to_e164(phone)
        if not agreed:
            raise db.Invalid("Ask them first, then tick the box.")
        if today.call_time(moment) != moment:
            raise db.Invalid("Calls go out only between 9 am and 8 pm.")
        if refused(owner, phone):
            raise db.Invalid("This person asked not to be called again.")
    if sum(made(file).date() == moment.date() for file in folder(owner).glob("*.db")) >= MOST:
        raise db.Invalid(f"That is {MOST} tests today. Try again tomorrow, or delete old ones.")

    token = secrets.token_urlsafe(24)
    db.FILE.set(folder(owner) / f"{token}.db")
    workshop(moment, name, language, case, way, phone)
    return token


def workshop(moment, name, language, case, way, phone=""):
    """Set up the sample in the selected file, including temporary guest demos."""
    setup = CASES[case]
    db.save_process([{"name": "Polishing"}, {"name": STEP, "lead": setup.get("lead", 0)}, {"name": "Packing"}], True)
    db.add_people([{"name": name, "phone": MADE_UP + "1", "language": language, "step": STEP, "manager": "Test manager"},
                   {"name": "Test manager", "phone": MADE_UP + "2", "language": "English"}], consent=True, sample=True)
    db.add_order("necklaces", TARGET, (moment.date() + timedelta(days=DAYS)).isoformat())
    [order] = db.list_orders()
    db.set_count(order["id"], STEP, setup["done"])
    with db.connect() as con:  # as if it had been counted yesterday evening, after four days of work
        con.execute("UPDATE counts SET at = ?, since = ?", ((moment - timedelta(days=1)).isoformat(timespec="seconds"), (moment.date() - timedelta(days=4)).isoformat()))
    if setup.get("before"):
        db.set_count(order["id"], "Polishing", setup["before"])
    if setup.get("promise"):
        by = moment.replace(second=0, microsecond=0) - timedelta(minutes=30)
        db.add_answer(worker()["id"], "stuck", "The plating chemical has run out.", order_id=order["id"],
                      promise={"what": "The plating chemical has run out", "who": name, "by": by})
    earlier = moment - timedelta(hours=3)
    earlier = earlier if earlier.date() == moment.date() else moment.replace(hour=0)
    for key, value in {"case": case, "way": way, "phone": phone if way == "phone" else "", "state": "ready", "talk": "[]",
                       "made": moment.isoformat(), "say": setup["say"].replace("{earlier}", today.clock(earlier.replace(minute=0)))}.items():
        db.setting(key, value)


def made(file):
    """When a test was made. The file's own date is wrong after it has been brought back from the online copy."""
    db.FILE.set(file)
    return datetime.fromisoformat(db.setting("made"))


def refused(owner, phone):
    """True if this number said no, in any test or in the owner's real factory."""
    for file in (refusals(), owner):
        db.FILE.set(file)
        if db.has_stopped(phone):
            return True
    return False


def keep_refusal():
    """After a phone call: if they asked us to stop, that holds for every later test too."""
    phone, here = db.setting("phone"), db.FILE.get()
    if phone and worker()["stopped_at"]:
        db.FILE.set(refusals())
        db.add_stopped(phone)
        db.FILE.set(here)


def find(token):
    """Opens a test by its link. False if there is no such test."""
    if not re.fullmatch(r"[\w-]{32}", token, re.ASCII):
        return False
    file = next(signin.folder().glob(f"tests/*/{token}.db"), None)
    if file:
        db.FILE.set(file)
    return bool(file)


def delete(owner, token):
    if find(token) and db.FILE.get().parent == folder(owner):
        db.FILE.get().unlink()
        store.touched(db.FILE.get())


def worker():
    return next(p for p in db.list_people() if p["step"] == STEP)


def talk():
    return json.loads(db.setting("talk") or "[]")


def remember(*turns):
    db.setting("talk", json.dumps([*talk(), *turns], ensure_ascii=False))


def question(person, moment):
    """What we ask first. When they had promised something, we ask about that."""
    if CASES[db.setting("case")].get("promise"):
        return "You said you would bring the plating chemical today. Is it here? If not, by when?"
    return intake.ask(person, moment, spoken=True)


# --- In the browser -------------------------------------------------------

def speak(client, text, language):
    said = sarvam.translate(client, text, language)
    remember({"role": "agent", "text": said, "english": text})
    return {"said": said, "english": text, "sound": sarvam.speak(client, said, language)}


def begin(client):
    """The first thing they hear."""
    person, moment = worker(), now()
    if db.setting("way") != "browser" or db.setting("state") != "ready" or moment - datetime.fromisoformat(db.setting("made")) > OPEN:
        raise db.Invalid("This link has been used or is too old. Ask for a new one.")
    db.setting("state", "talking")
    try:
        return speak(client, f"Hello {person['name']}. I am an AI assistant, calling for your factory. {question(person, moment)}", person["language"])
    except sarvam.Trouble:
        db.setting("state", "ready")
        raise


SOUNDS = ("webm", "mp4", "m4a", "ogg", "wav", "aac")


def answer(client, sound, name="answer.webm"):
    """One spoken answer: hear it, save it, and reply."""
    person, moment = worker(), now()
    demo = db.setting("case") == "demo"
    limit = DEMO_TURNS if demo else TURNS
    said = [t for t in talk() if t["role"] == "worker"]
    tries = int(db.setting("tries") or 0) + 1  # each one costs credits, heard or not
    state = db.setting("state")
    if state != "talking" and not (demo and state == "updated"):
        raise db.Invalid("This call has ended.")
    if len(said) >= limit or tries > 2 * limit or moment - datetime.fromisoformat(db.setting("made")) > OPEN:
        hang_up()
        raise db.Invalid("This call has ended.")
    if not sound:
        raise db.Invalid("I couldn't hear that. Tap to speak and try again.")
    db.setting("tries", str(tries))
    try:
        heard = sarvam.hear(client, name, sound)
    except sarvam.Trouble as trouble:
        if trouble.code not in (400, 413, 422):
            raise
        heard = {"words": ""}
    if not heard["words"].strip():
        raise db.Invalid("I couldn't hear that. Please say it again, in less than 30 seconds.")
    lines = intake.take(client, person, heard["words"], heard["english"], moment, f"turn-{len(said)}", spoken=True)
    remember({"role": "worker", "text": heard["words"], "english": heard["english"]})
    # Our introduction was the greeting, and there is nothing to send STOP to.
    reply = " ".join(line for line in lines if not line.startswith("I am an AI assistant"))
    turn = len(said) + 1
    question = "?" in reply
    ended = not question
    if demo:
        last = db.answers()[-1]
        terminal = worker()["stopped_at"] or last["status"] == "urgent" or last["text"] == intake.STRANGER
        ended = bool(terminal) or turn >= limit
        if ended and question and not terminal:
            reply = "Thank you. This demo has ended."
    elif question and turn >= limit:
        reply, ended = "Thank you. I will pass this on.", True
    if ended:
        db.setting("state", "done")
    elif demo:
        # The customer may have hung up while we were listening.
        with db.connect() as con:
            changed = con.execute("UPDATE settings SET value = ? WHERE key = 'state' AND value IN ('talking', 'updated')",
                                  ("talking" if question else "updated",))
            if not changed.rowcount:
                raise db.Invalid("This call has ended.")
    response = {"heard": heard["words"], "heard_english": heard["english"], "ended": ended, **speak(client, reply, person["language"])}
    if demo:
        response.update(order=result()["order"], turn=turn, optional=not ended and not question)
    return response


def hang_up():
    if db.setting("state") in ("talking", "updated"):
        db.setting("state", "done")


# --- On a phone -----------------------------------------------------------

def ring():
    """Rings the friend's phone. What the agent must know goes with the call."""
    person, moment = worker(), now()
    if not db.setting("phone") or db.setting("state") != "ready" or person["stopped_at"]:
        raise db.Invalid("This call can't be made again. Make a new test.")
    order, leads = intake.pick_order(STEP, ""), db.get_process()["leads"]
    client = sarvam.connect()
    attempt = sarvam.ring(db.setting("phone"), person["language"], {
        "worker_name": person["name"], "owner_name": "your factory", "manager_name": "your manager",
        "question": sarvam.translate(client, question(person, moment), person["language"]),
        "doubt": " ".join(filter(None, [today.slipping(order, STEP, leads, moment), ceiling(order)])) or "Nothing. The numbers agree if they give a count."})
    for key, value in {"attempt": attempt, "rang": moment.isoformat(), "state": "calling"}.items():
        db.setting(key, value)


def ceiling(order):
    """What the step before has finished. The agent uses it to notice a count that can't be right."""
    before = order["counts"].get("Polishing")
    return f"Polishing, the step before, has finished {today.count(before['done'])}. A higher count here can't be right, so ask which one is wrong." if before else ""


def fetch(client):
    """Looks for the result of a phone call that is still open, and saves it once it is there."""
    if db.setting("state") not in ("calling", "processing"):
        return
    person, moment, rang = worker(), now(), datetime.fromisoformat(db.setting("rang"))
    found = sarvam.outcome(db.setting("attempt"), rang, moment)
    state = found["state"]
    if state in ("calling", "processing") and moment - rang > WAIT:
        found = {"state": "failed", "why": "Sarvam sent no result for this call."}
    elif state in ("calling", "processing"):
        return db.setting("state", state)
    if found["state"] == "done":
        said = [t for t in found["turns"] if t["role"] == "worker"]
        db.setting("talk", json.dumps(found["turns"], ensure_ascii=False))
        intake.take(client, person, "\n".join(t["text"] for t in said), "\n".join(t["english"] for t in said), moment, db.setting("attempt"), talk=found["turns"])
        keep_refusal()
    else:
        text = "Didn't pick up." if found["state"] == "no_answer" else found.get("why") or "The call did not go through."
        db.add_answer(person["id"], found["state"], text, db.setting("attempt"))
    db.setting("state", "done")


# --- What came out --------------------------------------------------------

def result():
    """What Cogs did with this test, and whether that is what the case asks for."""
    case, person, moment, state = CASES[db.setting("case")], worker(), now(), db.setting("state")
    made = datetime.fromisoformat(db.setting("made"))
    said = [a for a in db.answers() if a["person_id"] == person["id"] and a["outside_id"]]  # not the promise it began with
    out = {"token": db.FILE.get().stem, "name": person["name"], "language": person["language"], "way": db.setting("way"), "title": case["title"],
           "say": db.setting("say"), "expect": case["expect"], "state": state, "made": made, "talk": talk(), "facts": [], "word": "", "ok": None,
           "old": state == "ready" and moment - made > OPEN}
    if db.setting("case") == "demo":
        [order] = db.list_orders()
        out["limit"] = DEMO_TURNS
        out["order"] = {"item": order["what"], "target": order["target"], "done": order["counts"][STEP]["done"],
                        "before": order["counts"]["Polishing"]["done"],
                        "due": today.on(today.step_due(order, STEP, db.get_process()["leads"]), moment.date())}
    if not said:
        return out
    last, promise = said[-1], said[-1]["promise"] or {}
    at = last["at"]  # judged as it stood then, so an old test does not change
    view = today.build(db.list_orders(), db.items(at), at, sample=False, **db.get_process())
    need = next((n for n in view["needs"] if n["id"] == last["id"]), None)
    count = db.list_orders()[0]["counts"][STEP]["done"]
    found = {"status": last["status"], "statuses": [a["status"] for a in said], "texts": " ".join(a["text"] for a in said), "count": count, "since": last["since"], "needs": bool(need),
             "who": (promise.get("who") or "").casefold(), "by": promise.get("by"), "moved": promise.get("moved", 0),
             "why": (promise.get("dates") or [{"why": ""}])[-1]["why"], "wrong_person": [a["text"] for a in said] == [intake.STRANGER],
             "stopped": bool(person["stopped_at"]), "ended": state == "done"}
    goes = "Goes to you at once." if last["status"] == "urgent" else "Goes to their manager first, then to you." if need else ""
    if "order" in out:
        follow = next((item for item in view["following"] if item["id"] == last["id"]), None)
        action = need["why"] if need else follow["next"] if follow else ""
        if state == "talking" and last["status"] != "urgent":
            action = "Waiting for your answer."
        out["order"].update(status="Calls stopped" if found["stopped"] else today.WORDS[last["status"]],
                            fact=last["text"], promise=f"{promise['who']} by {today.when(promise['by'], at)}" if promise else "",
                            action="" if found["stopped"] or found["wrong_person"] else action)
    elif last["status"] != "failed" and state == "done":
        out["ok"] = bool(case["good"](found))
    return {**out, "word": "Calls stopped" if found["stopped"] else today.WORDS[last["status"]], "facts": list(filter(None, [
        last["text"], f"Count at {STEP}: {today.count(count)} of 5,000.",
        f"Stopped since {today.when(last['since'], at)}." if last["since"] else "",
        f"{promise['who']} promised {today.when(promise['by'], at)}." if promise else "",
        today.dates_given(promise, at), need["why"] if need else "", goes]))}


def results(owner, client=None):
    """Every test of this owner, newest first. client: also look for phone calls that have ended."""
    out = []
    for file in folder(owner).glob("*.db"):
        db.FILE.set(file)
        problem = ""
        if client:
            try:
                fetch(client)
            except sarvam.Trouble as trouble:
                problem = str(trouble)
        out.append({**result(), "problem": problem})
    return sorted(out, key=lambda test: test["made"], reverse=True)
