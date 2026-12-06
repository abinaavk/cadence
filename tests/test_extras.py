import json

import pytest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from cadence.db import get_db, tx


def op():
    return str(uuid4())


def test_parser_example_and_ambiguity(api):
    out = api.call("POST", "/quick-add/parse", {"text": "physics revision daily 6pm #study !high"}).json["data"]
    assert out["task"]["title"] == "Physics revision"
    assert out["task"]["rule"]["kind"] == "daily"
    assert out["task"]["due_time"] == "18:00"
    assert out["task"]["category_name"] == "study"
    assert out["task"]["priority"] == "high"
    assert len(api.rows()) == 0
    assert api.call("POST", "/quick-add/parse", {"text": "read weekly daily 6pm 9pm"}).json["data"]["warnings"]


def test_template_preview_apply_retry_and_atomic_validation(api):
    assert api.call("POST", "/templates/seed", {}).status_code == 200
    api.call("POST", "/templates/seed", {})
    rows = api.call("GET", "/templates").json["data"]
    assert len(rows) == 3
    row = rows[0]
    preview = api.call("POST", "/templates/" + row["id"] + "/preview", {"start_date": "2026-12-08"}).json["data"]
    assert all(t["rule"]["anchor_date"] == "2026-12-08" for t in preview["tasks"])
    assert len(api.rows()) == 0
    body = {"start_date": "2026-12-08", "base_ver": row["ver"], "op_id": op()}
    one = api.call("POST", "/templates/" + row["id"] + "/apply", body)
    two = api.call("POST", "/templates/" + row["id"] + "/apply", body)
    assert one.json == two.json
    assert len(api.rows()) == len(row["items"])
    assert api.call("POST", "/templates", {"name": "Bad", "items": [{"task": {"title": "Valid"}}, {"task": {"title": ""}}]}).status_code == 400
    assert len(api.call("GET", "/templates").json["data"]) == 3


def test_focus_removed_but_legacy_history_is_readable(api, app):
    from cadence.db import tx
    from cadence.services import focus
    api.create()
    row = api.rows()[0]
    data = {"oid": row["id"], "goal_sec": 120, "op_id": op()}
    assert api.call("POST", "/focus/sessions", data).status_code == 410
    assert api.call("GET", "/focus/sessions").json["data"] == []
    # Existing personal history remains readable/exportable after removal.
    with app.app_context():
        with tx() as db:
            old = focus.start(db, "user", data)
    res = api.call("POST", "/focus/sessions/" + old["id"] + "/events", {"kind": "resume", "base_ver": old["ver"], "op_id": op()})
    assert res.status_code == 410 and res.json["error"]["code"] == "feature_removed"
    assert api.call("GET", "/focus/sessions/" + old["id"]).status_code == 200
    assert api.call("GET", "/export?format=json").json["tables"]["focus_sessions"][0]["id"] == old["id"]


def test_rest_days_keep_rate_but_are_neutral(api):
    api.create(rule={"kind": "daily", "anchor_date": "2026-12-05"})
    rows = api.rows("2026-12-05", "2026-12-07")
    for row in (rows[0], rows[2]):
        api.call("PUT", "/occurrences/" + row["id"] + "/completion", {"base_ver": row["ver"]})
    rest = api.call("PUT", "/rest-days/2026-12-06", {"reason": "Rest"}).json["data"]
    stats = api.call("GET", "/stats?from=2026-12-05&to=2026-12-07").json["data"]
    assert stats["current_streak"] == 2
    assert stats["summary"]["done"] == 2 and stats["summary"]["total"] == 3
    assert stats["task_streaks"][0]["current"] == 2
    assert stats["days"][1]["neutral"]
    cells = api.call("GET", "/views/month?month=2026-12").json["data"]["cells"]
    assert cells[5]["rest"]
    assert api.call("DELETE", "/rest-days/2026-12-06", {"base_ver": rest["ver"]}).status_code == 200


def test_countdowns_and_unique_review(api):
    date = api.call("POST", "/countdowns", {"title": "Exam", "target_date": "2026-12-08"}).json["data"]
    assert date["days_remaining"] == 1 and date["seconds_remaining"] is None
    timed = api.call("POST", "/countdowns", {"title": "Deadline", "target_date": "2026-12-07", "target_time": "10:30"}).json["data"]
    assert timed["seconds_remaining"] == 3600
    review = api.call("PUT", "/reviews/2026-12-07", {"note": "A steady day"}).json["data"]
    assert api.call("PUT", "/reviews/2026-12-07", {"note": "Changed"}).status_code == 400
    saved = api.call("PUT", "/reviews/2026-12-07", {"note": "Changed", "base_ver": review["ver"]}).json["data"]
    assert saved["id"] == review["id"]
    assert api.call("GET", "/reviews/2026-12-07").json["data"]["note"] == "Changed"


@pytest.mark.parametrize("route,field", [("reviews", "note"), ("rest-days", "reason")])
def test_dated_note_conflict_is_json_and_preserves_latest(api, route, field):
    path = "/" + route + "/2026-12-07"
    first = api.call("PUT", path, {field: "First version"}).json["data"]
    latest = api.call("PUT", path, {field: "Saved elsewhere", "base_ver": first["ver"]}).json["data"]
    stale = api.call("PUT", path, {field: "My draft", "base_ver": first["ver"]})
    assert stale.status_code == 409
    assert stale.json["error"]["code"] == "conflict"
    assert stale.json["error"]["fields"]["current"] == latest
    assert api.call("GET", path).json["data"][field] == "Saved elsewhere"
    resolved = api.call("PUT", path, {field: "My draft", "base_ver": latest["ver"]})
    assert resolved.status_code == 200
    assert resolved.json["data"][field] == "My draft"
