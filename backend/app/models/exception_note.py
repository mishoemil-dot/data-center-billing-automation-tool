"""Exception review notes.

PRD-001-FR08: stores an engineer's free-text note per exception, tied to
the cycle.
"""
from __future__ import annotations

from dataclasses import dataclass


class ExceptionNoteError(ValueError):
    """Raised when an exception-note submission is invalid."""


@dataclass(frozen=True)
class ExceptionNote:
    """A free-text note attached to one detected exception."""

    cycle_id: str
    exception_id: str
    note: str


_NOTES: dict[str, list[ExceptionNote]] = {}


def add_note(cycle_id: str, exception_id: str, note: str) -> ExceptionNote:
    if not note.strip():
        raise ExceptionNoteError("note is required")
    record = ExceptionNote(cycle_id=cycle_id, exception_id=exception_id, note=note)
    _NOTES.setdefault(cycle_id, []).append(record)
    return record


def notes_for_cycle(cycle_id: str) -> list[ExceptionNote]:
    return list(_NOTES.get(cycle_id, []))


def notes_for_exception(cycle_id: str, exception_id: str) -> list[ExceptionNote]:
    return [n for n in _NOTES.get(cycle_id, []) if n.exception_id == exception_id]


def reset() -> None:
    """Test-only helper: clear all stored notes."""
    _NOTES.clear()
