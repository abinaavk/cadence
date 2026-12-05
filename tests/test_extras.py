import json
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


def test_focus_pause_reload_resume_stop_accounting(api, app):
    api.create()
    row = api.rows()[0]
    data = {"oid": row["id"], "goal_sec": 120, "op_id": op()}
    focus = api.call("POST", "/focus/sessions", data).json["data"]
    assert api.call("POST", "/focus/sessions", data).json["data"]["id"] == focus["id"]
    assert api.call("POST", "/focus/sessions", {**data, "op_id": op()}).status_code == 409
    start = app.config["CLOCK"]()
    app.config["CLOCK"] = lambda: start + timedelta(seconds=30)
    pause = {"kind": "pause", "base_ver": focus["ver"], "op_id": op()}
    focus = api.call("POST", "/focus/sessions/" + focus["id"] + "/events", pause).json["data"]
    assert focus["actual_sec"] == 30
    assert api.call("POST", "/focus/sessions/" + focus["id"] + "/events", pause).json["data"]["actual_sec"] == 30
    app.config["CLOCK"] = lambda: start + timedelta(seconds=90)
    assert api.call("GET", "/focus/sessions/" + focus["id"]).json["data"]["actual_sec"] == 30
    focus = api.call("POST", "/focus/sessions/" + focus["id"] + "/events", {"kind": "resume", "base_ver": focus["ver"], "op_id": op()}).json["data"]
    app.config["CLOCK"] = lambda: start + timedelta(seconds=110)
    focus = api.call("POST", "/focus/sessions/" + focus["id"] + "/events", {"kind": "stop", "base_ver": focus["ver"], "op_id": op()}).json["data"]
    assert focus["actual_sec"] == 50 and focus["state"] == "done"
    stats = api.call("GET", "/stats?from=2026-12-07&to=2026-12-07").json["data"]
    assert stats["focus_seconds"] == 50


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
