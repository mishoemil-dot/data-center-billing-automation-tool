"""Meter inventory and reading storage.

PRD-001-FR02: stores a meter/asset inventory (hall -> meter, with
id/label/type: Electric/Water/Gas/Equipment).

No database dependency has been approved for this bead — this in-memory
store is the smallest slice that proves the inventory and reading shape
end to end. A persistence decision belongs to a later bead/PRD amendment.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Reading:
    """A single meter reading, in kWh, on a given date."""

    meter_id: str
    reading_date: date
    kwh: float


@dataclass(frozen=True)
class Meter:
    """One meter in the inventory."""

    id: str
    label: str
    hall: str
    type: str  # "Electric" | "Water" | "Gas" | "Equipment"


_METERS: dict[str, Meter] = {}
_READINGS: dict[str, list[Reading]] = {}


def register_meter(meter: Meter) -> None:
    _METERS[meter.id] = meter
    _READINGS.setdefault(meter.id, [])


def register_reading(reading: Reading) -> None:
    if reading.meter_id not in _METERS:
        raise ValueError(f"unknown meter_id: {reading.meter_id}")
    _READINGS[reading.meter_id].append(reading)


def get_meter(meter_id: str) -> Meter | None:
    return _METERS.get(meter_id)


def list_meters() -> list[Meter]:
    return list(_METERS.values())


def list_meters_by_hall() -> dict[str, list[Meter]]:
    grouped: dict[str, list[Meter]] = {}
    for meter in _METERS.values():
        grouped.setdefault(meter.hall, []).append(meter)
    return grouped


def readings_for_meter(meter_id: str) -> list[Reading]:
    return list(_READINGS.get(meter_id, []))


def reset() -> None:
    """Test-only helper: clear all registered meters and readings."""
    _METERS.clear()
    _READINGS.clear()
