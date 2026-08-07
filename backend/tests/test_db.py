"""PRD-003-FR01/FR02/FR03/FR05: MongoDB Atlas connection plumbing."""
from __future__ import annotations

import pytest

from app import db


@pytest.fixture(autouse=True)
def _reset_db_module():
    db.reset()
    yield
    db.reset()


def test_db_env_config_builds_client_from_mongodb_uri_and_db_name(monkeypatch):
    seen = {}

    class _FakeDB:
        def __init__(self, name):
            self.name = name

    class _FakeClient:
        def __init__(self, uri):
            seen["uri"] = uri

        def __getitem__(self, name):
            return _FakeDB(name)

    monkeypatch.setenv("MONGODB_URI", "mongodb+srv://fake-uri")
    monkeypatch.setenv("MONGODB_DB_NAME", "dcim_billing_tool")
    monkeypatch.setattr(db, "MongoClient", _FakeClient)

    result = db.get_db()

    assert seen["uri"] == "mongodb+srv://fake-uri"
    assert result.name == "dcim_billing_tool"


def test_db_env_config_defaults_db_name_to_dcim_billing_tool(monkeypatch):
    class _FakeDB:
        def __init__(self, name):
            self.name = name

    class _FakeClient:
        def __init__(self, uri):
            pass

        def __getitem__(self, name):
            return _FakeDB(name)

    monkeypatch.setenv("MONGODB_URI", "mongodb+srv://fake-uri")
    monkeypatch.delenv("MONGODB_DB_NAME", raising=False)
    monkeypatch.setattr(db, "MongoClient", _FakeClient)

    result = db.get_db()

    assert result.name == "dcim_billing_tool"


def test_db_missing_uri_raises_clear_error(monkeypatch):
    monkeypatch.delenv("MONGODB_URI", raising=False)

    with pytest.raises(db.DatabaseConfigError):
        db.get_db()


def test_db_get_db_accessor_caches_client_across_calls(monkeypatch):
    calls = []

    class _FakeDB:
        def __init__(self, name):
            self.name = name

    class _FakeClient:
        def __init__(self, uri):
            calls.append(uri)

        def __getitem__(self, name):
            return _FakeDB(name)

    monkeypatch.setenv("MONGODB_URI", "mongodb+srv://fake-uri")
    monkeypatch.setattr(db, "MongoClient", _FakeClient)

    db.get_db()
    db.get_db()

    assert len(calls) == 1
