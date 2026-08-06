from __future__ import annotations

from datetime import date

import pytest

from app.models import cycle as cycle_store
from app.models import exclusion as exclusion_store
from app.models import meter as meter_store
from app.services import pue as pue_service
from tests.fixtures import june_2026_cycle as fixture


@pytest.fixture(autouse=True)
def _reset_stores():
    meter_store.reset()
    cycle_store.reset()
    exclusion_store.reset()
    yield
    meter_store.reset()
    cycle_store.reset()
    exclusion_store.reset()


def test_cycle_confirmation_locks_the_period():
    """PRD-001-FR01"""
    cycle = fixture.confirm_fixture_cycle()
    assert cycle.locked is True
    assert cycle.start_date == fixture.CYCLE_START
    assert cycle.end_date == fixture.CYCLE_END

    with pytest.raises(cycle_store.CycleError):
        cycle_store.confirm_cycle(fixture.CYCLE_ID, fixture.CYCLE_START, fixture.CYCLE_END)


def test_inventory_returns_hall_to_meter_shape():
    """PRD-001-FR02"""
    fixture.load_meters_and_readings()
    grouped = meter_store.list_meters_by_hall()

    assert set(grouped.keys()) == {"Utility & Plant", "Data Hall A", "Data Hall B"}
    hall_a_ids = {meter.id for meter in grouped["Data Hall A"]}
    assert hall_a_ids == {"IT-PDU-A", "IT-PDU-B"}


def test_exclusion_omits_readings_from_reconciliation():
    """PRD-001-FR03"""
    fixture.load_meters_and_readings()
    fixture.confirm_fixture_cycle()
    fixture.exclude_pdu_c()

    result = pue_service.calculate_pue(fixture.CYCLE_ID)

    assert result.it_kwh == pytest.approx(fixture.EXPECTED_IT_KWH_EXCLUDING_PDU_C)
    assert result.pue == pytest.approx(fixture.EXPECTED_PUE_EXCLUDING_PDU_C)


def test_partial_range_exclusion_only_omits_readings_inside_the_window():
    """PRD-001-FR03 — a meter excluded for part of the cycle still counts its
    readings outside that window; excluding a meter is not the same as
    excluding the whole meter for the whole cycle."""
    fixture.load_meters_and_readings()
    fixture.confirm_fixture_cycle()
    exclusion_store.add_exclusion(
        exclusion_store.MeterExclusion(
            cycle_id=fixture.CYCLE_ID,
            meter_id="IT-PDU-C",
            start_date=date(2026, 6, 1),
            end_date=date(2026, 6, 15),
            reason="partial calibration window",
        )
    )

    result = pue_service.calculate_pue(fixture.CYCLE_ID)

    # Only the 2026-06-10 IT-PDU-C reading (9000.0) falls inside the excluded
    # window; the 06-20 and 06-28 readings for the same meter must still count.
    expected_it_kwh = fixture.EXPECTED_IT_KWH_ALL_METERS - 9000.0
    assert result.it_kwh == pytest.approx(expected_it_kwh)
    assert result.utility_kwh == pytest.approx(fixture.EXPECTED_UTILITY_KWH)


def test_pue_matches_hand_computed_value():
    """PRD-001-FR04"""
    fixture.load_meters_and_readings()
    fixture.confirm_fixture_cycle()

    result = pue_service.calculate_pue(fixture.CYCLE_ID)

    assert result.utility_kwh == pytest.approx(fixture.EXPECTED_UTILITY_KWH)
    assert result.it_kwh == pytest.approx(fixture.EXPECTED_IT_KWH_ALL_METERS)
    assert result.pue == pytest.approx(fixture.EXPECTED_PUE_ALL_METERS)


def test_pue_calculation_determinism():
    """PRD-001-NFR02"""
    fixture.load_meters_and_readings()
    fixture.confirm_fixture_cycle()

    first = pue_service.calculate_pue(fixture.CYCLE_ID)
    second = pue_service.calculate_pue(fixture.CYCLE_ID)

    assert first.pue == second.pue
    assert first.utility_kwh == second.utility_kwh
    assert first.it_kwh == second.it_kwh
