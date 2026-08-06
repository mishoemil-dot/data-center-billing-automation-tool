"""API endpoints for billing-cycle confirmation, meter inventory,
exclusions, and PUE reconciliation (PRD-001, bead B001)."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel

from app.models import cycle as cycle_store
from app.models import exclusion as exclusion_store
from app.models import exception_note as exception_note_store
from app.models import meter as meter_store
from app.services import exceptions as exceptions_service
from app.services import pdf_export as pdf_export_service
from app.services import pue as pue_service
from app.services import report as report_service

router = APIRouter()


class ConfirmCycleRequest(BaseModel):
    cycle_id: str
    start_date: date
    end_date: date


class CycleOut(BaseModel):
    id: str
    start_date: date
    end_date: date
    locked: bool


class MeterOut(BaseModel):
    id: str
    label: str
    hall: str
    type: str


class ExclusionRequest(BaseModel):
    meter_id: str
    start_date: date
    end_date: date
    reason: str


class ExclusionOut(BaseModel):
    cycle_id: str
    meter_id: str
    start_date: date
    end_date: date
    reason: str


class PUEOut(BaseModel):
    cycle_id: str
    utility_kwh: float
    it_kwh: float
    pue: float


class SpikeThresholdRequest(BaseModel):
    threshold_percent: float


class SpikeThresholdOut(BaseModel):
    threshold_percent: float


class ExceptionOut(BaseModel):
    id: str
    cycle_id: str
    meter_id: str
    reading_date: date
    kind: str
    detail: str


class ExceptionNoteRequest(BaseModel):
    note: str


class ExceptionNoteOut(BaseModel):
    cycle_id: str
    exception_id: str
    note: str


class PlaceholderMetricOut(BaseModel):
    value: float
    unit: str
    computed: bool
    compliant: bool
    compliance_badge_text: str


class CostEstimateOut(BaseModel):
    amount: float
    rate_per_kwh: float
    estimated: bool


class FacilityInfoOut(BaseModel):
    name: str
    address: str


class ExecSummaryOut(BaseModel):
    cycle_id: str
    start_date: date
    end_date: date
    pue: float
    utility_kwh: float
    it_kwh: float
    compliance_badge_text: str
    narrative: str
    compliant: bool
    pue_delta_vs_previous: float | None
    previous_period_label: str | None


class DailyChartPointOut(BaseModel):
    reading_date: date
    utility_kwh: float
    interpolated: bool
    flagged_spike: bool


class PUETrendPointOut(BaseModel):
    cycle_id: str
    start_date: date
    end_date: date
    pue: float


class MonthlyHistoryRowOut(BaseModel):
    cycle_id: str
    start_date: date
    end_date: date
    utility_kwh: float
    pue: float
    cost: CostEstimateOut


class ExceptionWithNotesOut(BaseModel):
    id: str
    meter_id: str
    reading_date: date
    kind: str
    detail: str
    notes: list[str]


class ReportOut(BaseModel):
    cycle_id: str
    facility: FacilityInfoOut
    exec_summary: ExecSummaryOut
    daily_chart_series: list[DailyChartPointOut]
    pue_trend: list[PUETrendPointOut]
    monthly_history: list[MonthlyHistoryRowOut]
    exceptions: list[ExceptionWithNotesOut]
    wue: PlaceholderMetricOut
    cue: PlaceholderMetricOut


class CostRateRequest(BaseModel):
    rate_per_kwh: float


class CostRateOut(BaseModel):
    rate_per_kwh: float


class FacilityInfoRequest(BaseModel):
    name: str
    address: str = ""


@router.post("/cycles", response_model=CycleOut)
def confirm_cycle(payload: ConfirmCycleRequest) -> CycleOut:
    try:
        cycle = cycle_store.confirm_cycle(payload.cycle_id, payload.start_date, payload.end_date)
    except cycle_store.CycleError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return CycleOut(id=cycle.id, start_date=cycle.start_date, end_date=cycle.end_date, locked=cycle.locked)


@router.get("/meters", response_model=dict[str, list[MeterOut]])
def list_meters() -> dict[str, list[MeterOut]]:
    grouped = meter_store.list_meters_by_hall()
    return {
        hall: [MeterOut(id=m.id, label=m.label, hall=m.hall, type=m.type) for m in meters]
        for hall, meters in grouped.items()
    }


@router.post("/cycles/{cycle_id}/exclusions", response_model=ExclusionOut)
def add_exclusion(cycle_id: str, payload: ExclusionRequest) -> ExclusionOut:
    if cycle_store.get_cycle(cycle_id) is None:
        raise HTTPException(status_code=404, detail=f"unknown cycle: {cycle_id}")
    try:
        exclusion = exclusion_store.add_exclusion(
            exclusion_store.MeterExclusion(
                cycle_id=cycle_id,
                meter_id=payload.meter_id,
                start_date=payload.start_date,
                end_date=payload.end_date,
                reason=payload.reason,
            )
        )
    except exclusion_store.ExclusionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ExclusionOut(
        cycle_id=exclusion.cycle_id,
        meter_id=exclusion.meter_id,
        start_date=exclusion.start_date,
        end_date=exclusion.end_date,
        reason=exclusion.reason,
    )


@router.get("/cycles/{cycle_id}/pue", response_model=PUEOut)
def get_pue(cycle_id: str) -> PUEOut:
    try:
        result = pue_service.calculate_pue(cycle_id)
    except pue_service.PUEError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return PUEOut(cycle_id=result.cycle_id, utility_kwh=result.utility_kwh, it_kwh=result.it_kwh, pue=result.pue)


@router.get("/settings/spike-threshold", response_model=SpikeThresholdOut)
def get_spike_threshold() -> SpikeThresholdOut:
    return SpikeThresholdOut(threshold_percent=exceptions_service.get_spike_threshold_percent())


@router.put("/settings/spike-threshold", response_model=SpikeThresholdOut)
def set_spike_threshold(payload: SpikeThresholdRequest) -> SpikeThresholdOut:
    try:
        value = exceptions_service.set_spike_threshold_percent(payload.threshold_percent)
    except exceptions_service.ExceptionServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return SpikeThresholdOut(threshold_percent=value)


@router.get("/cycles/{cycle_id}/exceptions", response_model=list[ExceptionOut])
def list_exceptions(cycle_id: str) -> list[ExceptionOut]:
    try:
        found = exceptions_service.detect_exceptions(cycle_id)
    except exceptions_service.ExceptionServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return [
        ExceptionOut(
            id=exc.id,
            cycle_id=exc.cycle_id,
            meter_id=exc.meter_id,
            reading_date=exc.reading_date,
            kind=exc.kind,
            detail=exc.detail,
        )
        for exc in found
    ]


def _require_known_exception(cycle_id: str, exception_id: str) -> None:
    try:
        known_ids = {exc.id for exc in exceptions_service.detect_exceptions(cycle_id)}
    except exceptions_service.ExceptionServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if exception_id not in known_ids:
        raise HTTPException(status_code=404, detail=f"unknown exception for cycle {cycle_id}: {exception_id}")


@router.post("/cycles/{cycle_id}/exceptions/{exception_id}/notes", response_model=ExceptionNoteOut)
def add_exception_note(cycle_id: str, exception_id: str, payload: ExceptionNoteRequest) -> ExceptionNoteOut:
    _require_known_exception(cycle_id, exception_id)
    try:
        note = exception_note_store.add_note(cycle_id, exception_id, payload.note)
    except exception_note_store.ExceptionNoteError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ExceptionNoteOut(cycle_id=note.cycle_id, exception_id=note.exception_id, note=note.note)


@router.get("/cycles/{cycle_id}/exceptions/{exception_id}/notes", response_model=list[ExceptionNoteOut])
def list_exception_notes(cycle_id: str, exception_id: str) -> list[ExceptionNoteOut]:
    _require_known_exception(cycle_id, exception_id)
    notes = exception_note_store.notes_for_exception(cycle_id, exception_id)
    return [ExceptionNoteOut(cycle_id=n.cycle_id, exception_id=n.exception_id, note=n.note) for n in notes]


def _parse_trend_cycle_ids(trend_cycle_ids: str | None) -> list[str] | None:
    if trend_cycle_ids is None:
        return None
    return [cycle_id.strip() for cycle_id in trend_cycle_ids.split(",") if cycle_id.strip()]


def _report_to_out(data: report_service.ReportData) -> ReportOut:
    summary = data.exec_summary
    return ReportOut(
        cycle_id=data.cycle_id,
        facility=FacilityInfoOut(name=data.facility.name, address=data.facility.address),
        exec_summary=ExecSummaryOut(
            cycle_id=summary.cycle_id,
            start_date=summary.start_date,
            end_date=summary.end_date,
            pue=summary.pue,
            utility_kwh=summary.utility_kwh,
            it_kwh=summary.it_kwh,
            compliance_badge_text=summary.compliance_badge_text,
            narrative=summary.narrative,
            compliant=summary.compliant,
            pue_delta_vs_previous=summary.pue_delta_vs_previous,
            previous_period_label=summary.previous_period_label,
        ),
        daily_chart_series=[
            DailyChartPointOut(
                reading_date=point.reading_date,
                utility_kwh=point.utility_kwh,
                interpolated=point.interpolated,
                flagged_spike=point.flagged_spike,
            )
            for point in data.daily_chart_series
        ],
        pue_trend=[
            PUETrendPointOut(
                cycle_id=point.cycle_id, start_date=point.start_date, end_date=point.end_date, pue=point.pue
            )
            for point in data.pue_trend
        ],
        monthly_history=[
            MonthlyHistoryRowOut(
                cycle_id=row.cycle_id,
                start_date=row.start_date,
                end_date=row.end_date,
                utility_kwh=row.utility_kwh,
                pue=row.pue,
                cost=CostEstimateOut(
                    amount=row.cost.amount, rate_per_kwh=row.cost.rate_per_kwh, estimated=row.cost.estimated
                ),
            )
            for row in data.monthly_history
        ],
        exceptions=[
            ExceptionWithNotesOut(
                id=exc.id,
                meter_id=exc.meter_id,
                reading_date=exc.reading_date,
                kind=exc.kind,
                detail=exc.detail,
                notes=exc.notes,
            )
            for exc in data.exceptions
        ],
        wue=PlaceholderMetricOut(
            value=data.wue.value, unit=data.wue.unit, computed=data.wue.computed,
            compliant=data.wue.compliant, compliance_badge_text=data.wue.compliance_badge_text,
        ),
        cue=PlaceholderMetricOut(
            value=data.cue.value, unit=data.cue.unit, computed=data.cue.computed,
            compliant=data.cue.compliant, compliance_badge_text=data.cue.compliance_badge_text,
        ),
    )


@router.get("/cycles/{cycle_id}/report", response_model=ReportOut)
def get_report(cycle_id: str, trend_cycle_ids: str | None = None) -> ReportOut:
    try:
        data = report_service.assemble_report(cycle_id, _parse_trend_cycle_ids(trend_cycle_ids))
    except report_service.ReportError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _report_to_out(data)


@router.get("/cycles/{cycle_id}/report/pdf")
def get_report_pdf(cycle_id: str, trend_cycle_ids: str | None = None) -> Response:
    try:
        data = report_service.assemble_report(cycle_id, _parse_trend_cycle_ids(trend_cycle_ids))
    except report_service.ReportError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    pdf_bytes = pdf_export_service.export_report_pdf(data)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="report-{cycle_id}.pdf"'},
    )


@router.get("/settings/cost-rate", response_model=CostRateOut)
def get_cost_rate() -> CostRateOut:
    return CostRateOut(rate_per_kwh=report_service.get_cost_rate_per_kwh())


@router.put("/settings/cost-rate", response_model=CostRateOut)
def set_cost_rate(payload: CostRateRequest) -> CostRateOut:
    try:
        value = report_service.set_cost_rate_per_kwh(payload.rate_per_kwh)
    except report_service.ReportError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return CostRateOut(rate_per_kwh=value)


@router.get("/settings/facility", response_model=FacilityInfoOut)
def get_facility() -> FacilityInfoOut:
    facility = report_service.get_facility_info()
    return FacilityInfoOut(name=facility.name, address=facility.address)


@router.put("/settings/facility", response_model=FacilityInfoOut)
def set_facility(payload: FacilityInfoRequest) -> FacilityInfoOut:
    try:
        facility = report_service.set_facility_info(payload.name, payload.address)
    except report_service.ReportError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return FacilityInfoOut(name=facility.name, address=facility.address)
