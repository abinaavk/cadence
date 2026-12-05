from datetime import datetime, timedelta
from urllib.parse import urlsplit

from flask import Blueprint, current_app, g, jsonify, request

from ...common import Error, now, stamp, uid
from ...db import get_db, tx
from ...services import reminders, sync, tasks

bp = Blueprint("push", __name__, url_prefix="/api/v1")


def req():
    return tasks.body_obj(request.get_json())


@bp.get("/push/key")
def key():
    return jsonify(data={"public_key": current_app.config.get("VAPID_PUBLIC_KEY"), "configured": bool(current_app.config.get("VAPID_PUBLIC_KEY") and current_app.config.get("VAPID_PRIVATE_KEY"))})


@bp.post("/push/subscriptions")
def subscribe():
    data = req()
    endpoint = tasks.text(data.get("endpoint"), 2048)
    try:
        url = urlsplit(endpoint)
        host = url.hostname or ""
        allowed = host in ("fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com") or host.endswith(".push.apple.com") or host.endswith(".notify.windows.com")
        if url.scheme != "https" or not allowed or url.username or url.password or url.port not in (None, 443) or url.fragment:
            raise ValueError()
    except ValueError:
        raise Error("Use a supported browser push endpoint.")
    keys = tasks.body_obj(data.get("keys"))
    import base64
    try:
        for name, size in (("p256dh", 65), ("auth", 16)):
            raw = tasks.text(keys.get(name), 200)
            if len(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))) != size:
                raise ValueError()
    except (ValueError, TypeError):
        raise Error("Invalid push subscription keys.")
    with tx() as db:
        sync.device(db, data.get("device_id"), g.user["id"])
        old = db.execute("SELECT * FROM push_subs WHERE endpoint=?", (endpoint,)).fetchone()
        if old and (old["uid"] != g.user["id"] or old["device_id"] != data["device_id"]):
            raise Error("This subscription belongs to another device.", "conflict", 409)
        id = old["id"] if old else uid()
        db.execute("INSERT INTO push_subs(id,uid,device_id,endpoint,p256dh,auth,ct) VALUES(?,?,?,?,?,?,?) ON CONFLICT(endpoint) DO UPDATE SET p256dh=excluded.p256dh,auth=excluded.auth,enabled=1", (id, g.user["id"], data["device_id"], endpoint, keys["p256dh"], keys["auth"], stamp()))
    return jsonify(data={"id": id, "enabled": True}), 201


@bp.delete("/push/subscriptions/<id>")
def unsubscribe(id):
    with tx() as db:
        db.execute("UPDATE push_subs SET enabled=0 WHERE id=? AND uid=?", (id, g.user["id"]))
    return jsonify(data={"enabled": False})


@bp.post("/push/test")
def test():
    data = req()
    with tx() as db:
        sync.device(db, data.get("device_id"), g.user["id"])
        sub = db.execute("SELECT * FROM push_subs WHERE uid=? AND device_id=? AND enabled=1", (g.user["id"], data.get("device_id"))).fetchone()
        if not sub:
            raise Error("Enable reminders on this device first.")
        if sub["last_test"] and datetime.fromisoformat(sub["last_test"]) > now() - timedelta(minutes=1):
            raise Error("Wait one minute before another test.", "throttled", 429)
        db.execute("UPDATE push_subs SET last_test=? WHERE id=?", (stamp(), sub["id"]))
    reminders.send(dict(sub), {"title": "Cadence reminders", "body": "Your test reminder is here.", "tag": "cadence-test", "url": "/settings"})
    return jsonify(data={"sent": True})


def values(data, task, old=None):
    row = dict(old or {}, **data)
    lead = tasks.integer(row.get("lead_min", 0), 0, 10080)
    tm = tasks.time(row.get("local_time"))
    if not tm and not task["due_time"]:
        raise Error("Choose a reminder time for an untimed task.")
    enabled = row.get("enabled", True)
    if enabled not in (True, False, 0, 1):
        raise Error("Use enabled true or false.")
    return {"lead_min": lead, "local_time": tm, "enabled": int(enabled)}


@bp.route("/tasks/<id>/reminders", methods=["GET", "POST"])
def rules(id):
    owner, db = g.user["id"], get_db()
    task = tasks.owned(db, "tasks", id, owner)
    if request.method == "GET":
        return jsonify(data=[dict(x) for x in db.execute("SELECT * FROM reminders WHERE tid=? AND del_at IS NULL", (id,))], meta={"cursor": None, "has_more": False})
    with tx() as db:
        if db.execute("SELECT count(*) FROM reminders WHERE tid=? AND del_at IS NULL", (id,)).fetchone()[0] >= 5:
            raise Error("Use at most five reminders per task.")
        row = tasks.entity(dict(values(req(), task), tid=id))
        tasks.insert(db, "reminders", row)
        row = dict(db.execute("SELECT * FROM reminders WHERE id=?", (row["id"],)).fetchone())
    return jsonify(data=row), 201


@bp.route("/reminders/<id>", methods=["PATCH", "DELETE"])
def rule(id):
    data = req()
    with tx() as db:
        old = db.execute("SELECT r.* FROM reminders r JOIN tasks t ON t.id=r.tid WHERE r.id=? AND t.uid=? AND r.del_at IS NULL", (id, g.user["id"])).fetchone()
        if not old:
            raise Error("Reminder not found.", "not_found", 404)
        tasks.check_ver(old, data)
        task = tasks.owned(db, "tasks", old["tid"], g.user["id"])
        tasks.update(db, "reminders", id, {"del_at": stamp(), "enabled": 0} if request.method == "DELETE" else values(data, task, dict(old)))
        row = dict(db.execute("SELECT * FROM reminders WHERE id=?", (id,)).fetchone())
    return jsonify(data=row)
