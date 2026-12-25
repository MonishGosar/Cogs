"""The owner's team, in one SQLite file."""
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
LANGUAGES = ("Hindi", "Marathi", "Gujarati", "English")

SCHEMA = """
CREATE TABLE IF NOT EXISTS workers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT NOT NULL UNIQUE,
    language TEXT NOT NULL,
    task TEXT NOT NULL,
    consent_at TEXT NOT NULL,
    stopped_at TEXT
)
"""


class Invalid(ValueError):
    """A problem the owner can fix. The message is shown to them as it is."""


@contextmanager
def connect():
    con = sqlite3.connect(os.environ.get("ATKA_DB", "atka.db"))
    con.row_factory = sqlite3.Row
    try:
        with con:
            con.execute(SCHEMA)
            yield con
    finally:
        con.close()


def now():
    return datetime.now(IST).isoformat(timespec="seconds")


def to_e164(text):
    """98..., 098..., 91 98... and +91 98... all become +9198..."""
    digits = re.sub(r"[\s\-().]", "", text)
    match = re.fullmatch(r"(?:\+91|0091|91|0)?([6-9]\d{9})", digits, re.ASCII)
    if not match:
        raise Invalid("Yeh number sahi nahi lag raha. 10 ank ka mobile number likhiye.")
    return "+91" + match[1]


def list_workers():
    with connect() as con:
        return [dict(row) for row in con.execute("SELECT * FROM workers ORDER BY name COLLATE NOCASE")]


def save_worker(name, phone, language, task, consent, worker_id=None):
    """Add a person, or change one.

    Consent is needed to add someone, and again to restart calls that were stopped.
    """
    name, task, phone = name.strip(), task.strip(), to_e164(phone)
    if not name:
        raise Invalid("Naam likhiye.")
    if not task:
        raise Invalid("Aaj ka kaam likhiye. Atka isi ke baare mein poochegi.")
    if language not in LANGUAGES:
        raise Invalid("Bhasha chuniye.")
    if worker_id is None and not consent:
        raise Invalid("Pehle unse poochiye. Unki haan ke bina call nahi jayega.")

    with connect() as con:
        taken = con.execute(
            "SELECT name FROM workers WHERE phone = ? AND id IS NOT ?", (phone, worker_id)
        ).fetchone()
        if taken:
            raise Invalid(f"Yeh number pehle se {taken['name']} ka hai.")
        if worker_id is None:
            con.execute(
                "INSERT INTO workers (name, phone, language, task, consent_at) VALUES (?, ?, ?, ?, ?)",
                (name, phone, language, task, now()),
            )
            return
        con.execute(
            "UPDATE workers SET name = ?, phone = ?, language = ?, task = ? WHERE id = ?",
            (name, phone, language, task, worker_id),
        )
        if consent:
            con.execute(
                "UPDATE workers SET consent_at = ?, stopped_at = NULL WHERE id = ?", (now(), worker_id)
            )


def stop_worker(worker_id):
    with connect() as con:
        con.execute("UPDATE workers SET stopped_at = ? WHERE id = ?", (now(), worker_id))


def delete_worker(worker_id):
    with connect() as con:
        con.execute("DELETE FROM workers WHERE id = ?", (worker_id,))
