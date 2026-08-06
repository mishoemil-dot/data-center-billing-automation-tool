"""Meter exclusion windows.

PRD-001-FR03: supports excluding a specific meter for a specific date
range, with a required reason, per cycle.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


class ExclusionError(ValueError):
    """Raised when a meter-exclusion request is invalid."""


@dataclass(frozen=True)
class MeterExclusion:
    """A meter excluded from reconciliation for a date range, with a reason."""

    cycle_id: str
    meter_id: str
    start_date: date
    end_date: date
    reason: str


_EXCLUSIONS: dict[str, list[MeterExclusion]] = {}


def add_exclusion(exclusion: MeterExclusion) -> MeterExclusion:
    if not exclusion.reason.strip():
        raise ExclusionError("reason is required")
    if exclusion.end_date < exclusion.start_date:
        raise ExclusionError("end_date must not be before start_date")
    _EXCLUSIONS.setdefault(exclusion.cycle_id, []).append(exclusion)
    return exclusion


def exclusions_for_cycle(cycle_id: str) -> list[MeterExclusion]:
    return list(_EXCLUSIONS.get(cycle_id, []))


def is_excluded(cycle_id: str, meter_id: str, reading_date: date) -> bool:
    for exclusion in _EXCLUSIONS.get(cycle_id, []):
        if exclusion.meter_id == meter_id and exclusion.start_date <= reading_date <= exclusion.end_date:
            return True
    return False


def reset() -> None:
    """Test-only helper: clear all exclusions."""
    _EXCLUSIONS.clear()
