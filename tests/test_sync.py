from uuid import uuid4

from conftest import API
from cadence.db import tx


def register(api):
    res = api.call("POST", "/devices", {"name": "Test browser"})
    assert res.status_code == 201
    return res.json["data"]["id"]


def send(api, did, ops=None, **kw):
    return api.call("POST", "/sync", {"device_id": did, "operations": ops or [], **kw})


def operation(path, method, body):
    return {"id": str(uuid4()), "path": path, "method": method, "body": body}


def test_replay_dedup_conflicts_and_dependencies(api):
    did = register(api)
    op = operation("/tasks", "POST", {"title": "Offline task", "rule": {"kind": "none", "anchor_date": "2026-12-07"}})
    one = send(api, did, [op]).json["data"]
    two = send(api, did, [op], epoch=one["epoch"]).json["data"]
    assert one["results"] == two["results"]
    assert len(api.rows()) == 1
    changed = dict(op, body={**op["body"], "title": "Different"})
    assert send(api, did, [changed]).json["data"]["results"][0]["error"]["code"] == "op_reused"
    row = api.rows()[0]
    api.call("PUT", "/occurrences/" + row["id"] + "/schedule", {"base_ver": row["ver"], "plan_date": "2026-12-08"})
    stale = operation("/occurrences/" + row["id"], "PATCH", {"base_ver": row["ver"], "title": "Offline edit"})
    later = operation("/tasks", "POST", {"title": "Dependent task"})
    out = send(api, did, [stale, later]).json["data"]["results"]
    assert [r["status"] for r in out] == ["conflict", "waiting"]
    assert out[0]["error"]["fields"]["current"]["plan_date"] == "2026-12-08"
    assert len(api.rows()) == 1


def test_feed_tombstones_cursor_and_revocation(api, app):
    did = register(api)
    init = send(api, did).json["data"]
    task = api.create()
    row = api.rows()[0]
    api.call("DELETE", "/occurrences/" + row["id"], {"base_ver": row["ver"]})
    feed = send(api, did, epoch=init["epoch"]).json["data"]
    assert not feed["rebootstrap"]
    assert any(c["entity"] == "occurrences" and c["body"]["status"] == "cancelled" and c["del_at"] for c in feed["changes"])
    assert any(c["entity"] == "rules" for c in feed["changes"])
    with app.app_context(), tx() as db:
        db.execute("UPDATE sync_state SET floor=?", (feed["cursor"],))
    assert send(api, did, epoch=init["epoch"], cursor=0).json["data"]["rebootstrap"]
    api.call("DELETE", "/devices/" + did, {})
    assert send(api, did).status_code == 403


def test_expired_session_cannot_replay_or_lose_pending(api, app):
    did = register(api)
    op = operation("/tasks", "POST", {"title": "Keep offline"})
    with app.app_context(), tx() as db:
        db.execute("UPDATE sessions SET expires_at='2020-01-01'")
    assert send(api, did, [op]).status_code == 401
    other = API(app)
    assert send(other, did, [op]).json["data"]["results"][0]["status"] == "applied"
    assert len(other.rows()) == 1


def test_sync_checklists_and_rollback(api):
    did = register(api)
    api.create(subtasks=["Read"])
    row = api.rows()[0]
    sub = row["subtasks"][0]
    op = operation("/occurrence-subtasks/" + sub["id"] + "/completion", "PUT", {"base_ver": sub["ver"]})
    assert send(api, did, [op]).json["data"]["results"][0]["status"] == "applied"
    assert api.rows()[0]["subtasks"][0]["done_at"]
    bad = operation("/tasks", "POST", {"title": "Rollback", "subtasks": [""]})
    assert send(api, did, [bad]).json["data"]["results"][0]["status"] == "rejected"
    assert len(api.rows()) == 1
