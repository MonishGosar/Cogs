"""Reading a list pasted from anywhere."""
import pytest

import db
import people

STEPS = ["Weaving", "Packing"]


def read(text):
    return people.read(text, STEPS)


@pytest.mark.parametrize("text", [
    "Suresh, 98765 43210, Weaving, Hindi, Loom 2",
    "Suresh\t9876543210\tweaving\tHINDI\tLoom 2",
    "Hindi; Suresh; +91 98765 43210; Loom 2; Weaving",
    "1, Suresh, 9876543210, Weaving, Hindi, Loom 2",
    "Name,Phone,Department,Language,Work\nSuresh,9876543210,Weaving,Hindi,Loom 2",
    "S.No\tWorker name\tMobile no\tSite name\tWork\n1\tSuresh\t98765-43210\tWeaving\tLoom 2",
])
def test_the_same_person_however_the_list_is_laid_out(text):
    [person] = read(text)
    assert db.to_e164(person.pop("phone")) == "+919876543210"
    assert person == {"name": "Suresh", "step": "Weaving", "language": "Hindi", "task": "Loom 2", "manager": ""}


def test_a_whatsapp_message():
    found = read("1. Raju 98765 43210 loom\n2) Asha - +91 98765-43211\n\nSunita 9876543212")
    assert [p["name"] for p in found] == ["Raju", "Asha", "Sunita"]
    assert [db.to_e164(p["phone"])[-1] for p in found] == ["0", "1", "2"]
    assert found[0]["task"] == "loom"


@pytest.mark.parametrize("titles, row", [
    ("Emp ID,Worker name,Contractor name,Mobile", "7,Suresh,Mahesh & Co,9876543210"), ("Serial No,Workman,Father name,Mob", "1,Suresh,Ramlal,9876543210"),
    ("Token number,Name,Contact number", "44,Suresh,9876543210"), ("Contact No,Name", "9876543210,Suresh"),
])
def test_titles_from_real_plant_lists(titles, row):
    [person] = read(f"{titles}\n{row}")
    assert (person["name"], person["phone"]) == ("Suresh", "9876543210")


def test_a_title_row_can_bring_steps_we_do_not_have_yet():
    assert read("Name,Phone,Team\nAnu,9876543210,Dyeing")[0]["step"] == "Dyeing"


def test_nobody_disappears_from_the_list():
    assert len(read('Raju "R" 9876543210\nAnu " 9876543211\nBina 9876543212')) == 3
    assert read("just a name")[0]["name"] == "just a name"
    assert read("") == read(" \n\n") == []


def test_a_very_long_list_is_cut_at_the_limit():
    assert len(read("\n".join(f"P{n}, 98765{n:05}" for n in range(900)))) == people.MOST


def test_problems_are_explained_row_by_row():
    rows = [{"name": "A", "phone": "9876543210", "language": "Hindi"}, {"name": "B", "phone": "123", "language": "Hindi"},
            {"name": "C", "phone": "9876543210", "language": "Hindi"}, {"name": "D", "phone": "9876543211", "language": "Tamil"},
            {"name": "", "phone": "9876543212", "language": "Hindi"}, {"name": "E", "phone": "9876543213", "language": "Hindi"}]
    problems = [p["problem"] for p in db.check(rows, taken={"+919876543213": "Old E"})]
    assert problems[0] is None
    assert "10 digits" in problems[1] and problems[2] == "A already has this number."
    assert "Pick a language" in problems[3] and problems[4] == "Add a name." and "Old E" in problems[5]


def test_made_up_numbers_work_only_in_the_sample():
    assert db.to_e164("00000 00011", sample=True) == "+910000000011"
    with pytest.raises(db.Invalid):
        db.to_e164("00000 00011")
