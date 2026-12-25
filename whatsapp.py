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
    person = db.person_with(message["from"].removeprefix("whatsapp:"))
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
        send(person, sarvam.translate(client, intake.QUESTION.format(step=person["step"] or "your work"), person["language"]))
        db.add_answer(person["id"], "asked", "Asked for today's count.", asked=1)
        asked += 1
    return {"asked": asked, "away": away}


def chase(client, now):
    """Checks on every promise that is due, and asks again where there was no clear answer."""
    if today.call_time(now) != now:
        return
    team = {p["name"].casefold(): p for p in db.list_people()}
    for item in today.build(db.list_orders(), db.items(now), now, sample=False, **db.get_process())["following"]:
        if item["next_at"] > now or not isinstance(item["id"], int):
            continue
        promise = item.get("promise") if item["look"] == "stuck" else None
        person = team.get((promise["who"] if promise else item["name"]).casefold())
        if not person or not reachable(person, now):
            continue  # after a while the owner is told that we could not check
        text = f"{intake.sentence(promise['what'])} Is it done? If not, by when?" if promise else intake.QUESTION.format(step=person["step"] or "your work")
        send(person, sarvam.translate(client, text, person["language"]))
        db.asked_about(item["id"])


# --- Running --------------------------------------------------------------

def look(client, now):
    """One pass: answer everyone who wrote, then check on what is due."""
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
