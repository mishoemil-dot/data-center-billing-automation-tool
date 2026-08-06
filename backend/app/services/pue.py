"""PUE calculation service.

PRD-001-FR04: computes real PUE from reconciled utility total + IT
equipment power total for a confirmed period.

PRD-001-NFR02: deterministic and reproducible from the same recorded
readings. This module holds no mutable calculation state of its own —
calculate_pue is a pure read over the meter/cycle/exclusion stores, so
calling it twice with no changes in between returns an identical result.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.models import cycle as cycle_store
from app.models import exclusion as exclusion_store
from app.models import meter as meter_store

UTILITY_TYPE = "Electric"
IT_EQUIPMENT_TYPE = "Equipment"


class PUEError(ValueError):
    """Raised when PUE cannot be computed for a cycle."""


@dataclass(frozen=True)
class PUEResult:
    cycle_id: str
    utility_kwh: float
    it_kwh: float
    pue: float


def _reconciled_total(cycle_id: str, meter_type: str) -> float:
    cycle = cycle_store.get_cycle(cycle_id)
    if cycle is None:
        raise PUEError(f"unknown or unconfirmed cycle: {cycle_id}")

    total = 0.0
    for meter in meter_store.list_meters():
        if meter.type != meter_type:
            continue
        for reading in meter_store.readings_for_meter(meter.id):
            if not (cycle.start_date <= reading.reading_date <= cycle.end_date):
                continue
            if exclusion_store.is_excluded(cycle_id, meter.id, reading.reading_date):
                continue
            total += reading.kwh
    return total


def calculate_pue(cycle_id: str) -> PUEResult:
    utility_kwh = _reconciled_total(cycle_id, UTILITY_TYPE)
    it_kwh = _reconciled_total(cycle_id, IT_EQUIPMENT_TYPE)
    if it_kwh <= 0:
        raise PUEError("cannot compute PUE with zero IT equipment power")
    return PUEResult(cycle_id=cycle_id, utility_kwh=utility_kwh, it_kwh=it_kwh, pue=utility_kwh / it_kwh)
