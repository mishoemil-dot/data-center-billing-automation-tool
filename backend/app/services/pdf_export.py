"""PDF export for assembled report data.

PRD-001-FR10: produces an exportable PDF from the report data shape
app.services.report.assemble_report returns. Visual design follows the
approved reference report (facility header, PUE/WUE/CUE score cards,
daily bar chart, PUE trend line, styled monthly-history table, and
callout-style exception notes) rather than a plain data dump — matching
the look reviewed and approved by the user against a frontend prototype.

PDF library choice (reportlab) is an implementation detail per the bead's
own note — pure-Python, no system dependencies (unlike e.g. WeasyPrint's
Pango/Cairo requirement), which keeps this bead from adding an
environment dependency beyond what pip already manages.
"""
from __future__ import annotations

from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.graphics.shapes import Circle, Drawing, Line, Rect, String
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.services.report import ReportData

# Approximate hues from the approved reference design's color tokens,
# translated to reportlab-friendly hex (reportlab has no oklch support).
COLOR_ACCENT = colors.HexColor("#2f6fb0")
COLOR_TEXT = colors.HexColor("#26313c")
COLOR_MUTED = colors.HexColor("#647383")
COLOR_CARD_BG = colors.HexColor("#f4f7f9")
COLOR_CARD_BORDER = colors.HexColor("#d9e1e8")
COLOR_GOOD_BG = colors.HexColor("#e5f3ea")
COLOR_GOOD_TEXT = colors.HexColor("#22794a")
COLOR_WARN_BG = colors.HexColor("#fdf1df")
COLOR_WARN_TEXT = colors.HexColor("#a5661a")
COLOR_BAR_NORMAL = colors.HexColor("#6f93b5")
COLOR_BAR_SPIKE = colors.HexColor("#d98c2b")
COLOR_BAR_GAP_FILL = colors.HexColor("#e7ebee")
COLOR_BAR_GAP_BORDER = colors.HexColor("#9aa7b2")
COLOR_TABLE_HEADER_BG = colors.HexColor("#eef2f5")
COLOR_TABLE_BORDER = colors.HexColor("#d5dde3")
COLOR_NOTE_BORDER = colors.HexColor("#d98c2b")

_CONTENT_WIDTH = LETTER[0] - 1.2 * inch

_base = getSampleStyleSheet()

_STYLE_FACILITY = ParagraphStyle(
    "Facility", parent=_base["Normal"], fontName="Helvetica-Bold", fontSize=9,
    textColor=COLOR_ACCENT, leading=11, spaceAfter=3,
)
_STYLE_ADDRESS = ParagraphStyle(
    "Address", parent=_base["Normal"], fontSize=8, textColor=COLOR_MUTED, spaceAfter=8,
)
_STYLE_TITLE = ParagraphStyle(
    "ReportTitle", parent=_base["Title"], fontSize=18, alignment=TA_LEFT,
    textColor=COLOR_TEXT, leading=21, spaceBefore=0, spaceAfter=3,
)
_STYLE_PERIOD = ParagraphStyle("Period", parent=_base["Normal"], fontSize=9, textColor=COLOR_MUTED)
_STYLE_NARRATIVE = ParagraphStyle(
    "Narrative", parent=_base["Normal"], fontSize=9.5, leading=13.5,
    textColor=COLOR_TEXT, spaceBefore=14, spaceAfter=16,
)
_STYLE_SECTION_LABEL = ParagraphStyle(
    "SectionLabel", parent=_base["Normal"], fontName="Helvetica-Bold", fontSize=8.5,
    textColor=COLOR_MUTED, spaceAfter=8,
)
_STYLE_CARD_LABEL = ParagraphStyle(
    "CardLabel", parent=_base["Normal"], fontName="Helvetica-Bold", fontSize=7.5,
    textColor=COLOR_MUTED, leading=9,
)
_STYLE_CARD_VALUE = ParagraphStyle(
    "CardValue", parent=_base["Normal"], fontName="Helvetica-Bold", fontSize=19,
    textColor=COLOR_TEXT, spaceBefore=5, leading=22,
)
_STYLE_CARD_DELTA_GOOD = ParagraphStyle(
    "CardDeltaGood", parent=_base["Normal"], fontSize=8.5, textColor=COLOR_GOOD_TEXT, spaceBefore=3,
)
_STYLE_CARD_DELTA_NEUTRAL = ParagraphStyle(
    "CardDeltaNeutral", parent=_base["Normal"], fontSize=8, textColor=COLOR_MUTED, spaceBefore=3,
)
_STYLE_BADGE = ParagraphStyle("Badge", parent=_base["Normal"], fontName="Helvetica-Bold", fontSize=7, leading=9)
_STYLE_NOTE_TITLE = ParagraphStyle(
    "NoteTitle", parent=_base["Normal"], fontName="Helvetica-Bold", fontSize=9.5, textColor=COLOR_TEXT,
)
_STYLE_NOTE_META = ParagraphStyle("NoteMeta", parent=_base["Normal"], fontSize=7.5, textColor=COLOR_MUTED, spaceAfter=2)
_STYLE_NOTE_BODY = ParagraphStyle(
    "NoteBody", parent=_base["Normal"], fontName="Helvetica-Oblique", fontSize=9, textColor=COLOR_TEXT, leading=12,
)
_STYLE_FOOTNOTE = ParagraphStyle("Footnote", parent=_base["Normal"], fontSize=7.5, textColor=COLOR_MUTED, spaceBefore=6)
_STYLE_FOOTER = ParagraphStyle("Footer", parent=_base["Normal"], fontSize=8, textColor=COLOR_MUTED)

_TABLE_STYLE = TableStyle(
    [
        ("BACKGROUND", (0, 0), (-1, 0), COLOR_TABLE_HEADER_BG),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("LINEBELOW", (0, 0), (-1, 0), 0.75, COLOR_TABLE_BORDER),
        ("LINEBELOW", (0, 1), (-1, -2), 0.5, COLOR_TABLE_BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
)


def _badge(text: str, good: bool, width: float) -> Table:
    bg = COLOR_GOOD_BG if good else COLOR_WARN_BG
    fg = COLOR_GOOD_TEXT if good else COLOR_WARN_TEXT
    mark = "✓ " if good else "! "
    style = ParagraphStyle("BadgeInstance", parent=_STYLE_BADGE, textColor=fg)
    table = Table([[Paragraph(mark + text, style)]], colWidths=[width])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), bg),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


def _score_card(label: str, value: str, delta_text: str, delta_good: bool, badge_text: str, badge_good: bool, width: float) -> Table:
    delta_style = _STYLE_CARD_DELTA_GOOD if delta_good else _STYLE_CARD_DELTA_NEUTRAL
    inner_width = width - 0.28 * inch
    rows = [
        [Paragraph(label.upper(), _STYLE_CARD_LABEL)],
        [Paragraph(value, _STYLE_CARD_VALUE)],
        [Paragraph(delta_text, delta_style)],
        [Spacer(1, 4)],
        [_badge(badge_text, badge_good, inner_width)],
    ]
    table = Table(rows, colWidths=[width])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), COLOR_CARD_BG),
                ("BOX", (0, 0), (-1, -1), 0.75, COLOR_CARD_BORDER),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return table


def _score_cards_row(report: ReportData) -> Table:
    gap = 0.15 * inch
    card_width = (_CONTENT_WIDTH - 2 * gap) / 3

    summary = report.exec_summary
    if summary.pue_delta_vs_previous is None:
        pue_delta_text, pue_delta_good = "No prior cycle to compare", False
    else:
        arrow = "▼" if summary.pue_delta_vs_previous < 0 else ("▲" if summary.pue_delta_vs_previous > 0 else "◆")
        pue_delta_text = f"{arrow} {abs(summary.pue_delta_vs_previous):.2f} vs {summary.previous_period_label}"
        pue_delta_good = summary.pue_delta_vs_previous <= 0

    static_delta_text = "Static estimate — not computed per cycle"

    pue_card = _score_card(
        "PUE — Power Usage Effectiveness", f"{summary.pue:.2f}", pue_delta_text, pue_delta_good,
        summary.compliance_badge_text, summary.compliant, card_width,
    )
    wue_card = _score_card(
        "WUE — Water Usage Effectiveness", f"{report.wue.value:.2f} {report.wue.unit}",
        static_delta_text, False, report.wue.compliance_badge_text, report.wue.compliant, card_width,
    )
    cue_card = _score_card(
        "CUE — Carbon Usage Effectiveness", f"{report.cue.value:.3f} {report.cue.unit}",
        static_delta_text, False, report.cue.compliance_badge_text, report.cue.compliant, card_width,
    )

    row = Table([[pue_card, wue_card, cue_card]], colWidths=[card_width, card_width, card_width])
    row.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (0, 0), gap),
                ("RIGHTPADDING", (1, 0), (1, 0), gap),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return row


def _daily_bar_chart_drawing(report: ReportData, width: float = _CONTENT_WIDTH, height: float = 150) -> Drawing:
    drawing = Drawing(width, height)
    series = report.daily_chart_series
    if not series:
        drawing.add(String(4, height / 2, "No daily readings recorded for this cycle.", fontSize=9, fillColor=COLOR_MUTED))
        return drawing

    plot_x, plot_y = 4, 22
    plot_w, plot_h = width - 8, height - 42
    values = [point.utility_kwh for point in series]
    max_value = max(values) * 1.15 if max(values) > 0 else 1
    n = len(series)
    gap = 2
    bar_width = max((plot_w - gap * (n - 1)) / n, 1)

    for i, point in enumerate(series):
        x = plot_x + i * (bar_width + gap)
        bar_height = (point.utility_kwh / max_value) * plot_h if max_value else 0
        if point.interpolated:
            fill, stroke = COLOR_BAR_GAP_FILL, COLOR_BAR_GAP_BORDER
        elif point.flagged_spike:
            fill, stroke = COLOR_BAR_SPIKE, None
        else:
            fill, stroke = COLOR_BAR_NORMAL, None
        rect = Rect(
            x, plot_y, bar_width, bar_height,
            fillColor=fill, strokeColor=stroke, strokeWidth=1 if stroke else 0,
        )
        if point.interpolated:
            rect.strokeDashArray = (2, 1.5)
        drawing.add(rect)

    drawing.add(String(plot_x, 6, series[0].reading_date.strftime("%b %d"), fontSize=7, fillColor=COLOR_MUTED))
    last_label = series[-1].reading_date.strftime("%b %d")
    drawing.add(String(plot_x + plot_w - 6 - 4 * len(last_label), 6, last_label, fontSize=7, fillColor=COLOR_MUTED))

    gap_points = [point for point in series if point.interpolated]
    spike_points = [point for point in series if point.flagged_spike]
    annotations = []
    if gap_points:
        annotations.append(f"{gap_points[0].reading_date.strftime('%b %d')} — reading missing (interpolated)")
    if spike_points:
        annotations.append(f"{spike_points[0].reading_date.strftime('%b %d')} — spike")
    if annotations:
        drawing.add(String(plot_x, height - 12, "; ".join(annotations), fontSize=7, fillColor=COLOR_MUTED))

    return drawing


def _pue_trend_drawing(report: ReportData, width: float = _CONTENT_WIDTH, height: float = 100) -> Drawing:
    drawing = Drawing(width, height)
    points = report.pue_trend
    if not points:
        drawing.add(String(4, height / 2, "No trend data available.", fontSize=9, fillColor=COLOR_MUTED))
        return drawing

    plot_x, plot_y = 16, 16
    plot_w, plot_h = width - 32, height - 32
    values = [point.pue for point in points]
    v_min, v_max = min(values), max(values)
    if v_min == v_max:
        v_min, v_max = v_min - 0.05, v_max + 0.05
    n = len(points)

    coords = []
    for i, point in enumerate(points):
        x = plot_x + (i / (n - 1) * plot_w if n > 1 else plot_w / 2)
        y = plot_y + (point.pue - v_min) / (v_max - v_min) * plot_h
        coords.append((x, y))

    for (x1, y1), (x2, y2) in zip(coords, coords[1:]):
        drawing.add(Line(x1, y1, x2, y2, strokeColor=COLOR_ACCENT, strokeWidth=2))

    for (x, y), point in zip(coords, points):
        drawing.add(Circle(x, y, 3, fillColor=COLOR_ACCENT, strokeColor=COLOR_ACCENT))
        label_y = y + 8 if y + 8 < height - 8 else y - 14
        drawing.add(String(x - 9, label_y, f"{point.pue:.2f}", fontSize=6.5, fillColor=COLOR_MUTED))

    return drawing


def _monthly_history_table(report: ReportData) -> Table:
    header = ["Month", "Electricity (kWh)", "PUE", "WUE‡", "CUE‡", "Cost†"]
    rows = [header]
    for row in report.monthly_history:
        rows.append(
            [
                row.start_date.strftime("%b %Y"),
                f"{row.utility_kwh:,.0f}",
                f"{row.pue:.2f}",
                f"{report.wue.value:.2f}",
                f"{report.cue.value:.3f}",
                f"${row.cost.amount:,.0f}",
            ]
        )
    table = Table(
        rows,
        colWidths=[1.3 * inch, 1.5 * inch, 0.8 * inch, 0.9 * inch, 0.9 * inch, 1.0 * inch],
        style=_TABLE_STYLE,
        repeatRows=1,
    )
    return table


def _exception_note_block(exc) -> Table:
    notes_text = " / ".join(exc.notes) if exc.notes else "No note recorded"
    content = [
        Paragraph(f"{exc.kind.title()} — {exc.meter_id}", _STYLE_NOTE_TITLE),
        Paragraph(f"{exc.reading_date.isoformat()}", _STYLE_NOTE_META),
        Paragraph(exc.detail, _STYLE_NOTE_META),
        Paragraph(f"“{notes_text}”", _STYLE_NOTE_BODY),
    ]
    table = Table([[content]], colWidths=[_CONTENT_WIDTH])
    table.setStyle(
        TableStyle(
            [
                ("LINEBEFORE", (0, 0), (0, 0), 2.5, COLOR_NOTE_BORDER),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    return table


def export_report_pdf(report: ReportData) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=LETTER,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
    )
    story: list = []

    summary = report.exec_summary
    story.append(Paragraph(report.facility.name.upper(), _STYLE_FACILITY))
    if report.facility.address:
        story.append(Paragraph(report.facility.address, _STYLE_ADDRESS))
    story.append(Paragraph("Utility &amp; Efficiency Report", _STYLE_TITLE))
    story.append(
        Paragraph(
            f"Billing cycle: {summary.start_date.isoformat()} – {summary.end_date.isoformat()}",
            _STYLE_PERIOD,
        )
    )
    story.append(Paragraph(summary.narrative, _STYLE_NARRATIVE))

    story.append(_score_cards_row(report))
    story.append(Spacer(1, 18))

    story.append(
        KeepTogether(
            [
                Paragraph("Daily Electricity Draw (kWh)", _STYLE_SECTION_LABEL),
                _daily_bar_chart_drawing(report),
            ]
        )
    )
    story.append(Spacer(1, 18))

    story.append(
        KeepTogether(
            [
                Paragraph("PUE Trend, Last 6 Cycles", _STYLE_SECTION_LABEL),
                _pue_trend_drawing(report),
            ]
        )
    )
    story.append(Spacer(1, 18))

    cost_footnote = "† Cost is an estimate derived from an ops-configurable rate"
    if report.monthly_history:
        cost_footnote += f" (currently ${report.monthly_history[0].cost.rate_per_kwh:.4f}/kWh)"
    cost_footnote += " — not a real billed amount."

    story.append(
        KeepTogether(
            [
                Paragraph("Past 6 Months", _STYLE_SECTION_LABEL),
                _monthly_history_table(report),
                Paragraph(cost_footnote, _STYLE_FOOTNOTE),
                Paragraph(
                    "‡ WUE and CUE are static placeholder values, not computed per cycle (see Executive Summary cards).",
                    _STYLE_FOOTNOTE,
                ),
            ]
        )
    )
    story.append(Spacer(1, 18))

    exceptions_heading = Paragraph("Reviewed By — Exceptions &amp; Notes", _STYLE_SECTION_LABEL)
    if report.exceptions:
        blocks = [exceptions_heading]
        for exc in report.exceptions:
            blocks.append(_exception_note_block(exc))
        story.append(KeepTogether(blocks))
    else:
        story.append(KeepTogether([exceptions_heading, Paragraph("No exceptions detected for this cycle.", _STYLE_FOOTER)]))

    story.append(Spacer(1, 16))
    story.append(
        Paragraph(f"Prepared for director audit · {report.facility.name} · Cycle {report.cycle_id}", _STYLE_FOOTER)
    )

    doc.build(story)
    return buffer.getvalue()
