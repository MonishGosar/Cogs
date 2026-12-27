"""The dashboard, and the menu that joins every screen to the landing page."""
import re

import pytest

import demo
import today
from app import SCREENS


def numbers(view):
    return {item["name"]: (item["number"], item["of"]) for item in view["counts"]}


def test_the_counts_agree_with_the_other_screens():
    view = demo.build(0, "jewellery")
    assert numbers(view) == {"Needs you": (1, ""), "Being followed up": (2, ""), "May be late": (1, "of 2 orders"), "Have answered": (4, "of 5 people")}
    assert len(view["needs"]) == 1 and len(view["following"]) == 2


def test_an_order_names_every_step_that_is_stuck():
    assert [order["stopped"] for order in demo.build(0, "jewellery")["orders"]] == ["Plating and Packing", ""]


def test_calling_someone_to_confirm_does_not_add_a_person():
    assert {numbers(demo.build(1000 + second, "jewellery", started=1000))["Have answered"][1] for second in range(60)} == {"of 5 people"}


def test_nobody_has_answered_when_a_round_starts():
    assert numbers(demo.build(1000, "jewellery", started=1000))["Have answered"] == (0, "of 5 people")


def test_setting_up_ends_when_everything_is_there():
    assert [item["done"] for item in today.setting_up(["Casting"], [], [])] == [True, False, False]
    assert today.setting_up(["Casting"], ["someone"], ["order"]) == []


def test_a_new_owner_is_taken_through_setup(owner):
    page = owner.get("/dashboard").text
    assert "Set up your factory" in page and page.count('class="button"') == 1 and 'class="counts"' not in page
    owner.put("/api/steps", json={"steps": [{"name": "Rolling"}], "flow": True})
    owner.post("/api/people", json={"people": [{"name": "Asha", "phone": "98765 43210", "step": "Rolling", "language": "Hindi"}], "consent": True})
    assert "Set up your factory" in owner.get("/dashboard").text
    owner.post("/api/orders", json={"what": "bars", "target": "40", "due": "2027-01-10"})
    page = owner.get("/dashboard").text
    assert "Set up your factory" not in page and "40 bars" in page and "0 of 40 done at Rolling" in page


@pytest.mark.parametrize("screen", SCREENS)
def test_every_screen_has_the_menu_and_a_way_home(visitor, owner, screen):
    for person in (visitor, owner):
        page = person.get(f"/{screen}").text
        menu = re.search(r"<nav.*?</nav>", page, re.S)[0]
        assert 'href="/"' in menu and all(f'href="/{key}"' in menu for key in SCREENS)
        assert re.findall(r'href="/(\w+)" aria-current="page"', menu) == [screen]


def test_the_landing_page_opens_every_screen_of_the_demo(visitor):
    page = visitor.get("/").text
    for key in SCREENS:
        assert f'href="/sample/{demo.FIRST}?view={key}"' in page
        assert visitor.get(f"/sample/{demo.FIRST}?view={key}", follow_redirects=False).headers["location"] == f"/{key}"


def test_an_owner_is_not_told_to_sign_in_again(visitor, owner):
    assert "Open demo" in visitor.get("/").text and "Sign in" not in owner.get("/").text
    owner.get("/sample/steel")
    page = owner.get("/dashboard").text
    assert "My factory" in page and "Sign in" not in page and "Sample" in page


def test_an_ended_session_leads_to_signing_in(visitor):
    visitor.cookies.set("session", "ended")
    assert visitor.get("/mine", follow_redirects=False).headers["location"] == "/sign-in"


def test_a_wrong_address_shows_a_way_back(visitor):
    answer = visitor.get("/nothing-here")
    assert answer.status_code == 404 and "This page doesn't exist." in answer.text.replace("&#39;", "'") and 'href="/dashboard"' in answer.text
    assert visitor.get("/api/nothing").json() == {"message": "Not Found"}
    assert visitor.delete("/dashboard").status_code == 405
