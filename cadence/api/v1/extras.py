import json
from datetime import datetime, timedelta

from flask import Blueprint, g, jsonify, request

from ...common import Error, TZ, now, stamp, today, uid
from ...db import get_db, tx
from ...services import focus, quick_add, tasks
from ...services.recurrence import day

from . import collection

bp = Blueprint("extras", __name__, url_prefix="/api/v1")


def req():
    return tasks.body_obj(request.get_json())


def owned(db, tab, id):
    row = db.execute("SELECT * FROM " + tab + " WHERE id=? AND uid=? AND del_at IS NULL", (id, g.user["id"])).fetchone()
    if not row:
        raise Error("Item not found.", "not_found", 404)
    return dict(row)


@bp.post("/quick-add/parse")
def parse():
    return jsonify(data=quick_add.parse(req().get("text")))


def template(db, id):
    row = owned(db, "templates", id)
    row["items"] = [{"task": json.loads(x["task_json"]), "day_offset": x["day_offset"]} for x in db.execute("SELECT * FROM template_items WHERE template_id=? AND del_at IS NULL ORDER BY pos,id", (id,))]
    return row


def save_items(db, id, items):
    if not isinstance(items, list) or not 1 <= len(items) <= 50:
        raise Error("Use 1 to 50 template items.")
    db.execute("DELETE FROM template_items WHERE template_id=?", (id,))
    for pos, item in enumerate(items):
        tasks.body_obj(item)
        task = tasks.body_obj(item.get("task"))
        vals = tasks.validate(db, task, g.user["id"])
        vals["rule"] = tasks.validate_rule(task.get("rule", {}))
        vals["subtasks"] = task.get("subtasks", [])
        if not isinstance(vals["subtasks"], list) or len(vals["subtasks"]) > 50:
            raise Error("Use at most 50 subtasks.")
        vals["subtasks"] = [tasks.text(x) for x in vals["subtasks"]]
        tasks.insert(db, "template_items", tasks.entity({"template_id": id, "task_json": json.dumps(vals), "day_offset": tasks.integer(item.get("day_offset", 0), 0, 365), "pos": pos}))


@bp.route("/templates", methods=["GET", "POST"])
def templates():
    if request.method == "GET":
        db = get_db()
        return collection(db, "SELECT id FROM templates WHERE uid=? AND del_at IS NULL ORDER BY ct,id", [g.user["id"]], lambda r: template(db, r["id"]))
    data = req()
    with tx() as db:
        row = tasks.entity({"uid": g.user["id"], "name": tasks.text(data.get("name"), 100), "notes": tasks.text(data.get("notes", ""), 2000, True)})
        tasks.insert(db, "templates", row)
        save_items(db, row["id"], data.get("items"))
        row = template(db, row["id"])
    return jsonify(data=row), 201


@bp.route("/templates/<id>", methods=["GET", "PATCH", "DELETE"])
def template_item(id):
    if request.method == "GET":
        return jsonify(data=template(get_db(), id))
    data = req()
    with tx() as db:
        old = template(db, id)
        tasks.check_ver(old, data)
        if request.method == "DELETE":
            tasks.update(db, "templates", id, {"del_at": stamp()})
            row = {"archived": True}
        else:
            tasks.update(db, "templates", id, {"name": tasks.text(data.get("name", old["name"]), 100), "notes": tasks.text(data.get("notes", old["notes"]), 2000, True)})
            if "items" in data:
                save_items(db, id, data["items"])
            row = template(db, id)
    return jsonify(data=row)


@bp.post("/templates/seed")
def seed():
    # Explicit user action; examples never appear as real scheduled tasks.
    with tx() as db:
        for name, titles in (("School day", ["Pack school bag", "Review class notes"]), ("Weekend", ["Plan the week", "Make time for a hobby"]), ("Exam week", ["Physics revision", "Practice questions"])):
            if db.execute("SELECT 1 FROM templates WHERE uid=? AND name=? AND del_at IS NULL", (g.user["id"], name)).fetchone():
                continue
            row = tasks.entity({"uid": g.user["id"], "name": name, "notes": "Editable example"})
            tasks.insert(db, "templates", row)
            save_items(db, row["id"], [{"task": {"title": title}} for title in titles])
    return jsonify(data={"seeded": True})


def preview(db, id, value):
    row = template(db, id)
    start = day(value)
    out = []
    for item in row["items"]:
        task = dict(item["task"])
        rule = dict(task["rule"])
        rule["anchor_date"] = (start + timedelta(days=item["day_offset"])).isoformat()
        rule.pop("effective_date", None)
        rule["end_date"] = None
        task["rule"] = rule
        out.append(task)
    return out


@bp.post("/templates/<id>/<action>")
def use_template(id, action):
    if action not in ("preview", "apply"):
        raise Error("Route not found.", "not_found", 404)
    data = req()
    with tx() as db:
        vals = preview(db, id, data.get("start_date"))
        if action == "preview":
            return jsonify(data={"tasks": vals, "template_ver": template(db, id)["ver"]})
        tasks.check_ver(template(db, id), data)
        op = tasks.text(data.get("op_id"), 80)
        old = db.execute("SELECT * FROM template_runs WHERE op_id=?", (op,)).fetchone()
        if old:
            if old["template_id"] != id or old["start_date"] != data["start_date"]:
                raise Error("Operation ID was reused.", "conflict", 409)
            ids = json.loads(old["created_ids_json"])
        else:
            ids = [tasks.create(db, task, g.user["id"])["id"] for task in vals]
            db.execute("INSERT INTO template_runs VALUES (?,?,?,?,?,?)", (uid(), id, data["start_date"], op, json.dumps(ids), stamp()))
    return jsonify(data={"created_ids": ids})


@bp.route("/focus/sessions", methods=["GET", "POST"])
def sessions():
    if request.method == "POST":
        with tx() as db:
            row = focus.start(db, g.user["id"], req())
        return jsonify(data=focus.view(row)), 201
    return collection(get_db(), "SELECT * FROM focus_sessions WHERE uid=? ORDER BY ct DESC,id", [g.user["id"]], lambda r: focus.view(dict(r)))


@bp.get("/focus/sessions/<id>")
def session(id):
    return jsonify(data=focus.view(focus.owned(get_db(), id, g.user["id"])))


@bp.post("/focus/sessions/<id>/events")
def focus_event(id):
    with tx() as db:
        row = focus.change(db, id, g.user["id"], req())
    return jsonify(data=focus.view(row))


def countdown(row):
    row = dict(row)
    row["days_remaining"] = (day(row["target_date"]) - today()).days
    row["seconds_remaining"] = int((datetime.fromisoformat(row["target_date"] + "T" + row["target_time"]).replace(tzinfo=TZ) - now()).total_seconds()) if row["target_time"] else None
    return row


def countdown_vals(db, data, old=None):
    row = dict(old or {}, **data)
    cat = row.get("cat_id")
    if cat:
        tasks.owned(db, "categories", cat, g.user["id"])
    return {"title": tasks.text(row.get("title")), "target_date": day(row.get("target_date")).isoformat(), "target_time": tasks.time(row.get("target_time")), "cat_id": cat}


@bp.route("/countdowns", methods=["GET", "POST"])
def countdowns():
    if request.method == "GET":
        return collection(get_db(), "SELECT * FROM countdowns WHERE uid=? AND del_at IS NULL ORDER BY target_date,target_time,id", [g.user["id"]], countdown)
    with tx() as db:
        row = tasks.entity(dict(countdown_vals(db, req()), uid=g.user["id"]))
        tasks.insert(db, "countdowns", row)
        row = countdown(db.execute("SELECT * FROM countdowns WHERE id=?", (row["id"],)).fetchone())
    return jsonify(data=row), 201


@bp.route("/countdowns/<id>", methods=["PATCH", "DELETE"])
def countdown_item(id):
    data = req()
    with tx() as db:
        old = owned(db, "countdowns", id)
        tasks.check_ver(old, data)
        tasks.update(db, "countdowns", id, {"del_at": stamp()} if request.method == "DELETE" else countdown_vals(db, data, old))
        row = countdown(db.execute("SELECT * FROM countdowns WHERE id=?", (id,)).fetchone())
    return jsonify(data=row)


@bp.route("/reviews/<value>", methods=["GET", "PUT"])
@bp.route("/rest-days/<value>", methods=["GET", "PUT", "DELETE"])
def dated(value):
    value = day(value).isoformat()
    tab = "reviews" if "/reviews/" in request.path else "rest_days"
    db, owner = get_db(), g.user["id"]
    old = db.execute("SELECT * FROM " + tab + " WHERE uid=? AND date=?", (owner, value)).fetchone()
    if request.method == "GET":
        return jsonify(data=dict(old) if old and not old["del_at"] else None)
    data = req()
    with tx() as db:
        # Re-read under the write lock before checking versions.
        old = db.execute("SELECT * FROM " + tab + " WHERE uid=? AND date=?", (owner, value)).fetchone()
        if old:
            tasks.check_ver(old, data)
        if request.method == "DELETE":
            if old:
                tasks.update(db, tab, old["id"], {"del_at": stamp()})
            row = None
        else:
            vals = {"note": tasks.text(data.get("note", ""), 5000, True), "mood": tasks.text(data.get("mood", ""), 40, True)} if tab == "reviews" else {"reason": tasks.text(data.get("reason", ""), 500, True)}
            vals["del_at"] = None
            if old:
                tasks.update(db, tab, old["id"], vals)
                id = old["id"]
            else:
                row = tasks.entity(dict(vals, uid=owner, date=value))
                id = row["id"]
                tasks.insert(db, tab, row)
            row = dict(db.execute("SELECT * FROM " + tab + " WHERE id=?", (id,)).fetchone())
    return jsonify(data=row)
