"""What the owner sees, and when the AI follows up."""
from datetime import date, datetime, timedelta

import pytest

import today
from db import IST

NOW = datetime(2026, 12, 24, 12, 30, tzinfo=IST)  # a Thursday
STEPS = ["Cutting", "Packing"]


def at(hour, minute=0, day=24):
    return datetime(2026, 12, day, hour, minute, tzinfo=IST)


def item(status="fine", state="done", **more):
    return {"id": 1, "name": "Asha", "step": "Packing", "order": 1, "state": state, "status": status,
            "text": "Something", "at": NOW, "story": [], **more}


def stuck(**promise):
    return item("stuck", promise={"what": "Boxes", "who": "Ravi", "by": at(14), **promise})


def order(due=date(2026, 12, 26), target=1000, **counts):
    return {"id": 1, "what": "shirts", "target": target, "due": due, "value": 180000,
            "counts": {step: {"done": done, "since": since, "at": when} for step, (done, since, when) in counts.items()}}


def view(*items, orders=None, now=NOW, flow=True):
    return today.build([order()] if orders is None else orders, list(items), now, sample=True, steps=STEPS, flow=flow)


# --- Who hears about it: the AI first, the owner only when the AI can't settle it ---

def test_a_promise_is_chased_and_the_owner_is_left_alone():
    v = view(stuck())
    assert not v["needs"] and v["heat"] == 0
    [chase] = v["following"]
    assert (chase["title"], chase["text"], chase["next"]) == ("Boxes", "Ravi said 2 pm.", "Checking at 2:15 pm")
    assert v["headline"] == ["Nothing needs you right now.", "One thing is being followed up."]


@pytest.mark.parametrize("promise, words", [
    ({"by": None}, "Nobody has said when"), ({"who": ""}, "Nobody has said when"),
    ({"by": at(9, day=25), "was": at(14)}, "Ravi said 2 pm, and now says tomorrow, 9 am."),
    ({"by": at(17), "was": at(14), "moved": 2}, "changed the time twice"),
    ({"by": at(9, day=27)}, "after the order is due"),
])
def test_the_owner_hears_when_a_promise_breaks(promise, words):
    v = view(stuck(**promise))
    assert not v["following"] and words in v["needs"][0]["why"] and v["heat"] > 0
    assert v["headline"] == ["One thing needs you."]


def test_a_small_slip_on_the_same_day_does_not_bother_the_owner():
    assert not view(stuck(by=at(16), was=at(14), moved=1))["needs"]


def test_a_problem_with_no_promise_at_all_goes_to_the_owner():
    assert view(item("stuck"))["needs"]


def test_danger_goes_to_the_owner_first_and_fills_the_sky():
    v = view(stuck(by=None), item("urgent", id=2))
    assert [n["look"] for n in v["needs"]] == ["urgent", "stuck"] and v["heat"] == 1


@pytest.mark.parametrize("status", ["unclear", "no_answer", "failed"])
def test_no_clear_answer_is_tried_once_more_then_handed_over(status):
    assert view(item(status))["following"][0]["next"].endswith("at 1:15 pm")
    assert "twice" in view(item(status, tries=2))["needs"][0]["why"]


@pytest.mark.parametrize("status", [None, "", "great"])
def test_a_status_we_do_not_know_is_never_good_news(status):
    assert not view(item(status))["well"] and view(item(status))["following"]


def test_the_summary_says_the_same_as_the_screen():
    lines = today.summary(view(stuck(by=None), item("no_answer", id=2), orders=[order(Cutting=(600, MON, NOW))]))
    assert lines[0].startswith("One thing needs you.") and "Nobody has said when" in lines[1] and "Calling again at 1:15 pm" in lines[2]
    assert "Cutting finishes on Sunday" in lines[3] and "600 of 1,000" in lines[3]


def test_sorting_it_out_calms_everything():
    v = view(stuck(by=None) | {"sorted": True})
    assert not v["needs"] and not v["following"] and v["heat"] == 0


def test_the_button_calls_whoever_holds_the_answer():
    ravi = item("fine", id=2, name="Ravi", phone="+91222")
    need = view(stuck(by=at(9, day=25), was=at(14)) | {"phone": "+91111"}, ravi)["needs"][0]
    assert (need["call"], need["phone"]) == ("Ravi", "+91222")
    need = view(item("stuck", phone="+91111"))["needs"][0]
    assert (need["call"], need["phone"]) == ("Asha", "+91111")


# --- When it calls ---

@pytest.mark.parametrize("wanted, allowed", [
    (at(8, 59), at(9)), (at(9), at(9)), (at(19, 59), at(19, 59)), (at(20), at(9, day=25)), (at(23, 30), at(9, day=25)),
])
def test_never_calls_before_nine_or_after_eight(wanted, allowed):
    assert today.call_time(wanted) == allowed


def test_a_late_promise_is_checked_the_next_morning():
    assert view(stuck(by=at(19, 50)))["following"][0]["next"] == "Checking tomorrow, 9 am"


# --- Orders ---

MON, WED = date(2026, 12, 21), date(2026, 12, 23)


def test_late_by_simple_pace():
    # 600 in 4 days is 150 a day, so 400 more take 3 days: Sunday.
    [o] = view(orders=[order(Cutting=(600, MON, NOW))])["orders"]
    assert o["late"] == "At this pace, Cutting finishes on Sunday. The order is due on Saturday."
    assert view(orders=[order(Cutting=(700, MON, NOW))])["orders"][0]["late"] is None


def test_the_first_late_step_is_named_as_the_cause():
    [o] = view(orders=[order(Cutting=(600, MON, NOW), Packing=(100, MON, NOW))])["orders"]
    assert "Cutting" in o["late"] and "Packing" not in o["late"]


def test_an_order_past_its_date_is_late_until_the_last_step_is_done():
    late = order(due=WED, Cutting=(1000, MON, NOW), Packing=(900, MON, NOW))
    assert view(orders=[late])["orders"][0]["late"] == "This order was due yesterday."
    late["counts"]["Packing"]["done"] = 1000
    assert view(orders=[late])["orders"][0]["late"] is None


def test_counts_that_cannot_both_be_true_are_asked_again():
    v = view(orders=[order(Cutting=(500, MON, NOW), Packing=(700, MON, NOW))])
    assert v["orders"][0]["clash"]["text"] == "Packing says 700, but Cutting has finished only 500."
    assert v["following"][0]["next"] == "Asking both again at 1:15 pm"
    assert "The counts don't match on one order." in v["orders_headline"]


def test_an_older_count_is_out_of_date_not_wrong():
    assert view(orders=[order(Cutting=(500, MON, at(18, day=23)), Packing=(700, MON, NOW))])["orders"][0]["clash"] is None


def test_teams_side_by_side_are_never_compared():
    assert view(orders=[order(Cutting=(500, MON, NOW), Packing=(700, MON, NOW))], flow=False)["orders"][0]["clash"] is None


# --- Each step has its own date ---

def dated(*items, lead=2, **counts):
    return today.build([order(**counts)], list(items), NOW, sample=True, steps=STEPS, flow=True, leads={"Cutting": lead})


def test_a_step_is_late_by_its_own_date_before_the_order_is():
    # The order is due on Saturday. Cutting must finish two days earlier, which is today.
    [o] = dated(Cutting=(800, MON, NOW))["orders"]
    assert o["late"] == "At this pace, Cutting finishes tomorrow. It is due today." and o["line"][0]["due_text"] == "Due today"
    assert dated(lead=3)["orders"][0]["late"] == "Cutting was due yesterday."
    assert dated(lead=3, Cutting=(1000, MON, NOW))["orders"][0]["late"] is None


def test_a_promise_after_the_steps_own_date_reaches_the_owner():
    late = item("stuck", step="Cutting", promise={"what": "Blade", "who": "Ravi", "by": at(12, day=25)})
    assert dated(late)["needs"][0]["why"] == "Ravi says tomorrow, 12 pm, which is after Cutting is due."


def test_the_question_starts_with_the_facts():
    asked = today.question("Cutting", order(Cutting=(600, MON, NOW)), {"Cutting": 1}, NOW)
    assert asked.startswith("1,000 shirts: the last count at Cutting is 600. Cutting must finish tomorrow. How many shirts are done at Cutting")
    assert "there is no count from Packing yet" in today.question("Packing", order(), {}, NOW)


def test_the_owner_sees_when_the_work_stopped():
    assert view(stuck(by=None), orders=[order()])["needs"][0]["stopped"] == ""
    assert view({**stuck(by=None), "since": at(9)})["needs"][0]["stopped"] == "Stopped since 9 am."


# --- Headlines never claim too much ---

def test_a_calm_headline_only_when_everyone_was_reached_and_nothing_is_late():
    assert view(item())["headline"] == ["Nobody reported a problem."]
    assert view(item(), item(state="none", id=2), item(state="waiting", id=3))["headline"] == ["Nobody reported a problem so far.", "Two people were not asked."]
    assert view(item(), item("no_answer", id=2))["headline"][0] == "Nothing needs you right now."
    assert view(item(), orders=[order(Cutting=(600, MON, NOW))])["headline"] == ["One order may be late."]


def test_while_calls_are_running():
    assert view(item(), item(state="calling", id=2))["headline"] == ["Calling one person."]
    assert view(stuck(by=None), item(state="calling", id=2), item(state="queued", id=3))["headline"] == ["One thing needs you.", "Calling one person."]
    assert view(item(state="processing"))["headline"] == ["Reading the answers."]


def test_before_the_first_call():
    assert view()["headline"] == ["Add your team to start."]
    assert view(item(state="none"))["headline"] == ["Nobody has been asked yet today."]
    assert view(item(state="waiting"))["headline"][0] == "Nobody can be called yet."
    assert view(orders=[])["orders_headline"] == ["Add your first order."]
    assert view()["orders_headline"] == ["No counts yet."]


# --- Words ---

def test_numbers_and_money_are_written_the_indian_way():
    assert [today.count(n) for n in (0, 999, 1000, 100000, 12345678)] == ["0", "999", "1,000", "1,00,000", "1,23,45,678"]
    assert [today.rupees(n) for n in (500, 95000, 180000, 200000, 25000000)] == ["₹500", "₹95,000", "₹1.8 lakh", "₹2 lakh", "₹2.5 crore"]


def test_days_are_said_the_way_people_say_them():
    said = [today.day(NOW.date() + timedelta(days=n), NOW.date()) for n in (-1, 0, 1, 2, 6, 7)]
    assert said == ["yesterday", "today", "tomorrow", "Saturday", "Wednesday", "31 December"]


def test_headline_numbers_are_words():
    words = [today.say(n) for n in range(1, 31)]
    assert (words[0], words[-1], len(set(words))) == ("One", "Thirty", 30)


# --- One answer against everyone else's ---

def picture(done=None, stuck=False, said="", ahead=3600, own=3000, items=(), flow=True, days_old=0, step="Plating"):
    at = NOW - timedelta(days=days_old)
    order = {"id": 1, "what": "necklaces", "target": 5000, "due": NOW.date() + timedelta(days=5), "counts": {
        "Polishing": {"done": ahead, "since": NOW.date() - timedelta(days=4), "at": at, "base": 0},
        "Plating": {"done": own, "since": NOW.date() - timedelta(days=4), "at": NOW - timedelta(days=1), "base": own}}}
    return today.against(order, step, done, stuck, said, ["Polishing", "Plating", "Packing"], flow, items, NOW)


def test_a_step_cannot_finish_more_than_the_one_before():
    assert picture(4500) == ("Polishing has finished only 3,600.", "Which count is right?")
    assert not picture(3600)
    assert not picture(3700, days_old=1)  # yesterday's count is out of date, not wrong
    assert not picture(3700, flow=False)  # side by side, one step says nothing about the next


def test_blaming_the_step_before_is_checked_with_its_count():
    assert picture(stuck=True, said="nothing is coming from polishing", ahead=4600)[0] == "Polishing has finished 4,600, and 3,000 are done at Plating."
    assert not picture(stuck=True, said="nothing is coming from polishing", ahead=3000)  # they really have run out
    assert not picture(stuck=True, said="the plating chemical has run out", ahead=4600)  # not about that step


def test_saying_fine_while_the_next_step_waits_for_you():
    waiting = {"step": "Packing", "status": "stuck", "text": "No pieces are coming from Plating."}
    assert picture(said="all fine", items=[waiting])[0] == "Packing says: No pieces are coming from Plating."
    assert not picture(said="all fine", items=[{**waiting, "sorted": True}]) and not picture(said="all fine", items=[{**waiting, "text": "The boxes have run out."}])


def test_a_sudden_jump_is_asked_about():
    fact, ask = picture(5000, ahead=5000, own=1000)
    assert fact == "That is 4,000 more since the last count. Before, it was about 250 a day." and ask == "Is that right?"
    assert not picture(3600)


def test_the_first_step_and_unknown_steps_have_nobody_before_them():
    assert not picture(4000, step="Polishing") and not picture(4000, step="Dispatch")
