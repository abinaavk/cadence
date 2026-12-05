from calendar import monthrange
from datetime import date, timedelta

from ..common import Error


def day(val):
    try:
        dt = date.fromisoformat(val)
        if dt.isoformat() != val:
            raise ValueError()
        return dt
    except (ValueError, TypeError):
        raise Error("Use a valid date in YYYY-MM-DD format.")


def dates(rule, lo, hi):
    a = day(rule["anchor_date"])
    lo = max(lo, a, day(rule["effective_date"]))
    if rule["end_date"]:
        hi = min(hi, day(rule["end_date"]))
    dt = lo
    while dt <= hi:
        k = rule["kind"]
        ok = k == "daily" or (k == "none" and dt == a)
        if k in ("weekdays", "weekly"):
            ok = bool(rule["weekdays"] & (1 << dt.weekday()))
        elif k == "interval":
            # Completion never changes the original interval anchor.
            ok = (dt - a).days % rule["step_days"] == 0
        elif k == "monthly":
            ok = dt.day == min(rule["month_day"], monthrange(dt.year, dt.month)[1])
        if ok:
            yield dt.isoformat()
        if dt == hi:
            break
        dt += timedelta(days=1)
