"""What the home screen says."""
import pytest

import today


def person(status, state="done", sorted=False):
    return {"id": 1, "name": "A", "state": state, "status": status, "sorted": sorted}


def headline(*people):
    return today.build(list(people), "5:42 pm", sample=True)["headline"]


def test_stuck_people_lead_the_headline():
    assert headline(person("fine"), person("fine"), person("stuck")) == ["Ek atka hai.", "Do theek hain."]


def test_all_fine_only_when_everyone_was_reached():
    assert headline(person("fine"), person("fine"))[0] == "Sab theek."
    assert headline(person("fine"), person("no_answer")) == ["Koi atka nahi mila.", "Ek se baat nahi hui."]
    assert headline(person("fine"), person("failed"))[0] != "Sab theek."
    assert headline(person("fine"), person("unclear")) == ["Ek saaf nahi.", "Ek theek hai."]


def test_never_says_fine_while_calls_are_running():
    lines = headline(person("fine"), person("stuck", state="calling"))
    assert lines == ["Ek se baat chal rahi hai."]


def test_numbers_are_spoken_for_any_team_we_expect():
    words = [today.say(n) for n in range(1, 31)]
    assert (words[0], words[-1], len(set(words))) == ("Ek", "Tees", 30)
    assert today.say(31) == "31"
    assert headline(person("stuck")) == ["Ek atka hai."]


def test_no_team_and_no_calls_yet():
    assert headline() == ["Pehle apni team jodiye."]
    assert headline(person(None, state="none")) == ["Aaj kisi se baat nahi hui."]


def test_a_sorted_person_calms_the_sky():
    assert today.build([person("stuck")], "", True)["heat"] > 0
    assert today.build([person("stuck", sorted=True)], "", True)["heat"] == 0


@pytest.mark.parametrize("statuses, order", [
    (["fine", "unclear", "stuck", "urgent"], ["urgent", "stuck", "unclear", "fine"]),
])
def test_most_urgent_first(statuses, order):
    people = today.build([person(s) for s in statuses], "", True)["people"]
    assert [p["status"] for p in people] == order


def test_sky_warms_with_more_people_and_fills_when_urgent():
    heats = [today.build([person("stuck")] * n, "", True)["heat"] for n in range(5)]
    assert heats == sorted(heats) and heats[-1] < 1
    assert today.build([person("urgent")], "", True)["heat"] == 1


def where(*people):
    return today.where([{**p, "task": f"Kaam{i}"} for i, p in enumerate(people)])


def test_process_headline_names_the_place_that_stopped():
    assert where(person("fine"), person("stuck")) == ["Kaam Kaam1 par ruka hai."]
    assert where(person("urgent"), person("stuck")) == ["Kaam do jagah ruka hai."]
    assert where(person("stuck"), person("fine", state="calling")) == ["Kaam Kaam0 par ruka hai.", "Baaki se pooch rahe hain."]


def test_process_headline_does_not_claim_more_than_it_knows():
    assert where(person("fine"), person("fine")) == ["Kaam chal raha hai."]
    assert where(person("fine"), person("no_answer")) == ["Kaam kahin ruka nahi mila.", "Ek jagah pakka nahi."]
    assert where(person("fine"), person("stuck", state="calling")) == ["Sabse pooch rahe hain."]
    assert where(person("fine"), person("stuck", sorted=True)) == ["Kaam chal raha hai."]
    assert where(person(None, state="none")) == ["Aaj kisi se baat nahi hui."]
    assert where() == ["Pehle apni team jodiye."]
