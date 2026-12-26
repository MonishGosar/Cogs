"""Adding, changing and stopping people, setting up steps, and who is allowed to."""
import pytest

import db

ASHA = {"name": "Asha", "phone": "98765 43210", "language": "Marathi", "step": "Packing", "task": "Boxes"}


def add(client, *changes, consent=True):
    rows = [{**ASHA, **change} for change in (changes or [{}])]
    return client.post("/api/people", json={"people": rows, "consent": consent})


def team():
    return {p["name"]: p for p in db.list_people()}


def steps(client, *rows, flow=True):
    rows = [{"name": row} if isinstance(row, str) else {"was": row[0], "name": row[1]} for row in rows]
    return client.put("/api/steps", json={"steps": rows, "flow": flow})


@pytest.mark.parametrize("text", ["9876543210", "09876543210", "+91 98765 43210", "91-98765-43210", "(0) 98765.43210"])
def test_phone_numbers_become_e164(text):
    assert db.to_e164(text) == "+919876543210"


def test_a_number_that_itself_starts_with_91():
    assert db.to_e164("9198765432") == "+919198765432"


@pytest.mark.parametrize("text", ["", "12345", "5876543210", "98765432101", "+1 987 654 3210", "९८७६५४३२१०", "call me"])
def test_bad_numbers_are_refused(text):
    with pytest.raises(db.Invalid):
        db.to_e164(text)


def test_add_then_show_on_today(owner):
    assert add(owner).json() == {"added": 1, "left": []}
    page = owner.get("/today").text
    assert "Nobody has been asked yet today." in page and "Asha" in page and "Sample" not in page


def test_good_rows_are_saved_and_bad_ones_come_back(owner):
    answer = add(owner, {}, {"name": "Bina", "phone": "123"}, {"name": "Chitra", "phone": "9876543211"}).json()
    assert answer["added"] == 2 and [p["name"] for p in answer["left"]] == ["Bina"]
    assert set(team()) == {"Asha", "Chitra"}
    assert add(owner, {"name": "Someone"}).json()["left"][0]["problem"] == "Asha already has this number."


def test_people_who_have_not_agreed_are_saved_but_marked(owner):
    add(owner, consent=False)
    assert team()["Asha"]["consent_at"] is None
    assert "Nobody can be called yet." in owner.get("/today").text
    assert "Waiting for a yes" in owner.get("/team").text
    for not_yes in (None, "true", 1):
        owner.put(f"/api/people/{team()['Asha']['id']}", json={**ASHA, "consent": not_yes})
        assert team()["Asha"]["consent_at"] is None
    owner.put(f"/api/people/{team()['Asha']['id']}", json={**ASHA, "consent": True})
    assert team()["Asha"]["consent_at"]


def test_stopped_people_leave_today_and_need_a_new_yes(owner):
    add(owner)
    url = f"/api/people/{team()['Asha']['id']}"
    owner.post(f"{url}/stop")
    assert "Asha" not in owner.get("/today").text
    owner.put(url, json={**ASHA, "task": "Labels"})
    assert team()["Asha"]["stopped_at"] and team()["Asha"]["task"] == "Labels"
    owner.put(url, json={**ASHA, "consent": True})
    assert team()["Asha"]["stopped_at"] is None


def test_a_yes_belongs_to_one_phone_number(owner):
    add(owner)
    url = f"/api/people/{team()['Asha']['id']}"
    owner.put(url, json={**ASHA, "task": "Labels"})
    assert team()["Asha"]["consent_at"]
    owner.put(url, json={**ASHA, "phone": "9876543219"})
    assert team()["Asha"]["consent_at"] is None


def test_asking_to_stop_outlives_being_deleted(owner):
    add(owner)
    url = f"/api/people/{team()['Asha']['id']}"
    owner.post(f"{url}/stop")
    owner.delete(url)
    add(owner)  # the whole list is ticked as agreed, but this person asked us to stop
    assert team()["Asha"]["consent_at"] is None
    owner.put(f"/api/people/{team()['Asha']['id']}", json={**ASHA, "consent": True})
    assert team()["Asha"]["consent_at"]


def test_changing_to_a_number_someone_else_has_is_refused(owner):
    add(owner, {}, {"name": "Bina", "phone": "9876543211"})
    answer = owner.put(f"/api/people/{team()['Bina']['id']}", json={**ASHA, "name": "Bina"})
    assert answer.status_code == 422 and answer.json()["message"] == "Asha already has this number."


def test_delete(owner):
    add(owner)
    owner.delete(f"/api/people/{team()['Asha']['id']}")
    assert db.list_people() == []


# --- Steps ---

def test_steps_come_from_the_list_when_none_are_set_up(owner):
    add(owner, {"step": "Cutting"}, {"name": "Bina", "phone": "9876543211", "step": "packing"},
        {"name": "Chitra", "phone": "9876543212", "step": "PACKING"}, {"name": "Dev", "phone": "9876543213", "step": ""})
    assert db.get_process() == {"steps": ["Cutting", "packing"], "flow": False, "leads": {}}  # nobody said the order is right
    assert team()["Chitra"]["step"] == "packing" and team()["Dev"]["step"] == ""
    page = owner.get("/team").text
    assert page.index("<h2>Cutting") < page.index("<h2>packing") < page.index("<h2>No step yet")


def test_reorder_and_rename_keep_people(owner):
    steps(owner, "Cutting", "Packing")
    add(owner)
    assert steps(owner, ("Packing", "Boxing"), ("Cutting", "Cutting"), flow=False).status_code == 200
    assert db.get_process() == {"steps": ["Boxing", "Cutting"], "flow": False, "leads": {}}
    assert team()["Asha"]["step"] == "Boxing"
    steps(owner, ("Boxing", "Cutting"), ("Cutting", "Boxing"))  # swap the names
    assert team()["Asha"]["step"] == "Cutting"


def test_removing_a_step_keeps_its_people(owner):
    steps(owner, "Cutting", "Packing")
    add(owner)
    asked = steps(owner, ("Cutting", "Cutting"))
    assert asked.status_code == 422 and asked.json()["unsure"] and "Packing has 1 person" in asked.json()["message"]
    assert team()["Asha"]["step"] == "Packing"
    owner.put("/api/steps", json={"steps": [{"was": "Cutting", "name": "Cutting"}], "flow": True, "sure": True})
    assert team()["Asha"]["step"] == ""


@pytest.mark.parametrize("rows, words", [([], "at least one"), (["Cutting", " "], "a name"), (["Cutting", "cutting "], "same name")])
def test_bad_steps_are_explained(owner, rows, words):
    steps(owner, "Before")
    answer = steps(owner, *rows)
    assert answer.status_code == 422 and words in answer.json()["message"]
    assert db.get_process()["steps"] == ["Before"]


# --- Orders ---

NECKLACES = {"what": "necklaces", "target": "5,000", "due": "2099-12-26", "value": "1,80,000"}


def test_an_order_and_its_counts(owner):
    steps(owner, "Casting", "Packing")
    assert owner.post("/api/orders", json=NECKLACES).status_code == 200
    [order] = db.list_orders()
    assert (order["target"], order["value"]) == (5000, 180000)
    count = lambda step, done: owner.put(f"/api/orders/{order['id']}/counts", json={"step": step, "done": done})
    assert count("Casting", "1,200").status_code == 200 and count("Casting", "1300").status_code == 200
    assert db.list_orders()[0]["counts"]["Casting"]["done"] == 1300
    assert "1,300 of 5,000" in owner.get("/orders").text
    assert "The order is for 5000" in count("Casting", "5001").json()["message"]
    assert count("Nowhere", "1").status_code == 422 and count("Casting", "-3").status_code == 422
    owner.delete(f"/api/orders/{order['id']}")
    assert db.list_orders() == []


def test_renaming_a_step_keeps_its_counts(owner):
    steps(owner, "Casting", "Packing")
    owner.post("/api/orders", json=NECKLACES)
    owner.put("/api/orders/1/counts", json={"step": "Casting", "done": "10"})
    steps(owner, ("Casting", "Moulding"), ("Packing", "Packing"))
    assert db.list_orders()[0]["counts"]["Moulding"]["done"] == 10


@pytest.mark.parametrize("change", [{"what": " "}, {"target": "many"}, {"target": "0"}, {"target": None}, {"due": ""}, {"due": "soon"}, {"value": "lots"}])
def test_bad_orders_are_explained(owner, change):
    answer = owner.post("/api/orders", json={**NECKLACES, **change})
    assert answer.status_code == 422 and answer.json()["message"] and db.list_orders() == []


# --- Who is allowed ---

def test_strangers_see_only_the_sample_and_change_nothing(owner, visitor):
    add(owner)
    person = team()["Asha"]["id"]
    for page in ("/", "/today", "/orders", "/team", "/steps"):
        assert "Asha</b>" not in visitor.get(page).text or page == "/"
    assert "Call Prakash" in visitor.get("/today").text
    assert add(visitor, {"phone": "9123456780"}).status_code == 403
    assert steps(visitor, "Mine").status_code == 403
    assert visitor.put(f"/api/people/{person}", json=ASHA).status_code == 403
    assert visitor.post(f"/api/people/{person}/stop").status_code == 403
    assert visitor.delete(f"/api/people/{person}").status_code == 403
    assert visitor.post("/api/orders", json=NECKLACES).status_code == 403
    assert visitor.put("/api/orders/1/counts", json={"step": "Packing", "done": "1"}).status_code == 403
    assert visitor.delete("/api/orders/1").status_code == 403
    assert len(db.list_people()) == 1 and db.get_process()["steps"] == ["Packing"]


def test_strangers_cannot_find_out_whose_number_is_on_the_team(owner, visitor):
    add(owner)
    [row] = visitor.post("/api/people/read", json={"text": "X, 98765 43210"}).json()["people"]
    assert row["problem"] is None


def test_the_owner_can_open_a_sample_and_come_back(owner):
    add(owner)
    owner.get("/sample/steel")
    assert "Asha" not in owner.get("/today").text and add(owner).status_code == 403
    owner.get("/owner/test-owner-key")
    assert "Asha" in owner.get("/today").text


def test_wrong_owner_key(visitor):
    assert visitor.get("/owner/guess", follow_redirects=False).status_code == 404
    visitor.cookies.set("owner", "guess")
    assert "Call Prakash" in visitor.get("/today").text


def test_without_an_owner_key_nobody_is_the_owner(visitor, monkeypatch):
    monkeypatch.setenv("OWNER_KEY", "")
    assert visitor.get("/owner/", follow_redirects=False).status_code == 404
    assert "Call Prakash" in visitor.get("/today").text


def test_names_are_escaped(owner):
    bad = '"><script>alert(1)</script>'
    add(owner, {"name": bad, "task": bad, "step": bad})
    for page in ("/today", "/orders", "/team", "/steps"):
        assert "<script>alert(1)" not in owner.get(page).text


def test_owner_is_told_calls_are_not_ready(owner):
    add(owner)
    answer = owner.post("/api/rounds")
    assert answer.status_code == 503 and "aren't set up yet" in answer.json()["message"]


# --- Dates for each step ---

def test_each_step_keeps_its_own_date(owner):
    owner.put("/api/steps", json={"steps": [{"name": "Purchase", "lead": "10"}, {"name": "Dispatch", "lead": ""}], "flow": True})
    assert db.get_process()["leads"] == {"Purchase": 10}
    owner.put("/api/steps", json={"steps": [{"name": "Buying", "was": "Purchase", "lead": "7"}, {"name": "Dispatch", "was": "Dispatch"}], "flow": True})
    assert db.get_process()["leads"] == {"Buying": 7}
    assert owner.put("/api/steps", json={"steps": [{"name": "Buying", "lead": "soon"}], "flow": True}).json()["message"] == "Write the days as a number, up to 365."


def test_a_factory_made_before_step_dates_still_opens(owner, tmp_path):
    import sqlite3
    old = tmp_path / "old.db"
    with sqlite3.connect(old) as con:
        con.execute("CREATE TABLE steps (id INTEGER PRIMARY KEY, name TEXT NOT NULL, position INTEGER NOT NULL)")
        con.execute("INSERT INTO steps (name, position) VALUES ('Rolling', 1)")
    con.close()
    db.FILE.set(old)
    assert db.get_process() == {"steps": ["Rolling"], "flow": False, "leads": {}}
