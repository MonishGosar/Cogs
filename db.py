"""The owner's team and the steps they work in, in one SQLite file."""
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
LANGUAGES = ("Hindi", "Marathi", "Gujarati", "English")

SCHEMA = """
CREATE TABLE IF NOT EXISTS steps (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    position INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS workers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT NOT NULL UNIQUE,
    language TEXT NOT NULL,
    step_id INTEGER REFERENCES steps(id) ON DELETE SET NULL,
    task TEXT NOT NULL,
    consent_at TEXT,  -- empty until they say yes; nobody is called while it is empty
    stopped_at TEXT
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


class Invalid(ValueError):
    """A problem the owner can fix. The message is shown to them as it is."""


@contextmanager
def connect():
    con = sqlite3.connect(os.environ.get("ATKA_DB", "atka.db"))
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA foreign_keys = ON")
        con.executescript(SCHEMA)
        with con:
            yield con
    finally:
        con.close()


def now():
    return datetime.now(IST).isoformat(timespec="seconds")


def tidy(value):
    return " ".join(str(value or "").split())


# --- Checking people ------------------------------------------------------

def to_e164(text, sample=False):
    """98..., 098..., 91 98... and +91 98... all become +9198...

    sample also allows the made-up 00000 numbers, which cannot ring anyone.
    """
    digits = re.sub(r"[\s\-().]", "", text)
    start = "[06-9]" if sample else "[6-9]"
    match = re.fullmatch(rf"(?:\+91|0091|91|0)??({start}\d{{9}})", digits, re.ASCII)
    if not match:
        raise Invalid("This number doesn't look right. It needs 10 digits." if digits else "Add a phone number.")
    return "+91" + match[1]


def clean(person, sample=False):
    """One person, ready to save. Raises Invalid with the first thing to fix."""
    out = {key: tidy(person.get(key)) for key in ("name", "phone", "language", "step", "task")}
    if not out["name"]:
        raise Invalid("Add a name.")
    out["phone"] = to_e164(out["phone"], sample)
    if out["language"] not in LANGUAGES:
        raise Invalid(f"Pick a language: {', '.join(LANGUAGES[:-1])} or {LANGUAGES[-1]}.")
    return out


def check(people, taken=None, sample=False):
    """The same rows with a problem on each one that cannot be saved yet. taken: phone to name."""
    seen, out = dict(taken or {}), []
    for person in people:
        try:
            person = clean(person, sample)
            if person["phone"] in seen:
                raise Invalid(f"{seen[person['phone']]} already has this number.")
            seen[person["phone"]] = person["name"]
            out.append({**person, "problem": None})
        except Invalid as problem:
            out.append({**person, "problem": str(problem)})
    return out


# --- People ---------------------------------------------------------------

def list_people():
    with connect() as con:
        return [dict(row) for row in con.execute(
            "SELECT workers.*, coalesce(steps.name, '') AS step FROM workers"
            " LEFT JOIN steps ON steps.id = step_id ORDER BY workers.name COLLATE NOCASE")]


def phones():
    return {p["phone"]: p["name"] for p in list_people()}


def step_id(con, name):
    """The step with this name. A name we have not seen becomes a new last step."""
    if not name:
        return None
    for row in con.execute("SELECT id, name FROM steps"):
        if row["name"].casefold() == name.casefold():
            return row["id"]
    return con.execute("INSERT INTO steps (name, position) SELECT ?, coalesce(max(position), 0) + 1 FROM steps",
                       (name,)).lastrowid


def add_people(people, consent):
    """Saves everyone who can be saved. Returns the rest, each with its problem."""
    rows = check(people, phones())
    with connect() as con:
        for p in rows:
            if not p["problem"]:
                con.execute(
                    "INSERT INTO workers (name, phone, language, step_id, task, consent_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (p["name"], p["phone"], p["language"], step_id(con, p["step"]), p["task"], now() if consent else None))
    return [p for p in rows if p["problem"]]


def change_person(person_id, person, consent):
    """consent records a new yes. It is needed before the first call, and again after calls were stopped."""
    p = clean(person)
    owner_of = {q["phone"]: q["name"] for q in list_people() if q["id"] != person_id}
    if p["phone"] in owner_of:
        raise Invalid(f"{owner_of[p['phone']]} already has this number.")
    with connect() as con:
        con.execute("UPDATE workers SET name = ?, phone = ?, language = ?, step_id = ?, task = ? WHERE id = ?",
                    (p["name"], p["phone"], p["language"], step_id(con, p["step"]), p["task"], person_id))
        if consent:
            con.execute("UPDATE workers SET consent_at = ?, stopped_at = NULL WHERE id = ?", (now(), person_id))


def stop_person(person_id):
    with connect() as con:
        con.execute("UPDATE workers SET stopped_at = ? WHERE id = ?", (now(), person_id))


def delete_person(person_id):
    with connect() as con:
        con.execute("DELETE FROM workers WHERE id = ?", (person_id,))


# --- Steps ----------------------------------------------------------------

def get_process():
    with connect() as con:
        steps = [row["name"] for row in con.execute("SELECT name FROM steps ORDER BY position")]
        flow = con.execute("SELECT value FROM settings WHERE key = 'flow'").fetchone()
    return {"steps": steps, "flow": not flow or flow["value"] == "yes"}


def save_process(steps, flow):
    """steps: dicts with name and was, the name it had before. Renaming keeps its people."""
    names = [tidy(step.get("name")) for step in steps]
    if not names:
        raise Invalid("Add at least one step.")
    if not all(names):
        raise Invalid("Give every step a name, or remove the empty one.")
    if len({name.casefold() for name in names}) < len(names):
        raise Invalid("Two steps have the same name.")
    with connect() as con:
        ids = {row["name"].casefold(): row["id"] for row in con.execute("SELECT id, name FROM steps")}
        same = [ids.pop(tidy(step.get("was")).casefold(), None) for step in steps]
        for position, (known, name) in enumerate(zip(same, names), 1):
            known = known or ids.pop(name.casefold(), None)
            if known:
                con.execute("UPDATE steps SET name = ?, position = ? WHERE id = ?", (name, position, known))
            else:
                con.execute("INSERT INTO steps (name, position) VALUES (?, ?)", (name, position))
        con.executemany("DELETE FROM steps WHERE id = ?", [(old,) for old in ids.values()])
        con.execute("INSERT OR REPLACE INTO settings VALUES ('flow', ?)", ("yes" if flow else "no",))
