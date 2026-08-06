from __future__ import annotations

from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models import cycle as cycle_store
from app.models import exception_note as exception_note_store
from app.services import exceptions as exceptions_service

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


def _confirm_cycle(
    cycle_id: str = CYCLE_ID,
    start: date = CYCLE_START,
    end: date = CYCLE_END,
    expected_dates: list[date] = EXPECTED_DATES,
) -> None:
    cycle_store.confirm_cycle(cycle_id, start, end)
    exceptions_service.set_expected_reading_dates(cycle_id, expected_dates)


def _register(meter_id: str, reading_date: date, value: float, unit: str = "kWh", cycle_id: str = CYCLE_ID) -> None:
    exceptions_service.register_candidate_reading(
        cycle_id,
        exceptions_service.CandidateReading(
            meter_id=meter_id,
            timestamp=datetime(reading_date.year, reading_date.month, reading_date.day, 12, 0),
            value=value,
            unit=unit,
        ),
    )


def test_missing_reading_is_flagged_as_exception():
    """PRD-001-FR07"""
    _confirm_cycle()
    # MTR-1 reports on all three expected dates.
    for d, v in zip(EXPECTED_DATES, [100.0, 102.0, 98.0]):
        _register("MTR-1", d, v)
    # MTR-2 is missing its 07-28 reading.
    _register("MTR-2", EXPECTED_DATES[0], 200.0)
    _register("MTR-2", EXPECTED_DATES[1], 204.0)

    found = exceptions_service.detect_exceptions(CYCLE_ID)

    missing = [e for e in found if e.kind == "missing"]
    assert len(missing) == 1
    assert missing[0].meter_id == "MTR-2"
    assert missing[0].reading_date == EXPECTED_DATES[2]
    assert missing[0].cycle_id == CYCLE_ID
    # The fully-reported meter must not be flagged.
    assert all(e.meter_id != "MTR-1" for e in found)


def test_missing_reading_is_flagged_for_a_completely_silent_meter():
    """PRD-001-FR07 — a meter that never registers a single reading all
    cycle must still be flagged (on every expected date), not silently
    skipped because it has no candidate readings to key off of."""
    _confirm_cycle()
    exceptions_service.set_expected_meters(CYCLE_ID, ["MTR-1", "MTR-SILENT"])
    for d, v in zip(EXPECTED_DATES, [100.0, 102.0, 98.0]):
        _register("MTR-1", d, v)
    # MTR-SILENT registers nothing at all.

    found = exceptions_service.detect_exceptions(CYCLE_ID)

    missing_for_silent = {e.reading_date for e in found if e.meter_id == "MTR-SILENT" and e.kind == "missing"}
    assert missing_for_silent == set(EXPECTED_DATES)
    assert all(e.meter_id != "MTR-1" for e in found)


def test_spike_reading_is_flagged_as_exception():
    """PRD-001-FR07"""
    _confirm_cycle()
    for d, v in zip(EXPECTED_DATES, [50.0, 51.0, 90.0]):
        _register("MTR-3", d, v)

    found = exceptions_service.detect_exceptions(CYCLE_ID)

    spikes = [e for e in found if e.kind == "spike"]
    assert len(spikes) == 1
    assert spikes[0].meter_id == "MTR-3"
    assert spikes[0].reading_date == EXPECTED_DATES[2]


def test_spike_threshold_is_editable_by_an_ops_engineer_without_retroactively_changing_past_cycles():
    """PRD-001-FR07 — the spike threshold is a runtime setting, not a
    hardcoded constant, but tightening/loosening it must not reclassify a
    cycle whose exceptions have already been computed (e.g. reviewed and
    noted in a prior month). A cycle's threshold is pinned the first time
    detect_exceptions runs for it; only cycles evaluated for the first
    time after a change pick up the new default."""
    old_cycle_id = "2026-05"
    new_cycle_id = "2026-06"
    old_dates = [date(2026, 5, 10), date(2026, 5, 20), date(2026, 5, 28)]
    new_dates = [date(2026, 6, 10), date(2026, 6, 20), date(2026, 6, 28)]
    _confirm_cycle(old_cycle_id, date(2026, 5, 1), date(2026, 5, 31), old_dates)
    for d, v in zip(old_dates, [100.0, 101.0, 125.0]):
        _register("MTR-5", d, v, cycle_id=old_cycle_id)

    # 125 vs. average of [100, 101] = 100.5 is a ~24.4% deviation: below
    # the default 38% threshold, so no spike yet — and this first look
    # pins the old cycle's threshold at 38%.
    assert exceptions_service.get_spike_threshold_percent() == pytest.approx(38.0)
    found_before = exceptions_service.detect_exceptions(old_cycle_id)
    assert not [e for e in found_before if e.kind == "spike"]

    # An ops engineer tightens the default while starting a new cycle's review.
    exceptions_service.set_spike_threshold_percent(20.0)

    # The already-reviewed old cycle must stay pinned at 38% — no new spike appears.
    found_after = exceptions_service.detect_exceptions(old_cycle_id)
    assert not [e for e in found_after if e.kind == "spike"]

    # A cycle evaluated for the first time after the change picks up the new default.
    _confirm_cycle(new_cycle_id, date(2026, 6, 1), date(2026, 6, 30), new_dates)
    for d, v in zip(new_dates, [100.0, 101.0, 125.0]):
        _register("MTR-5", d, v, cycle_id=new_cycle_id)
    found_new_cycle = exceptions_service.detect_exceptions(new_cycle_id)
    spikes = [e for e in found_new_cycle if e.kind == "spike"]
    assert len(spikes) == 1
    assert spikes[0].meter_id == "MTR-5"

    with pytest.raises(exceptions_service.ExceptionServiceError):
        exceptions_service.set_spike_threshold_percent(0)


def test_unit_mismatch_is_flagged_as_exception():
    """PRD-001-FR07"""
    _confirm_cycle()
    _register("MTR-4", EXPECTED_DATES[0], 30.0, unit="kWh")
    _register("MTR-4", EXPECTED_DATES[1], 30.0, unit="MWh")
    _register("MTR-4", EXPECTED_DATES[2], 31.0, unit="kWh")

    found = exceptions_service.detect_exceptions(CYCLE_ID)

    mismatches = [e for e in found if e.kind == "mismatch"]
    assert len(mismatches) == 1
    assert mismatches[0].meter_id == "MTR-4"
    assert mismatches[0].reading_date == EXPECTED_DATES[1]
    assert "unit" in mismatches[0].detail


def test_timestamp_mismatch_is_flagged_as_exception():
    """PRD-001-FR07"""
    _confirm_cycle()
    _register("MTR-6", EXPECTED_DATES[0], 40.0)
    exceptions_service.register_candidate_reading(
        CYCLE_ID,
        exceptions_service.CandidateReading(
            meter_id="MTR-6",
            timestamp=datetime(2026, 8, 15, 9, 0),  # outside the confirmed cycle window
            value=41.0,
            unit="kWh",
        ),
    )

    found = exceptions_service.detect_exceptions(CYCLE_ID)

    mismatches = [e for e in found if e.kind == "mismatch"]
    assert len(mismatches) == 1
    assert mismatches[0].meter_id == "MTR-6"
    assert "timestamp" in mismatches[0].detail


def test_exception_note_create_and_retrieve_tied_to_cycle_and_exception():
    """PRD-001-FR07/FR08 — a fixture with exactly one missing, one spike,
    and one mismatch is flagged (and nothing else, i.e. a clean meter is
    not flagged), and a note per exception is stored/retrievable tied to
    the correct cycle."""
    _confirm_cycle()
    # Clean meter: consistent values, all dates present, correct unit.
    for d, v in zip(EXPECTED_DATES, [100.0, 102.0, 98.0]):
        _register("MTR-CLEAN", d, v)
    # Missing.
    _register("MTR-MISSING", EXPECTED_DATES[0], 200.0)
    _register("MTR-MISSING", EXPECTED_DATES[1], 204.0)
    # Spike.
    for d, v in zip(EXPECTED_DATES, [50.0, 51.0, 90.0]):
        _register("MTR-SPIKE", d, v)
    # Mismatch (unit).
    _register("MTR-MISMATCH", EXPECTED_DATES[0], 30.0, unit="kWh")
    _register("MTR-MISMATCH", EXPECTED_DATES[1], 30.0, unit="MWh")
    _register("MTR-MISMATCH", EXPECTED_DATES[2], 31.0, unit="kWh")

    found = exceptions_service.detect_exceptions(CYCLE_ID)

    assert len(found) == 3
    kinds = {e.kind for e in found}
    assert kinds == {"missing", "spike", "mismatch"}
    assert all(e.meter_id != "MTR-CLEAN" for e in found)

    spike_exception = next(e for e in found if e.kind == "spike")
    note = exception_note_store.add_note(CYCLE_ID, spike_exception.id, "CRAC-2 restart caused the spike.")

    assert note.cycle_id == CYCLE_ID
    assert note.exception_id == spike_exception.id

    retrieved = exception_note_store.notes_for_exception(CYCLE_ID, spike_exception.id)
    assert [n.note for n in retrieved] == ["CRAC-2 restart caused the spike."]

    # Not tied to an unrelated cycle.
    assert exception_note_store.notes_for_exception("some-other-cycle", spike_exception.id) == []

    with pytest.raises(exception_note_store.ExceptionNoteError):
        exception_note_store.add_note(CYCLE_ID, spike_exception.id, "   ")


def test_exception_note_get_endpoint_404s_for_unknown_cycle_or_exception():
    """PRD-001-FR08, via the real HTTP layer — GET .../notes must
    distinguish 'this exception doesn't exist' (404) from 'it exists but
    has no notes yet' (200 []), matching the validation POST .../notes
    already does on the same resource."""
    client = TestClient(app)
    _confirm_cycle()
    for d, v in zip(EXPECTED_DATES, [50.0, 51.0, 90.0]):
        _register("MTR-3", d, v)
    real_exception_id = next(e.id for e in exceptions_service.detect_exceptions(CYCLE_ID) if e.kind == "spike")

    r = client.get(f"/cycles/{CYCLE_ID}/exceptions/not-a-real-id/notes")
    assert r.status_code == 404

    # An unknown cycle is a 400 here, matching every other cycle-scoped
    # endpoint in this file (get_pue, list_exceptions): unconfirmed cycles
    # are a bad request, not a missing resource.
    r = client.get(f"/cycles/unknown-cycle/exceptions/{real_exception_id}/notes")
    assert r.status_code == 400

    r = client.get(f"/cycles/{CYCLE_ID}/exceptions/{real_exception_id}/notes")
    assert r.status_code == 200
    assert r.json() == []

    client.post(f"/cycles/{CYCLE_ID}/exceptions/{real_exception_id}/notes", json={"note": "CRAC-2 restart."})
    r = client.get(f"/cycles/{CYCLE_ID}/exceptions/{real_exception_id}/notes")
    assert r.status_code == 200
    assert r.json() == [{"cycle_id": CYCLE_ID, "exception_id": real_exception_id, "note": "CRAC-2 restart."}]
