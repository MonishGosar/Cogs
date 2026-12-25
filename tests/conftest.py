import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent.parent))


@pytest.fixture
def visitor(tmp_path, monkeypatch):
    """Someone who opened the public link."""
    monkeypatch.setenv("ATKA_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("OWNER_KEY", "test-owner-key")
    from app import app
    return TestClient(app)


@pytest.fixture
def owner(visitor):
    """Someone who opened the private link."""
    from app import app
    client = TestClient(app)
    assert client.get("/owner/test-owner-key", follow_redirects=False).status_code == 303
    return client
