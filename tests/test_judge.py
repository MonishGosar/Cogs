"""What a finished call means."""
import pytest

import judge

CALM = {"blocked": 0.05, "needs_owner": 0.05, "specific": 0.9, "urgent": 0.02, "stop_calls": 0.02, "wrong_person": 0.02, "patched": 0.02}


def said(*texts):
    return [{"role": "worker", "text": text} for text in texts]


def status(turns=said("12 tonnes are cut.", "3 are left."), **changes):
    return judge.decide({**CALM, **changes}, turns)


def test_fine_has_to_be_earned():
    assert status() == "fine"
    assert status(specific=0.2) == "unclear"          # "sab theek hai" and nothing else
    assert status(turns=said("Haan.")) == "unclear"   # hung up early
    assert status(turns=said("Haan.", "  ")) == "unclear"
    assert status(turns=[]) == "unclear"


@pytest.mark.parametrize("question", ["blocked", "needs_owner"])
@pytest.mark.parametrize("value, expected", [(0.29, "fine"), (0.3, "unclear"), (0.59, "unclear"), (0.6, "stuck"), (1, "stuck")])
def test_every_edge(question, value, expected):
    assert status(**{question: value}) == expected


def test_danger_comes_first_even_in_one_short_sentence():
    assert status(turns=said("Haath kat gaya."), urgent=0.5) == "urgent"
    assert status(urgent=0.9, blocked=0.9, wrong_person=0.9) == "urgent"


def test_a_stuck_worker_who_hangs_up_is_still_stuck():
    assert status(turns=said("Machine band hai."), blocked=0.9) == "stuck"


@pytest.mark.parametrize("change", [{"urgent": 0.2}, {"urgent": 0.49}, {"wrong_person": 0.3}, {"patched": 0.5}])
def test_a_hint_of_trouble_is_never_fine(change):
    assert status(**change) == "unclear"


def test_the_wrong_person_never_counts_as_the_worker():
    assert status(wrong_person=0.9) == "unclear"
    assert status(wrong_person=0.9, blocked=0.9) == "unclear"


@pytest.mark.parametrize("answers", [
    None, {}, {**CALM, "blocked": None}, {**CALM, "specific": "yes"}, {**CALM, "urgent": float("nan")},
    {**CALM, "blocked": 1.4}, {key: value for key, value in CALM.items() if key != "needs_owner"},
])
def test_when_prism_fails_nobody_is_called_fine(answers):
    assert judge.decide(answers, said("12 tonnes are cut.", "3 are left.")) == "unclear"
    assert judge.wants_no_calls(answers) is False


def test_calls_stop_only_on_a_clear_request():
    assert judge.wants_no_calls({**CALM, "stop_calls": 0.7}) is True
    assert judge.wants_no_calls({**CALM, "stop_calls": 0.5}) is False


def test_questions_have_only_the_keys_prism_accepts():
    for question in judge.QUESTIONS.values():
        assert set(question) <= {"type", "instructions", "criteria"}
