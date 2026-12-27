"""Keeps a copy of every database file in one Postgres table, for hosts that lose their disk when they restart.

The app itself still works on its own SQLite files, one for each account. This copies a file out a moment after it changes,
and brings all of them back when the app starts. It does nothing unless DATABASE_URL is set.
One app only: a second one running at the same time would save over the first.
"""
import logging
import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

log = logging.getLogger("uvicorn.error")
AGAIN = 5  # seconds before another try, when the online copy can't be reached
changed, lock, wake = set(), threading.Lock(), threading.Event()
closing = threading.Event()
runner = None


def ready():
    return bool(os.environ.get("DATABASE_URL"))


def folder():
    return Path(os.getenv("COGS_DATA") or os.getenv("ATKA_DATA") or "data")


def owner_file():
    """Keep using an existing factory after the rename, including restored backups."""
    configured = os.getenv("COGS_DB") or os.getenv("ATKA_DB")
    if configured:
        return Path(configured)
    root = folder() if os.getenv("COGS_DATA") or os.getenv("ATKA_DATA") else Path(".")
    old = root / "atka.db"
    current = root / "cogs.db"
    return old if old.exists() and not current.exists() else current


@contextmanager
def online():
    import psycopg  # only a host without a disk needs it
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=30) as con:  # saves on leaving, or undoes on an error
        con.execute("CREATE TABLE IF NOT EXISTS files (name TEXT PRIMARY KEY, data BYTEA NOT NULL, saved_at TIMESTAMPTZ NOT NULL DEFAULT now())")
        yield con


def name(file):
    """Its place inside the data folder. None for a file kept elsewhere, which is not copied."""
    try:
        return Path(file).resolve().relative_to(folder().resolve()).as_posix()
    except ValueError:
        return None


def touched(file):
    """This file has changed, or is gone. The copy follows in the background, so nobody waits for it."""
    if ready() and name(file):
        with lock:
            changed.add(Path(file))
        wake.set()


@contextmanager
def noticing(con, file):
    """Wraps one use of a database, and notices if anything was really changed."""
    before = con.total_changes
    yield
    if con.total_changes != before:
        touched(file)


def picture(file):
    """The whole database as it is right now, even while someone else is writing."""
    con = sqlite3.connect(file)
    try:
        return con.serialize()
    finally:
        con.close()


def save():
    """Copies out everything that has changed. What fails stays on the list for the next try."""
    with lock:
        files = set(changed)
        changed.clear()
    if not files:
        return
    try:
        with online() as con:
            for file in files:
                if file.exists():
                    con.execute("INSERT INTO files (name, data) VALUES (%s, %s) ON CONFLICT (name) DO UPDATE SET data = excluded.data, saved_at = now()",
                                (name(file), picture(file)))
                else:
                    con.execute("DELETE FROM files WHERE name = %s", (name(file),))
    except Exception:
        with lock:
            changed.update(files)
        raise


def bring_back():
    """Fetches every file before the app opens. An error stops the app on purpose: starting empty would save over the real data."""
    with online() as con:
        rows = con.execute("SELECT name, data FROM files").fetchall()
    for place, data in rows:
        file = folder() / place
        if name(file) != place:
            raise ValueError("A saved file has a place outside the data folder.")
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(bytes(data))
    log.info("Storage: %s files brought back.", len(rows))


def run():
    while not closing.is_set():
        wake.wait()
        wake.clear()
        try:
            save()
        except Exception as error:  # noqa: BLE001 - never stop copying, and never print the address or the data
            log.warning("Storage: could not copy yet (%s). Trying again.", type(error).__name__)
            closing.wait(AGAIN)
            wake.set()


def start():
    global runner
    if ready():
        bring_back()
        closing.clear()
        runner = threading.Thread(target=run, daemon=True, name="storage")
        runner.start()


def stop():
    """Copies out what is left before the app closes."""
    if runner:
        closing.set()
        wake.set()
        runner.join(20)
        save()
