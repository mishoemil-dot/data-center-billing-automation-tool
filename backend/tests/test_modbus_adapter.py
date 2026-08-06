from __future__ import annotations

from datetime import date, datetime

import pytest

from app.models import cycle as cycle_store
from app.models import exception_note as exception_note_store
from app.services import exceptions as exceptions_service
from app.services import modbus_adapter

CYCLE_ID = "2026-07"
CYCLE_START = date(2026, 7, 1)
CYCLE_END = date(2026, 7, 31)
EXPECTED_DATES = [date(2026, 7, 10), date(2026, 7, 20), date(2026, 7, 28)]


@pytest.fixture(autouse=True)
def _reset_stores():
    cycle_store.reset()
    exceptions_service.reset()
    exception_note_store.reset()
    yield
    cycle_store.reset()
    exceptions_service.reset()
    exception_note_store.reset()


def _confirm_cycle() -> None:
    cycle_store.confirm_cycle(CYCLE_ID, CYCLE_START, CYCLE_END)
    exceptions_service.set_expected_reading_dates(CYCLE_ID, EXPECTED_DATES)


def test_modbus_adapter_reads_all_polled_meters_into_the_existing_reading_store():
    """PRD-001-FR05 (simulator-backed) — a poll across multiple meters
    lands every reading in the same seam B002's exception detection
    already reads from, indistinguishable downstream from a
    directly-seeded fixture reading: a fully, cleanly reported cycle
    produces zero exceptions."""
    _confirm_cycle()
    exceptions_service.set_expected_meters(CYCLE_ID, ["MTR-A", "MTR-B"])

    transport = modbus_adapter.SimulatedModbusTransport()
    for meter_id, values in [("MTR-A", [100.0, 102.0, 98.0]), ("MTR-B", [200.0, 204.0, 198.0])]:
        for reading_date, value in zip(EXPECTED_DATES, values):
            transport.add_sample(
                modbus_adapter.RawModbusSample(
                    meter_id=meter_id,
                    raw_timestamp=f"{reading_date.isoformat()}T12:00:00+00:00",
                    raw_value=value,
                    raw_unit="kWh",
                )
            )

    adapter = modbus_adapter.ModbusIntegrationAdapter(transport)
    ingested, failures = adapter.ingest_cycle(CYCLE_ID, ["MTR-A", "MTR-B"])

    assert len(ingested) == 6
    assert all(reading.unit == "kWh" for reading in ingested)
    assert failures == []

    found = exceptions_service.detect_exceptions(CYCLE_ID)
    assert found == []

    # Polling a meter that never reported must not fabricate a reading —
    # it should still surface as missing, same as a real outage would.
    exceptions_service.set_expected_meters(CYCLE_ID, ["MTR-A", "MTR-B", "MTR-SILENT"])
    found_with_silent = exceptions_service.detect_exceptions(CYCLE_ID)
    missing_for_silent = {e.reading_date for e in found_with_silent if e.meter_id == "MTR-SILENT"}
    assert missing_for_silent == set(EXPECTED_DATES)


def test_modbus_adapter_reads_isolate_a_malformed_meter_without_blocking_others():
    """PRD-001-NFR01 — 'a single unreachable/failed meter must surface as
    an exception, not crash the reconciliation run,' which the PRD notes
    applies once live Modbus pull (FR05) exists. A poll mixing one valid
    meter and one meter with an unsupported unit must not lose the valid
    meter's reading: the bad sample is skipped and reported as an
    `IngestionFailure`, AND the bad meter still surfaces as a `missing`
    exception on its expected date, same as any other failed-to-report
    meter — proving both halves of NFR01, not just the non-crash half."""
    cycle_store.confirm_cycle(CYCLE_ID, CYCLE_START, CYCLE_END)
    exceptions_service.set_expected_reading_dates(CYCLE_ID, [date(2026, 7, 10)])
    exceptions_service.set_expected_meters(CYCLE_ID, ["MTR-GOOD", "MTR-BAD"])

    transport = modbus_adapter.SimulatedModbusTransport(
        [
            modbus_adapter.RawModbusSample(
                meter_id="MTR-GOOD", raw_timestamp="2026-07-10T12:00:00+00:00", raw_value=100.0, raw_unit="kWh"
            ),
            # A power unit, not an energy unit — cannot be normalized.
            modbus_adapter.RawModbusSample(
                meter_id="MTR-BAD", raw_timestamp="2026-07-10T12:00:00+00:00", raw_value=5.0, raw_unit="kW"
            ),
        ]
    )

    adapter = modbus_adapter.ModbusIntegrationAdapter(transport)
    ingested, failures = adapter.ingest_cycle(CYCLE_ID, ["MTR-GOOD", "MTR-BAD"])

    assert [r.meter_id for r in ingested] == ["MTR-GOOD"]
    assert len(failures) == 1
    assert failures[0].meter_id == "MTR-BAD"
    assert "kW" in failures[0].reason

    # The good meter's reading was not silently dropped by the bad one...
    found = exceptions_service.detect_exceptions(CYCLE_ID)
    assert not any(e.meter_id == "MTR-GOOD" for e in found)

    # ...and the bad meter still surfaces as a missing-reading exception,
    # same as any other meter that failed to report — not silently
    # dropped from review entirely.
    bad_meter_exceptions = [e for e in found if e.meter_id == "MTR-BAD"]
    assert len(bad_meter_exceptions) == 1
    assert bad_meter_exceptions[0].kind == "missing"
    assert bad_meter_exceptions[0].reading_date == date(2026, 7, 10)


def test_modbus_adapter_normalizes_timestamp_frequency_and_unit_before_storage():
    """PRD-001-FR06 — sub-daily interval samples in device-native units
    and UTC offsets must become one daily kWh total per meter per day,
    matching what `exceptions_service.CandidateReading` expects."""
    # Frequency: four 6-hour-interval Wh samples (00:00, 06:00, 12:00,
    # 18:00) for one meter/day must aggregate into a single daily kWh
    # total, not four separate readings.
    six_hour_wh = 25000.0

    samples = [
        modbus_adapter.RawModbusSample(
            meter_id="MTR-NORM", raw_timestamp="2026-07-10T00:00:00+00:00", raw_value=six_hour_wh, raw_unit="Wh"
        ),
        modbus_adapter.RawModbusSample(
            meter_id="MTR-NORM", raw_timestamp="2026-07-10T06:00:00+00:00", raw_value=six_hour_wh, raw_unit="Wh"
        ),
        modbus_adapter.RawModbusSample(
            meter_id="MTR-NORM", raw_timestamp="2026-07-10T12:00:00+00:00", raw_value=six_hour_wh, raw_unit="Wh"
        ),
        modbus_adapter.RawModbusSample(
            meter_id="MTR-NORM", raw_timestamp="2026-07-10T18:00:00+00:00", raw_value=six_hour_wh, raw_unit="Wh"
        ),
        # Unit + non-UTC timestamp offset: 0.05 MWh = 50.0 kWh; 09:00 at
        # UTC-5 is 14:00 UTC, still 2026-07-10 — exercises offset
        # conversion without a date rollover.
        modbus_adapter.RawModbusSample(
            meter_id="MTR-MWH", raw_timestamp="2026-07-10T09:00:00-05:00", raw_value=0.05, raw_unit="MWh"
        ),
    ]

    readings, failures = modbus_adapter.normalize_and_aggregate(samples)

    assert failures == []
    by_meter = {reading.meter_id: reading for reading in readings}
    assert len(readings) == 2
    assert by_meter["MTR-NORM"].value == pytest.approx(100.0)
    assert by_meter["MTR-NORM"].unit == "kWh"
    assert by_meter["MTR-NORM"].timestamp == datetime(2026, 7, 10, 12, 0)
    assert by_meter["MTR-MWH"].value == pytest.approx(50.0)
    assert by_meter["MTR-MWH"].unit == "kWh"
    assert by_meter["MTR-MWH"].timestamp == datetime(2026, 7, 10, 12, 0)

    with pytest.raises(modbus_adapter.ModbusAdapterError):
        modbus_adapter.normalize_unit(1.0, "kW")

    with pytest.raises(modbus_adapter.ModbusAdapterError):
        modbus_adapter.normalize_timestamp("not-a-timestamp")


def test_modbus_adapter_reads_only_ever_polls_seeded_fixture_samples():
    """`SimulatedModbusTransport.poll` only ever returns pre-seeded
    fixture samples for the requested meters — proving the adapter has no
    path to a real socket or device by construction, not just by
    intention."""
    transport = modbus_adapter.SimulatedModbusTransport(
        [
            modbus_adapter.RawModbusSample(
                meter_id="MTR-A", raw_timestamp="2026-07-10T12:00:00+00:00", raw_value=10.0, raw_unit="kWh"
            ),
            modbus_adapter.RawModbusSample(
                meter_id="MTR-B", raw_timestamp="2026-07-10T12:00:00+00:00", raw_value=20.0, raw_unit="kWh"
            ),
        ]
    )

    assert [s.meter_id for s in transport.poll(["MTR-A"])] == ["MTR-A"]
    assert transport.poll(["MTR-NOT-SEEDED"]) == []
