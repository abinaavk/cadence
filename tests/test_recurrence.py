from datetime import date

import pytest

from cadence.common import Error
from cadence.services.recurrence import dates
from cadence.services.tasks import validate_rule


def rule(kind, anchor="2026-12-07", **kw):
    return validate_rule({"kind": kind, "anchor_date": anchor, **kw})


def test_monday_wednesday_only():
    r = rule("weekdays", weekdays=5)
    assert list(dates(r, date(2026, 12, 7), date(2026, 12, 20))) == ["2026-12-07", "2026-12-09", "2026-12-14", "2026-12-16"]


def test_weekly_sunday_and_end_date():
    r = rule("weekly", weekdays=64, end_date="2026-12-20")
    assert list(dates(r, date(2026, 12, 1), date(2026, 12, 31))) == ["2026-12-13", "2026-12-20"]


def test_interval_uses_anchor():
    r = rule("interval", step_days=3)
    assert list(dates(r, date(2026, 12, 8), date(2026, 12, 15))) == ["2026-12-10", "2026-12-13"]


@pytest.mark.parametrize("yr,md,feb", [(2024, 29, 29), (2025, 29, 28), (2024, 30, 29), (2025, 30, 28), (2024, 31, 29), (2025, 31, 28)])
def test_short_months_restore_requested_day(yr, md, feb):
    anchor = date(yr, 1, md).isoformat()
    r = rule("monthly", anchor, month_day=md)
    assert list(dates(r, date(yr, 1, 1), date(yr, 3, 31))) == [anchor, date(yr, 2, feb).isoformat(), date(yr, 3, md).isoformat()]


@pytest.mark.parametrize("data", [
    {"kind": "weekdays", "weekdays": 0}, {"kind": "weekdays", "weekdays": 128},
    {"kind": "weekly", "weekdays": 5}, {"kind": "interval", "step_days": 0},
    {"kind": "monthly", "month_day": 32}, {"kind": "daily", "weekdays": 5},
    {"kind": "none", "anchor_date": "2026-02-30"}, {"kind": "daily", "end_date": "2020-01-01"},
])
def test_invalid_rules(data):
    with pytest.raises(Error):
        validate_rule({"anchor_date": "2026-12-07", **data})


def test_one_off_is_once():
    assert list(dates(rule("none"), date(2026, 12, 1), date(2027, 1, 1))) == ["2026-12-07"]
