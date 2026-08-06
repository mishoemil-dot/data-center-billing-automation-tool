"""Modbus ingestion adapter (simulator/fixture-backed).

PRD-001-FR05 (partial): pulls raw meter readings from a Modbus-addressable
source. PRD-001-FR06: normalizes timestamps, sampling frequency, and units
before a reading reaches exception detection.

Per B005's Architecture Brief (tasks/beads/B005-modbus-ingestion-architecture-shaping.md),
this bead intentionally never talks to a real Modbus device or network —
`SimulatedModbusTransport` stands in for one, holding a fixed list of raw
samples instead of opening a socket. A later, separately-approved bead
wires a real client library to real hardware once dev/test access exists;
nothing here should need to change shape when that happens, since the
transport boundary is exactly where that swap would occur.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone

from app.services import exceptions as exceptions_service

NORMALIZED_UNIT = exceptions_service.EXPECTED_UNIT  # "kWh"

_UNIT_TO_KWH = {
    "kWh": 1.0,
    "Wh": 1.0 / 1000.0,
    "MWh": 1000.0,
}


class ModbusAdapterError(ValueError):
    """Raised by `normalize_timestamp`/`normalize_unit` for one bad sample.
    Callers that process a batch (`normalize_and_aggregate`, `ingest_cycle`)
    catch this per-sample rather than letting it propagate — see
    `IngestionFailure` — so one bad meter can't block every other meter in
    the same poll (PRD-001-NFR01)."""


@dataclass(frozen=True)
class IngestionFailure:
    """One raw sample that could not be normalized, captured instead of
    aborting the rest of the batch. The affected meter/day simply never
    gets a reading registered, so it surfaces through the existing
    'missing' exception path in `exceptions_service.detect_exceptions` —
    no new exception kind needed."""

    meter_id: str
    raw_timestamp: str
    reason: str


@dataclass(frozen=True)
class RawModbusSample:
    """One raw interval sample as it comes off a Modbus register poll.

    Stands in for whatever a real Modbus client library would hand back:
    a device-native timestamp string (any UTC offset), a sub-daily
    sampling interval, and a device-native energy unit — none of which
    match the daily-kWh shape `exceptions_service.CandidateReading`
    expects. Normalizing this gap is exactly PRD-001-FR06.
    """

    meter_id: str
    raw_timestamp: str  # ISO 8601, e.g. "2026-07-10T14:15:00+00:00"
    raw_value: float
    raw_unit: str  # e.g. "Wh", "kWh", "MWh"


class SimulatedModbusTransport:
    """A fixture-backed stand-in for a real Modbus device/network read.

    Holds a fixed list of raw samples and returns whichever ones belong
    to the polled meters — exactly the shape a real adapter would receive
    from a client library, just without a socket. No network or hardware
    access happens anywhere in this class.
    """

    def __init__(self, samples: list[RawModbusSample] | None = None) -> None:
        self._samples: list[RawModbusSample] = list(samples or [])

    def add_sample(self, sample: RawModbusSample) -> None:
        self._samples.append(sample)

    def poll(self, meter_ids: list[str]) -> list[RawModbusSample]:
        wanted = set(meter_ids)
        return [sample for sample in self._samples if sample.meter_id in wanted]


def normalize_timestamp(raw_timestamp: str) -> datetime:
    """Parse a device-native ISO 8601 timestamp (any UTC offset) into the
    naive UTC datetime shape the rest of the system already uses (see
    `CandidateReading.timestamp` and `backend/tests/test_exceptions.py`)."""
    try:
        parsed = datetime.fromisoformat(raw_timestamp)
    except ValueError as exc:
        raise ModbusAdapterError(f"unparseable Modbus timestamp: {raw_timestamp!r}") from exc
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def normalize_unit(raw_value: float, raw_unit: str) -> float:
    """Convert a device-native energy unit to kWh."""
    try:
        factor = _UNIT_TO_KWH[raw_unit]
    except KeyError as exc:
        raise ModbusAdapterError(f"unsupported Modbus unit: {raw_unit!r}") from exc
    return raw_value * factor


def normalize_and_aggregate(
    samples: list[RawModbusSample],
) -> tuple[list[exceptions_service.CandidateReading], list[IngestionFailure]]:
    """Normalize timestamps/units, then aggregate same-meter/same-day
    sub-daily samples into one daily total per meter — PRD-001-FR06's
    frequency normalization. A device polled every 15 minutes should not
    produce dozens of same-day candidate readings; the rest of the system
    (spike detection, missing-reading checks) is built around one reading
    per meter per day (see `backend/app/services/exceptions.py`).

    A sample that fails to normalize (bad unit, unparseable timestamp) is
    skipped and recorded as an `IngestionFailure`, not raised — per
    PRD-001-NFR01, one bad meter/sample must not block every other
    meter's valid readings in the same poll.
    """
    daily_totals: dict[tuple[str, date], float] = {}
    failures: list[IngestionFailure] = []
    for sample in samples:
        try:
            normalized_kwh = normalize_unit(sample.raw_value, sample.raw_unit)
            normalized_timestamp = normalize_timestamp(sample.raw_timestamp)
        except ModbusAdapterError as exc:
            failures.append(
                IngestionFailure(meter_id=sample.meter_id, raw_timestamp=sample.raw_timestamp, reason=str(exc))
            )
            continue
        key = (sample.meter_id, normalized_timestamp.date())
        daily_totals[key] = daily_totals.get(key, 0.0) + normalized_kwh

    readings: list[exceptions_service.CandidateReading] = []
    for (meter_id, reading_date), total_kwh in sorted(daily_totals.items()):
        readings.append(
            exceptions_service.CandidateReading(
                meter_id=meter_id,
                timestamp=datetime(reading_date.year, reading_date.month, reading_date.day, 12, 0),
                value=total_kwh,
                unit=NORMALIZED_UNIT,
            )
        )
    return readings, failures


class ModbusIntegrationAdapter:
    """Pulls raw readings from a (simulated) Modbus source, normalizes
    them, and writes them into the existing B002 candidate-reading seam
    (`exceptions_service.register_candidate_reading`).

    Never touches a real socket or device — `transport` is always a
    `SimulatedModbusTransport` in this bead.
    """

    def __init__(self, transport: SimulatedModbusTransport) -> None:
        self._transport = transport

    def ingest_cycle(
        self, cycle_id: str, meter_ids: list[str]
    ) -> tuple[list[exceptions_service.CandidateReading], list[IngestionFailure]]:
        raw_samples = self._transport.poll(meter_ids)
        readings, failures = normalize_and_aggregate(raw_samples)
        for reading in readings:
            exceptions_service.register_candidate_reading(cycle_id, reading)
        return readings, failures
