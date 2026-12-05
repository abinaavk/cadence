"""Server-clock focus accounting; reload does not restart a timer."""
from datetime import datetime

from ..common import Error, now, stamp, uid
from . import tasks


def owned(db, id, owner):
    row = db.execute("SELECT * FROM focus_sessions WHERE id=? AND uid=?", (id, owner)).fetchone()
    if row is None:
        raise Error("Focus session not found.", "not_found", 404)
    return dict(row)


def elapsed(row):
    extra = max(0, int((now() - datetime.fromisoformat(row["active_since"])).total_seconds())) if row["state"] == "running" and row["active_since"] else 0
    return row["elapsed_sec"] + extra


def view(row):
    return dict(row, actual_sec=elapsed(row), server_time=stamp())


def start(db, owner, req):
    oid = tasks.owned(db, "occurrences", req.get("oid"), owner)["id"]
    op = tasks.text(req.get("op_id"), 80)
    old = db.execute("SELECT session_id FROM focus_events WHERE op_id=?", (op,)).fetchone()
    if old:
        row = owned(db, old["session_id"], owner)
        if row["oid"] != oid:
            raise Error("Operation ID was reused.", "conflict", 409)
        return row
    if db.execute("SELECT 1 FROM focus_sessions WHERE uid=? AND state IN ('running','paused')", (owner,)).fetchone():
        raise Error("Finish the active focus session first.", "conflict", 409)
    goal = tasks.integer(req.get("goal_sec", 1500), 60, 86400)
    row = tasks.entity({"uid": owner, "oid": oid, "started_at": stamp(), "active_since": stamp(), "goal_sec": goal, "state": "running"})
    tasks.insert(db, "focus_sessions", row)
    tasks.insert(db, "focus_events", {"id": uid(), "session_id": row["id"], "kind": "start", "at": stamp(), "op_id": op})
    return owned(db, row["id"], owner)


def change(db, id, owner, req):
    row = owned(db, id, owner)
    op = tasks.text(req.get("op_id"), 80)
    kind = tasks.enum(req.get("kind"), ("pause", "resume", "stop", "cancel"))
    old = db.execute("SELECT * FROM focus_events WHERE op_id=?", (op,)).fetchone()
    if old:
        if old["session_id"] != id or old["kind"] != kind:
            raise Error("Operation ID was reused.", "conflict", 409)
        return row
    tasks.check_ver(row, req)
    if row["state"] not in ("running", "paused") or kind == "pause" and row["state"] != "running" or kind == "resume" and row["state"] != "paused":
        raise Error("This focus action does not match the timer state.", "conflict", 409)
    state = {"pause": "paused", "resume": "running", "stop": "done", "cancel": "cancelled"}[kind]
    tasks.update(db, "focus_sessions", id, {"state": state, "elapsed_sec": elapsed(row), "active_since": stamp() if kind == "resume" else None, "ended_at": stamp() if kind in ("stop", "cancel") else None})
    tasks.insert(db, "focus_events", {"id": uid(), "session_id": id, "kind": kind, "at": stamp(), "op_id": op})
    return owned(db, id, owner)
