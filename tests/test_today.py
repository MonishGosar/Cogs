"""What the Today and Process screens say."""
import pytest

import today


def person(status=None, state="done", sorted=False, name="Asha", step="Packing"):
    return {"id": 1, "name": name, "step": step, "state": state, "status": status, "sorted": sorted}


def view(*people, steps=("Cutting", "Packing"), flow=True):
    return today.build(list(people), "5:42 pm", sample=True, steps=steps, flow=flow)


def headline(*people):
    return view(*people)["headline"]


def where(*people):
    return view(*people)["where"]


def test_stuck_people_lead_the_headline():
    assert headline(person("fine"), person("fine"), person("stuck")) == ["One person is stuck.", "Two are fine."]
    assert headline(person("urgent"), person("stuck"))[0] == "One person needs a call now."


def test_everyone_is_fine_only_when_everyone_was_reached():
    assert headline(person("fine"), person("fine"))[0] == "Everyone is fine."
    assert headline(person("fine"), person("no_answer")) == ["Nobody is stuck so far.", "One person was not reached."]
    assert headline(person("fine"), person("failed"))[0] != "Everyone is fine."
    assert headline(person("fine"), person("unclear")) == ["One person is not clear.", "One is fine."]


def test_never_says_fine_while_calls_are_running():
    assert headline(person("fine"), person("stuck", state="calling")) == ["Talking to one person."]
    assert where(person("fine"), person("stuck", state="calling")) == ["Asking everyone now."]


def test_numbers_are_words_for_any_team_we_expect():
    words = [today.say(n) for n in range(1, 31)]
    assert (words[0], words[-1], len(set(words))) == ("One", "Thirty", 30)
    assert today.say(31) == "31"


def test_before_the_first_call():
    assert headline() == where() == ["Add your team to start."]
    assert headline(person(state="none")) == where(person(state="none")) == ["No calls yet today."]


def test_people_who_have_not_agreed_are_never_counted_as_called():
    assert headline(person(state="waiting")) == ["Nobody can be called yet.", "One person still needs to say yes."]
    assert headline(person(state="waiting"), person(state="waiting"))[1] == "Two people still need to say yes."
    assert headline(person(state="waiting"), person(state="none")) == ["No calls yet today."]


def test_a_sorted_person_calms_the_sky():
    assert view(person("stuck"))["heat"] > 0
    assert view(person("stuck", sorted=True))["heat"] == 0


def test_sky_warms_with_more_people_and_fills_when_urgent():
    heats = [view(*[person("stuck")] * n)["heat"] for n in range(5)]
    assert heats == sorted(heats) and heats[-1] < 1
    assert view(person("urgent"))["heat"] == 1


def test_most_urgent_first():
    people = view(*[person(s) for s in ("fine", "unclear", "stuck", "urgent")])["people"]
    assert [p["look"] for p in people] == ["urgent", "stuck", "unclear", "fine"]


# --- Process ---

def test_process_headline_names_the_person_and_the_place():
    assert where(person("fine"), person("stuck", name="Suresh", step="Cutting")) == ["Suresh is stuck at Cutting."]
    assert where(person("stuck", name="Suresh", step="")) == ["Suresh is stuck."]
    assert where(person("stuck"), person("urgent")) == ["Two people are stuck."]
    assert where(person("stuck"), person("fine", state="calling"))[1] == "Still asking the others."


def test_process_headline_does_not_claim_more_than_it_knows():
    assert where(person("fine"), person("fine")) == ["Work is moving everywhere."]
    assert where(person("fine"), person("no_answer")) == ["Nobody is stuck so far.", "One person gave no clear answer."]


def test_a_step_shows_the_state_that_matters_most_there():
    steps = view(person("fine"), person("stuck"), person("fine", step="Cutting"))["steps"]
    assert [(s["name"], s["look"], len(s["people"])) for s in steps] == [("Cutting", "fine", 1), ("Packing", "stuck", 2)]


def test_people_without_a_step_are_still_shown():
    steps = view(person("fine", step=""))["steps"]
    assert [(s["name"], s["look"]) for s in steps] == [("Cutting", "empty"), ("Packing", "empty"), ("", "fine")]


def test_every_state_has_a_name_on_screen():
    assert {*today.LIVE, *today.CARDS, "fine", "no_answer", "failed", "none", "waiting", "sorted"} == set(today.WORDS)
