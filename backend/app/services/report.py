"""Report data assembly for a confirmed billing cycle.

PRD-001-FR10: assembles report data (exec summary, daily chart series,
6-cycle PUE trend, 6-month history incl. cost, exception list w/ notes,
compliance badge text) from B001 (cycle/PUE) and B002 (exceptions/notes)
outputs.

PRD-001-FR09: WUE and CUE are static/placeholder values, clearly flagged
as non-computed — this module never calculates them.

Cost is not a real computed value either: no billing-rate/utility data
model exists anywhere in this codebase yet. Rather than inventing a
number and presenting it as authoritative, cost is derived from a single
ops-editable rate setting (get_cost_rate_per_kwh / set_cost_rate_per_kwh,
same pattern as app.services.exceptions's spike threshold) and every cost
figure this module produces carries estimated=True. A future bead that
adds real per-facility utility-rate lookup only needs to change what
get_cost_rate_per_kwh returns — report assembly, the PDF export, and
their tests are unaffected because they only ever call that one function.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Sequence

from app.models import cycle as cycle_store
from app.models import exclusion as exclusion_store
from app.models import exception_note as exception_note_store
from app.models import meter as meter_store
from app.services import exceptions as exceptions_service
from app.services import pue as pue_service

# PRD-001-FR09: static placeholder values, not computed from any reading.
PLACEHOLDER_WUE_L_PER_KWH = 1.18
PLACEHOLDER_CUE_KG_CO2E_PER_KWH = 0.361

# Same convention already used by the existing frontend mock
# (frontend/lib/data.ts SCORE_CARDS) — informal reference, not authority.
EPA_ENERGY_STAR_PUE_THRESHOLD = 1.50
EPA_WATERSENSE_WUE_THRESHOLD_L_PER_KWH = 1.90
EEA_CUE_THRESHOLD_KG_CO2E_PER_KWH = 0.50

_DEFAULT_COST_RATE_PER_KWH = 0.17

_cost_rate_per_kwh = _DEFAULT_COST_RATE_PER_KWH

# No facility/site data model exists anywhere in this codebase (single
# implicit facility, per PRD-001's no-multi-tenant v1 scope). Rather than
# hardcoding the frontend prototype's fixture facility name/address into a
# real report, this follows the same ops-editable-setting pattern as the
# cost rate above.
_DEFAULT_FACILITY_NAME = "Data Center"
_DEFAULT_FACILITY_ADDRESS = ""

_facility_name = _DEFAULT_FACILITY_NAME
_facility_address = _DEFAULT_FACILITY_ADDRESS

MAX_TREND_CYCLES = 6

_EXCEPTION_KIND_LABELS = {
    "missing": "a missing reading",
    "spike": "a spike",
    "mismatch": "a timestamp/unit mismatch",
}


class ReportError(ValueError):
    """Raised when report data cannot be assembled for a cycle."""


@dataclass(frozen=True)
class PlaceholderMetric:
    """A static, non-computed metric value shown for report display."""

    value: float
    unit: str
    computed: bool = False
    compliant: bool = True
    compliance_badge_text: str = ""


@dataclass(frozen=True)
class CostEstimate:
    """A cost figure derived from an ops-editable rate, not a real billed amount."""

    amount: float
    rate_per_kwh: float
    estimated: bool = True


@dataclass(frozen=True)
class FacilityInfo:
    """Ops-editable site identity shown on the report header, not tied to
    any real facility/site data model (there isn't one — see the module
    docstring)."""

    name: str
    address: str


@dataclass(frozen=True)
class ExecSummary:
    cycle_id: str
    start_date: date
    end_date: date
    pue: float
    utility_kwh: float
    it_kwh: float
    compliance_badge_text: str
    narrative: str
    compliant: bool = True
    pue_delta_vs_previous: float | None = None
    previous_period_label: str | None = None


@dataclass(frozen=True)
class DailyChartPoint:
    reading_date: date
    utility_kwh: float
    interpolated: bool = False
    flagged_spike: bool = False


@dataclass(frozen=True)
class PUETrendPoint:
    cycle_id: str
    start_date: date
    end_date: date
    pue: float


@dataclass(frozen=True)
class MonthlyHistoryRow:
    cycle_id: str
    start_date: date
    end_date: date
    utility_kwh: float
    pue: float
    cost: CostEstimate


@dataclass(frozen=True)
class ExceptionWithNotes:
    id: str
    meter_id: str
    reading_date: date
    kind: str
    detail: str
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ReportData:
    cycle_id: str
    facility: FacilityInfo
    exec_summary: ExecSummary
    daily_chart_series: list[DailyChartPoint]
    pue_trend: list[PUETrendPoint]
    monthly_history: list[MonthlyHistoryRow]
    exceptions: list[ExceptionWithNotes]
    wue: PlaceholderMetric
    cue: PlaceholderMetric


def get_cost_rate_per_kwh() -> float:
    return _cost_rate_per_kwh


def set_cost_rate_per_kwh(value: float) -> float:
    if value <= 0:
        raise ReportError("cost rate per kWh must be positive")
    global _cost_rate_per_kwh
    _cost_rate_per_kwh = value
    return _cost_rate_per_kwh


def get_facility_info() -> FacilityInfo:
    return FacilityInfo(name=_facility_name, address=_facility_address)


def set_facility_info(name: str, address: str) -> FacilityInfo:
    if not name.strip():
        raise ReportError("facility name must not be empty")
    global _facility_name, _facility_address
    _facility_name = name
    _facility_address = address
    return FacilityInfo(name=_facility_name, address=_facility_address)


def _compliance_badge_text(pue: float) -> str:
    if pue <= EPA_ENERGY_STAR_PUE_THRESHOLD:
        return f"Meets EPA ENERGY STAR benchmark (≤ {EPA_ENERGY_STAR_PUE_THRESHOLD:.2f})"
    return f"Does not meet EPA ENERGY STAR benchmark (≤ {EPA_ENERGY_STAR_PUE_THRESHOLD:.2f})"


def _wue_compliance_badge_text(value: float) -> str:
    threshold = EPA_WATERSENSE_WUE_THRESHOLD_L_PER_KWH
    verb = "Meets" if value <= threshold else "Does not meet"
    return f"{verb} EPA WaterSense benchmark (≤ {threshold:.2f} L/kWh) — static estimate, not computed"


def _cue_compliance_badge_text(value: float) -> str:
    threshold = EEA_CUE_THRESHOLD_KG_CO2E_PER_KWH
    verb = "Within" if value <= threshold else "Exceeds"
    return f"{verb} EEA carbon intensity guidance (≤ {threshold:.2f} kgCO2e/kWh) — static estimate, not computed"


def _narrative(cycle, pue_result, pue_delta: float | None, exceptions_with_notes: list["ExceptionWithNotes"]) -> str:
    """Exec-summary narrative, PRD-001-FR10. Built only from real fields
    already on the cycle/PUE/exceptions data — no invented facts beyond
    what those sources already carry."""
    period_label = cycle.start_date.strftime("%B %Y")

    if exceptions_with_notes:
        kind_phrases = [_EXCEPTION_KIND_LABELS.get(exc.kind, exc.kind) for exc in exceptions_with_notes]
        exceptions_clause = (
            f"{len(exceptions_with_notes)} item(s) needed a manual look — "
            f"{', '.join(kind_phrases)} — all noted below."
        )
    else:
        exceptions_clause = "No exceptions were detected for this cycle."

    if pue_delta is None:
        pue_clause = f"PUE was {pue_result.pue:.2f}."
    elif pue_delta < 0:
        pue_clause = f"PUE improved to {pue_result.pue:.2f}, down {abs(pue_delta):.2f} from the prior cycle."
    elif pue_delta > 0:
        pue_clause = f"PUE rose to {pue_result.pue:.2f}, up {pue_delta:.2f} from the prior cycle."
    else:
        pue_clause = f"PUE held steady at {pue_result.pue:.2f}."

    return f"{period_label} closed with utility data reconciled against equipment logs. {exceptions_clause} {pue_clause}"


def _utility_meter_ids() -> set[str]:
    """Electric-type meter ids currently in B001's inventory — the only
    meter identities that actually contribute to the daily utility total
    this chart renders."""
    return {meter.id for meter in meter_store.list_meters() if meter.type == pue_service.UTILITY_TYPE}


def _spike_dates_on_utility_meters(exceptions: list["ExceptionWithNotes"]) -> set[date]:
    """B002's exception detection runs on its own candidate-reading input
    (a separate meter_id namespace from B001's meter_store — see this
    module's docstring), so a "spike" exception's meter_id is not
    guaranteed to refer to a meter that actually contributes to this
    chart's utility total. Restricting to meter ids B001 actually knows as
    Electric avoids highlighting a day as a utility spike based on an
    unrelated meter that merely happens to share a calendar date."""
    utility_meter_ids = _utility_meter_ids()
    return {
        exc.reading_date
        for exc in exceptions
        if exc.kind == "spike" and exc.meter_id in utility_meter_ids
    }


def _reconciled_daily_utility_kwh(cycle, spike_dates: set[date] | None = None) -> list[DailyChartPoint]:
    """Utility (Electric-type) kWh per reading date, reconciled the same
    way as pue_service._reconciled_total: exclusions applied, only dates
    inside the confirmed cycle window.

    Real recorded dates are never altered. The one exception: a single
    missing day bounded on both sides by a real recorded reading is
    linearly interpolated (midpoint of the two neighbors) and flagged
    interpolated=True — never left silently blank, never guessed across a
    wider gap. Multi-day gaps and boundary days (no reading on one side)
    are left out entirely rather than extrapolated, since there is nothing
    to anchor an interpolation to.
    """
    spike_dates = spike_dates or set()
    totals_by_date: dict[date, float] = {}
    for meter in meter_store.list_meters():
        if meter.type != pue_service.UTILITY_TYPE:
            continue
        for reading in meter_store.readings_for_meter(meter.id):
            if not (cycle.start_date <= reading.reading_date <= cycle.end_date):
                continue
            if exclusion_store.is_excluded(cycle.id, meter.id, reading.reading_date):
                continue
            totals_by_date[reading.reading_date] = totals_by_date.get(reading.reading_date, 0.0) + reading.kwh

    one_day = timedelta(days=1)
    interpolated_by_date: dict[date, float] = {}
    current = cycle.start_date + one_day
    while current < cycle.end_date:
        if current not in totals_by_date:
            before, after = current - one_day, current + one_day
            if before in totals_by_date and after in totals_by_date:
                interpolated_by_date[current] = (totals_by_date[before] + totals_by_date[after]) / 2
        current += one_day

    points = [
        DailyChartPoint(
            reading_date=reading_date,
            utility_kwh=totals_by_date[reading_date],
            flagged_spike=reading_date in spike_dates,
        )
        for reading_date in totals_by_date
    ] + [
        DailyChartPoint(
            reading_date=reading_date,
            utility_kwh=value,
            interpolated=True,
            flagged_spike=reading_date in spike_dates,
        )
        for reading_date, value in interpolated_by_date.items()
    ]
    return sorted(points, key=lambda point: point.reading_date)


def _cycle_summary(cycle_id: str) -> tuple[cycle_store.BillingCycle, pue_service.PUEResult]:
    cycle = cycle_store.get_cycle(cycle_id)
    if cycle is None:
        raise ReportError(f"unknown or unconfirmed cycle: {cycle_id}")
    try:
        pue_result = pue_service.calculate_pue(cycle_id)
    except pue_service.PUEError as exc:
        raise ReportError(f"cannot compute PUE for cycle {cycle_id}: {exc}") from exc
    return cycle, pue_result


def _cost_for(utility_kwh: float) -> CostEstimate:
    rate = get_cost_rate_per_kwh()
    return CostEstimate(amount=utility_kwh * rate, rate_per_kwh=rate, estimated=True)


def assemble_report(cycle_id: str, trend_cycle_ids: Sequence[str] | None = None) -> ReportData:
    """Assemble PRD-001-FR10 report data for a confirmed cycle.

    trend_cycle_ids: an explicit, chronologically ascending list of cycle
    ids to show in the PUE trend / monthly history sections (e.g. the last
    six confirmed cycles). Defaults to just [cycle_id] when omitted, since
    this bead does not add a "list all cycles" capability to B001's cycle
    store. Only the most recent MAX_TREND_CYCLES entries are kept.
    """
    cycle, pue_result = _cycle_summary(cycle_id)

    found_exceptions = exceptions_service.detect_exceptions(cycle_id)
    daily_chart_series = _reconciled_daily_utility_kwh(cycle, _spike_dates_on_utility_meters(found_exceptions))

    trend_ids = list(trend_cycle_ids) if trend_cycle_ids is not None else [cycle_id]
    trend_ids = trend_ids[-MAX_TREND_CYCLES:]

    pue_trend: list[PUETrendPoint] = []
    monthly_history: list[MonthlyHistoryRow] = []
    for trend_cycle_id in trend_ids:
        trend_cycle, trend_pue = _cycle_summary(trend_cycle_id)
        pue_trend.append(
            PUETrendPoint(
                cycle_id=trend_cycle.id,
                start_date=trend_cycle.start_date,
                end_date=trend_cycle.end_date,
                pue=trend_pue.pue,
            )
        )
        monthly_history.append(
            MonthlyHistoryRow(
                cycle_id=trend_cycle.id,
                start_date=trend_cycle.start_date,
                end_date=trend_cycle.end_date,
                utility_kwh=trend_pue.utility_kwh,
                pue=trend_pue.pue,
                cost=_cost_for(trend_pue.utility_kwh),
            )
        )

    # The trend list's last entry is the cycle being reported on (see this
    # function's docstring / the caller contract already exercised by
    # test_report_assembly_trend_covers_multiple_confirmed_cycles_capped_at_six).
    # A delta is only meaningful once there's a prior cycle to compare against.
    pue_delta: float | None = None
    previous_period_label: str | None = None
    if len(pue_trend) >= 2:
        pue_delta = pue_trend[-1].pue - pue_trend[-2].pue
        previous_period_label = pue_trend[-2].end_date.strftime("%b")

    notes_by_exception: dict[str, list[str]] = {}
    for note in exception_note_store.notes_for_cycle(cycle_id):
        notes_by_exception.setdefault(note.exception_id, []).append(note.note)

    exceptions_with_notes = [
        ExceptionWithNotes(
            id=exc.id,
            meter_id=exc.meter_id,
            reading_date=exc.reading_date,
            kind=exc.kind,
            detail=exc.detail,
            notes=notes_by_exception.get(exc.id, []),
        )
        for exc in found_exceptions
    ]

    exec_summary = ExecSummary(
        cycle_id=cycle.id,
        start_date=cycle.start_date,
        end_date=cycle.end_date,
        pue=pue_result.pue,
        utility_kwh=pue_result.utility_kwh,
        it_kwh=pue_result.it_kwh,
        compliance_badge_text=_compliance_badge_text(pue_result.pue),
        narrative=_narrative(cycle, pue_result, pue_delta, exceptions_with_notes),
        compliant=pue_result.pue <= EPA_ENERGY_STAR_PUE_THRESHOLD,
        pue_delta_vs_previous=pue_delta,
        previous_period_label=previous_period_label,
    )

    return ReportData(
        cycle_id=cycle.id,
        facility=get_facility_info(),
        exec_summary=exec_summary,
        daily_chart_series=daily_chart_series,
        pue_trend=pue_trend,
        monthly_history=monthly_history,
        exceptions=exceptions_with_notes,
        wue=PlaceholderMetric(
            value=PLACEHOLDER_WUE_L_PER_KWH,
            unit="L/kWh",
            computed=False,
            compliant=PLACEHOLDER_WUE_L_PER_KWH <= EPA_WATERSENSE_WUE_THRESHOLD_L_PER_KWH,
            compliance_badge_text=_wue_compliance_badge_text(PLACEHOLDER_WUE_L_PER_KWH),
        ),
        cue=PlaceholderMetric(
            value=PLACEHOLDER_CUE_KG_CO2E_PER_KWH,
            unit="kgCO2e/kWh",
            computed=False,
            compliant=PLACEHOLDER_CUE_KG_CO2E_PER_KWH <= EEA_CUE_THRESHOLD_KG_CO2E_PER_KWH,
            compliance_badge_text=_cue_compliance_badge_text(PLACEHOLDER_CUE_KG_CO2E_PER_KWH),
        ),
    )


def reset() -> None:
    """Test-only helper: restore the default cost rate and facility info."""
    global _cost_rate_per_kwh, _facility_name, _facility_address
    _cost_rate_per_kwh = _DEFAULT_COST_RATE_PER_KWH
    _facility_name = _DEFAULT_FACILITY_NAME
    _facility_address = _DEFAULT_FACILITY_ADDRESS
