"""One temporary workshop per public browser conversation. Only the daily count is durable."""
import secrets
import sqlite3
import tempfile
import threading
from contextlib import closing
from datetime import timedelta
from pathlib import Path

import db
import store
import today
import trial

DAILY = 10
MINUTES = 20
active = {}


def preview(language):
    case, day = trial.CASES["demo"], trial.now().date()
    return {"way": "browser", "state": "ready", "language": language, "say": case["say"], "limit": trial.DEMO_TURNS,
            "order": {"item": "necklaces", "target": trial.TARGET, "done": case["done"], "before": case["before"],
                      "due": today.on(day + timedelta(days=trial.DAYS), day)}}


def reserve(day):
    """One atomic reservation across visitors, including overlapping deployments on the same Postgres."""
    online = store.ready()
    if not online:
        store.folder().mkdir(parents=True, exist_ok=True)
    with store.online() if online else closing(sqlite3.connect(store.folder() / "guest-count.db")) as con:
        con.execute("CREATE TABLE IF NOT EXISTS guest_starts (day TEXT PRIMARY KEY, started INTEGER NOT NULL)")
        query = """INSERT INTO guest_starts (day, started) VALUES (?, 1)
                   ON CONFLICT (day) DO UPDATE SET started = guest_starts.started + 1
                   WHERE guest_starts.started < ? RETURNING started"""
        row = con.execute(query.replace("?", "%s") if online else query, (day.isoformat(), DAILY)).fetchone()
        if not online:
            con.commit()
        return row is not None


class Conversation:
    def __init__(self):
        self.token = secrets.token_urlsafe(24)
        self.folder = tempfile.TemporaryDirectory()
        self.file = Path(self.folder.name) / "sample.db"
        self.lock = threading.Lock()
        self.timer = threading.Timer(MINUTES * 60, self.end)
        self.timer.daemon = True

    def start(self, client, language):
        db.FILE.set(self.file)
        try:
            trial.workshop(trial.now(), "Ravi", language, "demo", "browser")
            first = trial.begin(client)
        except Exception:
            self.close()
            raise
        active[self.token] = self
        self.timer.start()
        return {"token": self.token, **first}

    def answer(self, client, sound, name="answer.webm"):
        # Two uploads with the same token must never both spend the last turn.
        with self.lock:
            if self.token not in active:
                raise db.Invalid("This call has ended.")
            db.FILE.set(self.file)
            reply = trial.answer(client, sound, name)
            if reply["ended"]:
                self.close()
            return reply

    def end(self):
        with self.lock:
            self.close()

    def close(self):
        active.pop(self.token, None)
        self.timer.cancel()
        db.ready.discard(self.file)
        self.folder.cleanup()
