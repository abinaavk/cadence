import hashlib
import json
from datetime import datetime, timedelta

from flask import Blueprint, g, jsonify, request, send_file, make_response
from werkzeug.security import check_password_hash

from ...common import Error, now, stamp, uid
from ...db import get_db, tx
from ...services import tasks, transfer as svc

bp = Blueprint("transfer", __name__, url_prefix="/api/v1")


@bp.get("/export")
def export():
    fmt = tasks.enum(request.args.get("format", "json"), ("json", "csv"))
    # A read transaction gives all related rows one consistent snapshot.
    db = get_db()
    db.execute("BEGIN")
    try:
        data = svc.package(db, g.user["id"], snapshot=True)
    finally:
        db.rollback()
    content = svc.encode(data) if fmt == "json" else svc.csv_dump(data)
    res = make_response(content)
    res.mimetype = "application/json" if fmt == "json" else "text/csv"
    res.headers["Content-Disposition"] = 'attachment; filename="cadence-export.' + fmt + '"'
    return res


@bp.post("/imports/preview")
def preview():
    data = tasks.body_obj(request.get_json())
    fmt = tasks.enum(data.get("format"), ("json", "csv"))
    content = data.get("content")
    if not isinstance(content, str) or len(content.encode()) > 12 * 1024 * 1024:
        raise Error("Use an export of at most 12 MB.")
    cfg = svc.validate(svc.normalize(svc.decode(content, fmt), g.user["id"]), g.user["id"])
    row = {"id": uid(), "uid": g.user["id"], "format": fmt, "file_hash": hashlib.sha256(content.encode()).hexdigest(), "mode": "replace", "state": "preview", "ct": stamp()}
    with tx() as db:
        row["preview_json"] = json.dumps({"data": cfg, "base_hash": svc.fingerprint(db, g.user["id"])})
        tasks.insert(db, "imports", row)
    return jsonify(data={"id": row["id"], "mode": "replace", "counts": {k: len(v) for k, v in cfg["tables"].items()}, "omissions": svc.OMITTED if fmt == "csv" else [], "warning": "Commit replaces the imported sections of your personal data. A database backup is created first. Active imported timers are paused. CSV keeps existing settings and templates, and removes task reminders."}), 201


@bp.post("/imports/<id>/commit")
def commit(id):
    data = tasks.body_obj(request.get_json())
    op = tasks.text(data.get("op_id"), 80)
    if data.get("confirm_replace") is not True:
        raise Error("Confirm the reviewed replacement before importing.")
    old = get_db().execute("SELECT * FROM imports WHERE id=? AND uid=?", (id, g.user["id"])).fetchone()
    if not old:
        raise Error("Import not found.", "not_found", 404)
    if old["state"] == "applied":
        if old["applied_op_id"] != op:
            raise Error("This preview was already applied.", "conflict", 409)
        return jsonify(data={"applied": True})
    snap = svc.backup(g.user["id"])
    with tx() as db:
        old = db.execute("SELECT * FROM imports WHERE id=? AND uid=?", (id, g.user["id"])).fetchone()
        if old["state"] != "preview":
            raise Error("This preview was already applied.", "conflict", 409)
        preview = json.loads(old["preview_json"])
        if preview["base_hash"] != svc.fingerprint(db, g.user["id"]):
            raise Error("Your data changed since preview. Generate a new preview.", "conflict", 409)
        tasks.insert(db, "backups", snap)
        svc.replace(db, preview["data"], g.user["id"])
        db.execute("UPDATE imports SET state='applied',applied_op_id=? WHERE id=?", (op, id))
    return jsonify(data={"applied": True, "backup_id": snap["id"]})


@bp.route("/backups", methods=["GET", "POST"])
def backups():
    if request.method == "POST":
        row = svc.backup(g.user["id"])
        with tx() as db:
            tasks.insert(db, "backups", row)
        return jsonify(data={k: v for k, v in row.items() if k != "file_key"}), 201
    return jsonify(data=[{k: v for k, v in dict(row).items() if k != "file_key"} for row in get_db().execute("SELECT * FROM backups WHERE uid=? ORDER BY ct DESC LIMIT 200", (g.user["id"],))], meta={"cursor": None, "has_more": False})


@bp.post("/backups/<id>/unlock")
def unlock(id):
    data = tasks.body_obj(request.get_json())
    if not check_password_hash(g.user["pw_hash"], tasks.text(data.get("password"), 128)):
        raise Error("Password is incorrect.", "login_failed", 401)
    with tx() as db:
        db.execute("INSERT INTO backup_grants(session_id,expires_at) VALUES(?,?) ON CONFLICT(session_id) DO UPDATE SET expires_at=excluded.expires_at", (g.sess["id"], (now() + timedelta(minutes=5)).isoformat()))
    return jsonify(data={"unlocked": True})


@bp.get("/backups/<id>/download")
def download(id):
    db = get_db()
    grant = db.execute("SELECT * FROM backup_grants WHERE session_id=? AND expires_at>?", (g.sess["id"], stamp())).fetchone()
    if not grant:
        raise Error("Confirm your password before downloading a database backup.", "reauth", 403)
    row = db.execute("SELECT * FROM backups WHERE id=? AND uid=? AND state='ready'", (id, g.user["id"])).fetchone()
    if not row:
        raise Error("Backup not found.", "not_found", 404)
    path = svc.backup_dir() / row["file_key"]
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != row["checksum"]:
        raise Error("Backup integrity check failed.", "backup_integrity", 409)
    return send_file(path, as_attachment=True, download_name="cadence-backup.sqlite", mimetype="application/vnd.sqlite3")
