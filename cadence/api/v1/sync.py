import json

from flask import Blueprint, g, jsonify, request

from ...common import Error, stamp, uid
from ...db import get_db, tx
from ...services import sync as svc, tasks

bp = Blueprint("sync", __name__, url_prefix="/api/v1")


@bp.route("/devices", methods=["GET", "POST"])
def devices():
    if request.method == "GET":
        return jsonify(data=[dict(x) for x in get_db().execute("SELECT * FROM devices WHERE uid=? ORDER BY last_seen_at DESC", (g.user["id"],))], meta={"has_more": False, "cursor": None})
    data = tasks.body_obj(request.get_json())
    with tx() as db:
        id = data.get("id") or uid()
        tasks.text(id, 80)
        old = db.execute("SELECT * FROM devices WHERE id=?", (id,)).fetchone()
        if old:
            svc.device(db, id, g.user["id"])
            db.execute("UPDATE devices SET last_seen_at=? WHERE id=?", (stamp(), id))
        else:
            db.execute("INSERT INTO devices(id,uid,name,last_seen_at) VALUES(?,?,?,?)", (id, g.user["id"], tasks.text(data.get("name", "This browser"), 80), stamp()))
        row = svc.device(db, id, g.user["id"])
    return jsonify(data=row), 201


@bp.delete("/devices/<id>")
def revoke(id):
    with tx() as db:
        svc.device(db, id, g.user["id"])
        db.execute("UPDATE devices SET revoked_at=? WHERE id=?", (stamp(), id))
        db.execute("UPDATE push_subs SET enabled=0 WHERE device_id=?", (id,))
    return jsonify(data={"revoked": True})


@bp.post("/sync")
def sync():
    data = tasks.body_obj(request.get_json())
    db, owner = get_db(), g.user["id"]
    did = data.get("device_id")
    svc.device(db, did, owner)
    state = dict(db.execute("SELECT * FROM sync_state WHERE id=1").fetchone())
    cursor = data.get("cursor", 0)
    tasks.integer(cursor, 0, 2 ** 53 - 1)
    top = db.execute("SELECT coalesce(max(seq),0) FROM changes").fetchone()[0]
    fresh = data.get("epoch") != state["epoch"] or cursor < state["floor"] or cursor > top
    # Never discard a client's pending operations when a cursor expires.
    results = svc.replay(owner, did, data.get("operations", []))
    if fresh:
        return jsonify(data={"epoch": state["epoch"], "rebootstrap": True, "cursor": 0, "results": results, "changes": [], "has_more": False})
    rows = db.execute("SELECT * FROM changes WHERE uid=? AND seq>? ORDER BY seq LIMIT 501", (owner, cursor)).fetchall()
    more, rows = len(rows) > 500, rows[:500]
    changes = [{**dict(x), "body": json.loads(x["body_json"])} for x in rows]
    for row in changes:
        del row["body_json"]
    end = rows[-1]["seq"] if rows else cursor
    with tx() as db:
        db.execute("UPDATE devices SET ack_seq=?,last_seen_at=? WHERE id=?", (end, stamp(), did))
    return jsonify(data={"epoch": state["epoch"], "rebootstrap": False, "cursor": end, "results": results, "changes": changes, "has_more": more})
