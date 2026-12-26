"""Turns a finished call into a status. No network and no database, so every rule can be tested.

Sarvam Prism answers the questions with a number from 0 (no) to 1 (yes). Plain rules decide the rest.
When in doubt the answer is "unclear". "fine" has to be earned: the worker said something concrete,
and nothing pointed to a problem.
"""

# Each question may only have type, instructions and criteria. Prism refuses anything else.
QUESTIONS = {
    "blocked": {"type": "noul", "instructions":
        "Is something stopping this worker from continuing or finishing the work right now, "
        "which has not already been solved?"},
    "needs_owner": {"type": "noul", "instructions":
        "Does this worker need a decision, money, material, a repair or extra people from the owner?"},
    "specific": {"type": "noul", "instructions":
        "Did the worker say something concrete about what is done or what is left, "
        "rather than only a general 'it is fine' or 'it will be done'?"},
    "urgent": {"type": "noul", "instructions":
        "Is a person hurt or ill, or in danger of being hurt right now, such as by fire, gas, electricity or a threat? "
        "A machine that is weak, repaired for now, or may stop is not a danger by itself."},
    "patched": {"type": "noul", "instructions":
        "Is the work going on only because of a temporary fix, or a part that may fail soon?"},
    "stop_calls": {"type": "noul", "instructions":
        "Did the worker clearly ask not to be called again by this assistant?"},
    "wrong_person": {"type": "noul", "instructions":
        "Is the person who answered someone other than the worker who was called, or do they say that this is a wrong number?"},
    "reason": {"type": "choice", "instructions": "What is the main thing holding up the work?",
        "criteria": {
            "material": "Material or stock is missing or late",
            "machine": "A machine, tool, vehicle or power problem",
            "people": "Someone is absent or more hands are needed",
            "money": "Payment, cash or a purchase approval is pending",
            "instructions": "Waiting for a decision, drawing or clear instructions",
            "other": "Something else is holding it up",
            "none": "Nothing is holding up the work"}},
}
YES_NO = [name for name, question in QUESTIONS.items() if question["type"] == "noul"]

# Starting values. Tune them on half of the test cases and report the other half.
# They lean towards flagging: missing a stuck person costs more than one extra call.
URGENT = 0.5
STUCK = 0.6
DOUBT = 0.3
HINT = 0.2       # even a hint of danger is never "fine"
CONCRETE = 0.5
ASKED = 0.7      # stopping calls for good, or treating it as the wrong person, needs a clearer yes
ENOUGH_TURNS = 2


def decide(answers, turns, enough=ENOUGH_TURNS):
    """The status after a connected call: urgent, stuck, unclear or fine.

    answers: question name to a number from 0 to 1, or None when Prism could not answer.
    turns: dicts with role ("agent" or "worker") and text.
    enough: how many times the worker must speak before "fine" is believed. A voice note is one turn.
    """
    if not usable(answers):
        return "unclear"
    if answers["urgent"] >= URGENT:
        return "urgent"  # checked first: someone hurt may say one sentence and hang up
    if answers["wrong_person"] >= ASKED:
        return "unclear"
    if max(answers["blocked"], answers["needs_owner"]) >= STUCK:
        return "stuck"
    if len([t for t in turns if t["role"] == "worker" and t["text"].strip()]) < enough:
        return "unclear"
    if max(answers["blocked"], answers["needs_owner"], answers["wrong_person"]) >= DOUBT or answers["specific"] < CONCRETE:
        return "unclear"
    if answers["urgent"] >= HINT or answers["patched"] >= CONCRETE:
        return "unclear"  # still running, but on a patch: worth a call before it stops
    return "fine"


def usable(answers):
    """True only if every yes/no question has a real number from 0 to 1."""
    return bool(answers) and all(
        isinstance(answers.get(name), (int, float)) and 0 <= answers[name] <= 1 for name in YES_NO)


def wants_no_calls(answers):
    return usable(answers) and answers["stop_calls"] >= ASKED


def is_wrong_person(answers):
    return usable(answers) and answers["wrong_person"] >= ASKED
