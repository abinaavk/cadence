"""Read-only planner projections. History metrics use original obligation dates."""
from calendar import monthrange
from datetime import date, timedelta

from ..common import Error, TZ, today
from . import tasks as svc
from .recurrence import day


def span(lo, hi):
    return [lo + timedelta(days=n) for n in range((hi - lo).days + 1)]


def rows(db, uid, lo, hi, filters=None, overdue=False, original=False):
    col = "orig_date" if original else "plan_date"
    sql = "SELECT o.id FROM occurrences o JOIN tasks t ON t.id=o.tid WHERE t.uid=? AND o.status!='cancelled' AND "
    args = [uid, lo.isoformat(), hi.isoformat()]
    sql += "(o." + col + " BETWEEN ? AND ?"
    if overdue:
        sql += " OR (o.plan_date<? AND o.status='pending')"
        args.append(lo.isoformat())
    sql += ")"
    for key, col in (("category", "cat_id"), ("priority", "priority"), ("status", "status")):
        if (filters or {}).get(key):
            sql += " AND o." + col + "=?"
            args.append(filters[key])
    if (filters or {}).get("q"):
        sql += " AND (instr(lower(o.title),lower(?))>0 OR instr(lower(o.notes),lower(?))>0)"
        args.extend([filters["q"]] * 2)
    sql += " ORDER BY o.plan_date,coalesce(o.due_time,'99:99'),o.ct,o.id"
    return [svc.occurrence(db, r["id"], uid) for r in db.execute(sql, args).fetchall()]


def counts(items):
    total = len(items)
    done = sum(r["status"] == "done" for r in items)
    return {"total": total, "done": done, "skipped": sum(r["status"] == "skipped" for r in items),
            "rate": round(done * 100 / total, 1) if total else None,
            "minutes": sum(r["est_min"] or 0 for r in items)}


def daily(db, uid, dt, filters):
    items = rows(db, uid, dt, dt, filters, overdue=dt == today())
    groups = {k: [] for k in ("Overdue", "Morning", "Afternoon", "Evening", "No time")}
    for row in items:
        key = "Overdue" if row["plan_date"] < dt.isoformat() else "No time" if not row["due_time"] else "Morning" if row["due_time"] < "12:00" else "Afternoon" if row["due_time"] < "17:00" else "Evening"
        groups[key].append(row)
    active = [r for r in items if r["plan_date"] == dt.isoformat() and r["status"] != "skipped"]
    return {"date": dt.isoformat(), "groups": groups, "progress": counts(active)}


def weekly(db, uid, start, filters):
    start -= timedelta(days=start.weekday())
    end = start + timedelta(days=6)
    items = rows(db, uid, start, end, filters)
    days = []
    for dt in span(start, end):
        group = [r for r in items if r["plan_date"] == dt.isoformat()]
        days.append({"date": dt.isoformat(), "items": group, **counts(group)})
    return {"start": start.isoformat(), "days": days}


def monthly(db, uid, value, filters):
    try:
        start = date.fromisoformat(value + "-01")
    except (ValueError, TypeError):
        raise Error("Use a month in YYYY-MM format.")
    end = start.replace(day=monthrange(start.year, start.month)[1])
    # Heat counts are attributed to the original date, even after a move.
    items = rows(db, uid, start, end, filters, original=True)
    rests = {r[0] for r in db.execute("SELECT date FROM rest_days WHERE uid=? AND del_at IS NULL", (uid,))}
    cells = []
    for dt in span(start, end):
        group = [r for r in items if r["orig_date"] == dt.isoformat()]
        c = counts(group)
        cells.append({"date": dt.isoformat(), "future": dt > today(), "rest": dt.isoformat() in rests, **c})
    return {"month": value, "offset": start.weekday(), "cells": cells, "summary": counts(items)}


def statistics(db, uid, lo, hi, filters):
    items = rows(db, uid, lo, hi, filters, original=True)
    days = []
    rests = {r[0] for r in db.execute("SELECT date FROM rest_days WHERE uid=? AND del_at IS NULL", (uid,))}
    cur, best = 0, 0
    for dt in span(lo, hi):
        group = [r for r in items if r["orig_date"] == dt.isoformat()]
        c = counts(group)
        neutral = not group or dt.isoformat() in rests
        if dt <= today() and not neutral:
            if c["done"] == c["total"]:
                cur += 1
                best = max(best, cur)
            elif dt < today():
                cur = 0
        days.append({"date": dt.isoformat(), "neutral": neutral, **c})
    cats = {}
    tasks = {}
    for row in items:
        key = row["cat_id"] or "none"
        cats.setdefault(key, {"id": row["cat_id"], "name": row["cat_name"] or "Uncategorized", "items": []})["items"].append(row)
        tasks.setdefault(row["tid"], {"title": row["title"], "items": []})["items"].append(row)
    per_task = []
    for tid, obj in tasks.items():
        streak, longest = 0, 0
        for row in sorted(obj["items"], key=lambda r: r["orig_date"]):
            if row["orig_date"] > today().isoformat():
                continue
            if row["status"] == "done":
                streak += 1
                longest = max(longest, streak)
            elif row["orig_date"] < today().isoformat() and row["orig_date"] not in rests:
                streak = 0
        per_task.append({"id": tid, "title": obj["title"], "current": streak, "best": longest})
    eligible = [d for d in days if d["total"] and d["date"] <= today().isoformat()]
    high = max((d["rate"] for d in eligible), default=None)
    low = min((d["rate"] for d in eligible), default=None)
    from datetime import datetime
    late = sum(r["status"] == "done" and r["done_at"] and datetime.fromisoformat(r["done_at"]).astimezone(TZ).date().isoformat() > r["orig_date"] for r in items)
    focus_rows = db.execute("SELECT * FROM focus_sessions WHERE uid=? AND state!='cancelled'", (uid,)).fetchall()
    from .focus import elapsed
    focus_sec = sum(elapsed(dict(r)) for r in focus_rows if lo.isoformat() <= datetime.fromisoformat(r["started_at"]).astimezone(TZ).date().isoformat() <= hi.isoformat())
    return {"focus_seconds": focus_sec, "from": lo.isoformat(), "to": hi.isoformat(), "summary": counts(items), "days": days,
            "current_streak": cur, "best_streak": best, "late_completions": late,
            "categories": [{"id": obj["id"], "name": obj["name"], **counts(obj["items"])} for obj in cats.values()],
            "best_days": [d for d in eligible if d["rate"] == high], "worst_days": [d for d in eligible if d["rate"] == low], "task_streaks": per_task}
