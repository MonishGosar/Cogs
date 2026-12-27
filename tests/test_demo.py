"""The made-up factories that strangers see."""
import re

import pytest

import demo

ALL = pytest.mark.parametrize("business", demo.BUSINESSES)


def build(second=None, business="jewellery", **more):
    return demo.build(1000 + (second or 0), business, started=None if second is None else 1000, **more)


@ALL
def test_never_more_than_four_calls_at_once(business):
    for second in range(40):
        assert sum(item["look"] == "calling" for item in build(second, business)["live"]) <= 4


@ALL
def test_round_ends_with_the_same_result_as_the_first_view(business):
    ended, first = build(60, business), build(None, business)
    assert not ended["running"] and ended["headline"] == first["headline"] and ended["needs"][0]["why"] == first["needs"][0]["why"]


@ALL
def test_the_sample_shows_both_sides_of_the_product(business):
    v = build(None, business)
    assert len(v["needs"]) == 1 and len(v["following"]) >= 2
    after = demo.build(1060, business, later=1000)
    assert not after["following"] and len(after["needs"]) == 1  # the AI settled its own list, the owner's stays


@ALL
def test_every_sample_call_belongs_to_the_factory(business):
    shop = demo.BUSINESSES[business]
    assert {c["step"] for c in shop["calls"] if "step" in c} == set(shop["steps"])
    assert {c["id"] for c in shop["later"]} <= {c["id"] for c in shop["calls"]}


@ALL
def test_sample_people_can_never_be_dialled(business):
    v = build(None, business)
    assert all(not i.get("phone") for i in [*v["needs"], *v["following"], *v["well"]])
    assert all(p["phone"].startswith("+91 00000") for p in demo.people(business))


def test_one_answer_makes_the_ai_call_someone_else():
    names = lambda second: {item["name"] for item in build(second)["live"]}
    assert "Suresh" not in names(8)          # nobody has mentioned Suresh yet
    assert "Suresh" in names(13)             # Ramesh named him, so he is called next
    assert not build(13)["needs"]            # until Suresh answers, the promise still stands
    assert build(60)["needs"][0]["why"] == "Suresh said 2 pm, and now says tomorrow, 9 am."


def test_the_story_does_not_tell_what_is_not_known_yet():
    assert "Suresh" not in str([i.get("story") for i in build(5)["live"]])


def test_visitors_do_not_affect_each_other(visitor):
    from fastapi.testclient import TestClient
    from app import app
    other = TestClient(app)
    for person in (visitor, other):
        person.get("/sample/jewellery")
    visitor.post("/api/calls/3/sorted", json={"value": True})
    assert "One thing needs you." not in visitor.get("/today").text
    assert "One thing needs you." in other.get("/today").text
    visitor.post("/api/calls/3/sorted", json={"value": False})
    assert "One thing needs you." in visitor.get("/today").text


def test_skipping_ahead_checks_the_promises(visitor):
    visitor.get("/sample/jewellery")
    assert "Checking at 1:15 pm" in visitor.get("/today").text
    visitor.post("/api/later")
    assert "Calling two people." in visitor.get("/today").text
    visitor.post("/api/rounds")
    assert "Calling four people." in visitor.get("/today").text


def test_another_factory_starts_with_a_clean_round(visitor):
    visitor.post("/api/calls/3/sorted", json={"value": True})
    assert 'data-key="sorted"' not in visitor.get("/sample/steel").text
    assert visitor.get("/sample/nothing").status_code == 404
    assert visitor.get("/sample/steel?view=//evil.example").status_code == 404


@pytest.mark.parametrize("value", ["abc", "nan", "inf", "-1e20", "9e99", "x.2.;", "9" * 3000])
def test_bad_cookies_do_not_break_the_page(visitor, value):
    visitor.cookies.update({"session": value, "owner": value, "asking": value, "demo_started": value, "demo_later": value, "demo_sorted": value, "business": value})
    for page in PAGES:
        assert visitor.get(page).status_code == 200


def test_the_moulding_plant_tells_one_true_story():
    view = build(None, "moulding")
    assert view["needs"][0]["why"] == "Prakash said 2 pm, and now says tomorrow, 11 am."
    assert view["needs"][0]["dates"] == "Reason: a new pipe has to come."
    assert view["orders"][0]["late_step"] == "Blow moulding" and not view["orders"][1]["late"]
    for second in range(40):  # the counts never contradict each other, at any moment
        assert not any(o["clash"] for o in build(second, "moulding")["orders"] + demo.build(1000 + second, "moulding", later=1000)["orders"])


PAGES = ("/", "/dashboard", "/today", "/orders", "/team", "/steps", "/apps", "/sign-in", "/tests")


def test_no_setup_or_sign_in_dead_ends_in_demo_mode(visitor):
    for path in PAGES:
        page = visitor.get(path).text
        assert 'href="/mine"' not in page and 'href="/sign-in"' not in page
        assert "Sign in" not in page and "Set up my factory" not in page


def test_every_link_opens(visitor):
    for page in PAGES:
        for link in set(re.findall(r'(?:href|src)="(/[^"]*)"', visitor.get(page).text)):
            assert visitor.get(link).status_code == 200, (page, link)


def test_the_landing_page_shows_every_factory(visitor):
    page = visitor.get("/").text
    for shop in demo.BUSINESSES.values():
        assert shop["name"] in page and all(f"<h3>{step}</h3>" in page for step in shop["steps"])


def test_the_app_is_in_english(visitor):
    hinglish = re.compile(r"\b(hai|hain|karo|nahi|kijiye|kaam|aaj|theek)\b", re.I)
    for page in PAGES:
        assert not hinglish.search(re.sub(r"<[^>]*>", " ", visitor.get(page).text)), page
