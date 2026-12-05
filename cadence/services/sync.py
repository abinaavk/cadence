"""Bounded, device-aware outbox replay. Each operation is one transaction."""
import hashlib
import json
import re
import sqlite3

from ..common import Error, stamp
from ..db import tx
from . import tasks as svc


def device(db, id, owner):
    row = db.execute("SELECT * FROM devices WHERE id=? AND uid=? AND revoked_at IS NULL", (id, owner)).fetchone()
    if row is None:
        raise Error("Register this device again.", "device_revoked", 403)
    return dict(row)


def apply(db, owner, op):
    path, method = op.get("path", ""), op.get("method")
    if not isinstance(path, str) or not isinstance(method, str):
        raise Error("Use a path and method for each operation.")
    data = svc.body_obj(op.get("body", {}))
    data = dict(data, op_id=op["id"])
    if path == "/tasks" and method == "POST":
        return svc.create(db, data, owner)
    match = re.fullmatch(r"/tasks/([\w-]+)", path)
    if match and method in ("PATCH", "DELETE"):
        return (svc.edit if method == "PATCH" else svc.archive)(db, match[1], data, owner)
    match = re.fullmatch(r"/occurrences/([\w-]+)(?:/(completion|skip|schedule))?", path)
    if match and method in ("PUT", "DELETE", "PATCH"):
        action = match[2] or ("edit" if method == "PATCH" else "cancel")
        if (match[2] and method == "PATCH") or (not match[2] and method == "PUT") or (action == "schedule" and method != "PUT"):
            raise Error("Unsupported offline action.")
        return svc.mutate_occurrence(db, match[1], data, owner, action, method == "DELETE" and bool(match[2]))
    match = re.fullmatch(r"/occurrence-subtasks/([\w-]+)/completion", path)
    if match and method in ("PUT", "DELETE"):
        row = db.execute("SELECT s.* FROM occ_subtasks s JOIN occurrences o ON o.id=s.oid JOIN tasks t ON t.id=o.tid WHERE s.id=? AND t.uid=?", (match[1], owner)).fetchone()
        if row is None:
            raise Error("Checklist item not found.", "not_found", 404)
        row = dict(row)
        svc.check_ver(row, data)
        parent = svc.occurrence(db, row["oid"], owner)
        if parent["status"] != "pending":
            raise Error("Only pending tasks can change their checklist.")
        svc.update(db, "occ_subtasks", row["id"], {"done_at": stamp() if method == "PUT" else None})
        svc.update(db, "occurrences", row["oid"], {"touched": 1})
        new = svc.occurrence(db, row["oid"], owner)
        svc.event(db, owner, "checklist_changed", parent, new, data, row["oid"])
        return new
    raise Error("This action requires a connection.")


def replay(owner, did, ops):
    if not isinstance(ops, list) or len(ops) > 100:
        raise Error("Send at most 100 operations.")
    results, failed = [], False
    for op in ops:
        svc.body_obj(op)
        id = svc.text(op.get("id"), 80)
        hashed = hashlib.sha256(json.dumps(op, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        if failed:
            results.append({"id": id, "status": "waiting"})
            continue
        try:
            with tx() as db:
                device(db, did, owner)
                old = db.execute("SELECT * FROM ops WHERE id=?", (id,)).fetchone()
                if old:
                    if old["uid"] != owner or old["device_id"] != did or old["req_hash"] != hashed:
                        raise Error("Operation ID was reused with different content.", "op_reused", 409)
                    result = json.loads(old["result_json"])
                else:
                    row = apply(db, owner, op)
                    result = {"id": id, "status": "applied", "data": row}
                    db.execute("INSERT INTO ops VALUES (?,?,?,?,?,?)", (id, owner, did, hashed, json.dumps(result), stamp()))
                results.append(result)
        except (Error, sqlite3.IntegrityError) as err:
            if not isinstance(err, Error):
                err = Error("This action conflicts with an existing item.", "constraint", 409)
            results.append({"id": id, "status": "conflict" if err.status == 409 else "rejected", "error": {"code": err.code, "message": err.msg, "fields": err.fields}})
            failed = True  # Preserve dependency order until explicit resolution.
    return results
