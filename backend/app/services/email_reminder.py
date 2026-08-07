"""Billing-cycle-close reminder (mock-transport-backed).

PRD-001-FR11: given a confirmed billing cycle approaching its `end_date`,
compute the reminder-due date from a configurable global lead-time
setting, and send a reminder to both the ops engineer and the director.

Per B007's Architecture Brief (tasks/beads/B007-fr11-reminder-architecture-shaping.md),
this bead never talks to a real email provider — `MockEmailTransport`
stands in for one, recording sent reminders in an inspectable in-memory
log instead of opening a real network connection. A later, separately-approved bead wires
a real provider behind the same `EmailTransport` interface; nothing here
should need to change shape when that happens, since the transport
boundary is exactly where that swap would occur (same split as
`backend/app/services/modbus_adapter.py`'s simulator/real-hardware
boundary).

The periodic "is a reminder due" check is driven by an in-process
scheduler (`ReminderScheduler`, backed by APScheduler) rather than an
external cron entry or a check-on-request-with-caching approach — see the
2026-08-06 `DECISIONS.md` row from B007's Architecture Shaping interview.

`cycle_store` (`app.models.cycle`) has no "list all confirmed cycles"
capability by design (see `report.py`'s own docstring) and this bead does
not add one. `ReminderScheduler` instead takes an explicit,
caller-supplied `get_cycle_ids` callable — the same explicit-id style
already used by `ModbusIntegrationAdapter.ingest_cycle`.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Protocol

from apscheduler.schedulers.background import BackgroundScheduler

from app.models import cycle as cycle_store
from app.models.cycle import BillingCycle

_DEFAULT_REMINDER_LEAD_TIME_DAYS = 7

_reminder_lead_time_days = _DEFAULT_REMINDER_LEAD_TIME_DAYS

_reminded_cycle_ids: set[str] = set()


class EmailReminderError(ValueError):
    """Raised when a reminder-related setting or operation is invalid."""


@dataclass(frozen=True)
class Recipient:
    """An ops-editable-persona recipient. No User/identity model exists
    anywhere in this codebase yet (auth is explicitly out of PRD-001's
    scope), so the ops engineer and director are represented as fixed
    placeholder contacts, not real accounts."""

    name: str
    email: str
    role: str


OPS_ENGINEER = Recipient(name="Ops Engineer", email="ops-engineer@example.com", role="ops_engineer")
DIRECTOR = Recipient(name="Director", email="director@example.com", role="director")


def reminder_recipients() -> list[Recipient]:
    return [OPS_ENGINEER, DIRECTOR]


@dataclass(frozen=True)
class ReminderEmail:
    """The content of one cycle-close reminder — everything Done When
    requires to be inspectable via the mock transport's log."""

    cycle_id: str
    end_date: date
    lead_time_days: int
    recipients: list[Recipient]
    subject: str
    body: str


class EmailTransport(Protocol):
    """The swap boundary for a later real-provider bead. `MockEmailTransport`
    is the only implementation today; a real-provider implementation can be
    substituted later with zero changes to trigger/recipient/content
    logic above this boundary."""

    def send(self, email: ReminderEmail) -> None: ...


@dataclass(frozen=True)
class SentEmailRecord:
    """One inspectable log entry: the email that was sent, and when the
    mock transport recorded it."""

    email: ReminderEmail
    sent_at: datetime


class MockEmailTransport:
    """Records sent reminders in memory. Never opens a real network
    connection or calls any real email-provider API — `send` only ever
    appends to a list."""

    def __init__(self) -> None:
        self._sent: list[SentEmailRecord] = []

    def send(self, email: ReminderEmail) -> None:
        self._sent.append(SentEmailRecord(email=email, sent_at=datetime.now(timezone.utc)))

    @property
    def sent_log(self) -> list[ReminderEmail]:
        return [record.email for record in self._sent]

    @property
    def records(self) -> list[SentEmailRecord]:
        return list(self._sent)


def get_reminder_lead_time_days() -> int:
    return _reminder_lead_time_days


def set_reminder_lead_time_days(value: int) -> int:
    if value < 0:
        raise EmailReminderError("reminder lead time (days) must not be negative")
    global _reminder_lead_time_days
    _reminder_lead_time_days = value
    return _reminder_lead_time_days


def compute_reminder_due_date(cycle: BillingCycle, lead_time_days: int) -> date:
    return cycle.end_date - timedelta(days=lead_time_days)


def _build_reminder_email(cycle: BillingCycle, lead_time_days: int) -> ReminderEmail:
    recipients = reminder_recipients()
    subject = f"Billing cycle {cycle.id} closes on {cycle.end_date.isoformat()}"
    body = (
        f"Billing cycle {cycle.id} (period {cycle.start_date.isoformat()} to "
        f"{cycle.end_date.isoformat()}) closes in {lead_time_days} day(s). "
        "Please complete any outstanding reconciliation before close."
    )
    return ReminderEmail(
        cycle_id=cycle.id,
        end_date=cycle.end_date,
        lead_time_days=lead_time_days,
        recipients=recipients,
        subject=subject,
        body=body,
    )


def check_and_send_reminder(cycle_id: str, today: date, transport: EmailTransport) -> ReminderEmail | None:
    """Send a reminder for `cycle_id` if, and only if: the cycle is
    confirmed (present in `cycle_store`), its reminder-due date
    (`end_date` minus the global lead-time setting) has arrived, and it
    has not already been reminded. Returns the sent `ReminderEmail`, or
    `None` if no reminder was sent."""
    cycle = cycle_store.get_cycle(cycle_id)
    if cycle is None:
        return None

    lead_time_days = get_reminder_lead_time_days()
    due_date = compute_reminder_due_date(cycle, lead_time_days)
    if today < due_date:
        return None

    if cycle_id in _reminded_cycle_ids:
        return None

    email = _build_reminder_email(cycle, lead_time_days)
    transport.send(email)
    _reminded_cycle_ids.add(cycle_id)
    return email


class ReminderScheduler:
    """Drives the periodic reminder-due check via an in-process scheduler
    (APScheduler), per B007's Architecture Brief — not an external cron
    entry, and not check-on-request-with-caching.

    `get_cycle_ids` is caller-supplied rather than discovered globally,
    since `cycle_store` has no "list all confirmed cycles" capability
    (see module docstring)."""

    def __init__(
        self,
        transport: EmailTransport,
        get_cycle_ids: Callable[[], list[str]],
        interval_seconds: int = 3600,
        today_fn: Callable[[], date] = date.today,
    ) -> None:
        self._transport = transport
        self._get_cycle_ids = get_cycle_ids
        self._interval_seconds = interval_seconds
        self._today_fn = today_fn
        self._scheduler: BackgroundScheduler | None = None

    def tick(self) -> list[ReminderEmail]:
        today = self._today_fn()
        sent: list[ReminderEmail] = []
        for cycle_id in self._get_cycle_ids():
            result = check_and_send_reminder(cycle_id, today, self._transport)
            if result is not None:
                sent.append(result)
        return sent

    def start(self) -> None:
        if self._scheduler is not None:
            return
        scheduler = BackgroundScheduler()
        scheduler.add_job(self.tick, "interval", seconds=self._interval_seconds)
        scheduler.start()
        self._scheduler = scheduler

    def stop(self) -> None:
        if self._scheduler is None:
            return
        self._scheduler.shutdown(wait=False)
        self._scheduler = None


def reset() -> None:
    """Test-only helper: restore the default lead time and clear
    already-reminded tracking."""
    global _reminder_lead_time_days
    _reminder_lead_time_days = _DEFAULT_REMINDER_LEAD_TIME_DAYS
    _reminded_cycle_ids.clear()
