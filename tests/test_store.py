"""Losing the server's disk, and getting everything back. A small stand-in plays Postgres."""
import shutil
from contextlib import contextmanager

import pytest

import db
import signin
import store
import trial


def test_rename_preserves_the_existing_owner_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for key in ("COGS_DB", "COGS_DATA", "ATKA_DB", "ATKA_DATA"):
        monkeypatch.delenv(key, raising=False)
    assert store.owner_file().name == "cogs.db"
    old = tmp_path / "atka.db"
    old.touch()
    assert store.owner_file().resolve() == old
    monkeypatch.setenv("ATKA_DATA", str(tmp_path / "accounts"))
    assert store.owner_file().resolve() == old
    monkeypatch.setenv("ATKA_DB", str(old))
    assert store.folder() == tmp_path / "accounts" and store.owner_file() == old
    monkeypatch.setenv("COGS_DB", str(tmp_path / "factory.db"))
    assert store.owner_file() == tmp_path / "factory.db"


def test_restored_owner_file_in_render_data_directory(tmp_path, monkeypatch):
    monkeypatch.setenv("COGS_DATA", str(tmp_path))
    for key in ("ATKA_DB", "COGS_DB"):
        monkeypatch.delenv(key, raising=False)
    assert store.owner_file() == tmp_path / "cogs.db"
    (tmp_path / "atka.db").touch()
    assert store.owner_file() == tmp_path / "atka.db"


class Online:
    """The one table, kept outside the "server"."""

    def __init__(self):
        self.files, self.down, self.saves = {}, False, 0

    @contextmanager
    def connect(self):
        if self.down:
            raise ConnectionError("postgres://user:secret@host")
        kept = dict(self.files)
        try:
            yield self
        except Exception:
            self.files = kept
            raise

    def execute(self, sql, values=()):
        if sql.startswith("INSERT"):
            self.files[values[0]] = bytes(values[1])
            self.saves += 1
        elif sql.startswith("DELETE"):
            self.files.pop(values[0], None)
        return self

    def fetchall(self):
        return list(self.files.items())


@pytest.fixture
def online(visitor, tmp_path, monkeypatch):
    cloud = Online()
    monkeypatch.setenv("DATABASE_URL", "postgres://stand-in")
    monkeypatch.setenv("COGS_DB", str(tmp_path / "data" / "cogs.db"))
    monkeypatch.setattr(store, "online", cloud.connect)
    monkeypatch.setattr(store, "changed", set())
    db.FILE.set(tmp_path / "data" / "cogs.db")
    return cloud


def lose_the_disk(tmp_path):
    shutil.rmtree(tmp_path / "data")
    db.ready.clear()


def test_a_factory_comes_back_after_the_disk_is_lost(online, tmp_path):
    db.add_order("cans", 10000, "2027-01-10")
    token = signin.sign_in({"google_id": "g1", "email": "a@example.com", "name": "Asha"})
    store.save()
    assert set(online.files) == {"cogs.db", "accounts.db"}
    lose_the_disk(tmp_path)
    store.bring_back()
    assert db.list_orders()[0]["what"] == "cans" and signin.current(token)["name"] == "Asha"


def test_a_test_call_comes_back_and_a_deleted_one_stays_deleted(online, tmp_path):
    owner = tmp_path / "data" / "cogs.db"
    kept, gone = (trial.make(owner, "Asha", "Hindi", "fine", "browser") for _ in range(2))
    store.save()
    trial.delete(owner, gone)
    store.save()
    lose_the_disk(tmp_path)
    store.bring_back()
    assert trial.find(kept) and not trial.find(gone) and trial.result()["name"] == "Asha"


def test_reading_copies_nothing(online):
    db.add_order("cans", 10, "2027-01-10")
    store.save()
    saves = online.saves
    db.list_orders(), db.items(trial.now()), db.get_process()
    store.save()
    assert online.saves == saves


def test_what_fails_is_tried_again(online):
    db.add_order("cans", 10, "2027-01-10")
    online.down = True
    with pytest.raises(ConnectionError):
        store.save()
    online.down = False
    store.save()
    assert "cogs.db" in online.files


def test_the_app_does_not_open_empty_when_the_copy_cannot_be_read(online):
    online.down = True
    with pytest.raises(ConnectionError):
        store.start()


def test_a_saved_name_cannot_write_outside_the_folder(online, tmp_path):
    online.files["../../evil.db"] = b"x"
    with pytest.raises(ValueError):
        store.bring_back()
    assert not (tmp_path.parent / "evil.db").exists()


def test_the_whole_app_saves_by_itself_and_never_logs_the_address(online, tmp_path, caplog, monkeypatch):
    from fastapi.testclient import TestClient
    from app import app
    monkeypatch.setattr(store, "AGAIN", 0.05)
    online.files["x.db"] = b""  # something was saved before
    with TestClient(app) as client:
        client.get("/owner/test-owner-key")
        online.down = True
        client.post("/api/orders", json={"what": "cans", "target": "10", "due": "2027-01-10"})
        for _ in range(100):
            if "could not copy" in caplog.text:
                break
            store.closing.wait(0.02)
        online.down = False
    assert b"cans" in online.files["cogs.db"] and "secret" not in caplog.text


def test_without_an_address_nothing_happens(visitor, monkeypatch):
    monkeypatch.setattr(store, "online", None)
    db.add_order("cans", 10, "2027-01-10")
    store.start()
    store.stop()
