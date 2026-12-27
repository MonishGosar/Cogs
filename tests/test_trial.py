"""Test calls: who may make one, a call in the browser, and a call on a phone. Stand-ins play Sarvam."""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from types import SimpleNamespace as Box

import httpx
import pytest

import db
import guest
import sarvam
import signin
import trial
from db import IST

CALM = {"blocked": 0.05, "needs_owner": 0.05, "specific": 0.9, "urgent": 0.02, "stop_calls": 0.02, "wrong_person": 0.02, "patched": 0.02}
EMPTY = {"done": None, "counted": "unknown", "problem": "", "cause": "", "who": "", "day": "none", "time": "", "since": ""}
FRIEND = "9876543210"
LINE = {"SARVAM_CALLS_KEY": "hush", "SARVAM_ORG_ID": "org", "SARVAM_WORKSPACE_ID": "ws", "SARVAM_APP_ID": "app", "SARVAM_APP_VERSION": "2",
        "SARVAM_CONNECTION_ID": "con", "SARVAM_AGENT_NUMBER": "+918000000000"}


class Line:
    """Sarvam's voices, its judge and its phone line."""

    def __init__(self, monkeypatch):
        self.now, self.means, self.rung, self.asked, self.attempt, self.call, self.fails = datetime(2026, 12, 28, 12, 30, tzinfo=IST), {}, [], [], None, None, 0
        self.files = []
        client = Box(speech_to_text=Box(transcribe=lambda **a: self.files.append(a["file"][0]) or Box(transcript=a["file"][1].decode(), language_code="hi-IN")),
                     decisions=Box(create=self.judge), chat=Box(completions_v2=self.form),
                     text=Box(translate=lambda **a: Box(translated_text=a["input"])), text_to_speech=Box(convert=lambda **a: Box(audios=["c291bmQ="])))
        monkeypatch.setattr(sarvam, "connect", lambda: client)
        monkeypatch.setattr(sarvam, "web", httpx.Client(transport=httpx.MockTransport(self.apps)))
        monkeypatch.setattr(trial, "now", lambda: self.now)
        monkeypatch.setattr(db, "now", lambda: self.now.isoformat(timespec="seconds"))

    def meaning(self, text):
        return next((value for said, value in self.means.items() if said in text), ({}, {}))

    def judge(self, **asked):
        self.asked.append(asked["state"])
        said = " ".join(t["text"] for t in asked["state"] if t["speaker"] == "worker")
        return Box(answers={k: Box(noul=v) for k, v in {**CALM, **self.meaning(said)[0]}.items()})

    def form(self, **asked):
        said = asked["messages"][-1]["content"].split("worker: ", 1)[1]
        return Box(choices=[Box(message=Box(content=json.dumps({**EMPTY, **self.meaning(said)[1]})))])

    def apps(self, request):
        assert request.headers["X-API-Key"] == "hush"
        if self.fails:
            return httpx.Response(self.fails, json={})
        if request.method == "POST":
            self.rung.append(json.loads(request.content))
            return httpx.Response(200, json={"attempt_id": "at-1"})
        [wanted] = json.loads(request.url.params["filter_conditions"])
        assert wanted["value"] == "at-1"
        found = self.attempt if request.url.path.endswith("/attempts") else self.call
        return httpx.Response(200, json={"items": [found] if found else []})

    def ended(self, *turns):
        """The friend picked up. turns: who, their words, and the English."""
        self.attempt = {"connectivity_status": "connected"}
        self.call = {"original_transcript": [{"role": who, "text": text} for who, text, _ in turns],
                     "translate_transcript": [{"role": who, "text": english} for who, _, english in turns]}


@pytest.fixture
def line(monkeypatch):
    for name in LINE:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("SARVAM_API_KEY", "stand-in")
    return Line(monkeypatch)


@pytest.fixture
def phone(line, monkeypatch):
    for name, value in LINE.items():
        monkeypatch.setenv(name, value)
    return line


def make(client, case="fine", way="browser", **more):
    return client.post("/api/tests", json={"name": "Asha", "language": "Hindi", "case": case, "way": way, **more})


def ring(client, case="fine", **more):
    return make(client, case, "phone", **{"phone": FRIEND, "agreed": True, **more})


def outcome(client, token):
    client.get("/tests")
    trial.find(token)
    return trial.result()


# --- Who may make one ---

def test_a_visitor_can_preview_the_demo_but_not_make_a_test(visitor, line):
    page = visitor.get("/tests").text
    assert "Copy demo link" in page and 'id="new"' not in page
    assert make(visitor).status_code == 403 and ring(visitor).status_code == 403


def public(client, **changes):
    return client.post("/api/demo/start", json={"language": "English", "agreed": True, **changes})


def test_public_demo_only_uses_a_temporary_browser_session(visitor, owner, phone):
    assert "<option selected>Marathi" in visitor.get("/tests?language=Marathi").text
    reply = public(visitor, way="phone", phone=FRIEND, case="fine").json()
    token = reply["token"]
    session = guest.active[token]
    assert reply["sound"] and "Ravi" in reply["english"] and not phone.rung
    assert not trial.find(token) and visitor.get("/talk/" + token).status_code == 404
    assert visitor.post(f"/api/talk/{token}/start").status_code == 404
    assert "Your tests" not in owner.get("/tests").text
    assert visitor.post("/api/orders", json={}).status_code == 403
    assert visitor.post(f"/api/talk/{token}/end").is_success
    assert not session.file.exists() and token not in guest.active


def test_no_public_voice_when_key_is_missing(visitor):
    assert "Listen to the example" in visitor.get("/tests").text
    assert public(visitor).status_code == 503


def test_quota_only_counts_valid_starts_and_resets_at_midnight(visitor, owner, line, monkeypatch):
    monkeypatch.setattr(guest, "DAILY", 1)
    assert public(visitor, agreed=False).status_code == 422 and public(visitor, language="other").status_code == 422
    assert visitor.get("/tests").is_success
    first = public(visitor).json()["token"]
    visitor.post(f"/api/talk/{first}/end")
    assert public(owner).status_code == 429 and make(owner, "demo").is_success
    line.now = (line.now + timedelta(days=1)).replace(hour=0, minute=0)
    new = public(visitor).json()["token"]
    guest.active[new].timer.function()
    assert visitor.post(f"/api/talk/{new}/answer", content=b"more").status_code == 404


def test_only_ten_simultaneous_guests_can_start(visitor, line):
    with ThreadPoolExecutor(12) as pool:
        starts = list(pool.map(guest.reserve, [line.now.date()] * 15))
    assert sum(starts) == 10 and public(visitor).status_code == 429


def test_demo_stays_closed_when_shared_counter_is_unavailable(visitor, line, monkeypatch):
    def unavailable():
        raise ConnectionError("private details")

    monkeypatch.setenv("DATABASE_URL", "stand-in")
    monkeypatch.setattr(guest.store, "online", unavailable)
    response = public(visitor)
    assert response.status_code == 503 and "private details" not in response.text


def test_guest_calls_are_separate_and_stop_at_seven(visitor, line):
    first, second = (public(visitor).json()["token"] for _ in range(2))
    line.means["3500"] = ({}, {"done": 3500, "counted": "total"})
    for turn in range(1, 8):
        data = visitor.post(f"/api/talk/{first}/answer", content=b"3500").json()
        assert data["turn"] == turn and data["order"]["done"] == 3500
    assert data["ended"] and first not in guest.active
    assert visitor.post(f"/api/talk/{first}/answer", content=b"3500").status_code == 404
    other = visitor.post(f"/api/talk/{second}/answer", content=b"all fine").json()
    assert other["turn"] == 1 and other["order"]["done"] == 3000
    guest.active[second].end()


def test_signing_in_is_not_enough_to_spend_money(visitor, phone, monkeypatch):
    token = signin.sign_in({"google_id": "g1", "email": "someone@example.com", "name": "Someone"})
    visitor.cookies.set("session", token)
    assert ring(visitor).status_code == 403 and make(visitor).status_code == 403 and not phone.rung
    assert "CALL_ACCOUNTS" in visitor.get("/tests").text
    monkeypatch.setenv("CALL_ACCOUNTS", "other@example.com, Someone@Example.com")
    assert ring(visitor).status_code == 200 and len(phone.rung) == 1


def test_a_test_never_touches_the_real_factory(owner, line, tmp_path):
    make(owner)
    db.FILE.set(tmp_path / "owner.db")
    assert not db.list_people() and not db.list_orders()


def test_one_owner_cannot_delete_the_test_of_another(owner, line, tmp_path):
    token = make(owner).json()["token"]
    trial.delete(tmp_path / "factory-9.db", token)
    assert trial.find(token)
    assert owner.delete(f"/api/tests/{token}").status_code == 200 and not trial.find(token)


@pytest.mark.parametrize("token", ["x", "..%2F..%2Fowner", "a" * 32])
def test_a_made_up_link_opens_nothing(visitor, line, token):
    assert visitor.get(f"/talk/{token}").status_code == 404
    assert visitor.post(f"/api/talk/{token}/start").status_code == 404


def test_there_is_a_limit_for_one_day(owner, line, monkeypatch):
    monkeypatch.setattr(trial, "MOST", 1)
    line.now = datetime.now(IST)
    assert make(owner).status_code == 200 and make(owner).status_code == 422


# --- In the browser ---

def test_demo_checks_a_live_answer_without_scoring_it(owner, visitor, line):
    line.means["4500"] = ({}, {"done": 4500, "counted": "total"})
    assert make(visitor, "demo").status_code == 403
    token = make(owner, "demo").json()["token"]
    page = visitor.get(f"/talk/{token}").text
    assert "Sample order" in page and "3,000" in page and "3,600" in page
    assert "No reminders or alerts" in page and "4,500" not in page
    assert visitor.post(f"/api/talk/{token}/start").json()["sound"]
    reply = visitor.post(f"/api/talk/{token}/answer", content=b"4500").json()
    assert not reply["ended"] and reply["sound"]
    assert "Polishing has finished only 3,600" in reply["english"]
    assert reply["order"]["status"] == "Not clear"
    assert reply["order"]["done"] == 4500 and reply["order"]["before"] == 3600
    visitor.post(f"/api/talk/{token}/end")
    assert outcome(owner, token)["ok"] is None
    assert "As expected" not in owner.get("/tests").text
    assert "4,500" not in visitor.get(f"/talk/{token}").text
    assert visitor.post(f"/api/talk/{token}/start").status_code == 422


def test_an_iphone_recording_is_named_mp4_and_an_empty_one_is_asked_again(owner, line):
    token = make(owner, "demo").json()["token"]
    owner.post(f"/api/talk/{token}/start")
    empty = owner.post(f"/api/talk/{token}/answer?kind=mp4", content=b"")
    assert empty.status_code == 422 and empty.json()["message"].startswith("I couldn't hear that") and not line.files
    assert owner.post(f"/api/talk/{token}/answer?kind=mp4", content=b"3500").status_code == 200
    assert owner.post(f"/api/talk/{token}/answer?kind=../x", content=b"3600").status_code == 200
    assert set(line.files) == {"answer.mp4", "answer.webm"}


def test_empty_guest_recording_can_retry_without_spending_a_turn(visitor, line):
    token = public(visitor, language="Marathi").json()["token"]
    url = f"/api/talk/{token}/answer?kind=mp4"
    for _ in range(2 * trial.DEMO_TURNS):
        response = visitor.post(url, content=b"", headers={"Content-Type": "application/octet-stream"})
        assert response.status_code == 422 and "Tap to speak" in response.json()["message"]
    assert not line.files and not line.asked
    answer = visitor.post(url, content=b"3500", headers={"Content-Type": "application/octet-stream"})
    assert answer.json()["turn"] == 1 and set(line.files) == {"answer.mp4"}
    visitor.post(f"/api/talk/{token}/end")


def test_demo_shows_the_saved_promise_and_check_time(owner, line):
    line.means["Suresh"] = ({"blocked": 0.95}, {"problem": "Pump stopped", "who": "Suresh", "day": "today", "time": "14:00"})
    token = make(owner, "demo").json()["token"]
    owner.post(f"/api/talk/{token}/start")
    reply = owner.post(f"/api/talk/{token}/answer", content=b"Pump stopped. Suresh will fix it by 2 pm today").json()
    assert reply["order"]["promise"] == "Suresh by 2 pm"
    assert reply["order"]["action"] == "Checking at 2:15 pm"
    assert reply["order"]["done"] == 3000 and reply["optional"] and not reply["ended"]
    owner.post(f"/api/talk/{token}/end")
    assert owner.post(f"/api/talk/{token}/answer", content=b"more").status_code == 422


def test_late_reply_does_not_reopen_a_demo(owner, line, monkeypatch):
    take = trial.intake.take

    def end_during_answer(*args, **kwargs):
        reply = take(*args, **kwargs)
        trial.hang_up()
        return reply

    monkeypatch.setattr(trial.intake, "take", end_during_answer)
    line.means["3500"] = ({}, {"done": 3500, "counted": "total"})
    link = "/api/talk/" + make(owner, "demo").json()["token"]
    owner.post(link + "/start")
    assert owner.post(link + "/answer", content=b"3500").status_code == 422
    assert owner.post(link + "/answer", content=b"more").status_code == 422
    assert len(line.asked) == 1


def test_customer_can_give_seven_updates_and_no_eighth(owner, visitor, line):
    token = make(owner, "demo").json()["token"]
    link = f"/api/talk/{token}"
    visitor.post(link + "/start")
    for turn in range(1, 8):
        total = 3200 + turn * 50
        line.means[str(total)] = ({}, {"done": total, "counted": "total"})
        reply = visitor.post(link + "/answer", content=f"{total} in total".encode()).json()
        assert reply["turn"] == turn and reply["order"]["done"] == total
        assert reply["optional"] == (turn < 7)
        assert reply["ended"] == (turn == 7)
    assert len(outcome(owner, token)["talk"]) == 15
    assert visitor.post(link + "/answer", content=b"one more").status_code == 422
    assert len(line.asked) == 7


@pytest.mark.parametrize("words,signal", [("stop", "stop_calls"), ("wrong number", "wrong_person"), ("danger", "urgent")])
def test_safety_ends_a_demo_even_after_an_update(owner, line, words, signal):
    line.means["3500"] = ({}, {"done": 3500, "counted": "total"})
    line.means[words] = ({signal: 1.0, "specific": 0.1}, {})
    link = "/api/talk/" + make(owner, "demo").json()["token"]
    owner.post(link + "/start")
    assert owner.post(link + "/answer", content=b"3500").json()["optional"]
    reply = owner.post(link + "/answer", content=words.encode()).json()
    assert reply["ended"] and not reply["optional"]
    assert owner.post(link + "/answer", content=b"3500").status_code == 422


def test_live_demo_cannot_dial_even_for_an_authorised_host(owner, phone):
    assert ring(owner, "demo").status_code == 422 and not phone.rung


def test_host_can_leave_sample_to_present_demo(owner, line):
    owner.get("/sample/moulding")
    assert "Leave the sample" in owner.get("/tests").text
    assert "Create demo link" in owner.get("/mine?view=tests").text


def test_a_friend_talks_without_signing_in(owner, visitor, line):
    line.means["4800"] = ({}, {"done": 4800, "counted": "total"})
    token = make(owner).json()["token"]
    page = visitor.get(f"/talk/{token}")
    assert "You will be talking to an AI" in page.text
    first = visitor.post(f"/api/talk/{token}/start").json()
    assert first["english"].startswith("Hello Asha. I am an AI assistant") and "last count at Plating is 4,000" in first["english"] and first["sound"]
    reply = visitor.post(f"/api/talk/{token}/answer", content=b"4800 ho gaye").json()
    assert reply["ended"] and "4,800 of 5,000 necklaces" in reply["english"] and "STOP" not in reply["english"]
    assert outcome(owner, token)["ok"] is True
    assert "As expected" in owner.get("/tests").text
    assert visitor.post(f"/api/talk/{token}/answer", content=b"4800 ho gaye").status_code == 422  # the call is over
    assert visitor.post(f"/api/talk/{token}/start").status_code == 422


def test_theek_hai_twice_goes_to_the_manager(owner, line):
    line.means["theek"] = ({"specific": 0.1}, {})
    token = make(owner, "vague").json()["token"]
    owner.post(f"/api/talk/{token}/start")
    again = owner.post(f"/api/talk/{token}/answer", content=b"sab theek hai").json()
    assert not again["ended"] and again["english"].startswith("I need the number") and "last count" not in again["english"]  # short, because it is heard
    assert outcome(owner, token)["ok"] is None  # not judged while they are still talking
    reply = owner.post(f"/api/talk/{token}/answer", content=b"theek hai").json()
    assert reply["ended"] and "I will tell Test manager or the owner" in reply["english"]
    result = outcome(owner, token)
    assert result["ok"] is True and "Goes to their manager first, then to you." in result["facts"]


def test_a_wrong_answer_is_reported_as_wrong(owner, line):
    token = make(owner, "vague").json()["token"]
    owner.post(f"/api/talk/{token}/start")
    owner.post(f"/api/talk/{token}/answer", content=b"judged fine by mistake")
    assert outcome(owner, token)["ok"] is False and "Not as expected" in owner.get("/tests").text


def test_a_stranger_hears_nothing_more_about_the_order(owner, line):
    line.means["wrong number"] = ({"wrong_person": 0.95, "specific": 0.1}, {})
    token = make(owner, "wrong").json()["token"]
    owner.post(f"/api/talk/{token}/start")
    reply = owner.post(f"/api/talk/{token}/answer", content=b"wrong number").json()
    assert reply["ended"] and reply["english"] == "Sorry, I have the wrong person. Thank you."
    assert outcome(owner, token)["ok"] is True


def test_a_moved_date_keeps_both_dates_and_the_reason(owner, line):
    line.means["shop was closed"] = ({"blocked": 0.8}, {"cause": "The shop was closed", "day": "tomorrow", "time": "11:00"})
    token = make(owner, "moved").json()["token"]
    assert "You said you would bring the plating chemical" in owner.post(f"/api/talk/{token}/start").json()["english"]
    reply = owner.post(f"/api/talk/{token}/answer", content=b"shop was closed, 11 tomorrow").json()["english"]
    assert "The first date was 12 pm" in reply and "the date has changed" in reply
    result = outcome(owner, token)
    assert result["ok"] is True and "Dates given: 12 pm, then tomorrow, 11 am (The shop was closed)." in result["facts"]


def test_silence_and_an_old_link_cost_nothing_more(owner, line):
    token = make(owner).json()["token"]
    line.now += timedelta(days=2)
    assert owner.post(f"/api/talk/{token}/start").status_code == 422
    token = make(owner).json()["token"]
    owner.post(f"/api/talk/{token}/start")
    codes = [owner.post(f"/api/talk/{token}/answer", content=b" ").json()["message"] for _ in range(9)]
    assert codes[0].startswith("I couldn't hear that") and codes[-1] == "This call has ended."


# --- On a phone ---

def test_a_phone_does_not_ring_until_everything_is_set_up(owner, line):
    assert ring(owner).status_code == 503 and not line.rung
    page = owner.get("/tests").text
    assert "What is needed to ring a phone" in page and "SARVAM_AGENT_NUMBER" in page


def test_the_call_carries_what_the_agent_must_know(owner, phone):
    assert ring(owner, "behind").status_code == 200
    [sent] = phone.rung
    know = sent["app_config"]["agent_variables"]
    assert sent["user_config"] == {"user_phone_number": "+91" + FRIEND} and sent["app_config"]["app_version"] == 2
    assert sent["app_config"]["app_overrides"] == {"initial_language_name": "Hindi"}
    assert know["worker_name"] == "Asha" and "last count at Plating is 1,000" in know["question"] and know["doubt"] == "Plating was due yesterday."


@pytest.mark.parametrize("change, hour", [({"agreed": False}, 12), ({"phone": "12"}, 12), ({}, 21), ({}, 8)])
def test_nobody_is_rung_without_a_yes_or_at_night(owner, phone, change, hour):
    phone.now = phone.now.replace(hour=hour)
    assert ring(owner, **change).status_code == 422 and not phone.rung


def test_a_whole_call_becomes_an_answer(owner, phone):
    phone.means["maal nahi aaya"] = ({"blocked": 0.9}, {"problem": "The material has not come", "who": "Suresh", "day": "tomorrow", "time": "10:00", "since": "09:00"})
    token = ring(owner, "late_news").json()["token"]
    assert outcome(owner, token)["state"] == "calling"
    phone.attempt = {"connectivity_status": "connected"}
    assert outcome(owner, token)["state"] == "processing"  # it ended, but the words are not there yet
    phone.ended(("agent", "Kitne hue?", "How many are done?"), ("user", "maal nahi aaya, 9 baje se band hai", "The material has not come, stopped since 9"),
                ("agent", "Kaun layega?", "Who will bring it?"), ("user", "Suresh, kal 10 baje", "Suresh, tomorrow at 10"))
    result = outcome(owner, token)
    assert result["ok"] is True and "Suresh promised tomorrow, 10 am." in result["facts"] and "Stopped since 9 am." in result["facts"]
    assert [t["speaker"] for t in phone.asked[-1]] == ["assistant", "worker", "assistant", "worker"]
    before = len(phone.asked)
    outcome(owner, token)
    assert len(phone.asked) == before  # a finished call is not read again


def test_one_word_and_a_hang_up_is_never_fine(owner, phone):
    token = ring(owner).json()["token"]
    phone.ended(("agent", "Kitne hue?", "How many?"), ("user", "4800", "4800"))
    assert outcome(owner, token)["word"] == "Not clear"


@pytest.mark.parametrize("status, word", [("no_answer", "No answer"), ("busy", "No answer"), ("failed", "Call did not go through")])
def test_a_call_that_never_connected(owner, phone, status, word):
    token = ring(owner, "no_answer").json()["token"]
    phone.attempt = {"connectivity_status": status, "failure_reason": "vobiz: Phone number is registered under TRAI NDNC"}
    result = outcome(owner, token)
    assert result["word"] == word and result["ok"] is (True if word == "No answer" else None)
    if status == "failed":
        assert "TRAI NDNC" in result["facts"][0]


def test_a_result_that_never_comes_is_not_shown_as_calling_for_ever(owner, phone):
    token = ring(owner).json()["token"]
    phone.now += timedelta(minutes=21)
    assert outcome(owner, token)["word"] == "Call did not go through"


def test_a_no_outlives_the_test_it_was_said_in(owner, phone):
    phone.means["mat karna"] = ({"stop_calls": 0.95}, {})
    token = ring(owner, "stop").json()["token"]
    phone.ended(("agent", "Kitne hue?", "How many?"), ("user", "dobara call mat karna", "Do not call again"))
    assert outcome(owner, token)["ok"] is True
    owner.delete(f"/api/tests/{token}")
    answer = ring(owner)
    assert answer.status_code == 422 and "asked not to be called" in answer.json()["message"] and len(phone.rung) == 1


def test_someone_who_stopped_calls_in_the_real_factory_is_not_rung(owner, phone, tmp_path):
    db.FILE.set(tmp_path / "owner.db")
    db.add_stopped("+91" + FRIEND)
    assert ring(owner).status_code == 422 and not phone.rung


def test_a_refused_key_is_explained_and_leaves_nothing_behind(owner, phone):
    phone.fails = 401
    answer = ring(owner)
    assert answer.status_code == 503 and "SARVAM_CALLS_KEY" in answer.json()["message"]
    phone.fails = 0
    assert "Your tests" not in owner.get("/tests").text


def test_the_agent_text_uses_exactly_the_words_we_send(owner, phone):
    import re
    from pathlib import Path
    ring(owner)
    text = Path("agent/prompt.md").read_text(encoding="utf-8").split("## Greeting")[1]
    assert set(re.findall(r"{(\w+)}", text)) == set(phone.rung[0]["app_config"]["agent_variables"])
