import json
import re
from datetime import timedelta

from ..common import Error, stamp, today, uid
from ..services.recurrence import dates, day

TASK_FIELDS = ("title", "notes", "cat_id", "priority", "cadence", "due_time", "est_min", "missed_policy")
RULE_FIELDS = ("kind", "anchor_date", "effective_date", "end_date", "step_days", "weekdays", "month_day")


def text(val, limit=200, blank=False):
    if not isinstance(val, str) or len(val.strip()) > limit or (not blank and not val.strip()):
        raise Error("Enter text of at most " + str(limit) + " characters.")
    return val.strip()


def enum(val, opts):
    if val not in opts:
        raise Error("Choose one of: " + ", ".join(opts) + ".")
    return val


def integer(val, lo, hi):
    if type(val) is not int or not lo <= val <= hi:
        raise Error("Enter a whole number between " + str(lo) + " and " + str(hi) + ".")
    return val


def time(val):
    if val is None or val == "":
        return None
    if not isinstance(val, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", val):
        raise Error("Use a time in HH:MM format.")
    return val


def body_obj(val):
    if not isinstance(val, dict):
        raise Error("Expected a JSON object.")
    if "op_id" in val and (not isinstance(val["op_id"], str) or not 1 <= len(val["op_id"]) <= 80):
        raise Error("Use a string operation ID of at most 80 characters.")
    return val


def owned(db, tab, id, owner):
    # Table names come only from server code, never from request input.
    if tab in ("tasks", "categories"):
        row = db.execute("SELECT * FROM " + tab + " WHERE id=? AND uid=?", (id, owner)).fetchone()
    elif tab == "occurrences":
        row = db.execute("SELECT o.* FROM occurrences o JOIN tasks t ON t.id=o.tid WHERE o.id=? AND t.uid=?", (id, owner)).fetchone()
    else:
        row = db.execute("SELECT s.* FROM subtasks s JOIN tasks t ON t.id=s.tid WHERE s.id=? AND t.uid=?", (id, owner)).fetchone()
    if row is None:
        raise Error("Item not found.", "not_found", 404)
    return dict(row)


def check_ver(row, req):
    if type(req.get("base_ver")) is not int:
        raise Error("Supply base_ver for an existing item.")
    if row["ver"] != req["base_ver"]:
        raise Error("This item changed. Reload it before saving.", "conflict", 409, {"current": row})


def update(db, tab, id, vals):
    vals = dict(vals, ut=stamp())
    cols = list(vals)
    sql = "UPDATE " + tab + " SET " + ",".join(k + "=?" for k in cols) + ",ver=ver+1 WHERE id=?"
    db.execute(sql, [vals[k] for k in cols] + [id])


def insert(db, tab, vals):
    cols = list(vals)
    sql = "INSERT INTO " + tab + " (" + ",".join(cols) + ") VALUES (" + ",".join("?" for k in cols) + ")"
    db.execute(sql, [vals[k] for k in cols])


def entity(vals):
    return dict(vals, id=uid(), ct=stamp(), ut=stamp())


def event(db, owner, kind, before, after, req=None, oid=None):
    insert(db, "events", {"id": uid(), "uid": owner, "oid": oid, "kind": kind,
                          "before_json": json.dumps(before), "after_json": json.dumps(after),
                          "op_id": (req or {}).get("op_id"), "at": stamp()})


def definition(db, tid, owner):
    row = owned(db, "tasks", tid, owner)
    row["rule"] = dict(db.execute("SELECT * FROM rules WHERE tid=?", (tid,)).fetchone())
    row["subtasks"] = [dict(x) for x in db.execute("SELECT * FROM subtasks WHERE tid=? AND del_at IS NULL ORDER BY pos,id", (tid,))]
    return row


def occurrence(db, oid, owner):
    row = owned(db, "occurrences", oid, owner)
    row["subtasks"] = [dict(x) for x in db.execute("SELECT * FROM occ_subtasks WHERE oid=? AND del_at IS NULL ORDER BY pos,id", (oid,))]
    row["overdue"] = row["status"] == "pending" and (row["plan_date"] < today().isoformat())
    if row["status"] == "pending" and row["plan_date"] == today().isoformat() and row["due_time"]:
        from ..common import TZ, now
        row["overdue"] = row["due_time"] < now().astimezone(TZ).strftime("%H:%M")
    return row


def validate(db, req, owner, old=None):
    body_obj(req)
    vals = dict(old or {}, **{k: v for k, v in req.items() if k in TASK_FIELDS})
    row = {"title": text(vals.get("title")), "notes": text(vals.get("notes", ""), 10000, True),
           "priority": enum(vals.get("priority", "normal"), ("low", "normal", "high")),
           "cadence": enum(vals.get("cadence", "once"), ("day", "week", "month", "once")),
           "missed_policy": enum(vals.get("missed_policy", "ask"), ("ask", "carry", "skip")),
           "due_time": time(vals.get("due_time")), "cat_id": vals.get("cat_id") or None,
           "est_min": None if vals.get("est_min") in (None, "") else integer(vals["est_min"], 1, 1440)}
    if row["cat_id"]:
        if not isinstance(row["cat_id"], str):
            raise Error("Use a category ID.")
        cat = owned(db, "categories", row["cat_id"], owner)
        if cat["del_at"]:
            raise Error("This category is archived.")
    return row


def validate_rule(req, old=None):
    req = dict(old or {}, **body_obj(req))
    kind = enum(req.get("kind", "none"), ("none", "daily", "weekdays", "interval", "weekly", "monthly"))
    a = day(req["anchor_date"] if "anchor_date" in req else today().isoformat())
    end = day(req["end_date"]) if req.get("end_date") else None
    if end and end < a:
        raise Error("End date cannot be before the start date.")
    row = {"kind": kind, "anchor_date": a.isoformat(), "end_date": end.isoformat() if end else None,
           "step_days": None, "weekdays": None, "month_day": None, "effective_date": a.isoformat()}
    if kind in ("weekdays", "weekly"):
        days = req.get("weekdays")
        # API accepts the same Monday-first bit mask used by the day buttons.
        row["weekdays"] = integer(days, 1, 127)
        if kind == "weekly" and days & (days - 1):
            raise Error("Weekly repetition needs one day; use chosen weekdays for several.")
    if kind == "interval":
        row["step_days"] = integer(req.get("step_days"), 1, 365)
    if kind == "monthly":
        row["month_day"] = integer(req.get("month_day"), 1, 31)
    for k in ("weekdays", "step_days", "month_day"):
        if req.get(k) is not None and row[k] is None:
            raise Error("Repeat settings contain fields unrelated to this rule.")
    return row


def snapshots(db, task, rule, lo, hi):
    cat = db.execute("SELECT * FROM categories WHERE id=?", (task["cat_id"],)).fetchone()
    subs = db.execute("SELECT * FROM subtasks WHERE tid=? AND del_at IS NULL ORDER BY pos,id", (task["id"],)).fetchall()
    for dt in dates(rule, lo, hi):
        old = db.execute("SELECT * FROM occurrences WHERE tid=? AND orig_date=?", (task["id"], dt)).fetchone()
        if old is not None:
            continue
        row = entity({"tid": task["id"], "rule_id": rule["id"], "sched_ver": rule["sched_ver"],
                      "orig_date": dt, "plan_date": dt, "cat_name": cat["name"] if cat else None,
                      "cat_color": cat["color"] if cat else None})
        row.update({k: task[k] for k in ("title", "notes", "cat_id", "priority", "est_min", "due_time")})
        insert(db, "occurrences", row)
        for sub in subs:
            insert(db, "occ_subtasks", entity({"oid": row["id"], "src_id": sub["id"], "title": sub["title"], "pos": sub["pos"]}))


def create(db, req, owner):
    vals = validate(db, req, owner)
    rule = validate_rule(req.get("rule", {}))
    if "cadence" not in req:
        vals["cadence"] = {"none": "once", "weekly": "week", "monthly": "month"}.get(rule["kind"], "day")
    a = day(rule["anchor_date"])
    if a < today() - timedelta(days=365):
        raise Error("New tasks can start up to one year in the past.")
    task = entity(dict(vals, uid=owner))
    insert(db, "tasks", task)
    rule = entity(dict(rule, tid=task["id"], sched_ver=1))
    insert(db, "rules", rule)
    subs = req.get("subtasks", [])
    if not isinstance(subs, list) or len(subs) > 50:
        raise Error("Use at most 50 subtasks.")
    for pos, val in enumerate(subs):
        insert(db, "subtasks", entity({"tid": task["id"], "title": text(val), "pos": pos}))
    snapshots(db, task, rule, a, max(a, today() + timedelta(days=60)))
    row = definition(db, task["id"], owner)
    event(db, owner, "task_created", None, row, req)
    return row


def ensure(db, owner, lo, hi):
    for task in db.execute("SELECT * FROM tasks WHERE uid=? AND archived_at IS NULL", (owner,)).fetchall():
        rule = db.execute("SELECT * FROM rules WHERE tid=?", (task["id"],)).fetchone()
        snapshots(db, task, rule, lo, hi)
    # Automatic policies operate on original obligations, retaining all history.
    rows = db.execute("SELECT o.*,t.missed_policy FROM occurrences o JOIN tasks t ON t.id=o.tid WHERE t.uid=? AND o.status='pending' AND o.plan_date<? AND t.missed_policy!='ask'", (owner, today().isoformat())).fetchall()
    for row in rows:
        vals = {"touched": 1}
        if row["missed_policy"] == "carry":
            vals["plan_date"] = today().isoformat()
        else:
            vals.update(status="skipped", skip_reason="Automatic missed-task policy")
        update(db, "occurrences", row["id"], vals)
        event(db, owner, "automatic_" + row["missed_policy"], dict(row), occurrence(db, row["id"], owner), oid=row["id"])


def replace_future(db, old, task, rule, effective, owner, req):
    # Untouched projections may be replaced; cancelled/touched history never is.
    rows = db.execute("SELECT * FROM occurrences WHERE tid=? AND orig_date>=? AND touched=0", (task["id"], effective)).fetchall()
    cat = db.execute("SELECT * FROM categories WHERE id=?", (task["cat_id"],)).fetchone()
    subs = db.execute("SELECT * FROM subtasks WHERE tid=? AND del_at IS NULL ORDER BY pos,id", (task["id"],)).fetchall()
    for row in rows:
        vals = {k: task[k] for k in ("title", "notes", "cat_id", "priority", "due_time", "est_min")}
        vals.update(sched_ver=rule["sched_ver"], cat_name=cat["name"] if cat else None, cat_color=cat["color"] if cat else None)
        # Materialized far-future dates also use the new rule.
        match = bool(list(dates(rule, day(row["orig_date"]), day(row["orig_date"]))))
        vals["status"] = "pending" if match else "cancelled"
        update(db, "occurrences", row["id"], vals)
        event(db, owner, "series_projection_changed", dict(row), occurrence(db, row["id"], owner), req, row["id"])
        if "subtasks" in req:
            db.execute("DELETE FROM occ_subtasks WHERE oid=?", (row["id"],))
            for sub in subs:
                insert(db, "occ_subtasks", entity({"oid": row["id"], "src_id": sub["id"], "title": sub["title"], "pos": sub["pos"]}))
    snapshots(db, task, rule, day(effective), max(day(effective), today() + timedelta(days=60)))


def edit(db, tid, req, owner):
    old = definition(db, tid, owner)
    check_ver(old, req)
    if old["archived_at"]:
        raise Error("This task is archived.")
    effective = day(req.get("effective_date"))
    if effective < today() or effective > today() + timedelta(days=365):
        raise Error("Choose today or a date within the next year for a series edit.")
    if effective.isoformat() < old["rule"]["effective_date"]:
        raise Error("A series edit cannot precede the previous series edit.")
    vals = validate(db, req, owner, old)
    rule_req = req.get("rule", {k: old["rule"][k] for k in RULE_FIELDS})
    rule = validate_rule(rule_req)
    # Preserve all old obligations before installing a new scheduling authority.
    snapshots(db, old, old["rule"], day(old["rule"]["effective_date"]), effective - timedelta(days=1))
    update(db, "tasks", tid, vals)
    if "subtasks" in req:
        subs = req["subtasks"]
        if not isinstance(subs, list) or len(subs) > 50:
            raise Error("Use at most 50 subtasks.")
        db.execute("UPDATE subtasks SET del_at=?,ut=?,ver=ver+1 WHERE tid=? AND del_at IS NULL", (stamp(), stamp(), tid))
        for pos, val in enumerate(subs):
            insert(db, "subtasks", entity({"tid": tid, "title": text(val), "pos": pos}))
    rule.update(effective_date=effective.isoformat(), sched_ver=old["rule"]["sched_ver"] + 1)
    update(db, "rules", old["rule"]["id"], rule)
    new = definition(db, tid, owner)
    replace_future(db, old, new, new["rule"], effective.isoformat(), owner, req)
    event(db, owner, "task_edited", old, new, req)
    return new


def archive(db, tid, req, owner):
    old = definition(db, tid, owner)
    check_ver(old, req)
    if old["archived_at"]:
        return old
    update(db, "tasks", tid, {"archived_at": stamp(), "del_at": stamp()})
    for row in db.execute("SELECT * FROM occurrences WHERE tid=? AND orig_date>=? AND touched=0 AND status='pending'", (tid, today().isoformat())).fetchall():
        update(db, "occurrences", row["id"], {"status": "cancelled"})
        event(db, owner, "series_archived", dict(row), occurrence(db, row["id"], owner), req, row["id"])
    new = definition(db, tid, owner)
    event(db, owner, "task_archived", old, new, req)
    return new


def mutate_occurrence(db, oid, req, owner, action, undo=False):
    old = occurrence(db, oid, owner)
    # Repeated desired-state actions are safe even after their own version bump.
    if action == "completion" and ((not undo and old["status"] == "done") or (undo and old["status"] == "pending")):
        return old
    if action == "skip" and ((not undo and old["status"] == "skipped") or (undo and old["status"] == "pending")):
        return old
    check_ver(old, req)
    if old["status"] == "cancelled":
        raise Error("This occurrence is cancelled.")
    vals = {"touched": 1}
    kind = action
    if action == "completion":
        if old["status"] == "skipped":
            raise Error("Undo skip before completing this task.")
        vals.update(status="pending" if undo else "done", done_at=None if undo else stamp())
        kind = "completion_undone" if undo else "completed"
    elif action == "skip":
        if old["status"] == "done":
            raise Error("Undo completion before skipping this task.")
        vals.update(status="pending" if undo else "skipped", skip_reason=None if undo else text(req.get("reason", ""), 500, True))
        kind = "skip_undone" if undo else "skipped"
    elif action == "schedule":
        if old["status"] != "pending":
            raise Error("Only pending occurrences can be moved.")
        vals["plan_date"] = day(req.get("plan_date")).isoformat()
        vals["due_time"] = time(req.get("due_time", old["due_time"]))
        enum(req.get("mode", "reschedule"), ("carry", "reschedule"))
        text(req.get("reason", ""), 500, True)
    elif action == "cancel":
        vals.update(status="cancelled", del_at=stamp())
    elif action == "edit":
        for k in ("title", "notes", "priority", "due_time", "est_min"):
            if k in req:
                if k == "title":
                    vals[k] = text(req[k])
                elif k == "notes":
                    vals[k] = text(req[k], 10000, True)
                elif k == "priority":
                    vals[k] = enum(req[k], ("low", "normal", "high"))
                elif k == "due_time":
                    vals[k] = time(req[k])
                else:
                    vals[k] = None if req[k] is None else integer(req[k], 1, 1440)
    update(db, "occurrences", oid, vals)
    new = occurrence(db, oid, owner)
    event(db, owner, kind, old, new, req, oid)
    return new
