from datetime import datetime, timezone

import pytest

from cadence.db import get_db


def test_weekday_api_and_idempotent_generation(api):
    task = api.create(rule={"kind": "weekdays", "anchor_date": "2026-12-07", "weekdays": 5})
    assert task["cadence"] == "day"
    rows = api.rows()
    assert [x["orig_date"] for x in rows] == ["2026-12-07", "2026-12-09"]
    ids = [x["id"] for x in rows]
    for i in range(2):
        assert api.call("POST", "/occurrences/ensure", {"from": "2026-12-07", "to": "2026-12-13"}).status_code == 200
    assert [x["id"] for x in api.rows()] == ids


def test_complete_undo_history_and_subtask_reset(api):
    api.create(subtasks=["Read", "Practice"], rule={"kind": "daily", "anchor_date": "2026-12-07"})
    first, second = api.rows()[:2]
    sub = first["subtasks"][0]
    assert api.call("PUT", "/occurrence-subtasks/" + sub["id"] + "/completion", {"base_ver": sub["ver"]}).status_code == 200
    first = api.call("GET", "/occurrences/" + first["id"]).json["data"]
    url = "/occurrences/" + first["id"] + "/completion"
    done = api.call("PUT", url, {"base_ver": first["ver"]})
    assert done.status_code == 200
    again = api.call("PUT", url, {"base_ver": first["ver"]})
    assert again.json["data"]["ver"] == done.json["data"]["ver"]
    undo = api.call("DELETE", url, {"base_ver": done.json["data"]["ver"]})
    assert undo.json["data"]["status"] == "pending"
    kinds = [x["kind"] for x in api.call("GET", "/occurrences/" + first["id"] + "/history").json["data"]]
    assert kinds == ["subtask_checked", "completed", "completion_undone"]
    next_row = api.call("GET", "/occurrences/" + second["id"]).json["data"]
    assert next_row["subtasks"][0]["done_at"] is None


def test_carry_skip_reschedule_preserve_obligations(api):
    api.create(rule={"kind": "daily", "anchor_date": "2026-12-06"})
    old = api.rows("2026-12-06", "2026-12-07")[0]
    url = "/occurrences/" + old["id"]
    moved = api.call("PUT", url + "/schedule", {"base_ver": old["ver"], "plan_date": "2026-12-07", "mode": "carry"}).json["data"]
    rows = api.rows("2026-12-07", "2026-12-07")
    assert len(rows) == 2
    assert moved["orig_date"] == "2026-12-06"
    skip = api.call("PUT", url + "/skip", {"base_ver": moved["ver"], "reason": "Rest"}).json["data"]
    assert skip["status"] == "skipped"
    undo = api.call("DELETE", url + "/skip", {"base_ver": skip["ver"]}).json["data"]
    later = api.call("PUT", url + "/schedule", {"base_ver": undo["ver"], "plan_date": "2026-12-10"}).json["data"]
    assert later["id"] == old["id"] and later["orig_date"] == old["orig_date"]


def test_series_edit_preserves_completed_and_touched(api):
    task = api.create(rule={"kind": "daily", "anchor_date": "2026-12-06"}, subtasks=["Old checklist"])
    rows = api.rows("2026-12-06", "2026-12-13")
    yesterday, mon, tue = rows[:3]
    assert api.call("PUT", "/occurrences/" + mon["id"] + "/completion", {"base_ver": mon["ver"]}).status_code == 200
    assert api.call("PATCH", "/occurrences/" + tue["id"], {"base_ver": tue["ver"], "title": "Custom"}).status_code == 200
    edit = api.call("PATCH", "/tasks/" + task["id"], {"base_ver": task["ver"], "effective_date": "2026-12-07", "title": "New title", "subtasks": ["New checklist"], "rule": {"kind": "weekdays", "anchor_date": "2026-12-06", "weekdays": 5}})
    assert edit.status_code == 200, edit.json
    rows = api.rows("2026-12-06", "2026-12-13")
    assert [x["orig_date"] for x in rows] == ["2026-12-06", "2026-12-07", "2026-12-08", "2026-12-09"]
    assert rows[0]["title"] == "Physics revision"  # Past snapshot retained.
    assert rows[1]["title"] == "Physics revision" and rows[1]["status"] == "done"
    assert rows[2]["title"] == "Custom"
    assert rows[3]["title"] == "New title" and rows[3]["subtasks"][0]["title"] == "New checklist"
    assert api.call("POST", "/occurrences/ensure", {"from": "2026-12-06", "to": "2026-12-13"}).status_code == 200
    assert len(api.rows("2026-12-06", "2026-12-13")) == 4


def test_versions_rollback_and_archive(app, api):
    task = api.create()
    row = api.rows()[0]
    assert api.call("PATCH", "/occurrences/" + row["id"], {"base_ver": 99, "title": "stale"}).status_code == 409
    assert api.call("PATCH", "/tasks/" + task["id"], {"base_ver": task["ver"], "effective_date": "2026-12-07", "title": "bad edit", "subtasks": [""]}).status_code == 400
    assert api.call("GET", "/tasks/" + task["id"]).json["data"]["title"] == task["title"]
    assert api.call("PUT", "/occurrences/" + row["id"] + "/completion", {"base_ver": row["ver"]}).status_code == 200
    assert api.call("DELETE", "/tasks/" + task["id"], {"base_ver": task["ver"]}).status_code == 200
    assert api.rows()[0]["status"] == "done"
    assert api.call("GET", "/tasks").json["data"] == []


def test_archive_cancels_only_untouched_future(api):
    task = api.create(rule={"kind": "daily", "anchor_date": "2026-12-06"})
    assert api.call("DELETE", "/tasks/" + task["id"], {"base_ver": task["ver"]}).status_code == 200
    assert [x["orig_date"] for x in api.rows("2026-12-06", "2026-12-13")] == ["2026-12-06"]
    api.call("POST", "/occurrences/ensure", {"from": "2026-12-07", "to": "2026-12-13"})
    assert api.rows() == []


def test_categories_search_and_snapshot(api):
    cat = api.call("POST", "/categories", {"name": "Study", "color": "#123456"}).json["data"]
    task = api.create(cat_id=cat["id"])
    assert len(api.call("GET", "/tasks?q=physics&category=" + cat["id"]).json["data"]) == 1
    assert api.call("POST", "/categories", {"name": "study"}).status_code == 409
    assert api.call("DELETE", "/categories/" + cat["id"], {"base_ver": cat["ver"]}).status_code == 200
    assert api.call("GET", "/tasks/" + task["id"]).json["data"]["cat_id"] is None
    assert api.rows()[0]["cat_name"] == "Study"


def test_subtask_definition_changes_preserve_history(api):
    task = api.create(subtasks=["Read"], rule={"kind": "daily", "anchor_date": "2026-12-06"})
    sub = task["subtasks"][0]
    assert api.call("PATCH", "/subtasks/" + sub["id"], {"base_ver": sub["ver"], "title": "Practice"}).status_code == 200
    rows = api.rows("2026-12-06", "2026-12-07")
    assert rows[0]["subtasks"][0]["title"] == "Read"
    assert rows[1]["subtasks"][0]["title"] == "Practice"


def test_india_midnight_and_due_time(app, api):
    api.create(rule={"kind": "none", "anchor_date": "2026-12-07"}, due_time="23:59")
    app.config["CLOCK"] = lambda: datetime(2026, 12, 7, 18, 29, tzinfo=timezone.utc)
    assert not api.rows()[0]["overdue"]
    app.config["CLOCK"] = lambda: datetime(2026, 12, 7, 18, 30, tzinfo=timezone.utc)
    assert api.rows()[0]["overdue"]
    # New tasks with an omitted anchor use India's new local day.
    task = api.create(rule={"kind": "none"})
    assert task["rule"]["anchor_date"] == "2026-12-08"


@pytest.mark.parametrize("policy,status,plan", [("carry", "pending", "2026-12-07"), ("skip", "skipped", "2026-12-06")])
def test_automatic_missed_policies(api, policy, status, plan):
    api.create(missed_policy=policy, rule={"kind": "none", "anchor_date": "2026-12-06"})
    api.call("POST", "/occurrences/ensure", {"from": "2026-12-06", "to": "2026-12-07"})
    row = api.rows("2026-12-06", "2026-12-07")[0]
    assert row["status"] == status and row["plan_date"] == plan and row["orig_date"] == "2026-12-06"


@pytest.mark.parametrize("payload", [{"title": ""}, {"title": "x", "due_time": "24:01"}, {"title": "x", "est_min": -1}, {"title": "x", "priority": "bad"}, {"title": "x", "subtasks": "not a list"}])
def test_invalid_create_rolls_back(app, api, payload):
    assert api.call("POST", "/tasks", payload).status_code == 400
    with app.app_context():
        assert get_db().execute("SELECT count(*) FROM tasks").fetchone()[0] == 0


def test_pagination_date_bounds_and_reads_are_read_only(app, api):
    api.create(rule={"kind": "daily", "anchor_date": "2026-12-07"})
    res = api.call("GET", "/occurrences?from=2026-12-07&to=2026-12-13&limit=2").json
    assert len(res["data"]) == 2 and res["meta"]["has_more"]
    assert api.call("GET", "/occurrences?from=2026-12-07&to=2028-12-13").status_code == 400
    assert api.call("GET", "/tasks?limit=201").status_code == 400
    with app.app_context():
        before = get_db().execute("SELECT count(*) FROM occurrences").fetchone()[0]
    assert api.rows("2027-03-01", "2027-03-07") == []
    with app.app_context():
        assert get_db().execute("SELECT count(*) FROM occurrences").fetchone()[0] == before


def test_unknown_and_foreign_record_ids(api):
    assert api.call("GET", "/tasks/unknown").status_code == 404
    assert api.call("GET", "/occurrences/unknown").status_code == 404
    assert api.call("PATCH", "/categories/unknown", {"base_ver": 1, "name": "x"}).status_code == 404
