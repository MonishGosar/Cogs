"""Whole WhatsApp conversations. Stand-ins play Twilio and Sarvam, and the clock is ours."""
import json
from datetime import datetime, timedelta
from email.utils import format_datetime
from types import SimpleNamespace as Box
from urllib.parse import parse_qs

import httpx
import pytest
from sarvamai.core.api_error import ApiError

import db
import today
import whatsapp
from db import IST

CALM = {"blocked": 0.05, "needs_owner": 0.05, "specific": 0.9, "urgent": 0.02, "stop_calls": 0.02, "wrong_person": 0.02, "patched": 0.02}
EMPTY = {"done": None, "counted": "unknown", "problem": "", "who": "", "day": "none", "time": ""}
RAMESH, SURESH, KAVITA = "+919876543211", "+919876543212", "+919876543213"


class Shop:
    """A small factory, its WhatsApp, and a clock."""

    def __init__(self, monkeypatch):
        self.now, self.inbox, self.sent, self.deleted, self.sounds, self.means, self.read = datetime(2026, 12, 28, 12, 30, tzinfo=IST), [], [], [], {}, {}, []
        self.twilio_fails = 0
        monkeypatch.setattr(whatsapp, "web", httpx.Client(transport=httpx.MockTransport(self.twilio)))
        monkeypatch.setattr(whatsapp, "GAP", 0)
        monkeypatch.setattr(db, "now", lambda: self.now.isoformat(timespec="seconds"))
        whatsapp.fails.clear()
        self.client = Box(speech_to_text=Box(transcribe=self.hear), decisions=Box(create=self.judge),
                          chat=Box(completions_v2=self.form), text=Box(translate=lambda **d: Box(translated_text=d["input"])))

    # --- Twilio ---
    def twilio(self, request):
        path = request.url.path
        if self.twilio_fails:
            return httpx.Response(self.twilio_fails)
        if request.method == "POST":
            form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
            self.sent.append((form["To"].removeprefix("whatsapp:"), form["Body"]))
            return httpx.Response(201, json={})
        if request.method == "DELETE":
            self.deleted.append(path)
            return httpx.Response(204)
        if path.endswith("/Messages.json"):
            return httpx.Response(200, json={"messages": self.inbox})
        sid = path.split("/Messages/")[1].split("/")[0]
        if path.endswith("/Media.json"):
            return httpx.Response(200, json={"media_list": [{"content_type": "audio/ogg", "uri": f"/2010-04-01/Accounts/AC1/Messages/{sid}/Media/ME1.json"}]})
        return httpx.Response(200, content=self.sounds[sid])

    # --- Sarvam ---
    def hear(self, **asked):
        words = asked["file"][1].decode()
        if words == "too long":
            raise ApiError(status_code=400)
        return Box(transcript=words, language_code="hi-IN")

    def meaning(self, text):
        return next((value for said, value in self.means.items() if said in text), ({}, {}))

    def judge(self, **asked):
        self.read.append(asked["state"][-1]["text"])
        return Box(answers={k: Box(noul=v) for k, v in {**CALM, **self.meaning(asked["state"][-1]["text"])[0]}.items()})

    def form(self, **asked):
        said = asked["messages"][-1]["content"].split("worker: ")[1]
        return Box(choices=[Box(message=Box(content=json.dumps({**EMPTY, **self.meaning(said)[1]})))])

    # --- What people do ---
    def writes(self, phone, words, judged=None, form=None, voice=False):
        self.means[words] = (judged or {}, form or {})
        sid = f"SM{len(self.inbox)}"
        self.sounds[sid] = words.encode()
        self.inbox.append({"sid": sid, "direction": "inbound", "from": f"whatsapp:{phone}", "body": "" if voice else words,
                           "num_media": "1" if voice else "0", "date_sent": format_datetime(self.now)})
        self.look()

    def look(self):
        whatsapp.look(self.client, self.now)

    def later(self, **delta):
        self.now += timedelta(**delta)
        self.look()

    def screen(self):
        return today.build(db.list_orders(), db.items(self.now), self.now, sample=False, **db.get_process())

    def replies(self, phone):
        return [text for to, text in self.sent if to == phone]

    def count(self, step="Plating"):
        return (db.list_orders()[0]["counts"].get(step) or {"done": 0})["done"]


@pytest.fixture
def shop(visitor, monkeypatch):
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "AC1")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "hush")
    monkeypatch.delenv("WHATSAPP_ACCOUNT", raising=False)
    monkeypatch.delenv("WHATSAPP_NUMBER", raising=False)
    shop = Shop(monkeypatch)
    monkeypatch.setattr(whatsapp.sarvam, "connect", lambda: shop.client)
    db.save_process([{"name": name} for name in ("Polishing", "Plating", "Packing")], True)
    db.add_people([{"name": "Ramesh", "phone": RAMESH, "language": "Hindi", "step": "Plating"},
                   {"name": "Suresh", "phone": SURESH, "language": "Hindi", "task": "Buys material"},
                   {"name": "Kavita", "phone": KAVITA, "language": "Marathi", "step": "Polishing"}], consent=True)
    db.add_order("necklaces", 5000, "2026-12-31")
    return shop


STUCK = {"blocked": 0.9}
NO_CHEMICAL = {"done": 3000, "counted": "total", "problem": "plating chemical has run out", "who": "Suresh", "day": "today", "time": "14:00"}
BAD_NEWS = "3000 done, chemical is over, Suresh brings it at 2"


# --- From a voice note to the owner's screen ---

def test_a_voice_note_updates_the_order_and_the_promise(shop):
    shop.writes(RAMESH, BAD_NEWS, STUCK, NO_CHEMICAL, voice=True)
    view = shop.screen()
    assert shop.count() == 3000 and not view["needs"]
    [chase] = view["following"]
    assert (chase["title"], chase["text"], chase["next"]) == ("plating chemical has run out", "Suresh said 2 pm.", "Checking at 2:15 pm")
    [reply] = shop.replies(RAMESH)
    assert reply.startswith("I am an AI assistant") and "3,000 of 5,000 necklaces" in reply and "Suresh will fix it by 2 pm" in reply
    assert shop.deleted  # the recording is not kept


def test_the_same_message_is_never_counted_twice(shop):
    shop.writes(RAMESH, BAD_NEWS, STUCK, NO_CHEMICAL)
    shop.look()
    assert len(shop.sent) == 1 and len(db.answers()) == 1
    with db.connect() as con:
        con.execute("DELETE FROM handled")  # as if the app stopped after saving, before finishing
    shop.look()
    assert len(shop.sent) == 1 and len(db.answers()) == 1


def test_today_is_added_to_yesterday(shop):
    shop.writes(RAMESH, "2650 so far", form={"done": 2650, "counted": "total"})
    shop.later(days=1)
    shop.writes(RAMESH, "350 today", form={"done": 350, "counted": "today"})
    assert shop.count() == 3000
    shop.writes(RAMESH, "400 today", form={"done": 400, "counted": "today"})
    assert shop.count() == 3050  # a newer count for today replaces the first one


def test_a_number_that_cannot_be_right_is_asked_again(shop):
    shop.writes(RAMESH, "35000 done", form={"done": 35000, "counted": "total"})
    assert shop.count() == 0 and "The order is for 5,000" in shop.replies(RAMESH)[0]


def test_an_answer_in_two_messages_is_understood(shop):
    shop.writes(RAMESH, "machine is off", STUCK, {"problem": "the machine is off"})
    assert "Who will fix this, and by when?" in shop.replies(RAMESH)[0]
    assert shop.screen()["needs"][0]["why"] == "Nobody has said when this will be fixed."
    shop.writes(RAMESH, "Suresh, by 3", form={"who": "Suresh", "day": "today", "time": "15:00"})
    view = shop.screen()
    assert not view["needs"] and view["following"][0]["text"] == "Suresh said 3 pm."


def test_danger_reaches_the_owner_and_the_worker_is_told_to_get_help(shop):
    shop.writes(RAMESH, "someone is hurt", {"urgent": 0.9})
    assert shop.screen()["needs"][0]["why"] == "This can't wait."
    reply = shop.replies(RAMESH)[0]
    assert "call 112 now" in reply and "Phone the owner yourself" in reply and "owner has been told" not in reply


# --- Checking on promises ---

def promised(shop):
    shop.writes(SURESH, "hello", {"specific": 0.1})
    shop.writes(RAMESH, BAD_NEWS, STUCK, NO_CHEMICAL)
    shop.sent.clear()


def test_the_person_who_promised_is_asked_on_time_and_only_once(shop):
    promised(shop)
    shop.later(hours=1, minutes=40)  # 2:10 pm
    assert not [t for t in shop.replies(SURESH) if "Is it done" in t]
    shop.later(minutes=6)            # 2:16 pm
    shop.look()
    assert [t for t in shop.replies(SURESH) if "Is it done" in t] == ["Plating chemical has run out. Is it done? If not, by when?"]


def test_a_slip_to_tomorrow_reaches_the_owner(shop):
    promised(shop)
    shop.writes(SURESH, "tomorrow at 9", {"blocked": 0.7}, {"day": "tomorrow", "time": "09:00"})
    view = shop.screen()
    [need] = view["needs"]
    assert need["name"] == "Ramesh" and need["call"] == "Suresh" and need["why"] == "Suresh said 2 pm, and now says tomorrow, 9 am."
    assert "We will check then." in shop.replies(SURESH)[-1]


def test_good_news_from_the_person_who_promised_settles_it(shop):
    promised(shop)
    shop.writes(SURESH, "the chemical has come", {})
    assert not shop.screen()["needs"] and not [f for f in shop.screen()["following"] if f["name"] == "Ramesh"]
    assert "marked as sorted" in shop.replies(SURESH)[-1]


def test_silence_after_two_questions_reaches_the_owner(shop):
    promised(shop)
    shop.later(hours=1, minutes=50)  # asked at 2:20
    shop.later(minutes=46)           # asked again
    assert not [n for n in shop.screen()["needs"] if n["name"] == "Ramesh"]
    shop.later(minutes=46)
    assert [n["why"] for n in shop.screen()["needs"] if n["name"] == "Ramesh"] == ["Asked Suresh twice, and there is still no answer."]


def test_someone_we_cannot_reach_is_not_silently_forgotten(shop):
    shop.writes(RAMESH, BAD_NEWS, STUCK, NO_CHEMICAL)  # Suresh has never written to us
    shop.later(hours=2, minutes=35)
    assert not shop.replies(SURESH)
    assert "couldn't reach them to check" in shop.screen()["needs"][0]["why"]


def test_nothing_is_sent_at_night(shop):
    promised(shop)
    shop.now = shop.now.replace(hour=20, minute=30)
    shop.look()
    assert not shop.replies(SURESH)
    with pytest.raises(whatsapp.Trouble, match="between 9 am and 8 pm"):
        whatsapp.ask_everyone(shop.client, shop.now)


# --- Who is left alone ---

def test_strangers_and_people_who_have_not_agreed_are_not_read(shop):
    db.add_people([{"name": "Dev", "phone": "+919876543219", "language": "Hindi"}], consent=False)
    shop.writes("+919999999999", "private words")
    shop.writes("+919876543219", "more private words")
    assert not shop.read and not shop.sent and not db.answers()


def test_stop_means_stop(shop):
    shop.writes(RAMESH, "STOP")
    assert db.person_with(RAMESH)["stopped_at"] and len(shop.sent) == 1
    shop.writes(RAMESH, "3000 done")
    assert not shop.read and len(shop.sent) == 1 and not whatsapp.reachable(db.person_with(RAMESH), shop.now)


def test_asking_everyone_reaches_only_people_who_wrote_to_us(shop):
    shop.writes(RAMESH, "hello", {"specific": 0.1})
    shop.sent.clear()
    assert whatsapp.ask_everyone(shop.client, shop.now) == {"asked": 1, "away": ["Kavita", "Suresh"]}
    assert "How many necklaces are done at Plating" in shop.replies(RAMESH)[0]
    assert "Waiting for Ramesh." in [f["title"] for f in shop.screen()["following"]]
    shop.now += timedelta(days=1)
    assert whatsapp.ask_everyone(shop.client, shop.now)["asked"] == 0  # WhatsApp's 24 hours are over


# --- When things go wrong ---

def test_a_long_voice_note_gets_a_helpful_reply(shop):
    shop.writes(RAMESH, "too long", voice=True)
    assert "shorter than 30 seconds" in shop.replies(RAMESH)[0] and not db.answers()


def test_one_bad_message_does_not_block_the_others(shop):
    shop.writes(RAMESH, "fine", form={"done": 10, "counted": "total"})
    shop.inbox.insert(0, {**shop.inbox[0], "sid": "BAD", "num_media": "1"})  # its sound is missing
    for _ in range(whatsapp.MOST_FAILS - 1):
        with pytest.raises(KeyError):
            shop.look()
    shop.writes(RAMESH, "20 now", form={"done": 20, "counted": "total"})
    assert shop.count() == 20


def test_when_sarvam_is_down_the_message_waits(shop):
    judge, shop.client.decisions.create = shop.client.decisions.create, lambda **d: (_ for _ in ()).throw(ApiError(status_code=503))
    with pytest.raises(Exception):
        shop.writes(RAMESH, "3000 done", form={"done": 3000, "counted": "total"})
    assert not db.answers()
    shop.client.decisions.create = judge
    shop.look()
    assert shop.count() == 3000


@pytest.mark.parametrize("code, words", [(401, "refused the account"), (500, "error 500")])
def test_twilio_problems_are_explained_without_secrets(shop, code, words):
    shop.twilio_fails = code
    with pytest.raises(whatsapp.Trouble, match=words) as told:
        shop.look()
    assert "hush" not in str(told.value) and "AC1" not in str(told.value)


# --- On the owner's screens ---

def test_only_the_right_factory_has_whatsapp(shop, owner, visitor, monkeypatch):
    monkeypatch.setenv("WHATSAPP_JOIN", "happy-elephant")
    assert "Ask everyone" in owner.get("/today").text
    assert "join%20happy-elephant" in owner.get("/apps").text and "wa.me/14155238886" in owner.get("/team").text
    assert "happy-elephant" not in visitor.get("/apps").text and "Call everyone" in visitor.get("/today").text
    monkeypatch.setenv("WHATSAPP_ACCOUNT", "someone@example.com")
    assert "happy-elephant" not in owner.get("/apps").text
    assert owner.post("/api/rounds").status_code == 503


def test_the_owner_can_mark_a_real_problem_as_sorted(shop, owner):
    shop.writes(RAMESH, "machine is off", STUCK, {"problem": "the machine is off"})
    answer = db.answers()[0]["id"]
    owner.post(f"/api/calls/{answer}/sorted", json={"value": True})
    assert not shop.screen()["needs"]
    owner.post(f"/api/calls/{answer}/sorted", json={"value": False})
    assert shop.screen()["needs"]


# --- "Everything is fine" is checked against the numbers ---

VAGUE = {"specific": 0.1}
OWNER = "+919876500000"


def test_theek_hai_is_answered_with_the_facts(shop):
    db.set_count(1, "Plating", "1000")
    shop.writes(RAMESH, "theek hai, line chal raha hai", VAGUE)
    reply = shop.replies(RAMESH)[-1]
    assert "the last count at Plating is 1,000" in reply and "How many necklaces are done at Plating" in reply
    assert not shop.screen()["needs"]
    shop.writes(RAMESH, "haan sab theek hai", VAGUE)
    assert shop.screen()["needs"][0]["why"] == "Asked Ramesh twice, and there is still no clear answer."


def test_a_good_word_about_a_late_step_is_asked_why(shop):
    db.save_process([{"name": "Polishing"}, {"name": "Plating", "was": "Plating", "lead": 4}, {"name": "Packing"}], True)
    shop.writes(RAMESH, "3000 done, all fine", {}, {"done": 3000, "counted": "total"})
    assert shop.count() == 3000
    assert "Plating was due yesterday. What is the reason for the delay, and by when will it finish?" in shop.replies(RAMESH)[-1]
    [chase] = shop.screen()["following"]
    assert "No reason given for the delay." in chase["title"]


def test_the_reason_becomes_a_promise_we_check(shop):
    db.save_process([{"name": "Polishing"}, {"name": "Plating", "was": "Plating", "lead": 3}, {"name": "Packing"}], True)
    shop.writes(RAMESH, "100 done, it will finish by 6 today", {}, {"done": 100, "counted": "total", "day": "today", "time": "18:00"})
    [chase] = shop.screen()["following"]
    assert (chase["title"], chase["next"]) == ("Finishing Plating", "Checking at 6:15 pm")


def test_a_count_that_has_not_moved_is_asked_about(shop):
    shop.writes(RAMESH, "1000 done", {}, {"done": 1000, "counted": "total"})
    shop.now += timedelta(days=1)
    shop.writes(RAMESH, "still 1000, all fine", {}, {"done": 1000, "counted": "total"})
    assert "The count is still 1,000, the same as before today. What is the reason for the delay" in shop.replies(RAMESH)[-1]


def test_a_step_on_time_is_simply_thanked(shop):
    shop.writes(RAMESH, "4500 done", {}, {"done": 4500, "counted": "total"})
    assert "holding it up" not in shop.replies(RAMESH)[-1] and not shop.screen()["following"]


# --- Problems told late, or not at all ---

def test_a_problem_told_hours_later_keeps_the_time_it_began(shop):
    shop.writes(RAMESH, "no chemical since 9", STUCK, {"problem": "no chemical", "since": "09:00"})
    assert shop.screen()["needs"][0]["stopped"] == "Stopped since 9 am."
    assert "When did it stop?" not in shop.replies(RAMESH)[-1]
    shop.writes(RAMESH, "Suresh tomorrow", {}, {"who": "Suresh", "day": "tomorrow"})
    assert db.answers()[-1]["since"].hour == 9


def test_we_ask_when_it_stopped_if_nobody_said(shop):
    shop.writes(RAMESH, "no chemical", STUCK, {"problem": "no chemical"})
    assert shop.replies(RAMESH)[-1].endswith("Who will fix this, and by when? When did it stop?")


def test_people_are_reminded_the_day_before_their_step_is_due(shop):
    shop.writes(RAMESH, "4500 done", {}, {"done": 4500, "counted": "total"})
    shop.now = datetime(2026, 12, 29, 9, 30, tzinfo=IST)
    before = len(shop.replies(RAMESH))
    shop.look()
    assert len(shop.replies(RAMESH)) == before  # due on Thursday, so not yet
    db.save_process([{"name": "Polishing"}, {"name": "Plating", "was": "Plating", "lead": 1}, {"name": "Packing"}], True)
    shop.look()
    shop.look()
    [reminder] = shop.replies(RAMESH)[before:]
    assert "the last count at Plating is 4,500. Plating must finish tomorrow." in reminder


def test_asking_again_does_not_hide_an_open_problem(shop):
    shop.writes(RAMESH, "no chemical", STUCK, {"problem": "no chemical"})
    whatsapp.ask_everyone(shop.client, shop.now)
    assert [n["text"] for n in shop.screen()["needs"]] == ["No chemical."]


# --- The owner hears at once ---

def test_the_owner_gets_one_message_as_soon_as_something_needs_them(shop, monkeypatch):
    monkeypatch.setenv("WHATSAPP_OWNER", "98765 00000")
    shop.writes(RAMESH, "no chemical since 9", STUCK, {"problem": "no chemical", "since": "09:00"})
    assert not shop.replies(OWNER)  # WhatsApp does not let us write first
    shop.writes(OWNER, "Hello")
    hello, told = shop.replies(OWNER)
    assert told == "Plating: No chemical. Stopped since 9 am. Nobody has said when this will be fixed. Call Ramesh: +919876543211"
    shop.later(minutes=5)
    assert len(shop.replies(OWNER)) == 2


def test_the_owner_is_woken_only_for_danger(shop, monkeypatch):
    monkeypatch.setenv("WHATSAPP_OWNER", OWNER)
    shop.now = datetime(2026, 12, 28, 21, 0, tzinfo=IST)
    shop.writes(OWNER, "Hello")
    shop.writes(RAMESH, "no chemical", STUCK, {"problem": "no chemical"})
    assert len(shop.replies(OWNER)) == 1
    shop.writes(KAVITA, "someone is hurt", {"urgent": 0.9}, {"problem": "someone is hurt"})
    assert len(shop.replies(OWNER)) == 2 and "Someone is hurt." in shop.replies(OWNER)[-1]


# --- Managers, dates and decisions ---

ANIL = "+919876543214"


def managed(shop, heard=True):
    """Ramesh and Suresh report to Anil, who has no step of his own."""
    assert not db.add_people([{"name": "Anil", "phone": ANIL, "language": "English"}], consent=True)
    for person in db.list_people():
        if person["name"] in ("Ramesh", "Suresh"):
            db.change_person(person["id"], {**person, "manager": "Anil"}, consent=False)
    if heard:
        shop.writes(ANIL, "hello", {"specific": 0.1})
    shop.sent.clear()


def needs(shop):
    return [n["name"] for n in shop.screen()["needs"] if n["name"] == "Ramesh"]


def test_the_manager_hears_first_and_the_owner_two_hours_later(shop):
    managed(shop)
    shop.writes(RAMESH, "machine is off", STUCK, {"problem": "the machine is off"})
    [told] = shop.replies(ANIL)
    assert "The machine is off" in told or "the machine is off" in told.casefold()
    assert "The owner hears in two hours" in told and not needs(shop)
    [chase] = [f for f in shop.screen()["following"] if f["name"] == "Ramesh"]
    assert "Anil was told at 12:30 pm." in chase["text"] and chase["next"] == "You hear at 2:30 pm if it is still open"
    shop.look()
    assert len(shop.replies(ANIL)) == 1
    shop.later(hours=2, minutes=1)
    assert needs(shop) == ["Ramesh"]


def test_a_manager_we_cannot_write_to_does_not_delay_the_owner(shop):
    managed(shop, heard=False)
    shop.writes(RAMESH, "machine is off", STUCK, {"problem": "the machine is off"})
    assert needs(shop) == ["Ramesh"] and not shop.replies(ANIL)


def test_danger_skips_the_manager(shop):
    managed(shop)
    shop.writes(RAMESH, "someone is hurt", {"urgent": 0.9})
    assert needs(shop) == ["Ramesh"] and not shop.replies(ANIL)


def test_every_date_is_kept(shop):
    promised(shop)
    shop.writes(SURESH, "at 5", {"blocked": 0.7}, {"day": "today", "time": "17:00", "cause": "The van is late"})
    shop.writes(SURESH, "tomorrow at 9", {"blocked": 0.7}, {"day": "tomorrow", "time": "09:00", "cause": "The shop was closed"})
    [need] = shop.screen()["needs"]
    assert need["dates"] == "Dates given: 2 pm, then 5 pm (The van is late), then tomorrow, 9 am (The shop was closed)."


def test_the_second_question_is_firmer_and_says_who_hears_next(shop):
    managed(shop)
    promised(shop)
    shop.later(hours=1, minutes=50)
    shop.later(minutes=46)
    first, second = [t for t in shop.replies(SURESH) if "Is it done" in t]
    assert "second time" not in first and "second time" in second and "I will tell Anil or the owner" in second


def test_the_owners_decision_is_passed_on_and_checked(shop, owner):
    shop.writes(RAMESH, "machine is off", STUCK, {"problem": "the machine is off"})
    [need] = shop.screen()["needs"]
    shop.sent.clear()
    said = owner.post(f"/api/calls/{need['id']}/decide", json={"decision": "Call the outside mechanic."}).json()["message"]
    assert said.startswith("Sent to Ramesh") and "Call the outside mechanic" in shop.replies(RAMESH)[0]
    view = shop.screen()
    assert not view["needs"] and view["following"][0]["text"] == "You decided: Call the outside mechanic."
    shop.later(hours=2, minutes=1)
    assert "The owner has decided: Call the outside mechanic. Is it done?" in shop.replies(RAMESH)[-1]
    shop.later(minutes=46)
    shop.later(minutes=46)
    assert "there is still no answer" in shop.screen()["needs"][0]["why"]


def test_a_decision_we_cannot_send_is_said_plainly(shop, owner):
    shop.writes(RAMESH, "machine is off", STUCK, {"problem": "the machine is off"})
    [need] = shop.screen()["needs"]
    with db.connect() as con:
        con.execute("UPDATE workers SET heard_at = NULL")  # they have not written to us in the last day
    assert "please tell them yourself" in owner.post(f"/api/calls/{need['id']}/decide", json={"decision": "Wait"}).json()["message"]
    assert owner.post(f"/api/calls/{need['id']}/decide", json={"decision": " "}).status_code == 422
    assert owner.post("/api/calls/999/decide", json={"decision": "Wait"}).status_code == 422


def test_saying_do_not_call_me_in_a_sentence_stops_everything(shop):
    shop.writes(RAMESH, "please never call me again", {"stop_calls": 0.9})
    assert db.person_with(RAMESH)["stopped_at"] and "You won't get any more" in shop.replies(RAMESH)[0]


def test_a_problem_stays_open_when_the_next_answer_is_unclear(shop):
    shop.writes(RAMESH, "machine is off", STUCK, {"problem": "the machine is off"})
    shop.writes(RAMESH, "I don't know", {"specific": 0.1})
    assert db.answers()[-1]["status"] == "stuck" and "I still don't know who will fix it" in shop.replies(RAMESH)[-1]


def test_a_manager_must_be_on_the_team(shop):
    left = db.add_people([{"name": "Asha", "phone": "9876543219", "language": "Hindi", "manager": "Nobody"}], consent=True)
    assert "isn't on your team yet" in left[0]["problem"]
    assert not db.add_people([{"name": "Asha", "phone": "9876543219", "language": "Hindi", "manager": "Bina"},
                              {"name": "Bina", "phone": "9876543218", "language": "Hindi"}], consent=True)
    chart = today.chart(db.list_people())
    assert [p["name"] for p in chart] == ["Bina", "Kavita", "Ramesh", "Suresh"] and chart[0]["people"][0]["name"] == "Asha"


# --- The whole picture ---

def test_a_count_higher_than_the_step_before_is_not_just_noted(shop):
    db.set_count(1, "Polishing", "3600")
    shop.writes(RAMESH, "4500 done", form={"done": 4500, "counted": "total"})
    assert "Polishing has finished only 3,600. Which count is right?" in shop.replies(RAMESH)[0]
    assert db.answers()[-1]["status"] == "unclear" and not shop.screen()["well"]
    shop.writes(RAMESH, "sorry, 3500", form={"done": 3500, "counted": "total"})
    assert db.answers()[-1]["status"] == "fine" and shop.count() == 3500


def test_insisting_on_it_reaches_the_owner_as_facts(shop):
    db.set_count(1, "Polishing", "3600")
    shop.writes(RAMESH, "4500 done", form={"done": 4500, "counted": "total"})
    shop.writes(RAMESH, "4500, I am sure", form={"done": 4500, "counted": "total"})
    [need] = shop.screen()["needs"]
    assert "The two don't match, so I will tell the owner." in shop.replies(RAMESH)[-1]
    assert need["text"] == "4,500 are done. Polishing has finished only 3,600." and "lie" not in str(need).casefold()


def test_when_two_counts_clash_both_people_are_really_asked(shop):
    db.set_count(1, "Polishing", "3600")
    shop.writes(KAVITA, "hello", {"specific": 0.1})
    shop.writes(RAMESH, "4500 done", form={"done": 4500, "counted": "total"})
    shop.sent.clear()
    shop.later(minutes=46)
    shop.look()
    for phone, step in ((RAMESH, "Plating"), (KAVITA, "Polishing")):
        assert len([t for t in shop.replies(phone) if f"Please count again. What is the total at {step}?" in t]) == 1


def test_a_real_problem_is_never_argued_away(shop):
    db.set_count(1, "Polishing", "4600")
    shop.writes(RAMESH, "nothing from polishing, danger, a man is hurt", {"urgent": 0.9})
    assert "112" in shop.replies(RAMESH)[0] and "Polishing has finished" not in shop.replies(RAMESH)[0]
    shop.writes(RAMESH, "nothing is coming from polishing", STUCK, {"problem": "nothing is coming from polishing"})
    assert db.answers()[-1]["status"] == "stuck" and "What exactly is missing?" in shop.replies(RAMESH)[-1]
    replies = len(shop.replies(RAMESH))
    shop.writes(RAMESH, "they send nothing at all", STUCK, {"problem": "Is it fixed? If not, who will fix it?"})
    assert "What exactly is missing?" not in shop.replies(RAMESH)[replies] and "?" not in db.answers()[-1]["text"]
    assert db.answers()[-1]["text"].count("Polishing has finished 4,600") == 1
