"""Fixture reading dataset for a single June 2026 billing cycle.

Hand-computed expected values (shown for audit, not re-derived at import time):

Without exclusions:
  utility total = 40000 + 42000 + 41000 = 123000 kWh
  IT total      = (12000+12500+12200) + (11000+11500+11300) + (9000+9200+9100)
                = 36700 + 33800 + 27300 = 97800 kWh
  PUE           = 123000 / 97800 = 1.2576687116564417...

With IT-PDU-C excluded for its full reading window (2026-06-01..2026-06-30):
  IT total      = 36700 + 33800 = 70500 kWh
  PUE           = 123000 / 70500 = 1.7446808510638299...
"""
from __future__ import annotations

from datetime import date

from app.models.cycle import confirm_cycle
from app.models.exclusion import MeterExclusion, add_exclusion
from app.models.meter import Meter, Reading, register_meter, register_reading

CYCLE_ID = "2026-06"
CYCLE_START = date(2026, 6, 1)
CYCLE_END = date(2026, 6, 30)

EXPECTED_UTILITY_KWH = 123000.0
EXPECTED_IT_KWH_ALL_METERS = 97800.0
EXPECTED_PUE_ALL_METERS = EXPECTED_UTILITY_KWH / EXPECTED_IT_KWH_ALL_METERS

EXPECTED_IT_KWH_EXCLUDING_PDU_C = 70500.0
EXPECTED_PUE_EXCLUDING_PDU_C = EXPECTED_UTILITY_KWH / EXPECTED_IT_KWH_EXCLUDING_PDU_C


def load_meters_and_readings() -> None:
    """Register the fixture meters and readings into the in-memory stores."""
    register_meter(Meter(id="UTIL-01", label="Utility meter 01", hall="Utility & Plant", type="Electric"))
    register_meter(Meter(id="IT-PDU-A", label="PDU A", hall="Data Hall A", type="Equipment"))
    register_meter(Meter(id="IT-PDU-B", label="PDU B", hall="Data Hall A", type="Equipment"))
    register_meter(Meter(id="IT-PDU-C", label="PDU C", hall="Data Hall B", type="Equipment"))

    reading_dates = [date(2026, 6, 10), date(2026, 6, 20), date(2026, 6, 28)]

    utility_readings = [40000.0, 42000.0, 41000.0]
    pdu_a_readings = [12000.0, 12500.0, 12200.0]
    pdu_b_readings = [11000.0, 11500.0, 11300.0]
    pdu_c_readings = [9000.0, 9200.0, 9100.0]

    for value, reading_date in zip(utility_readings, reading_dates):
        register_reading(Reading(meter_id="UTIL-01", reading_date=reading_date, kwh=value))
    for value, reading_date in zip(pdu_a_readings, reading_dates):
        register_reading(Reading(meter_id="IT-PDU-A", reading_date=reading_date, kwh=value))
    for value, reading_date in zip(pdu_b_readings, reading_dates):
        register_reading(Reading(meter_id="IT-PDU-B", reading_date=reading_date, kwh=value))
    for value, reading_date in zip(pdu_c_readings, reading_dates):
        register_reading(Reading(meter_id="IT-PDU-C", reading_date=reading_date, kwh=value))


def confirm_fixture_cycle():
    return confirm_cycle(CYCLE_ID, CYCLE_START, CYCLE_END)


def exclude_pdu_c(reason: str = "PDU C in calibration for full cycle") -> MeterExclusion:
    return add_exclusion(
        MeterExclusion(
            cycle_id=CYCLE_ID,
            meter_id="IT-PDU-C",
            start_date=CYCLE_START,
            end_date=CYCLE_END,
            reason=reason,
        )
    )
