"""MongoDB Atlas connection plumbing (PRD-003).

Connection-only: no existing in-memory model (`cycle.py`, `meter.py`,
`exclusion.py`, `exception_note.py`) is migrated onto MongoDB here.
"""
from __future__ import annotations

import os

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.database import Database

load_dotenv()

_DEFAULT_DB_NAME = "dcim_billing_tool"

_client: MongoClient | None = None


class DatabaseConfigError(ValueError):
    """Raised when MongoDB connection configuration is missing or invalid."""


def get_db() -> Database:
    """Return the configured MongoDB Atlas database handle.

    Reads `MONGODB_URI` (required) and `MONGODB_DB_NAME` (optional,
    defaults to `dcim_billing_tool`) from the environment. The client is
    created once and cached for subsequent calls.
    """
    global _client

    if _client is None:
        uri = os.getenv("MONGODB_URI")
        if not uri:
            raise DatabaseConfigError("MONGODB_URI environment variable is not set")
        _client = MongoClient(uri)

    db_name = os.getenv("MONGODB_DB_NAME", _DEFAULT_DB_NAME)
    return _client[db_name]


def ping_db() -> bool:
    """Perform a real round-trip against the configured database.

    Returns True if the ping succeeds. Raises whatever the driver raises
    on connection failure — callers should not treat a raised exception
    as "not connected yet" and silently retry or fall back.
    """
    get_db().command("ping")
    return True


def reset() -> None:
    """Test-only helper: drop the cached client so the next `get_db()`
    call re-reads the environment and reconnects."""
    global _client
    _client = None
