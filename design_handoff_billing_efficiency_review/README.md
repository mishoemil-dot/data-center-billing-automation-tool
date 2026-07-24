# Handoff: Billing Efficiency Review Tool

## Overview
A clickable prototype for a data center controls/ops engineer's monthly billing-cycle review: confirm the billing period, select active meters, watch the tool pull and reconcile utility + equipment data, review a short list of flagged anomalies with notes, then generate a one-page efficiency report for director audit.

## About the Design Files
The bundled file (`Billing Efficiency Review.dc.html`) is a **design reference built in HTML** — a working prototype showing intended look, flow, and interaction, not production code to copy directly. The task is to **recreate this design in the target codebase's existing environment** (React/Next.js, Vue, native, etc.) using its established component library, state management, and data-fetching patterns. If no environment exists yet, choose the framework best suited to the project (a Next.js/React app is a natural fit given the form- and state-driven flow).

## Fidelity
**High-fidelity.** Colors, typography, spacing, copy, and interaction states shown are final-intent — recreate pixel-close using the codebase's own design system/components where equivalents exist.

## Screens / Views

### 1. Home
- **Purpose**: Entry point; shows the detected upcoming billing cycle and past completed reports.
- **Layout**: Centered column, max-width 1040px. Header row (facility name + engineer name) → cycle-confirmation card → past reports list.
- **Components**:
  - Cycle card: white bg, 1px border `oklch(0.9 0.006 250)`, 14px radius, padding 32px. Eyebrow label "Next billing cycle detected" (12px, bold, blue `oklch(0.55 0.15 250)`), date range (22px/600), description (14px, gray), primary button "Start June review →" (blue bg, white text, 9px radius).
  - Past reports: single-column list, 1px row dividers, month + PUE/WUE/CUE summary + green "Completed" pill.

### 2. Confirm billing cycle
- **Purpose**: Engineer confirms/adjusts start and end dates.
- **Layout**: Single card, two side-by-side native `<input type="date">` fields with labels, helper text, Back link + primary button.

### 3. Confirm data sources (added mid-project)
- **Purpose**: 2D-style view of data halls and meters feeding the pull; engineer can uncheck any under maintenance.
- **Layout**: Three dashed-border "hall" panels (Data Hall A, Data Hall B, Utility & Plant) in a row, each containing checkbox rows per meter (checkbox + colored dot by meter type + label). Footer shows "N of M meters included" count, Back link, primary button.
- **Meter types/colors**: Electric = blue, Water = cyan-blue, Gas = amber, Equipment = gray.

### 4. Pulling & combining data
- **Purpose**: Progress feedback while "pulling" meters/logs.
- **Layout**: Progress bar (blue fill, animates 0→100%) + 6-step checklist (electric meter, water meter, gas meter, equipment logs, timestamp/unit alignment, anomaly scan). Any step tied to an unchecked meter renders grayed out with a dash icon and "— skipped, excluded" suffix instead of running.
- **Timing**: ~900ms per step (configurable via a `fastPull` prop), auto-advances to Review on completion.

### 5. Review anomalies
- **Purpose**: Engineer reviews exactly 3 flagged items and must add a note to each before continuing.
- **Layout**: Vertical stack of cards, each: colored tag pill (Missing data / Spike / Unit-time mismatch), title, detail text, and a required `<textarea>` note field. Confirm button disabled until all 3 notes are filled; shows "N of 3 noted" counter.
- **Demo anomalies**: missing water reading (interpolated), electricity spike (+38%, tied to CRAC-2 restart), gas meter timestamp/UTC offset.

### 6. Report (one page)
- **Purpose**: Final audit-ready summary.
- **Layout** (single white card, 48px padding):
  - Header: facility name (blue eyebrow) → facility address (smaller, muted, grouped under name) → report title (24px/600) → cycle dates + generated date line → "Export PDF" button (top right).
  - Summary paragraph (14px, ~1.6 line-height).
  - 3 score cards in a grid (PUE, WUE, CUE): value (30px/700, tabular nums), delta vs prior month (green), and a compliance badge pill underneath (✓ + benchmark text, e.g. "Meets EPA ENERGY STAR benchmark (≤ 1.50)"; amber "!" variant reserved for non-compliant).
  - Daily electricity bar chart (30 days): amber bar for the spike day, dashed/light bar for the interpolated missing-data day, blue bars otherwise; axis caption calls out both.
  - PUE trend line chart: 6-cycle SVG polyline + dots, hover title per point.
  - 6-month history table: Month, Electricity (kWh), Water (gal), Gas (therms) — unit shown as a smaller second line centered under each header, data cells centered to match — Cost, PUE, WUE, CUE.
  - "Reviewed by" section: each anomaly title + engineer's note in italics, left border accent.
  - Footer: "Prepared for director audit" + Back to home link.

## Interactions & Behavior
- All screens are client-side state transitions within one component (`screen` state: home/dates/sources/pulling/review/report).
- Meter checkboxes toggle a `meters` state object; unchecked meters both remove their step from the "pulling" animation (shown as skipped) and appear as an "Excluded from this pull" note.
- Notes are per-anomaly free text; Confirm button is disabled (gray, not-allowed cursor) until all 3 are non-empty (togglable via a `requireNotes` prop for future flexibility).
- "Export PDF" triggers browser print (`window.print()`) — a real implementation should generate/print the report layout cleanly at print resolution.
- No error states currently modeled — this is a happy-path prototype.

## State Management
Suggested state shape:
- `screen`: enum of the 6 views
- `startDate`, `endDate`: strings
- `meters`: map of meter id → boolean (included/excluded)
- `pullStep`: integer, driven by a timer during the pulling screen
- `notes`: map of anomaly id → string

Data requirements for a real build: billing-cycle date range, list of meters/halls with type and current status, per-meter time series (kWh/gal/therms), anomaly detection results, computed PUE/WUE/CUE, 6-month history with cost, and facility address/metadata.

## Design Tokens
- **Background**: `oklch(0.985 0.004 250)` (page), white cards
- **Primary accent (blue)**: `oklch(0.55 0.15 250)`
- **Text**: primary `oklch(0.24 0.02 250)`, muted `oklch(0.5 0.015 250)`, faint `oklch(0.6 0.015 250)`
- **Borders**: `oklch(0.9 0.006 250)` default, `oklch(0.85 0.008 250)` inputs
- **Status colors**: green (compliant/completed) `oklch(0.55-0.6 0.13 150)`, amber (spike/warning/non-compliant) `oklch(0.55-0.68 0.13-0.15 70)`
- **Typography**: Helvetica Neue/Helvetica/Arial system stack throughout; numeric values use `font-variant-numeric: tabular-nums`
- **Radius**: 14px cards, 9px buttons, 8-9px inputs, 20px pills
- **Spacing**: 32-48px card padding, 16-24px gaps between stacked elements

## Assets
No external images/icons — all visuals are inline SVG (chart), CSS shapes (dots, pills), and system font glyphs (✓, →, –). No brand assets used.

## Files
- `Billing Efficiency Review.dc.html` — full prototype (template + logic in one file, view in any browser)
