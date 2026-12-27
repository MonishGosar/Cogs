"""Reading Sarvam's answers. No test here touches the network; a stand-in plays Sarvam."""
import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace as Box

import httpx
import pytest
from sarvamai.core.api_error import ApiError

import judge
import listen
import sarvam
from db import IST

NOW = datetime(2026, 12, 24, 12, 30, tzinfo=IST)
CALM = {"blocked": 0.05, "needs_owner": 0.05, "specific": 0.9, "urgent": 0.02, "stop_calls": 0.02, "wrong_person": 0.02, "patched": 0.02}
FORM = {"done": 350, "counted": "total", "problem": "Plating chemical has run out", "who": "Suresh", "day": "today", "time": "14:00"}
SAID = "worker: 350 are done. The chemical has run out. Suresh will bring it by 2."


def stand_in(words="350 हुए हैं, केमिकल खत्म", english="350 are done. The chemical has run out. Suresh will bring it by 2.",
             judged=CALM, form=FORM, fail=None):
    def answer(result):
        def call(**details):
            if fail:
                raise fail
            return result(details)
        return call
    return Box(
        speech_to_text=Box(transcribe=answer(lambda d: Box(transcript=words if d["mode"] == "transcribe" else english, language_code="hi-IN"))),
        decisions=Box(create=answer(lambda d: Box(answers={name: Box(noul=value) for name, value in judged.items()}))),
        chat=Box(completions_v2=answer(lambda d: Box(choices=[Box(message=Box(content=form if isinstance(form, str) else json.dumps(form)))]))))


@pytest.mark.parametrize("extension,kind", [("mp4", "audio/mp4"), ("m4a", "audio/mp4"), ("webm", "audio/webm")])
def test_both_speech_requests_label_browser_recordings_as_audio(extension, kind):
    sent = {}

    def transcribe(**request):
        sent[request["mode"]] = request["file"]
        return Box(transcript="3500", language_code="mr-IN")

    name = "answer." + extension
    sarvam.hear(Box(speech_to_text=Box(transcribe=transcribe)), name, b"recording")
    assert sent == {mode: (name, b"recording", kind) for mode in ("transcribe", "translate")}


# --- A model can misread. What nobody said must never reach an order. ---

def test_what_was_said_is_kept():
    kept = sarvam.check(FORM, SAID, NOW)
    assert (kept["done"], kept["who"], kept["by"]) == (350, "Suresh", datetime(2026, 12, 24, 14, tzinfo=IST))


@pytest.mark.parametrize("change, field, value", [
    ({"done": 3500}, "done", None), ({"done": True}, "done", None), ({"done": "350"}, "done", None),
    ({"who": "Prakash"}, "who", ""), ({"day": "none"}, "by", None), ({"day": "someday"}, "by", None),
    ({"time": "25:00"}, "by", None), ({"time": "11:00"}, "by", None),
])
def test_what_was_not_said_is_dropped(change, field, value):
    assert sarvam.check({**FORM, **change}, SAID, NOW)[field] == value


def test_numbers_written_with_commas_are_understood():
    assert sarvam.check({**FORM, "done": 100000}, "worker: 1,00,000 pieces", NOW)["done"] == 100000


def test_a_number_in_our_own_question_is_not_an_answer():
    turns = [{"speaker": "assistant", "text": "The last count is 350. How many are done now?"}, {"speaker": "worker", "text": "All fine, the line is running."}]
    assert sarvam.details(stand_in(), turns, NOW)["done"] is None


@pytest.mark.parametrize("day, clock, expected", [
    ("tomorrow", "10 o'clock", (25, 10)), ("today", "2 o'clock", (24, 14)), ("today", "02:00", (24, 14)), ("tomorrow", "5", (25, 17)),
    ("today", "2 pm", (24, 14)), ("tomorrow", "8 a.m.", (25, 8)), ("today", "4.30 pm", (24, 16)), ("today", "soon", None), ("today", "27 o'clock", None)])
def test_times_the_way_sarvam_really_writes_them(day, clock, expected):
    moment = sarvam.promised(day, clock, NOW)
    assert (moment and (moment.day, moment.hour)) == expected


def test_the_translation_never_changes_a_count():
    # Real answer, 26 December: the Hindi said 4800 and the English said 4820.
    turns = [{"speaker": "worker", "text": "4800 पीस हो गए हैं"}, {"speaker": "worker, in English", "text": "There are 4820 pieces in total"}]
    assert sarvam.details(stand_in(form={**FORM, "done": 4820}), turns, NOW)["done"] is None
    assert sarvam.details(stand_in(form={**FORM, "done": 4800}), turns, NOW)["done"] == 4800


def test_numbers_said_as_words_are_read_from_the_english():
    turns = [{"speaker": "worker", "text": "ग्यारह बजे से बंद है"}, {"speaker": "worker, in English", "text": "Closed since 11 o'clock"}]
    assert sarvam.details(stand_in(form={**FORM, "since": "11 o'clock"}), turns, NOW)["since"].hour == 11


@pytest.mark.parametrize("problem, kept", [("Nothing in the way", ""), ("No problem at all.", ""), ("None", ""), ("No truck for the next load", "No truck for the next load")])
def test_no_problem_is_not_a_problem(problem, kept):
    assert sarvam.check({**FORM, "problem": problem}, SAID, NOW)["problem"] == kept


@pytest.mark.parametrize("since, said, hour", [
    ("11:00", "worker: stopped since 11", 11), ("11:00", "worker: stopped", None), ("15:00", "worker: stopped at 3", None), ("", "worker: 11", None), ("nonsense", "worker: 11", None)])
def test_when_it_stopped_is_kept_only_if_it_was_said(since, said, hour):
    kept = sarvam.check({**FORM, "since": since}, said, NOW)["since"]
    assert (kept and kept.hour) == hour


def test_tomorrow_without_a_time_means_by_the_evening():
    assert sarvam.promised("tomorrow", "", NOW) == datetime(2026, 12, 25, 18, tzinfo=IST)


@pytest.mark.parametrize("form", ["", "not json", "[]", "null", "{}"])
def test_a_broken_answer_is_empty_not_wrong(form):
    assert sarvam.details(stand_in(form=form), [{"speaker": "worker", "text": SAID}], NOW) == {"done": None, "counted": "unknown", "problem": "", "cause": "", "who": "", "by": None, "since": None}


def test_a_missing_answer_from_prism_counts_as_no_answer():
    assert sarvam.answers(stand_in(judged={"blocked": 0.9}), []) is None


@pytest.mark.parametrize("fail, words", [
    (ApiError(status_code=403), "refused the key"), (ApiError(status_code=402), "no Sarvam credits"),
    (ApiError(status_code=429), "too many requests"), (ApiError(status_code=500), "error 500"),
    (httpx.ReadTimeout("slow"), "Could not reach"),
])
def test_every_failure_says_what_to_do(fail, words):
    with pytest.raises(sarvam.Trouble, match=words):
        sarvam.hear(stand_in(fail=fail), "a.ogg", b"")


def test_cogs_speaks_as_a_man_in_every_language():
    sent = []
    sarvam.translate(Box(text=Box(translate=lambda **d: sent.append(d) or Box(translated_text="ठीक है"))), "All right", "Hindi")
    assert sent[0]["speaker_gender"] == "Male" and set(sarvam.VOICES) == set(sarvam.CODES)
    assert sarvam.VOICES == {"Hindi": "shubh_hi_customer", "Marathi": "nilesh_mr_conversation",
                             "Gujarati": "bhavik_gu_conversation", "English": "shubh_en_recovery"}
    page = Path("templates/landing.html").read_text(encoding="utf-8")
    assert "बोल रहा हूँ" in page and "रही हूँ" not in page and "rahi hoon" not in Path("agent/prompt.md").read_text(encoding="utf-8")


def test_a_translation_that_changes_a_number_is_not_sent():
    says = lambda words: Box(text=Box(translate=lambda **d: Box(translated_text=words)))
    assert sarvam.translate(says("3,000 हो गए"), "3,000 are done", "Hindi") == "3,000 हो गए"
    assert sarvam.translate(says("300 हो गए"), "3,000 are done", "Hindi") == "3,000 are done"
    assert sarvam.translate(says(""), "Thank you", "Marathi") == "Thank you"
    assert sarvam.translate(None, "Thank you", "English") == "Thank you"


def test_no_key_stops_before_any_request(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "")
    with pytest.raises(sarvam.Trouble, match="same line"):
        sarvam.connect()


# --- Orders in emails are suggestions, and only if the number is really there ---

MAILS = [{"sender": "buyer@example.com", "subject": "Order", "text": "Please send 5,000 necklaces by 2 January."}]
FOUND = {"email": 1, "target": 5000, "what": "necklaces", "due": "2027-01-02"}


def orders(*found):
    return sarvam.orders_in(stand_in(form={"orders": list(found)}), MAILS, NOW.date())


def test_an_order_in_an_email_is_suggested():
    assert orders(FOUND) == [{"target": 5000, "what": "necklaces", "due": "2027-01-02", "sender": "buyer@example.com", "subject": "Order"}]


@pytest.mark.parametrize("change", [{"target": 90000}, {"target": 0}, {"target": "5000"}, {"email": 2}, {"email": 0}, {"what": " "}])
def test_an_order_nobody_wrote_is_dropped(change):
    assert orders({**FOUND, **change}) == []


@pytest.mark.parametrize("due", ["", "soon", "2020-01-01", None])
def test_a_date_that_cannot_be_right_is_left_empty(due):
    assert orders({**FOUND, "due": due})[0]["due"] == ""


def test_no_emails_means_no_request():
    assert sarvam.orders_in(None, [], NOW.date()) == []
    assert sarvam.orders_in(stand_in(form="broken"), MAILS, NOW.date()) == []


# --- A voice note, all the way to the owner's screen ---

def note(tmp_path, name, **sarvam_says):
    path = tmp_path / name
    path.write_bytes(b"sound")
    return listen.listen(stand_in(**sarvam_says), path, NOW)


def test_a_promise_is_followed_up(tmp_path):
    r = note(tmp_path, "Plating Ramesh (stuck).ogg", judged={**CALM, "blocked": 0.9})
    assert (r["step"], r["name"], r["truth"], r["status"], r["done"]) == ("Plating", "Ramesh", "stuck", "stuck", 350)
    assert r["screen"] == "FOLLOWING UP: Plating chemical has run out Suresh said 2 pm. Checking at 2:15 pm."


def test_a_problem_without_a_promise_reaches_the_owner(tmp_path):
    r = note(tmp_path, "Plating Ramesh.ogg", judged={**CALM, "blocked": 0.9}, form={**FORM, "day": "none"})
    assert r["screen"].startswith("NEEDS YOU") and r["truth"] is None


def test_silence_is_never_fine(tmp_path):
    assert note(tmp_path, "Packing Imran.ogg", words="", english=" ")["status"] == "unclear"


def test_file_names_people_really_use():
    names = {p: listen.label(Path(p)) for p in ("Stone setting Farida (fine).m4a", "Ramesh.ogg", "PTT-2026 (1).opus")}
    assert names["Stone setting Farida (fine).m4a"] == {"step": "Stone setting", "name": "Farida", "truth": "fine"}
    assert names["Ramesh.ogg"]["name"] == "Ramesh" and names["PTT-2026 (1).opus"]["truth"] is None


def test_the_score_leads_with_the_mistake_that_hurts():
    rows = [{"truth": "stuck", "status": "fine"}, {"truth": "stuck", "status": "stuck"}, {"truth": "fine", "status": "stuck"}, {"truth": None, "status": "fine"}]
    lines = listen.score(rows).splitlines()
    assert "marked fine:  1 of 2" in lines[0] and "1 of 2" in lines[1] and "1 of 1" in lines[2]


def test_questions_sent_to_prism_are_the_ones_we_judge():
    assert set(judge.YES_NO) == set(CALM)


@pytest.mark.parametrize("problem, kept", [("Work stopping.", False), ("Work is not stopping", False), ("Unknown", False), ("Not mentioned", False), ("Is it fixed?", False),
                                           ("Work stopping due to a power cut", True), ("Unclear drawing from the customer", True), ("No material", True)])
def test_empty_phrases_are_not_problems_but_real_ones_stay(problem, kept):
    assert bool(sarvam.check({**FORM, "problem": problem}, SAID, NOW)["problem"]) is kept
