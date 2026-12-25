"""Adding, changing and stopping people, and who is allowed to."""
import pytest

import db

ASHA = {"name": "Asha", "phone": "98765 43210", "language": "Marathi", "task": "Packing", "consent": True}


def add(client, **changes):
    return client.post("/api/workers", json={**ASHA, **changes})


@pytest.mark.parametrize("text", ["9876543210", "09876543210", "+91 98765 43210", "91-98765-43210", "(0) 98765.43210"])
def test_phone_numbers_become_e164(text):
    assert db.to_e164(text) == "+919876543210"


def test_a_number_that_itself_starts_with_91():
    assert db.to_e164("9198765432") == "+919198765432"


@pytest.mark.parametrize("text", ["", "12345", "5876543210", "98765432101", "+1 987 654 3210", "९८७६५४३२१०", "call me"])
def test_bad_numbers_are_refused(text):
    with pytest.raises(db.Invalid):
        db.to_e164(text)


def test_nobody_is_added_without_consent(owner):
    answer = add(owner, consent=False)
    assert answer.status_code == 422 and "haan" in answer.json()["message"]
    assert add(owner, consent="false").status_code == 422
    assert db.list_workers() == []


def test_add_then_show_on_home(owner):
    assert add(owner).status_code == 200
    today = owner.get("/api/today").json()
    assert today["headline"] == ["Aaj kisi se baat nahi hui."] and today["sample"] is False


def test_same_number_twice_is_refused(owner):
    add(owner)
    assert add(owner, name="Someone").json()["message"] == "Yeh number pehle se Asha ka hai."


@pytest.mark.parametrize("field, value", [("name", "  "), ("task", ""), ("language", "French"), ("phone", None)])
def test_missing_details_are_explained(owner, field, value):
    answer = add(owner, **{field: value})
    assert answer.status_code == 422 and answer.json()["message"]


def test_stopped_people_leave_home_and_need_a_new_yes(owner):
    add(owner)
    worker = db.list_workers()[0]["id"]
    owner.post(f"/api/workers/{worker}/stop")
    assert owner.get("/api/today").json()["people"] == []
    add(owner, id=worker, consent=False, task="Loom")
    assert db.list_workers()[0]["stopped_at"] and db.list_workers()[0]["task"] == "Loom"
    add(owner, id=worker, consent=True)
    assert db.list_workers()[0]["stopped_at"] is None


def test_delete(owner):
    add(owner)
    owner.delete(f"/api/workers/{db.list_workers()[0]['id']}")
    assert db.list_workers() == []


def test_strangers_see_only_the_sample_and_change_nothing(owner, visitor):
    add(owner)
    worker = db.list_workers()[0]["id"]
    for page in ("/aaj", "/kaam", "/team", "/api/today"):
        assert "Asha" not in visitor.get(page).text and "Suresh" in visitor.get(page).text
    assert add(visitor, phone="9123456780").status_code == 403
    assert visitor.post(f"/api/workers/{worker}/stop").status_code == 403
    assert visitor.delete(f"/api/workers/{worker}").status_code == 403
    assert len(db.list_workers()) == 1 and db.list_workers()[0]["stopped_at"] is None


def test_wrong_owner_key(visitor):
    assert visitor.get("/owner/guess", follow_redirects=False).status_code == 404
    visitor.cookies.set("owner", "guess")
    assert visitor.get("/api/today").json()["sample"] is True


def test_without_an_owner_key_nobody_is_the_owner(visitor, monkeypatch):
    monkeypatch.setenv("OWNER_KEY", "")
    assert visitor.get("/owner/", follow_redirects=False).status_code == 404
    assert visitor.get("/api/today").json()["sample"] is True


def test_names_are_escaped(owner):
    add(owner, name="<script>alert(1)</script>", task="</script><b>")
    for page in ("/aaj", "/kaam", "/team"):
        text = owner.get(page).text
        assert "<script>alert(1)" not in text and "</script><b>" not in text


def test_owner_is_told_calls_are_not_ready(owner):
    assert owner.post("/api/rounds").status_code == 503


def test_the_process_screen_follows_the_order_people_were_added(owner):
    add(owner, name="Zoya", task="Cutting", phone="9123456781")
    add(owner, name="Asha", task="Silai", phone="9123456782")
    page = owner.get("/kaam").text
    assert page.index("Cutting") < page.index("Silai")
    assert "Aaj kisi se baat nahi hui." in page
