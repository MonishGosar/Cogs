"""WhatsApp through Twilio. Workers send a voice note or a text; we read it, reply, and check on promises.

It asks Twilio for new messages every few seconds. So it needs no public address, and nobody can send it fake ones.
WhatsApp lets us write freely only for 24 hours after someone's last message, so we never write first.
"""
import logging
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import httpx

import db
import intake
import sarvam
import signin
import today

web = httpx.Client(timeout=20, follow_redirects=True)
log = logging.getLogger("uvicorn.error")
API = "https://api.twilio.com/2010-04-01/Accounts"
EVERY = 5                         # seconds between looks at the inbox
GAP = 3                           # the sandbox may send one message every three seconds
WINDOW = timedelta(hours=23)      # a little less than WhatsApp's 24
OLDEST = timedelta(hours=12)      # older messages are left alone
LARGEST = 5_000_000               # bytes in one voice note
STOP = {"stop", "unsubscribe", "band karo", "बंद करो", "बंद करा", "બંધ કરો"}
MOST_FAILS = 3                    # tries for one message before it is set aside
last_sent = 0.0
fails = {}


class Trouble(Exception):
    pass


def ready():
    return bool(os.environ.get("TWILIO_ACCOUNT_SID") and os.environ.get("TWILIO_AUTH_TOKEN"))


def number():
    return os.environ.get("WHATSAPP_NUMBER") or "+14155238886"  # Twilio's shared sandbox number


def file():
    """The one factory these messages belong to: the account named in WHATSAPP_ACCOUNT, or the private link's."""
    email = os.environ.get("WHATSAPP_ACCOUNT", "")
    return signin.file_of(email) if email else Path(os.environ.get("ATKA_DB", "atka.db"))


def serves():
    """True if the factory open right now is the one WhatsApp belongs to."""
    return ready() and db.FILE.get(None) == file()


def twilio(method, address, **more):
    sid = os.environ["TWILIO_ACCOUNT_SID"]
    url = address if address.startswith("https://api.twilio.com/") else f"{API}/{sid}/{address}"
    try:
        answer = web.request(method, url, auth=(sid, os.environ["TWILIO_AUTH_TOKEN"]), **more)
    except httpx.HTTPError as error:
        raise Trouble("Could not reach Twilio.") from error
    if answer.status_code >= 400:
        raise Trouble({401: "Twilio refused the account details. Check .env."}.get(answer.status_code, f"Twilio answered with error {answer.status_code}."))
    return answer


# --- Reading --------------------------------------------------------------

def inbox(now):
    """New messages to our number, oldest first."""
    since = (now - OLDEST).astimezone(timezone.utc)
    listed = twilio("GET", "Messages.json", params={"To": f"whatsapp:{number()}", "DateSent>": f"{since:%Y-%m-%d}", "PageSize": 100}).json()
    fresh = [m for m in listed.get("messages", []) if m.get("direction") == "inbound" and sent_at(m) >= since and not db.is_handled(m["sid"])]
    return sorted(fresh, key=sent_at)


def sent_at(message):
    return parsedate_to_datetime(message.get("date_sent") or message["date_created"])


def voice(message):
    """The voice note in a message as (address, bytes), or None."""
    if not int(message.get("num_media") or 0):
        return None
    for media in twilio("GET", f"Messages/{message['sid']}/Media.json").json().get("media_list", []):
        if media["content_type"].startswith("audio/"):
            address = "https://api.twilio.com" + media["uri"].removesuffix(".json")
            sound = twilio("GET", address).content
            return (address, sound) if len(sound) <= LARGEST else None
    return None


def handle(client, message, now):
    """One message, from arrival to reply."""
    phone = message["from"].removeprefix("whatsapp:")
    person = db.person_with(phone)
    if phone == owner():
        db.setting("owner_heard", now.isoformat())  # WhatsApp now lets us write to them for a day
        if not person:
            return send({"phone": phone}, "You will get a message here as soon as something needs you.")
    if not person or person["stopped_at"]:
        return  # strangers, and people who asked us to stop, are left alone
    body = (message.get("body") or "").strip()
    if body.casefold() in STOP:
        db.stop_person(person["id"])
        return send(person, "You won't get any more messages from us.")
    db.heard_from(person["id"])
    if not person["consent_at"]:
        return  # the owner has not marked their yes, so their words are not read

    note = voice(message)
    try:
        heard = sarvam.hear(client, "note.ogg", note[1]) if note else {"words": body, "english": body}
    except sarvam.Trouble as trouble:
        if trouble.code not in (400, 413, 422):
            raise
        return send(person, "I couldn't hear that. Please send a voice note shorter than 30 seconds, or type it.")
    if not heard["words"].strip():
        return send(person, "I couldn't hear that. Please send it again, or type it.")
    lines = intake.take(client, person, heard["words"], heard["english"], now, message["sid"])
    if lines:
        send(person, sarvam.translate(client, " ".join(lines), person["language"]))
    if note:
        try:
            twilio("DELETE", note[0] + ".json")  # the words are saved, so the recording is not kept
        except Trouble:
            log.warning("A voice note could not be deleted from Twilio.")


# --- Writing --------------------------------------------------------------

def send(person, text):
    global last_sent
    time.sleep(max(0, last_sent + GAP - time.monotonic()))
    twilio("POST", "Messages.json", data={"From": f"whatsapp:{number()}", "To": f"whatsapp:{person['phone']}", "Body": text[:1500]})
    last_sent = time.monotonic()


def reachable(person, now):
    """Only people who agreed, have not stopped, and wrote to us in the last day."""
    heard = person["heard_at"] and datetime.fromisoformat(person["heard_at"])
    return bool(person["consent_at"] and not person["stopped_at"] and heard and now - heard < WINDOW)


def ask_everyone(client, now):
    """Asks each person for today's count. Returns how many were asked, and who has to write to us first."""
    if today.call_time(now) != now:
        raise Trouble("Messages go out between 9 am and 8 pm.")
    asked, away = 0, []
    for person in db.list_people():
        if person["stopped_at"] or not person["consent_at"]:
            continue
        if not reachable(person, now):
            away.append(person["name"])
            continue
        send(person, sarvam.translate(client, intake.ask(person, now), person["language"]))
        db.add_answer(person["id"], "asked", "Asked for today's count.", asked=1)
        asked += 1
    return {"asked": asked, "away": away}


def chase(client, now):
    """Checks on every promise that is due, and asks again where there was no clear answer."""
    if today.call_time(now) != now:
        return
    team = {p["name"].casefold(): p for p in db.list_people()}
    for item in today.build(db.list_orders(), db.items(now), now, sample=False, **db.get_process())["following"]:
        if item["next_at"] > now:
            continue
        if item.get("steps") and str(item["id"]).startswith("clash"):
            count_again(client, item, now)
            continue
        promise = item.get("promise") if item["look"] == "stuck" and not item.get("decided_at") else None
        person = team.get((promise["who"] if promise else item["name"]).casefold())
        if not person or not reachable(person, now):
            continue  # after a while the owner is told that we could not check
        text = today.nudge(item, intake.ask(person, now), intake.boss(item))
        send(person, sarvam.translate(client, text, person["language"]))
        db.asked_about(item["id"])


def count_again(client, item, now):
    """Asks both steps for their count, once a day, when the two can't both be true."""
    for person in db.list_people():
        key = f"{item['id']}-{person['id']}-{now.date()}"
        if person["step"] in item["steps"] and reachable(person, now) and not db.is_handled(key):
            send(person, sarvam.translate(client, f"{item['text']} Please count again. What is the total at {person['step']}?", person["language"]))
            db.handled(key)


def heads_up(client, now):
    """Reminds people whose step is due by tomorrow, or behind, and asks where it stands. Once a day each."""
    if today.call_time(now) != now:
        return
    leads, answers = db.get_process()["leads"], db.answers()
    for person in db.list_people():
        order, key = intake.pick_order(person["step"], ""), f"heads-up-{person['id']}-{now.date()}"
        if not order or not reachable(person, now) or db.is_handled(key):
            continue
        mine = [a for a in answers if a["person_id"] == person["id"]]
        if any(a["at"].date() == now.date() for a in mine) or (mine and mine[-1]["status"] in ("urgent", "stuck") and not mine[-1]["sorted_at"]):
            continue  # we have spoken today, or their problem is being chased already
        near = today.step_due(order, person["step"], leads) <= now.date() + timedelta(days=1)
        if near or today.slipping(order, person["step"], leads, now):
            send(person, sarvam.translate(client, intake.ask(person, now), person["language"]))
            db.add_answer(person["id"], "asked", "Reminded of the date and asked for a count.", asked=1)
            db.handled(key)


def tell_managers(client, now):
    """Tells the manager first, once for each thing. The owner hears if it is still open two hours later."""
    if today.call_time(now) != now:
        return
    team = {p["id"]: p for p in db.list_people()}
    for item in today.build(db.list_orders(), db.items(now), now, sample=False, **db.get_process())["needs"]:
        manager = team.get(item["manager_id"])
        if item["look"] == "urgent" or item["told_at"] or item["decided_at"] or not manager or not reachable(manager, now):
            continue  # danger goes straight to the owner, and so does anything a manager can't be told
        send(manager, sarvam.translate(client, f"{summary(item)}. Can you sort this out? Reply with who will fix it, and by when. The owner hears in two hours if it is still open.", manager["language"]))
        db.told_manager(item["id"])


def summary(item):
    call = f"Call {item['call']}: {item['phone']}" if item["phone"] else ""
    return " ".join(filter(None, [f"{item['step'] or item['name']}:", item["text"], item["stopped"], item["why"], item["dates"], item["late"], call]))


def pass_on(answer_id, decision, now):
    """Sends the owner's decision to the person it is about. Returns their name, and whether they could be told."""
    item = next((i for i in db.items(now) if i["id"] == answer_id and i["state"] == "done"), None)
    if not item:
        raise db.Invalid("This is no longer open. Reload the page.")
    person = next(p for p in db.list_people() if p["id"] == item["person_id"])
    told = serves() and reachable(person, now)
    if told:
        send(person, sarvam.translate(sarvam.connect(), f"The owner has decided: {decision}. I will check on this later.", person["language"]))
    return person["name"], told


def owner():
    """The owner's own WhatsApp number, if they want to hear at once."""
    try:
        return db.to_e164(os.environ.get("WHATSAPP_OWNER", ""))
    except db.Invalid:
        return None


def tell_owner(now):
    """Sends the owner each thing that needs them, once, as soon as it does. Only danger is sent at night."""
    phone, heard = owner(), db.setting("owner_heard")
    if not phone or not heard or now - datetime.fromisoformat(heard) >= WINDOW:
        return
    for item in today.build(db.list_orders(), db.items(now), now, sample=False, **db.get_process())["needs"]:
        promise = item.get("promise") or {}
        key = f"told-{item['id']}-{item['look']}-{promise.get('by')}-{item.get('asked')}-{item.get('decided_at')}"
        if db.is_handled(key) or (item["look"] != "urgent" and today.call_time(now) != now):
            continue
        send({"phone": phone}, summary(item))
        db.handled(key)


# --- Running --------------------------------------------------------------

def look(client, now):
    """One pass: answer everyone who wrote, check on what is due, then tell the owner what needs them."""
    for message in inbox(now):
        sid = message["sid"]
        try:
            handle(client, message, now)
        except Exception:
            fails[sid] = fails.get(sid, 0) + 1
            if fails[sid] < MOST_FAILS:
                raise  # try this one again on the next pass
            log.warning("WhatsApp: one message failed %s times and was set aside.", MOST_FAILS)
        fails.pop(sid, None)
        db.handled(sid)
    chase(client, now)
    heads_up(client, now)
    tell_managers(client, now)
    tell_owner(now)


def run():
    """Runs beside the app until it stops. One failure never ends it."""
    told = None
    while True:
        try:
            path = file()
            if path:
                db.FILE.set(path)
                look(sarvam.connect(), datetime.now(db.IST))
            told = None
        except Exception as error:  # noqa: BLE001 - keep going, whatever happened
            if str(error) != told:  # say each problem once, without anyone's words or number
                told = str(error)
                log.warning("WhatsApp: %s", told if isinstance(error, (Trouble, sarvam.Trouble)) else type(error).__name__)
            time.sleep(25)
        time.sleep(EVERY)


def start():
    if ready():
        threading.Thread(target=run, daemon=True, name="whatsapp").start()
