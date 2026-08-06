"""Exception detection for a billing cycle's raw meter readings.

PRD-001-FR07: detects missing readings, spikes vs. daily average, and
timestamp/unit mismatches. PRD-001-FR06 (normalizing timestamps/units
across sources) is deferred past this bead, so detection here runs on raw
candidate readings — each carrying its own timestamp and unit — submitted
ahead of that normalization step. This is a separate input shape from the
already-normalized, always-kWh `app.models.meter.Reading` that B001 owns;
this bead does not read or modify `app.models.meter`.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from app.models import cycle as cycle_store

EXPECTED_UNIT = "kWh"

_DEFAULT_SPIKE_THRESHOLD_PERCENT = 38.0

# The threshold that applies to a cycle not yet reviewed. Editable by an
# ops engineer going forward; changing it must not reclassify a cycle
# whose exceptions have already been computed (see _SPIKE_THRESHOLD_BY_CYCLE).
_default_spike_threshold_percent = _DEFAULT_SPIKE_THRESHOLD_PERCENT

# Pinned per-cycle threshold, set the first time a cycle's exceptions are
# computed (from whatever the default was at that moment). This is what
# keeps a later default change from retroactively rewriting an
# already-reviewed cycle's exception list.
_SPIKE_THRESHOLD_BY_CYCLE: dict[str, float] = {}

_CANDIDATE_READINGS: dict[str, list["CandidateReading"]] = {}
_EXPECTED_DATES: dict[str, list[date]] = {}
_EXPECTED_METERS: dict[str, list[str]] = {}


class ExceptionServiceError(ValueError):
    """Raised when an exception-detection input or setting is invalid."""


@dataclass(frozen=True)
class CandidateReading:
    """A raw, pre-normalization reading submitted for exception review."""

    meter_id: str
    timestamp: datetime
    value: float
    unit: str


@dataclass(frozen=True)
class ReadingException:
    """A flagged anomaly for one meter/date in a cycle."""

    id: str
    cycle_id: str
    meter_id: str
    reading_date: date
    kind: str  # "missing" | "spike" | "mismatch"
    detail: str


def get_spike_threshold_percent() -> float:
    """The threshold that applies to a cycle not yet evaluated. Does not
    reflect what an already-reviewed cycle used — see detect_exceptions."""
    return _default_spike_threshold_percent


def set_spike_threshold_percent(value: float) -> float:
    """Ops-editable spike sensitivity, going forward. Default 38%,
    matching the one worked example available before this bead (a +38%
    demo anomaly); there is no other formal spec for the number itself.

    This only changes the default applied to a cycle the first time its
    exceptions are computed. A cycle already evaluated keeps the
    threshold it was pinned to (see _SPIKE_THRESHOLD_BY_CYCLE) — otherwise
    tightening the threshold while reviewing a new cycle would silently
    reclassify every already-closed cycle's exception list too.
    """
    if value <= 0:
        raise ExceptionServiceError("spike threshold percent must be positive")
    global _default_spike_threshold_percent
    _default_spike_threshold_percent = value
    return _default_spike_threshold_percent


def register_candidate_reading(cycle_id: str, reading: CandidateReading) -> None:
    _CANDIDATE_READINGS.setdefault(cycle_id, []).append(reading)


def set_expected_reading_dates(cycle_id: str, expected_dates: list[date]) -> None:
    _EXPECTED_DATES[cycle_id] = list(expected_dates)


def set_expected_meters(cycle_id: str, meter_ids: list[str]) -> None:
    """Meters known to be in service for this cycle, independent of
    whether they've actually reported anything. Without this, a meter
    that reports zero readings all cycle never appears in the candidate
    set at all and a total outage goes undetected instead of being
    flagged as missing on every expected date."""
    _EXPECTED_METERS[cycle_id] = list(meter_ids)


def _exception_id(cycle_id: str, meter_id: str, reading_date: date, kind: str) -> str:
    return f"{cycle_id}:{meter_id}:{reading_date.isoformat()}:{kind}"


def detect_exceptions(cycle_id: str) -> list[ReadingException]:
    cycle = cycle_store.get_cycle(cycle_id)
    if cycle is None:
        raise ExceptionServiceError(f"unknown or unconfirmed cycle: {cycle_id}")

    readings = _CANDIDATE_READINGS.get(cycle_id, [])
    expected_dates = _EXPECTED_DATES.get(cycle_id, [])
    expected_meters = _EXPECTED_METERS.get(cycle_id, [])

    # Pin this cycle's spike threshold to the current default the first
    # time it's evaluated; later default changes affect only cycles not
    # yet pinned (see set_spike_threshold_percent).
    threshold_percent = _SPIKE_THRESHOLD_BY_CYCLE.setdefault(cycle_id, _default_spike_threshold_percent)

    by_meter: dict[str, list[CandidateReading]] = {}
    for reading in readings:
        by_meter.setdefault(reading.meter_id, []).append(reading)

    exceptions: list[ReadingException] = []

    # Missing: a meter expected to report this cycle — either it has
    # already registered at least one reading, or it's on the explicit
    # expected-meters roster — has no reading on one of the cycle's
    # expected dates. A meter that never reports at all still surfaces
    # here (every expected date comes back missing) as long as it's on
    # that roster; without it, a total outage would otherwise produce no
    # candidate readings at all and go undetected.
    meters_to_check = sorted(set(by_meter.keys()) | set(expected_meters))
    for meter_id in meters_to_check:
        reported_dates = {r.timestamp.date() for r in by_meter.get(meter_id, [])}
        for expected_date in expected_dates:
            if expected_date not in reported_dates:
                exceptions.append(
                    ReadingException(
                        id=_exception_id(cycle_id, meter_id, expected_date, "missing"),
                        cycle_id=cycle_id,
                        meter_id=meter_id,
                        reading_date=expected_date,
                        kind="missing",
                        detail=f"no reading recorded for {expected_date.isoformat()}",
                    )
                )

    # Spike: a reading whose value deviates from that meter's own average
    # (over its other readings this cycle) by at least the configured
    # percentage.
    for meter_id, meter_readings in by_meter.items():
        for reading in meter_readings:
            others = [r.value for r in meter_readings if r is not reading]
            if not others:
                continue
            average = sum(others) / len(others)
            if average == 0:
                continue
            deviation_percent = abs(reading.value - average) / average * 100
            if deviation_percent >= threshold_percent:
                exceptions.append(
                    ReadingException(
                        id=_exception_id(cycle_id, meter_id, reading.timestamp.date(), "spike"),
                        cycle_id=cycle_id,
                        meter_id=meter_id,
                        reading_date=reading.timestamp.date(),
                        kind="spike",
                        detail=(
                            f"{reading.value} deviates {deviation_percent:.1f}% from "
                            f"meter average {average:.1f} (threshold {threshold_percent}%)"
                        ),
                    )
                )

    # Mismatch: wrong unit, or a timestamp outside the confirmed cycle window.
    for reading in readings:
        reasons = []
        if reading.unit != EXPECTED_UNIT:
            reasons.append(f"unit {reading.unit!r} != expected {EXPECTED_UNIT!r}")
        reading_date = reading.timestamp.date()
        if not (cycle.start_date <= reading_date <= cycle.end_date):
            reasons.append(f"timestamp {reading.timestamp.isoformat()} outside cycle window")
        if reasons:
            exceptions.append(
                ReadingException(
                    id=_exception_id(cycle_id, reading.meter_id, reading_date, "mismatch"),
                    cycle_id=cycle_id,
                    meter_id=reading.meter_id,
                    reading_date=reading_date,
                    kind="mismatch",
                    detail="; ".join(reasons),
                )
            )

    return exceptions


def reset() -> None:
    """Test-only helper: clear registered readings/expected dates/meters,
    clear pinned per-cycle thresholds, and restore the default spike
    threshold."""
    global _default_spike_threshold_percent
    _CANDIDATE_READINGS.clear()
    _EXPECTED_DATES.clear()
    _EXPECTED_METERS.clear()
    _SPIKE_THRESHOLD_BY_CYCLE.clear()
    _default_spike_threshold_percent = _DEFAULT_SPIKE_THRESHOLD_PERCENT
