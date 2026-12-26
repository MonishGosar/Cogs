"""One owner's orders, team and steps. Every account has its own SQLite file."""
import json
import re
import sqlite3
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, datetime, timedelta, timezone

import store

IST = timezone(timedelta(hours=5, minutes=30))
LANGUAGES = ("Hindi", "Marathi", "Gujarati", "English")
FILE = ContextVar("the signed-in account's file")  # set for each request; reading without it is an error on purpose

SCHEMA = """
CREATE TABLE IF NOT EXISTS steps (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    position INTEGER NOT NULL,
    lead INTEGER NOT NULL DEFAULT 0  -- how many days before the order is due this step must finish
);
CREATE TABLE IF NOT EXISTS workers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT NOT NULL UNIQUE,
    language TEXT NOT NULL,
    step_id INTEGER REFERENCES steps(id) ON DELETE SET NULL,
    task TEXT NOT NULL,
    consent_at TEXT,  -- empty until they say yes; nobody is called while it is empty
    stopped_at TEXT,
    heard_at TEXT,    -- their last message to us; WhatsApp lets us write freely for a day after it
    manager_id INTEGER REFERENCES workers(id) ON DELETE SET NULL  -- who hears before the owner does
);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY,
    what TEXT NOT NULL,
    target INTEGER NOT NULL,
    due TEXT NOT NULL,
    value INTEGER
);
CREATE TABLE IF NOT EXISTS counts (
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    step_id INTEGER NOT NULL REFERENCES steps(id) ON DELETE CASCADE,
    done INTEGER NOT NULL,
    since TEXT NOT NULL,  -- the day work on this step began
    base INTEGER NOT NULL DEFAULT 0,  -- the count before today, for people who say "350 today"
    at TEXT NOT NULL,     -- when this count was given
    PRIMARY KEY (order_id, step_id)
);
CREATE TABLE IF NOT EXISTS answers (
    id INTEGER PRIMARY KEY,
    person_id INTEGER NOT NULL REFERENCES workers(id) ON DELETE CASCADE,
    order_id INTEGER REFERENCES orders(id) ON DELETE SET NULL,
    at TEXT NOT NULL,
    outside_id TEXT UNIQUE,    -- the message it came from, so nothing is counted twice
    status TEXT NOT NULL,      -- urgent, stuck, unclear or fine; asked while we wait for a first answer
    text TEXT NOT NULL,        -- the fact, in English
    words TEXT NOT NULL DEFAULT '',    -- their own words
    english TEXT NOT NULL DEFAULT '',
    what TEXT, who TEXT, by TEXT, was TEXT, moved INTEGER NOT NULL DEFAULT 0,  -- the promise
    asked INTEGER NOT NULL DEFAULT 0, asked_at TEXT,  -- follow-ups we sent about it
    sorted_at TEXT,
    since TEXT,                -- when the work stopped, if they said so
    dates TEXT,                -- every date given for the promise, oldest first, each with the reason
    told_at TEXT,              -- when their manager was told
    decision TEXT, decided_at TEXT  -- what the owner decided
);
CREATE TABLE IF NOT EXISTS handled (outside_id TEXT PRIMARY KEY);  -- messages we have finished with
CREATE TABLE IF NOT EXISTS stopped (phone TEXT PRIMARY KEY, at TEXT NOT NULL);  -- outlives the person's row
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


# Columns added later. Files made before that get them the next time they are opened.
ready = set()  # files whose tables are known to be up to date
ADDED = (("steps", "lead", "INTEGER NOT NULL DEFAULT 0"), ("answers", "since", "TEXT"), ("answers", "dates", "TEXT"), ("answers", "told_at", "TEXT"),
         ("answers", "decision", "TEXT"), ("answers", "decided_at", "TEXT"), ("workers", "manager_id", "INTEGER REFERENCES workers(id) ON DELETE SET NULL"))


class Invalid(ValueError):
    """A problem the owner can fix. The message is shown to them as it is."""


class Unsure(Invalid):
    """The owner has to confirm this first."""


@contextmanager
def connect():
    file = FILE.get()
    new = file not in ready or not file.exists()
    file.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(file)
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA foreign_keys = ON")
        if new:
            con.executescript(SCHEMA)
            for table, column, kind in ADDED:
                if column not in [row["name"] for row in con.execute(f"PRAGMA table_info({table})")]:
                    con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
            con.commit()
            ready.add(file)
        with store.noticing(con, file), con:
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
    out = {key: tidy(person.get(key)) for key in ("name", "phone", "language", "step", "task", "manager")}
    if not out["name"]:
        raise Invalid("Add a name.")
    out["phone"] = to_e164(out["phone"], sample)
    if out["language"] not in LANGUAGES:
        raise Invalid(f"Pick a language: {', '.join(LANGUAGES[:-1])} or {LANGUAGES[-1]}.")
    return out


def check(people, taken=None, sample=False):
    """The same rows with a problem on each one that cannot be saved yet. taken: phone to name."""
    seen, out = dict(taken or {}), []
    names = {tidy(name).casefold() for name in [*seen.values(), *(person.get("name") for person in people)]}
    for person in people:
        try:
            person = clean(person, sample)
            if person["phone"] in seen:
                raise Invalid(f"{seen[person['phone']]} already has this number.")
            known_manager(person, names)
            seen[person["phone"]] = person["name"]
            out.append({**person, "problem": None})
        except Invalid as problem:
            out.append({**person, "problem": str(problem)})
    return out


def known_manager(person, names):
    manager = person["manager"].casefold()
    if manager and manager == person["name"].casefold():
        raise Invalid("A person can't report to themselves. Leave it empty if they report to you.")
    if manager and manager not in names:
        raise Invalid(f"{person['manager']} isn't on your team yet. Add them too, or leave it empty.")


# --- People ---------------------------------------------------------------

def list_people():
    with connect() as con:
        return [dict(row) for row in con.execute(
            "SELECT workers.*, coalesce(steps.name, '') AS step, coalesce(boss.name, '') AS manager FROM workers"
            " LEFT JOIN steps ON steps.id = workers.step_id LEFT JOIN workers AS boss ON boss.id = workers.manager_id ORDER BY workers.name COLLATE NOCASE")]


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


def set_manager(con, person_id, name):
    ids = {row["name"].casefold(): row["id"] for row in con.execute("SELECT id, name FROM workers WHERE id <> ?", (person_id,))}
    con.execute("UPDATE workers SET manager_id = ? WHERE id = ?", (ids.get(name.casefold()), person_id))


def add_people(people, consent, sample=False):
    """Saves everyone who can be saved. Returns the rest, each with its problem.

    A yes for the whole list never covers someone who asked us to stop. They have to say yes themselves.
    """
    rows, added = check(people, phones(), sample), []
    with connect() as con:
        stopped = {row["phone"] for row in con.execute("SELECT phone FROM stopped")}
        for p in rows:
            if not p["problem"]:
                added.append((con.execute(
                    "INSERT INTO workers (name, phone, language, step_id, task, consent_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (p["name"], p["phone"], p["language"], step_id(con, p["step"]), p["task"], now() if consent and p["phone"] not in stopped else None)).lastrowid, p["manager"]))
        for person_id, manager in added:  # once everyone is in, because a manager may come later in the list
            set_manager(con, person_id, manager)
    return [p for p in rows if p["problem"]]


def change_person(person_id, person, consent):
    """consent records a new yes. It is needed before the first call, after calls were stopped, and for a new number."""
    p = clean(person)
    owner_of = {q["phone"]: q["name"] for q in list_people() if q["id"] != person_id}
    if p["phone"] in owner_of:
        raise Invalid(f"{owner_of[p['phone']]} already has this number.")
    known_manager(p, {name.casefold() for name in owner_of.values()})
    with connect() as con:
        con.execute("UPDATE workers SET consent_at = NULL WHERE id = ? AND phone <> ?", (person_id, p["phone"]))
        con.execute("UPDATE workers SET name = ?, phone = ?, language = ?, step_id = ?, task = ? WHERE id = ?",
                    (p["name"], p["phone"], p["language"], step_id(con, p["step"]), p["task"], person_id))
        set_manager(con, person_id, p["manager"])
        if consent:
            con.execute("UPDATE workers SET consent_at = ?, stopped_at = NULL WHERE id = ?", (now(), person_id))
            con.execute("DELETE FROM stopped WHERE phone = ?", (p["phone"],))


def stop_person(person_id):
    with connect() as con:
        con.execute("UPDATE workers SET stopped_at = ? WHERE id = ?", (now(), person_id))
        con.execute("INSERT OR REPLACE INTO stopped SELECT phone, ? FROM workers WHERE id = ?", (now(), person_id))


def has_stopped(phone):
    with connect() as con:
        return con.execute("SELECT 1 FROM stopped WHERE phone = ?", (phone,)).fetchone() is not None


def add_stopped(phone):
    with connect() as con:
        con.execute("INSERT OR REPLACE INTO stopped VALUES (?, ?)", (phone, now()))


def delete_person(person_id):
    with connect() as con:
        con.execute("DELETE FROM workers WHERE id = ?", (person_id,))


# --- Steps ----------------------------------------------------------------

def get_process():
    with connect() as con:
        rows = con.execute("SELECT name, lead FROM steps ORDER BY position").fetchall()
        flow = con.execute("SELECT value FROM settings WHERE key = 'flow'").fetchone()
    # Until the owner has said so, never claim that one step holds up the next.
    return {"steps": [row["name"] for row in rows], "flow": bool(flow) and flow["value"] == "yes",
            "leads": {row["name"]: row["lead"] for row in rows if row["lead"]}}


def save_process(steps, flow, sure=False):
    """steps: dicts with name, was (the name it had before) and lead. Renaming keeps its people and counts.

    sure: the owner has seen what removing a step would undo.
    """
    names = [tidy(step.get("name")) for step in steps]
    if not names:
        raise Invalid("Add at least one step.")
    if not all(names):
        raise Invalid("Give every step a name, or remove the empty one.")
    if len({name.casefold() for name in names}) < len(names):
        raise Invalid("Two steps have the same name.")
    leads = [whole(step.get("lead") or 0, "Write the days as a number, up to 365.", 365) for step in steps]
    with connect() as con:
        ids = {row["name"].casefold(): row["id"] for row in con.execute("SELECT id, name FROM steps")}
        same = [ids.pop(tidy(step.get("was")).casefold(), None) for step in steps]
        for position, (known, name, lead) in enumerate(zip(same, names, leads), 1):
            known = known or ids.pop(name.casefold(), None)
            if known:
                con.execute("UPDATE steps SET name = ?, position = ?, lead = ? WHERE id = ?", (name, position, lead, known))
            else:
                con.execute("INSERT INTO steps (name, position, lead) VALUES (?, ?, ?)", (name, position, lead))
        lost = [f"{name} has {what}" for old in ids.values() for name, what in con.execute(
            "SELECT steps.name, CASE WHEN people = 1 THEN '1 person' WHEN people THEN people || ' people' ELSE 'counts' END FROM steps,"
            " (SELECT count(*) AS people FROM workers WHERE step_id = ?1), (SELECT count(*) AS counts FROM counts WHERE step_id = ?1)"
            " WHERE steps.id = ?1 AND (people OR counts)", (old,))]
        if lost and not sure:
            raise Unsure(f"{', '.join(lost)}. People stay on your team without a step, and counts for that step are deleted. Save anyway?")
        con.executemany("DELETE FROM steps WHERE id = ?", [(old,) for old in ids.values()])
        con.execute("INSERT OR REPLACE INTO settings VALUES ('flow', ?)", ("yes" if flow else "no",))


# --- Orders ---------------------------------------------------------------

def whole(value, problem, most=10_000_000_000):
    """1,000 and 1000 both become 1000."""
    text = re.sub(r"[,\s₹]", "", str(value if value is not None else ""))
    if not re.fullmatch(r"\d+", text, re.ASCII) or int(text) > most:
        raise Invalid(problem)
    return int(text)


def list_orders():
    with connect() as con:
        orders = [dict(row) for row in con.execute("SELECT * FROM orders ORDER BY due, id")]
        counts = con.execute("SELECT counts.*, steps.name FROM counts JOIN steps ON steps.id = step_id").fetchall()
    for order in orders:
        order["due"] = date.fromisoformat(order["due"])
        order["counts"] = {c["name"]: {"done": c["done"], "since": date.fromisoformat(c["since"]), "at": datetime.fromisoformat(c["at"]),
                                       "base": c["base"] if c["at"][:10] == now()[:10] else c["done"]}
                           for c in counts if c["order_id"] == order["id"]}
    return orders


def add_order(what, target, due, value=None):
    what = tidy(what)
    if not what:
        raise Invalid("Write what you are making.")
    target = whole(target, "Write how many, as a number.")
    if not target:
        raise Invalid("Write how many, as a number.")
    try:
        due = date.fromisoformat(str(due))
    except ValueError:
        raise Invalid("Pick the date it is due.") from None
    value = whole(value, "Write the order value as a number, or leave it empty.") if tidy(value) else None
    with connect() as con:
        con.execute("INSERT INTO orders (what, target, due, value) VALUES (?, ?, ?, ?)", (what, target, due.isoformat(), value))


def set_count(order_id, step, done):
    """The latest count for one step. It replaces the one before."""
    done = whole(done, "Write how many are done, as a number.")
    with connect() as con:
        row = con.execute("SELECT steps.id, target FROM steps, orders WHERE steps.name = ? AND orders.id = ?", (step, order_id)).fetchone()
        if not row:
            raise Invalid("This order or step is no longer there. Reload the page.")
        if done > row["target"]:
            raise Invalid(f"The order is for {row['target']}. Check the number.")
        con.execute("INSERT INTO counts (order_id, step_id, done, since, at) VALUES (?, ?, ?, ?, ?) ON CONFLICT DO UPDATE SET"
                    " base = CASE WHEN substr(counts.at, 1, 10) < substr(excluded.at, 1, 10) THEN counts.done ELSE base END,"
                    " done = excluded.done, at = excluded.at", (order_id, row["id"], done, now()[:10], now()))


def delete_order(order_id):
    with connect() as con:
        con.execute("DELETE FROM orders WHERE id = ?", (order_id,))


# --- What people told us --------------------------------------------------

def setting(key, value=None):
    """Reads one setting, or saves it when a value is given."""
    with connect() as con:
        if value is not None:
            con.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, value))
        row = con.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row and row["value"]


def person_with(phone):
    return next((p for p in list_people() if p["phone"] == phone), None)


def heard_from(person_id):
    with connect() as con:
        con.execute("UPDATE workers SET heard_at = ? WHERE id = ?", (now(), person_id))


def is_handled(outside_id):
    with connect() as con:
        return con.execute("SELECT 1 FROM handled WHERE outside_id = ?", (outside_id,)).fetchone() is not None


def handled(outside_id):
    with connect() as con:
        con.execute("INSERT OR IGNORE INTO handled VALUES (?)", (outside_id,))


def add_answer(person_id, status, text, outside_id=None, order_id=None, words="", english="", promise=None, asked=0, since=None):
    """Saves one answer. False if this message was already saved."""
    promise = promise or {}
    by, was = (moment.isoformat(timespec="minutes") if moment else None for moment in (promise.get("by"), promise.get("was")))
    with connect() as con:
        return con.execute(
            "INSERT OR IGNORE INTO answers (person_id, order_id, at, outside_id, status, text, words, english, what, who, by, was, moved, asked, asked_at, since, dates)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (person_id, order_id, now(), outside_id, status, text, words, english, promise.get("what"), promise.get("who"), by, was,
             promise.get("moved", 0), asked, now() if asked else None, since and since.isoformat(timespec="minutes"), pack(promise.get("dates")))).rowcount == 1


def pack(dates):
    return json.dumps([[date["by"].isoformat(timespec="minutes"), date["why"]] for date in dates], ensure_ascii=False) if dates else None


def answers():
    """Everything people told us, oldest first, with times and promises ready to use."""
    with connect() as con:
        rows = [dict(row) for row in con.execute("SELECT * FROM answers ORDER BY at, id")]
    moment = lambda text: datetime.fromisoformat(text) if text else None
    for row in rows:
        row.update(at=moment(row["at"]), asked_at=moment(row["asked_at"]), since=moment(row["since"]), told_at=moment(row["told_at"]), decided_at=moment(row["decided_at"]))
        dates = [{"by": moment(by), "why": why} for by, why in json.loads(row["dates"] or "[]")]
        row["promise"] = {"what": row["what"], "who": row["who"], "by": moment(row["by"]), "was": moment(row["was"]), "moved": row["moved"],
                          "dates": dates or [{"by": moment(row["by"]), "why": ""}]} if row["who"] else None
    return rows


def move_promise(answer_id, by, why=""):
    """The same promise with a new time. Every earlier time is kept, so a slip can be seen."""
    old = next(a["promise"] for a in answers() if a["id"] == answer_id)
    with connect() as con:
        con.execute("UPDATE answers SET was = coalesce(was, by), by = ?, moved = moved + 1, asked = 0, asked_at = NULL, dates = ? WHERE id = ? AND by <> ?",
                    (by.isoformat(timespec="minutes"), pack([*old["dates"], {"by": by, "why": why}]), answer_id, by.isoformat(timespec="minutes")))


def sort_answer(answer_id, done=True):
    with connect() as con:
        con.execute("UPDATE answers SET sorted_at = ? WHERE id = ?", (now() if done else None, answer_id))


def told_manager(answer_id):
    with connect() as con:
        con.execute("UPDATE answers SET told_at = ? WHERE id = ?", (now(), answer_id))


def decide(answer_id, decision):
    """What the owner wants done about it. We check on it later, like on a promise."""
    with connect() as con:
        con.execute("UPDATE answers SET decision = ?, decided_at = ?, asked = 0, asked_at = NULL WHERE id = ?", (decision, now(), answer_id))


def asked_about(answer_id):
    with connect() as con:
        con.execute("UPDATE answers SET asked = asked + 1, asked_at = ? WHERE id = ?", (now(), answer_id))


def items(moment):
    """One entry for each person who can be asked, with their latest answer. Yesterday's good news does not count today."""
    said, team, out = answers(), list_people(), []
    names = {p["id"]: p["name"].casefold() for p in team}
    for person in team:
        mine = [a for a in said if a["person_id"] == person["id"]]
        last = next((a for a in reversed(mine) if a["at"].date() == moment.date() or (a["status"] in ("urgent", "stuck") and not a["sorted_at"])), None)
        if last and last["status"] == "asked":  # asking again must not hide a problem that is still open
            heard = [a for a in mine if a["status"] != "asked"][-1:]
            last = next((a for a in heard if a["status"] in ("urgent", "stuck") and not a["sorted_at"]), last)
        if person["stopped_at"] and not (last and last["status"] == "urgent" and not last["sorted_at"]):
            continue  # they are left alone, but danger they told us about is never hidden
        if not last:
            out.append({**person, "state": "none" if person["consent_at"] else "waiting"})
            continue
        # The story also holds what the person who made the promise said.
        holder = (last["promise"] or {}).get("who", "").casefold()
        told = [a for a in said if a["status"] != "asked" and a["at"].date() == moment.date()
                and (a["person_id"] == person["id"] or (holder and holder == names.get(a["person_id"])))]
        out.append({**person, "id": last["id"], "person_id": person["id"], "order": last["order_id"], "state": "done", "status": last["status"],
                    "text": last["text"], "at": last["at"], "promise": last["promise"], "sorted": bool(last["sorted_at"]),
                    "since": last["since"], "told_at": last["told_at"], "decision": last["decision"], "decided_at": last["decided_at"],
                    "asked": last["asked"], "asked_at": last["asked_at"], "tries": sum(a["status"] == "unclear" and a["at"].date() == moment.date() for a in mine),
                    "quote": last["words"], "quote_lang": "", "quote_en": last["english"] if last["english"] != last["words"] else "",
                    "story": [(a["at"], a["text"]) for a in told]})
    return out
