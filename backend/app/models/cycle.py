"""Billing-cycle confirmation and locking.

PRD-001-FR01: stores a billing-cycle period (start/end date) that, once
confirmed, is locked for that reconciliation run.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


class CycleError(ValueError):
    """Raised when a billing-cycle operation is invalid."""


@dataclass(frozen=True)
class BillingCycle:
    """A confirmed, locked billing-cycle period."""

    id: str
    start_date: date
    end_date: date
    locked: bool = True


_CYCLES: dict[str, BillingCycle] = {}


def confirm_cycle(cycle_id: str, start_date: date, end_date: date) -> BillingCycle:
    """Create and lock a billing cycle.

    A cycle_id may only be confirmed once; re-confirming an existing
    cycle_id raises CycleError rather than silently overwriting the
    locked period.
    """
    if cycle_id in _CYCLES:
        raise CycleError(f"cycle already confirmed: {cycle_id}")
    if end_date < start_date:
        raise CycleError("end_date must not be before start_date")
    cycle = BillingCycle(id=cycle_id, start_date=start_date, end_date=end_date, locked=True)
    _CYCLES[cycle_id] = cycle
    return cycle


def get_cycle(cycle_id: str) -> BillingCycle | None:
    return _CYCLES.get(cycle_id)


def reset() -> None:
    """Test-only helper: clear all confirmed cycles."""
    _CYCLES.clear()
