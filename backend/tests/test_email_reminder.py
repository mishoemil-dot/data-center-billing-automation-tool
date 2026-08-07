from __future__ import annotations

from datetime import date

import pytest

from app.models import cycle as cycle_store
from app.services import email_reminder

CYCLE_ID = "2026-07"
CYCLE_START = date(2026, 7, 1)
CYCLE_END = date(2026, 7, 31)
LEAD_TIME_DAYS = 5
DUE_DATE = date(2026, 7, 26)  # CYCLE_END - LEAD_TIME_DAYS


@pytest.fixture(autouse=True)
def _reset_stores():
    cycle_store.reset()
    email_reminder.reset()
    yield
    cycle_store.reset()
    email_reminder.reset()


def _confirm_cycle() -> None:
    cycle_store.confirm_cycle(CYCLE_ID, CYCLE_START, CYCLE_END)


def test_email_reminder_due_date_is_computed_from_end_date_minus_global_lead_time():
    """PRD-001-FR11: the reminder-due date is `end_date` minus the
    configurable global lead-time setting, and no reminder is sent before
    that date has arrived — proven both via the pure computation and via
    `check_and_send_reminder` refusing to fire early."""
    email_reminder.set_reminder_lead_time_days(LEAD_TIME_DAYS)
    _confirm_cycle()
    cycle = cycle_store.get_cycle(CYCLE_ID)

    assert email_reminder.compute_reminder_due_date(cycle, LEAD_TIME_DAYS) == DUE_DATE

    transport = email_reminder.MockEmailTransport()

    day_before_due = DUE_DATE.replace(day=DUE_DATE.day - 1)
    result = email_reminder.check_and_send_reminder(CYCLE_ID, day_before_due, transport)
    assert result is None
    assert transport.sent_log == []

    result_on_due_date = email_reminder.check_and_send_reminder(CYCLE_ID, DUE_DATE, transport)
    assert result_on_due_date is not None
    assert len(transport.sent_log) == 1


def test_email_reminder_due_date_fires_on_or_after_due_date_not_only_exactly_on_it():
    """A reminder-due check that runs any day on/after the due date (not
    just exactly on it) must still fire — the scheduler tick may not run
    on the exact calendar day."""
    email_reminder.set_reminder_lead_time_days(LEAD_TIME_DAYS)
    _confirm_cycle()
    transport = email_reminder.MockEmailTransport()

    later_than_due = DUE_DATE.replace(day=DUE_DATE.day + 2)
    result = email_reminder.check_and_send_reminder(CYCLE_ID, later_than_due, transport)

    assert result is not None
    assert len(transport.sent_log) == 1


def test_email_reminder_recipients_include_both_ops_engineer_and_director():
    """PRD-001-FR11: both the ops engineer and the director must receive
    the reminder."""
    email_reminder.set_reminder_lead_time_days(LEAD_TIME_DAYS)
    _confirm_cycle()
    transport = email_reminder.MockEmailTransport()

    result = email_reminder.check_and_send_reminder(CYCLE_ID, DUE_DATE, transport)

    assert result is not None
    recipient_emails = {r.email for r in result.recipients}
    recipient_roles = {r.role for r in result.recipients}
    assert email_reminder.OPS_ENGINEER.email in recipient_emails
    assert email_reminder.DIRECTOR.email in recipient_emails
    assert recipient_roles == {"ops_engineer", "director"}


def test_email_reminder_recipients_unconfirmed_cycle_produces_no_reminder():
    """An unconfirmed cycle (never passed to `cycle_store.confirm_cycle`)
    must never produce a reminder, no matter what today's date is."""
    email_reminder.set_reminder_lead_time_days(LEAD_TIME_DAYS)
    transport = email_reminder.MockEmailTransport()

    result = email_reminder.check_and_send_reminder("2026-07-UNCONFIRMED", DUE_DATE, transport)

    assert result is None
    assert transport.sent_log == []


def test_email_reminder_mock_transport_records_exactly_one_call_with_correct_content():
    """The mock transport's log is the inspectable record of what was
    sent: exactly one entry per due reminder (a repeat due-check on the
    same cycle must not duplicate it), carrying cycle identity, end_date,
    and lead-time in its content."""
    email_reminder.set_reminder_lead_time_days(LEAD_TIME_DAYS)
    _confirm_cycle()
    transport = email_reminder.MockEmailTransport()

    first = email_reminder.check_and_send_reminder(CYCLE_ID, DUE_DATE, transport)
    second = email_reminder.check_and_send_reminder(CYCLE_ID, DUE_DATE.replace(day=DUE_DATE.day + 1), transport)

    assert first is not None
    assert second is None  # already reminded — must not send twice
    assert len(transport.sent_log) == 1

    sent = transport.sent_log[0]
    assert sent.cycle_id == CYCLE_ID
    assert sent.end_date == CYCLE_END
    assert sent.lead_time_days == LEAD_TIME_DAYS


def test_email_reminder_mock_transport_never_touches_real_network_or_socket_symbols():
    """Structural proof (same idiom as `test_modbus_adapter.py`'s
    fixture-only-poll test) that the email_reminder module has no path to
    a real email provider: it must not import smtplib or socket."""
    import inspect

    source = inspect.getsource(email_reminder)
    assert "smtplib" not in source
    assert "socket" not in source


def test_email_reminder_scheduler_tick_runs_due_checks_for_supplied_cycle_ids():
    """`ReminderScheduler.tick` drives the periodic due-check across an
    explicit, caller-supplied set of cycle ids (no global cycle-discovery
    capability exists in `cycle_store`), sending through the transport for
    each cycle whose reminder is due."""
    email_reminder.set_reminder_lead_time_days(LEAD_TIME_DAYS)
    _confirm_cycle()
    transport = email_reminder.MockEmailTransport()

    scheduler = email_reminder.ReminderScheduler(
        transport=transport,
        get_cycle_ids=lambda: [CYCLE_ID],
        today_fn=lambda: DUE_DATE,
    )

    sent = scheduler.tick()

    assert len(sent) == 1
    assert len(transport.sent_log) == 1


def test_email_reminder_scheduler_start_and_stop_do_not_raise():
    """The in-process scheduler wiring itself (APScheduler) must start
    and stop cleanly without requiring any external/manual setup."""
    transport = email_reminder.MockEmailTransport()
    scheduler = email_reminder.ReminderScheduler(
        transport=transport,
        get_cycle_ids=lambda: [],
        interval_seconds=3600,
    )

    scheduler.start()
    scheduler.stop()
