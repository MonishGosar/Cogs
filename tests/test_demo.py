"""The made-up factories that strangers see."""
import re

import pytest

import demo

ALL = pytest.mark.parametrize("business", demo.BUSINESSES)


def people(at, business=demo.FIRST):
    return demo.build(1000 + at, business, started=1000)["people"]


@ALL
def test_never_more_than_four_calls_at_once(business):
    for second in range(40):
        assert [p["state"] for p in people(second, business)].count("calling") <= 4


@ALL
def test_round_ends_with_the_same_result_as_the_first_view(business):
    ended, first = demo.build(1040, business, started=1000), demo.build(1040, business)
    assert not ended["running"] and ended["headline"] == first["headline"]
    assert ended["heat"] > 0


@ALL
def test_every_person_belongs_to_a_step(business):
    shop = demo.BUSINESSES[business]
    assert {p["step"] for p in shop["team"]} == set(shop["steps"])
    assert len({p["id"] for p in shop["team"]}) == len(shop["team"])


@ALL
def test_sample_people_can_never_be_dialled(business):
    assert all(p["phone"] is None for p in demo.build(1000, business)["people"])
    assert all(p["phone"].startswith("+91 00000") for p in demo.people(business))


def test_the_stuck_person_arrives_alone():
    done = lambda at: {p["name"] for p in people(at) if p["state"] == "done"}
    assert {"Suresh"} in [done(second) - done(second - 2) for second in range(2, 20, 2)]


def test_a_retry_reaches_the_person_who_did_not_answer():
    kavita = lambda at: next(p for p in demo.build(1000 + at, retried=1000)["people"] if p["name"] == "Kavita")
    assert kavita(1)["state"] == "calling"
    assert (kavita(30)["state"], kavita(30)["status"]) == ("done", "fine")


def test_the_story_does_not_tell_today_before_the_call_ends():
    suresh = lambda at: next(p for p in people(at) if p["name"] == "Suresh")
    assert [when for when, _ in suresh(2)["story"]] == ["Yesterday"]
    assert [when for when, _ in suresh(30)["story"]][:2] == ["Yesterday", "Morning"]


def test_the_line_breaks_where_someone_is_stuck_and_joins_again(visitor):
    page = visitor.get("/process").text
    places = [page.index(f"<h2>{step}</h2>") for step in demo.BUSINESSES["steel"]["steps"]]
    assert places == sorted(places)
    assert "Suresh is stuck at Rolling." in page and page.count('class="snap"') == 1
    assert "This can hold up Cooling bed." in page
    visitor.post("/api/calls/2/sorted", json={"value": True})
    assert 'class="snap"' not in visitor.get("/process").text


def test_side_by_side_work_has_no_line_to_break(visitor):
    page = visitor.get("/sample/maintenance?view=process").text
    assert "Nitin needs a call now." in page
    assert 'class="snap"' not in page and "hold up" not in page and 'class="work apart"' in page


def test_visitors_do_not_affect_each_other(visitor):
    from fastapi.testclient import TestClient
    from app import app
    other = TestClient(app)
    visitor.post("/api/calls/2/sorted", json={"value": True})
    assert "One person is stuck." not in visitor.get("/today").text
    assert "One person is stuck." in other.get("/today").text


def test_sorted_and_undo(visitor):
    visitor.post("/api/calls/2/sorted", json={"value": True})
    assert 'data-key="sorted"' in visitor.get("/today").text
    visitor.post("/api/calls/2/sorted", json={"value": False})
    assert "One person is stuck." in visitor.get("/today").text


def test_another_business_starts_with_a_clean_round(visitor):
    visitor.post("/api/calls/2/sorted", json={"value": True})
    assert "Sorted" not in visitor.get("/sample/machine").text
    assert visitor.get("/sample/nothing").status_code == 404
    assert visitor.get("/sample/steel?view=//evil.example").status_code == 404


@pytest.mark.parametrize("value", ["abc", "nan", "inf", "-1e20", "9e99", "x.2.;", "9" * 3000])
def test_bad_cookies_do_not_break_the_page(visitor, value):
    visitor.cookies.update({"demo_started": value, "demo_retried": value, "demo_sorted": value, "business": value})
    for page in ("/today", "/process", "/team"):
        assert visitor.get(page).status_code == 200


def test_every_link_opens(visitor):
    for page in ("/", "/today", "/process", "/team", "/steps"):
        for link in set(re.findall(r'(?:href|src)="(/[^"]*)"', visitor.get(page).text)):
            assert visitor.get(link).status_code == 200, (page, link)


def test_the_landing_page_shows_every_business(visitor):
    page = visitor.get("/").text
    for shop in demo.BUSINESSES.values():
        assert shop["name"] in page and all(f"<h2>{step}</h2>" in page for step in shop["steps"])


def test_the_app_is_in_english(visitor):
    hinglish = re.compile(r"\b(hai|hain|karo|nahi|kijiye|kaam|aaj|theek)\b", re.I)
    for page in ("/", "/today", "/process", "/team", "/steps"):
        assert not hinglish.search(re.sub(r"<[^>]*>", " ", visitor.get(page).text)), page
