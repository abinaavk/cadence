from flask import Blueprint, g, jsonify, request

from ...common import Error, stamp, today
from ...db import get_db, tx
from ...services import tasks as svc
from ...services.recurrence import day

bp = Blueprint("api", __name__, url_prefix="/api/v1")


def req():
    return svc.body_obj(request.get_json())


def owner():
    return g.user["id"]


def result(data, status=200):
    return jsonify(data=data), status


def page_bounds():
    try:
        off, lim = int(request.args.get("cursor", 0)), int(request.args.get("limit", 100))
        if off < 0 or not 1 <= lim <= 200:
            raise ValueError()
    except ValueError:
        raise Error("Use a nonnegative cursor and a limit between 1 and 200.")
    if off > 1000000:
        raise Error("Cursor is outside the supported range.")
    return off, lim


def paged(rows):
    off, lim = page_bounds()
    more = len(rows) > off + lim
    return jsonify(data=rows[off:off + lim], meta={"cursor": str(off + lim) if more else None, "has_more": more})


def collection(db, sql, args, fn=dict):
    off, lim = page_bounds()
    # Bound database work before loading snapshots and checklist data.
    rows = db.execute(sql + " LIMIT ? OFFSET ?", [*args, lim + 1, off]).fetchall()
    more = len(rows) > lim
    return jsonify(data=[fn(row) for row in rows[:lim]], meta={"cursor": str(off + lim) if more else None, "has_more": more})


def date_range():
    lo, hi = day(request.args.get("from")), day(request.args.get("to"))
    if hi < lo or (hi - lo).days > 365:
        raise Error("Request an ordered date range of at most 366 days.")
    return lo, hi


@bp.get("/health")
def health():
    return result({"status": "ok"})


@bp.get("/settings")
def settings_get():
    return result(dict(get_db().execute("SELECT * FROM settings WHERE uid=?", (owner(),)).fetchone()))


@bp.patch("/settings")
def settings_patch():
    data = req()
    if set(data) - {"base_ver", "theme", "quiet_start", "quiet_end", "op_id"}:
        raise Error("Unknown settings field.")
    with tx() as db:
        old = dict(db.execute("SELECT * FROM settings WHERE uid=?", (owner(),)).fetchone())
        svc.check_ver(old, data)
        theme = svc.enum(data.get("theme", old["theme"]), ("system", "light", "dark"))
        start = svc.time(data.get("quiet_start", old["quiet_start"]))
        end = svc.time(data.get("quiet_end", old["quiet_end"]))
        if bool(start) != bool(end):
            raise Error("Set both quiet-hour times, or clear both.")
        db.execute("UPDATE settings SET theme=?,quiet_start=?,quiet_end=?,ver=ver+1,ut=? WHERE uid=?", (theme, start, end, stamp(), owner()))
        new = dict(db.execute("SELECT * FROM settings WHERE uid=?", (owner(),)).fetchone())
        svc.event(db, owner(), "settings_edited", old, new, data)
    return result(new)


def category_vals(data, old=None):
    data = dict(old or {}, **data)
    name = svc.text(data.get("name"), 80)
    color = data.get("color", "#607080")
    import re
    if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise Error("Use a six-digit hex colour.")
    return {"name": name, "color": color, "pos": svc.integer(data.get("pos", 0), 0, 999)}


@bp.route("/categories", methods=["GET", "POST"])
def categories():
    if request.method == "GET":
        return collection(get_db(), "SELECT * FROM categories WHERE uid=? AND del_at IS NULL ORDER BY pos,name,id", (owner(),))
    data = req()
    with tx() as db:
        row = svc.entity(dict(category_vals(data), uid=owner()))
        svc.insert(db, "categories", row)
        row = svc.owned(db, "categories", row["id"], owner())
        svc.event(db, owner(), "category_created", None, row, data)
    return result(row, 201)


@bp.route("/categories/<id>", methods=["PATCH", "DELETE"])
def category(id):
    data = req()
    with tx() as db:
        old = svc.owned(db, "categories", id, owner())
        svc.check_ver(old, data)
        if old["del_at"]:
            raise Error("This category is archived.")
        if request.method == "DELETE":
            vals = {"del_at": stamp()}
            for task in db.execute("SELECT * FROM tasks WHERE uid=? AND cat_id=? AND archived_at IS NULL", (owner(), id)).fetchall():
                svc.update(db, "tasks", task["id"], {"cat_id": None})
                svc.event(db, owner(), "category_unassigned", dict(task), svc.owned(db, "tasks", task["id"], owner()), data)
        else:
            vals = category_vals(data, old)
        svc.update(db, "categories", id, vals)
        new = svc.owned(db, "categories", id, owner())
        svc.event(db, owner(), "category_changed", old, new, data)
    return result(new)


@bp.route("/tasks", methods=["GET", "POST"])
def tasks():
    if request.method == "POST":
        with tx() as db:
            row = svc.create(db, req(), owner())
        return result(row, 201)
    sql, args = "SELECT * FROM tasks WHERE uid=? AND archived_at IS NULL", [owner()]
    for key, col in (("category", "cat_id"), ("priority", "priority"), ("cadence", "cadence")):
        if request.args.get(key):
            sql += " AND " + col + "=?"
            args.append(request.args[key])
    if request.args.get("q"):
        sql += " AND (instr(lower(title),lower(?))>0 OR instr(lower(notes),lower(?))>0)"
        args.extend([request.args["q"]] * 2)
    db = get_db()
    return collection(db, sql + " ORDER BY ct,id", args, lambda row: svc.definition(db, row["id"], owner()))


@bp.route("/tasks/<id>", methods=["GET", "PATCH", "DELETE"])
def task(id):
    if request.method == "GET":
        return result(svc.definition(get_db(), id, owner()))
    with tx() as db:
        fn = svc.edit if request.method == "PATCH" else svc.archive
        row = fn(db, id, req(), owner())
    return result(row)


def refresh_subtasks(db, tid):
    # Only untouched future projections inherit definition checklist changes.
    rows = db.execute("SELECT id FROM occurrences WHERE tid=? AND orig_date>=? AND touched=0 AND status='pending'", (tid, today().isoformat())).fetchall()
    subs = db.execute("SELECT * FROM subtasks WHERE tid=? AND del_at IS NULL ORDER BY pos,id", (tid,)).fetchall()
    for row in rows:
        db.execute("DELETE FROM occ_subtasks WHERE oid=?", (row["id"],))
        for sub in subs:
            svc.insert(db, "occ_subtasks", svc.entity({"oid": row["id"], "src_id": sub["id"], "title": sub["title"], "pos": sub["pos"]}))
        svc.update(db, "occurrences", row["id"], {})


@bp.route("/tasks/<id>/subtasks", methods=["GET", "POST"])
def subtasks(id):
    if request.method == "GET":
        return paged(svc.definition(get_db(), id, owner())["subtasks"])
    data = req()
    with tx() as db:
        old = svc.definition(db, id, owner())
        svc.check_ver(old, data)
        if old["archived_at"] or len(old["subtasks"]) >= 50:
            raise Error("Task is archived or already has 50 subtasks.")
        row = svc.entity({"tid": id, "title": svc.text(data.get("title")), "pos": svc.integer(data.get("pos", len(old["subtasks"])), 0, 999)})
        svc.insert(db, "subtasks", row)
        svc.update(db, "tasks", id, {})
        refresh_subtasks(db, id)
        svc.event(db, owner(), "subtask_added", old, svc.definition(db, id, owner()), data)
        row = svc.owned(db, "subtasks", row["id"], owner())
    return result(row, 201)


@bp.route("/subtasks/<id>", methods=["PATCH", "DELETE"])
def subtask(id):
    data = req()
    with tx() as db:
        old = svc.owned(db, "subtasks", id, owner())
        svc.check_ver(old, data)
        task = svc.owned(db, "tasks", old["tid"], owner())
        if old["del_at"] or task["archived_at"]:
            raise Error("This item is archived.")
        vals = {"del_at": stamp()} if request.method == "DELETE" else {"title": svc.text(data.get("title", old["title"])), "pos": svc.integer(data.get("pos", old["pos"]), 0, 999)}
        svc.update(db, "subtasks", id, vals)
        svc.update(db, "tasks", old["tid"], {})
        refresh_subtasks(db, old["tid"])
        new = svc.owned(db, "subtasks", id, owner())
        svc.event(db, owner(), "subtask_changed", old, new, data)
    return result(new)


@bp.post("/occurrences/ensure")
def ensure():
    data = req()
    lo, hi = day(data.get("from")), day(data.get("to"))
    if hi < lo or (hi - lo).days > 365:
        raise Error("Ensure at most 366 days at once.")
    with tx() as db:
        svc.ensure(db, owner(), lo, hi)
    return result({"from": lo.isoformat(), "to": hi.isoformat()})


@bp.get("/occurrences")
def occurrences():
    lo, hi = date_range()
    sql = "SELECT o.id FROM occurrences o JOIN tasks t ON t.id=o.tid WHERE t.uid=? AND "
    args = [owner(), lo.isoformat(), hi.isoformat()]
    if request.args.get("overdue") == "1":
        sql += "(o.plan_date BETWEEN ? AND ? OR (o.status='pending' AND o.plan_date<?))"
        args.append(lo.isoformat())
    else:
        sql += "o." + ("orig_date" if request.args.get("attribution") == "original" else "plan_date") + " BETWEEN ? AND ?"
    if request.args.get("status"):
        svc.enum(request.args["status"], ("pending", "done", "skipped", "cancelled"))
        sql += " AND o.status=?"
        args.append(request.args["status"])
    else:
        sql += " AND o.status!='cancelled'"
    for key, col in (("category", "cat_id"), ("priority", "priority")):
        if request.args.get(key):
            sql += " AND o." + col + "=?"
            args.append(request.args[key])
    if request.args.get("q"):
        sql += " AND (instr(lower(o.title),lower(?))>0 OR instr(lower(o.notes),lower(?))>0)"
        args.extend([request.args["q"]] * 2)
    db = get_db()
    return collection(db, sql + " ORDER BY o.plan_date,coalesce(o.due_time,'99:99'),o.ct,o.id", args, lambda row: svc.occurrence(db, row["id"], owner()))


@bp.route("/occurrences/<id>", methods=["GET", "PATCH", "DELETE"])
def occurrence(id):
    if request.method == "GET":
        return result(svc.occurrence(get_db(), id, owner()))
    with tx() as db:
        row = svc.mutate_occurrence(db, id, req(), owner(), "edit" if request.method == "PATCH" else "cancel")
    return result(row)


@bp.route("/occurrences/<id>/<action>", methods=["PUT", "DELETE"])
def action(id, action):
    if action not in ("completion", "skip", "schedule") or (action == "schedule" and request.method == "DELETE"):
        raise Error("Route not found.", "not_found", 404)
    with tx() as db:
        row = svc.mutate_occurrence(db, id, req(), owner(), action, request.method == "DELETE")
    return result(row)


@bp.get("/occurrences/<id>/history")
def history(id):
    db = get_db()
    svc.owned(db, "occurrences", id, owner())
    return collection(db, "SELECT * FROM events WHERE oid=? AND uid=? ORDER BY seq", (id, owner()))


@bp.route("/occurrence-subtasks/<id>/completion", methods=["PUT", "DELETE"])
def sub_completion(id):
    data = req()
    with tx() as db:
        sub = db.execute("SELECT s.* FROM occ_subtasks s JOIN occurrences o ON o.id=s.oid JOIN tasks t ON t.id=o.tid WHERE s.id=? AND t.uid=?", (id, owner())).fetchone()
        if not sub or sub["del_at"]:
            raise Error("Item not found.", "not_found", 404)
        old = dict(sub)
        undo = request.method == "DELETE"
        if bool(sub["done_at"]) != (not undo):
            svc.check_ver(old, data)
            occ = svc.occurrence(db, sub["oid"], owner())
            if occ["status"] != "pending":
                raise Error("Only pending tasks can have their checklist changed.")
            svc.update(db, "occ_subtasks", id, {"done_at": None if undo else stamp()})
            svc.update(db, "occurrences", sub["oid"], {"touched": 1})
            new = dict(db.execute("SELECT * FROM occ_subtasks WHERE id=?", (id,)).fetchone())
            svc.event(db, owner(), "subtask_unchecked" if undo else "subtask_checked", old, new, data, sub["oid"])
        else:
            new = old
    return result(new)
