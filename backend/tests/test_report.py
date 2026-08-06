from __future__ import annotations

from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models import cycle as cycle_store
from app.models import exception_note as exception_note_store
from app.models import exclusion as exclusion_store
from app.models import meter as meter_store
from app.services import exceptions as exceptions_service
from app.services import pdf_export as pdf_export_service
from app.services import report as report_service
from tests.fixtures import june_2026_cycle as fixture


@pytest.fixture(autouse=True)
def _reset_stores():
    meter_store.reset()
    cycle_store.reset()
    exclusion_store.reset()
    exceptions_service.reset()
    exception_note_store.reset()
    report_service.reset()
    yield
    meter_store.reset()
    cycle_store.reset()
    exclusion_store.reset()
    exceptions_service.reset()
    exception_note_store.reset()
    report_service.reset()


def _register_one_spike_exception_with_note() -> str:
    """Registers exactly one spike exception (via the B002 candidate-reading
    path, which is independent of B001's meter.Reading store) for the
    fixture cycle, attaches one note, and returns the exception id."""
    exceptions_service.set_expected_reading_dates(
        fixture.CYCLE_ID, [date(2026, 6, 10), date(2026, 6, 20), date(2026, 6, 28)]
    )
    for reading_date, value in zip([date(2026, 6, 10), date(2026, 6, 20), date(2026, 6, 28)], [50.0, 51.0, 90.0]):
        exceptions_service.register_candidate_reading(
            fixture.CYCLE_ID,
            exceptions_service.CandidateReading(
                meter_id="UTIL-01",
                timestamp=datetime(reading_date.year, reading_date.month, reading_date.day, 12, 0),
                value=value,
                unit="kWh",
            ),
        )
    spike = next(e for e in exceptions_service.detect_exceptions(fixture.CYCLE_ID) if e.kind == "spike")
    exception_note_store.add_note(fixture.CYCLE_ID, spike.id, "CRAC-2 restart caused the spike.")
    return spike.id


def test_report_assembly_matches_fr10_shape():
    """PRD-001-FR10 — report data includes exec summary, daily chart
    series, PUE trend, monthly history w/ cost, and exceptions w/ notes,
    built from B001's PUE and B002's exceptions/notes."""
    fixture.load_meters_and_readings()
    fixture.confirm_fixture_cycle()
    spike_id = _register_one_spike_exception_with_note()

    report = report_service.assemble_report(fixture.CYCLE_ID)

    assert report.cycle_id == fixture.CYCLE_ID
    assert report.exec_summary.pue == pytest.approx(fixture.EXPECTED_PUE_ALL_METERS)
    assert report.exec_summary.utility_kwh == pytest.approx(fixture.EXPECTED_UTILITY_KWH)
    assert report.exec_summary.it_kwh == pytest.approx(fixture.EXPECTED_IT_KWH_ALL_METERS)
    assert "EPA ENERGY STAR" in report.exec_summary.compliance_badge_text

    assert [p.reading_date for p in report.daily_chart_series] == [
        date(2026, 6, 10),
        date(2026, 6, 20),
        date(2026, 6, 28),
    ]
    assert report.daily_chart_series[0].utility_kwh == pytest.approx(40000.0)

    assert len(report.pue_trend) == 1
    assert report.pue_trend[0].cycle_id == fixture.CYCLE_ID
    assert report.pue_trend[0].pue == pytest.approx(fixture.EXPECTED_PUE_ALL_METERS)

    assert len(report.monthly_history) == 1
    assert report.monthly_history[0].utility_kwh == pytest.approx(fixture.EXPECTED_UTILITY_KWH)

    assert len(report.exceptions) == 1
    assert report.exceptions[0].id == spike_id
    assert report.exceptions[0].notes == ["CRAC-2 restart caused the spike."]


def test_report_assembly_is_deterministic_given_same_b001_b002_inputs():
    """PRD-001-FR10 check: report_assembly — calling assemble_report twice
    with unchanged store state returns identical data."""
    fixture.load_meters_and_readings()
    fixture.confirm_fixture_cycle()
    _register_one_spike_exception_with_note()

    first = report_service.assemble_report(fixture.CYCLE_ID)
    second = report_service.assemble_report(fixture.CYCLE_ID)

    assert first == second


def test_report_assembly_reflects_b001_exclusions_in_daily_series_and_summary():
    """PRD-001-FR10 — an excluded meter's readings must not appear in
    either the exec summary totals or the daily chart series, since both
    are derived the same reconciled way B001's PUE calculation is."""
    fixture.load_meters_and_readings()
    fixture.confirm_fixture_cycle()
    fixture.exclude_pdu_c()

    report = report_service.assemble_report(fixture.CYCLE_ID)

    assert report.exec_summary.it_kwh == pytest.approx(fixture.EXPECTED_IT_KWH_EXCLUDING_PDU_C)
    assert report.exec_summary.pue == pytest.approx(fixture.EXPECTED_PUE_EXCLUDING_PDU_C)
    # IT-PDU-C is Equipment type, not Electric, so it was never part of the
    # utility daily series in the first place — utility totals are untouched.
    assert report.daily_chart_series[0].utility_kwh == pytest.approx(40000.0)


def test_report_assembly_trend_covers_multiple_confirmed_cycles_capped_at_six():
    """PRD-001-FR10 — 6-cycle PUE trend / 6-month history draw from an
    explicit, caller-supplied list of confirmed cycle ids (this bead does
    not add cycle enumeration to B001's cycle store), capped at the most
    recent six entries given."""
    fixture.load_meters_and_readings()
    fixture.confirm_fixture_cycle()

    extra_cycle_ids = []
    for month in range(1, 8):
        cycle_id = f"2026-{month:02d}-extra"
        start = date(2026, month, 1)
        end = date(2026, month, 28)
        cycle_store.confirm_cycle(cycle_id, start, end)
        meter_store.register_reading(meter_store.Reading(meter_id="UTIL-01", reading_date=start, kwh=1000.0))
        meter_store.register_reading(meter_store.Reading(meter_id="IT-PDU-A", reading_date=start, kwh=500.0))
        extra_cycle_ids.append(cycle_id)

    trend_ids = extra_cycle_ids + [fixture.CYCLE_ID]  # 8 total, ascending
    report = report_service.assemble_report(fixture.CYCLE_ID, trend_cycle_ids=trend_ids)

    assert len(report.pue_trend) == report_service.MAX_TREND_CYCLES
    assert [p.cycle_id for p in report.pue_trend] == trend_ids[-report_service.MAX_TREND_CYCLES:]
    assert report.pue_trend[-1].cycle_id == fixture.CYCLE_ID


def test_report_assembly_raises_for_unconfirmed_cycle():
    with pytest.raises(report_service.ReportError):
        report_service.assemble_report("no-such-cycle")


def test_placeholder_metrics_wue_and_cue_are_static_and_flagged_non_computed():
    """PRD-001-FR09 check: placeholder_metrics — WUE/CUE never change with
    input data and are explicitly marked computed=False."""
    fixture.load_meters_and_readings()
    fixture.confirm_fixture_cycle()

    report_before = report_service.assemble_report(fixture.CYCLE_ID)
    assert report_before.wue.computed is False
    assert report_before.cue.computed is False
    assert report_before.wue.value == pytest.approx(report_service.PLACEHOLDER_WUE_L_PER_KWH)
    assert report_before.cue.value == pytest.approx(report_service.PLACEHOLDER_CUE_KG_CO2E_PER_KWH)

    # Change the underlying readings entirely (a different exclusion window
    # changes utility/IT totals) — WUE/CUE must not move, because they are
    # never derived from readings at all.
    fixture.exclude_pdu_c()
    report_after = report_service.assemble_report(fixture.CYCLE_ID)
    assert report_after.wue == report_before.wue
    assert report_after.cue == report_before.cue


def test_placeholder_metrics_cost_is_an_estimate_not_a_real_computation():
    """No billing-rate/utility data model exists in this codebase, so cost
    figures must always be flagged estimated=True and must scale with the
    single ops-editable rate setting, not a hidden real calculation."""
    fixture.load_meters_and_readings()
    fixture.confirm_fixture_cycle()

    default_rate = report_service.get_cost_rate_per_kwh()
    report_default = report_service.assemble_report(fixture.CYCLE_ID)
    row = report_default.monthly_history[0]
    assert row.cost.estimated is True
    assert row.cost.rate_per_kwh == pytest.approx(default_rate)
    assert row.cost.amount == pytest.approx(fixture.EXPECTED_UTILITY_KWH * default_rate)

    report_service.set_cost_rate_per_kwh(0.25)
    report_updated = report_service.assemble_report(fixture.CYCLE_ID)
    updated_row = report_updated.monthly_history[0]
    assert updated_row.cost.rate_per_kwh == pytest.approx(0.25)
    assert updated_row.cost.amount == pytest.approx(fixture.EXPECTED_UTILITY_KWH * 0.25)
    assert updated_row.cost.estimated is True

    with pytest.raises(report_service.ReportError):
        report_service.set_cost_rate_per_kwh(0)


def test_report_facility_info_defaults_and_is_ops_editable():
    """No facility/site data model exists anywhere in this codebase — the
    report header follows the same ops-editable-setting pattern already
    used for the cost rate, rather than hardcoding the reference design's
    fixture facility name/address."""
    fixture.load_meters_and_readings()
    fixture.confirm_fixture_cycle()

    default = report_service.get_facility_info()
    assert default.name == "Data Center"
    assert default.address == ""

    report = report_service.assemble_report(fixture.CYCLE_ID)
    assert report.facility == default

    updated = report_service.set_facility_info("Northgate Data Center", "4750 Meridian Parkway, Ashburn, VA")
    assert updated.name == "Northgate Data Center"
    assert updated.address == "4750 Meridian Parkway, Ashburn, VA"

    report_after = report_service.assemble_report(fixture.CYCLE_ID)
    assert report_after.facility == updated

    with pytest.raises(report_service.ReportError):
        report_service.set_facility_info("   ", "somewhere")


def test_exec_summary_narrative_reflects_real_exceptions_and_pue():
    """The narrative is generated only from real fields already on the
    cycle/PUE/exceptions data — no invented facts."""
    fixture.load_meters_and_readings()
    fixture.confirm_fixture_cycle()
    _register_one_spike_exception_with_note()

    report = report_service.assemble_report(fixture.CYCLE_ID)
    narrative = report.exec_summary.narrative
    assert "1 item(s) needed a manual look" in narrative
    assert "a spike" in narrative
    assert f"{report.exec_summary.pue:.2f}" in narrative


def test_exec_summary_narrative_with_no_exceptions():
    fixture.load_meters_and_readings()
    fixture.confirm_fixture_cycle()

    report = report_service.assemble_report(fixture.CYCLE_ID)
    assert "No exceptions were detected for this cycle." in report.exec_summary.narrative


def test_exec_summary_pue_delta_only_present_with_a_prior_cycle_in_trend():
    """A delta vs. the prior cycle is only meaningful once there is a
    prior cycle in the trend — no fabricated comparison for a first cycle."""
    fixture.load_meters_and_readings()
    fixture.confirm_fixture_cycle()

    report_single = report_service.assemble_report(fixture.CYCLE_ID)
    assert report_single.exec_summary.pue_delta_vs_previous is None
    assert report_single.exec_summary.previous_period_label is None

    cycle_store.confirm_cycle("2026-05", date(2026, 5, 1), date(2026, 5, 31))
    meter_store.register_reading(meter_store.Reading(meter_id="UTIL-01", reading_date=date(2026, 5, 15), kwh=1000.0))
    meter_store.register_reading(meter_store.Reading(meter_id="IT-PDU-A", reading_date=date(2026, 5, 15), kwh=500.0))

    report_with_prior = report_service.assemble_report(
        fixture.CYCLE_ID, trend_cycle_ids=["2026-05", fixture.CYCLE_ID]
    )
    expected_delta = report_with_prior.pue_trend[-1].pue - report_with_prior.pue_trend[-2].pue
    assert report_with_prior.exec_summary.pue_delta_vs_previous == pytest.approx(expected_delta)
    assert report_with_prior.exec_summary.previous_period_label == "May"


def test_wue_and_cue_carry_compliance_badges_flagged_as_static_estimates():
    """WUE/CUE compliance is a deterministic threshold check on the static
    placeholder value, not a real per-cycle computation — the badge text
    must say so explicitly."""
    fixture.load_meters_and_readings()
    fixture.confirm_fixture_cycle()

    report = report_service.assemble_report(fixture.CYCLE_ID)

    assert report.wue.compliant is True
    assert "EPA WaterSense" in report.wue.compliance_badge_text
    assert "static estimate" in report.wue.compliance_badge_text.lower()

    assert report.cue.compliant is True
    assert "EEA carbon" in report.cue.compliance_badge_text
    assert "static estimate" in report.cue.compliance_badge_text.lower()


def test_daily_chart_series_interpolates_a_single_missing_day_between_two_real_readings():
    meter_store.register_meter(meter_store.Meter(id="UTIL-01", label="Utility 01", hall="Plant", type="Electric"))
    meter_store.register_meter(meter_store.Meter(id="IT-01", label="IT 01", hall="Hall A", type="Equipment"))
    cycle_store.confirm_cycle("gap-cycle", date(2026, 6, 1), date(2026, 6, 5))
    meter_store.register_reading(meter_store.Reading(meter_id="IT-01", reading_date=date(2026, 6, 2), kwh=100.0))
    meter_store.register_reading(meter_store.Reading(meter_id="UTIL-01", reading_date=date(2026, 6, 1), kwh=400.0))
    meter_store.register_reading(meter_store.Reading(meter_id="UTIL-01", reading_date=date(2026, 6, 3), kwh=460.0))

    report = report_service.assemble_report("gap-cycle")

    by_date = {point.reading_date: point for point in report.daily_chart_series}
    assert by_date[date(2026, 6, 1)].interpolated is False
    assert by_date[date(2026, 6, 3)].interpolated is False
    gap_point = by_date[date(2026, 6, 2)]
    assert gap_point.interpolated is True
    assert gap_point.utility_kwh == pytest.approx(430.0)


def test_daily_chart_series_does_not_interpolate_across_a_multi_day_gap():
    """A multi-day gap has no single pair of adjacent real readings to
    anchor an interpolation to — leave it out rather than guess across it."""
    meter_store.register_meter(meter_store.Meter(id="UTIL-01", label="Utility 01", hall="Plant", type="Electric"))
    meter_store.register_meter(meter_store.Meter(id="IT-01", label="IT 01", hall="Hall A", type="Equipment"))
    cycle_store.confirm_cycle("wide-gap-cycle", date(2026, 6, 1), date(2026, 6, 10))
    meter_store.register_reading(meter_store.Reading(meter_id="IT-01", reading_date=date(2026, 6, 1), kwh=100.0))
    meter_store.register_reading(meter_store.Reading(meter_id="UTIL-01", reading_date=date(2026, 6, 1), kwh=400.0))
    meter_store.register_reading(meter_store.Reading(meter_id="UTIL-01", reading_date=date(2026, 6, 5), kwh=460.0))

    report = report_service.assemble_report("wide-gap-cycle")

    dates = [point.reading_date for point in report.daily_chart_series]
    assert dates == [date(2026, 6, 1), date(2026, 6, 5)]
    assert all(not point.interpolated for point in report.daily_chart_series)


def test_daily_chart_spike_highlight_only_applies_to_a_known_utility_meter():
    """B002's exception detection runs on its own candidate-reading input,
    a separate meter_id namespace from B001's meter_store (see report.py's
    module docstring) — a spike tied to a meter_id that isn't actually a
    registered Electric meter must not highlight any chart day, even if
    its date coincides with a real reading."""
    fixture.load_meters_and_readings()
    fixture.confirm_fixture_cycle()

    exceptions_service.set_expected_reading_dates(
        fixture.CYCLE_ID, [date(2026, 6, 10), date(2026, 6, 20), date(2026, 6, 28)]
    )
    for reading_date, value in zip([date(2026, 6, 10), date(2026, 6, 20), date(2026, 6, 28)], [50.0, 51.0, 90.0]):
        exceptions_service.register_candidate_reading(
            fixture.CYCLE_ID,
            exceptions_service.CandidateReading(
                meter_id="GHOST-METER-NOT-IN-INVENTORY",
                timestamp=datetime(reading_date.year, reading_date.month, reading_date.day, 12, 0),
                value=value,
                unit="kWh",
            ),
        )

    report = report_service.assemble_report(fixture.CYCLE_ID)

    assert any(exc.kind == "spike" for exc in report.exceptions)
    assert all(not point.flagged_spike for point in report.daily_chart_series)


def test_daily_chart_spike_highlight_applies_when_exception_meter_is_a_real_utility_meter():
    fixture.load_meters_and_readings()
    fixture.confirm_fixture_cycle()
    spike_id = _register_one_spike_exception_with_note()  # meter_id="UTIL-01", a real Electric meter

    report = report_service.assemble_report(fixture.CYCLE_ID)

    spike_exception = next(exc for exc in report.exceptions if exc.id == spike_id)
    flagged_dates = {point.reading_date for point in report.daily_chart_series if point.flagged_spike}
    assert spike_exception.reading_date in flagged_dates


def test_pdf_export_produces_a_pdf_for_the_assembled_report():
    fixture.load_meters_and_readings()
    fixture.confirm_fixture_cycle()
    _register_one_spike_exception_with_note()

    report = report_service.assemble_report(fixture.CYCLE_ID)
    pdf_bytes = pdf_export_service.export_report_pdf(report)

    assert pdf_bytes.startswith(b"%PDF")
    assert pdf_bytes.rstrip().endswith(b"%%EOF")


def test_pdf_export_handles_a_cycle_with_no_daily_readings_and_no_exceptions():
    """No fabricated chart data — a cycle with a real PUE but no daily
    utility readings (all excluded, or none registered) must still export
    a valid PDF instead of crashing the chart renderer on empty data."""
    meter_store.register_meter(meter_store.Meter(id="UTIL-X", label="Utility X", hall="Hall X", type="Electric"))
    meter_store.register_meter(meter_store.Meter(id="IT-X", label="IT X", hall="Hall X", type="Equipment"))
    cycle_store.confirm_cycle("empty-cycle", date(2026, 1, 1), date(2026, 1, 31))
    meter_store.register_reading(meter_store.Reading(meter_id="IT-X", reading_date=date(2026, 1, 15), kwh=100.0))
    exclusion_store.add_exclusion(
        exclusion_store.MeterExclusion(
            cycle_id="empty-cycle",
            meter_id="UTIL-X",
            start_date=date(2026, 1, 1),
            end_date=date(2026, 1, 31),
            reason="no utility data available",
        )
    )
    meter_store.register_reading(meter_store.Reading(meter_id="UTIL-X", reading_date=date(2026, 1, 15), kwh=50.0))

    report = report_service.assemble_report("empty-cycle")
    assert report.daily_chart_series == []
    assert report.exceptions == []

    pdf_bytes = pdf_export_service.export_report_pdf(report)
    assert pdf_bytes.startswith(b"%PDF")


def test_report_and_pdf_endpoints_return_the_assembled_shape():
    """Route-level coverage for the additive endpoints in routes.py."""
    fixture.load_meters_and_readings()
    fixture.confirm_fixture_cycle()
    _register_one_spike_exception_with_note()
    client = TestClient(app)

    r = client.get(f"/cycles/{fixture.CYCLE_ID}/report")
    assert r.status_code == 200
    body = r.json()
    assert body["cycle_id"] == fixture.CYCLE_ID
    assert body["exec_summary"]["pue"] == pytest.approx(fixture.EXPECTED_PUE_ALL_METERS)
    assert body["exec_summary"]["narrative"]
    assert body["wue"]["computed"] is False
    assert body["wue"]["compliance_badge_text"]
    assert body["facility"]["name"] == "Data Center"
    assert len(body["exceptions"]) == 1

    r_pdf = client.get(f"/cycles/{fixture.CYCLE_ID}/report/pdf")
    assert r_pdf.status_code == 200
    assert r_pdf.headers["content-type"] == "application/pdf"
    assert r_pdf.content.startswith(b"%PDF")

    r_unknown = client.get("/cycles/no-such-cycle/report")
    assert r_unknown.status_code == 400

    r_rate = client.put("/settings/cost-rate", json={"rate_per_kwh": 0.30})
    assert r_rate.status_code == 200
    assert r_rate.json() == {"rate_per_kwh": 0.30}
    assert client.get("/settings/cost-rate").json() == {"rate_per_kwh": 0.30}

    r_facility = client.put(
        "/settings/facility", json={"name": "Northgate Data Center", "address": "4750 Meridian Parkway, Ashburn, VA"}
    )
    assert r_facility.status_code == 200
    assert r_facility.json() == {"name": "Northgate Data Center", "address": "4750 Meridian Parkway, Ashburn, VA"}
    assert client.get("/settings/facility").json() == {
        "name": "Northgate Data Center", "address": "4750 Meridian Parkway, Ashburn, VA"
    }
