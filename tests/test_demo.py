"""The public sample round."""
import pytest

import demo


def states(at):
    return [p["state"] for p in demo.build(1000 + at, started=1000)["people"]]


def test_never_more_than_four_calls_at_once():
    for second in range(40):
        assert states(second).count("calling") <= 4
    assert states(0).count("queued") == 2


def test_round_ends_with_the_same_result_as_the_first_view():
    assert not demo.build(1040, started=1000)["running"]
    ended, first = demo.build(1040, started=1000), demo.build(1040)
    assert ended["headline"] == first["headline"] == ["Ek atka hai.", "Ek saaf nahi.", "Teen theek hain."]


def test_the_stuck_person_arrives_alone():
    done = lambda at: {p["name"] for p in demo.build(1000 + at, started=1000)["people"] if p["state"] == "done"}
    arrivals = [done(second) - done(second - 2) for second in range(2, 20, 2)]
    assert {"Suresh"} in arrivals


def test_a_retry_reaches_the_person_who_did_not_answer():
    kavita = lambda at: next(p for p in demo.build(1000 + at, retried=1000)["people"] if p["name"] == "Kavita")
    assert kavita(1)["state"] == "calling"
    assert (kavita(30)["state"], kavita(30)["status"]) == ("done", "fine")


def test_sample_people_can_never_be_dialled(visitor):
    assert all(p["phone"] is None for p in demo.build(1000)["people"])
    assert all(p["phone"].startswith("+91 00000") for p in demo.workers())


def test_visitors_do_not_affect_each_other(visitor):
    from fastapi.testclient import TestClient
    from app import app
    other = TestClient(app)
    visitor.post("/api/calls/2/sorted", json={"value": True})
    assert visitor.get("/api/today").json()["heat"] == 0
    assert other.get("/api/today").json()["heat"] > 0


def test_ho_gaya_and_wapas_lao(visitor):
    assert visitor.post("/api/calls/2/sorted", json={"value": True}).json()["headline"][0] == "Ek saaf nahi."
    assert visitor.post("/api/calls/2/sorted", json={"value": False}).json()["headline"][0] == "Ek atka hai."


@pytest.mark.parametrize("value", ["abc", "nan", "inf", "-1e20", "9e99", "x.2.;", "9" * 3000])
def test_bad_cookies_do_not_break_the_page(visitor, value):
    visitor.cookies.update({"demo_started": value, "demo_retried": value, "demo_sorted": value})
    assert visitor.get("/aaj").status_code == 200


def test_every_link_on_the_landing_page_opens(visitor):
    import re
    page = visitor.get("/").text
    links = set(re.findall(r'(?:href|src)="(/[^"]*)"', page))
    assert "/aaj" in links
    assert all(visitor.get(link).status_code == 200 for link in links)
