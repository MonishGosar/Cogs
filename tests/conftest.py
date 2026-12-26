import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent.parent))


@pytest.fixture
def visitor(tmp_path, monkeypatch):
    """Someone who opened the public link."""
    import db
    monkeypatch.setenv("ATKA_DB", str(tmp_path / "owner.db"))
    monkeypatch.setenv("ATKA_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("OWNER_KEY", "test-owner-key")
    monkeypatch.setenv("SARVAM_API_KEY", "")  # no test may reach the real Sarvam
    monkeypatch.delenv("CALL_ACCOUNTS", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    for name in ("GOOGLE", "MICROSOFT", "NOTION"):
        monkeypatch.delenv(f"{name}_CLIENT_ID", raising=False)
        monkeypatch.delenv(f"{name}_CLIENT_SECRET", raising=False)
    db.FILE.set(tmp_path / "owner.db")  # so a test can look inside the owner's file
    from app import app
    return TestClient(app)


@pytest.fixture
def owner(visitor):
    """Someone who opened the private link."""
    from app import app
    client = TestClient(app)
    assert client.get("/owner/test-owner-key", follow_redirects=False).status_code == 303
    return client
