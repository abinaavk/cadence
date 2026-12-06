import csv
import io
import json
import sqlite3
from pathlib import Path
from uuid import uuid4

from cadence.db import get_db


def preview(api, content, fmt="json"):
    return api.call("POST", "/imports/preview", {"format": fmt, "content": content})


def test_json_full_portable_roundtrip_and_backup(api, app, tmp_path):
    app.config["BACKUP_DIR"] = str(tmp_path / "backups")
    task = api.create(subtasks=["Check"], rule={"kind": "weekdays", "anchor_date": "2026-12-07", "weekdays": 5})
    row = api.rows()[0]
    api.call("PUT", "/occurrences/" + row["id"] + "/completion", {"base_ver": row["ver"]})
    api.call("POST", "/templates/seed", {})
    api.call("PUT", "/reviews/2026-12-07", {"note": "Steady"})
    api.call("POST", "/countdowns", {"title": "Exam", "target_date": "2027-01-01"})
    content = api.call("GET", "/export?format=json").text
    original = json.loads(content)
    assert not set(original["tables"]) & {"users", "sessions", "push_subs", "devices", "ops"}
    out = preview(api, content)
    assert out.status_code == 201, out.json
    body = {"confirm_replace": True, "op_id": str(uuid4())}
    commit = api.call("POST", "/imports/" + out.json["data"]["id"] + "/commit", body)
    assert commit.status_code == 200, commit.json
    assert api.call("POST", "/imports/" + out.json["data"]["id"] + "/commit", body).status_code == 200
    restored = api.call("GET", "/export?format=json").json
    for tab in original["tables"]:
        if tab == "events":
            assert [r["id"] for r in original["tables"][tab]] == [r["id"] for r in restored["tables"][tab]]
        else:
            assert original["tables"][tab] == restored["tables"][tab], tab
    with app.app_context():
        file = get_db().execute("SELECT file_key FROM backups").fetchone()[0]
        conn = sqlite3.connect(str(tmp_path / "backups" / file))
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        conn.close()


def test_csv_documented_subset_and_formula_protection(api, app, tmp_path):
    app.config["BACKUP_DIR"] = str(tmp_path / "backups")
    api.create(title="=SUM(A1:A2)")
    text = api.call("GET", "/export?format=csv").text
    rows = list(csv.DictReader(io.StringIO(text)))
    assert next(r for r in rows if r["row_type"] == "tasks")["title"].startswith("'=")
    out = preview(api, text, "csv")
    assert out.status_code == 201, out.json
    assert "Settings" in out.json["data"]["omissions"]
    assert api.call("POST", "/imports/" + out.json["data"]["id"] + "/commit", {"confirm_replace": True, "op_id": str(uuid4())}).status_code == 200
    assert api.rows()[0]["title"] == "=SUM(A1:A2)"


def test_invalid_import_and_stale_preview_leave_data_untouched(api, app, tmp_path):
    app.config["BACKUP_DIR"] = str(tmp_path / "backups")
    api.create()
    original = api.call("GET", "/export?format=json").text
    bad = json.loads(original)
    bad["tables"]["tasks"][0]["title"] = ""
    assert preview(api, json.dumps(bad)).status_code == 400
    bad = json.loads(original)
    bad["tables"]["occurrences"][0]["tid"] = "missing"
    assert preview(api, json.dumps(bad)).status_code == 400
    assert api.call("GET", "/export?format=json").text == original
    out = preview(api, original).json["data"]
    api.create(title="Keep this newer task")
    assert api.call("POST", "/imports/" + out["id"] + "/commit", {"confirm_replace": True, "op_id": str(uuid4())}).status_code == 409
    assert len(api.rows()) == 2


def test_backup_requires_reauthentication_and_restore_drill(api, app, tmp_path):
    app.config["BACKUP_DIR"] = str(tmp_path / "backups")
    api.create(title="Before backup")
    snap = api.call("POST", "/backups", {}).json["data"]
    url = "/backups/" + snap["id"]
    assert api.call("GET", url + "/download").status_code == 403
    assert api.call("POST", url + "/unlock", {"password": "my private password"}).status_code == 200
    assert api.call("GET", url + "/download").status_code == 200
    api.create(title="After backup")
    with app.app_context():
        key = get_db().execute("SELECT file_key FROM backups WHERE id=?", (snap["id"],)).fetchone()[0]
    result = app.test_cli_runner().invoke(args=["restore", str(tmp_path / "backups" / key), "--yes"])
    assert result.exit_code == 0, result.output
    with app.app_context():
        assert get_db().execute("SELECT count(*) FROM tasks").fetchone()[0] == 1
        assert get_db().execute("SELECT count(*) FROM sessions").fetchone()[0] == 0
        assert get_db().execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_import_ignores_credentials_and_rejects_unknown_tables(api):
    data = api.call("GET", "/export?format=json").json
    data["tables"]["users"] = [{"pw_hash": "malicious"}]
    assert preview(api, json.dumps(data)).status_code == 400


def test_legacy_running_focus_is_exported_as_paused_with_actual_time(api, app):
    from datetime import timedelta
    api.create()
    row = api.rows()[0]
    from cadence.db import tx
    from cadence.services import focus as legacy_focus
    with app.app_context():
        with tx() as db:
            legacy_focus.start(db, "user", {"oid": row["id"], "op_id": str(uuid4())})
    start=app.config["CLOCK"]()
    app.config["CLOCK"] = lambda: start+timedelta(seconds=45)
    data=api.call("GET", "/export?format=json").json
    focus=data["tables"]["focus_sessions"][0]
    assert focus["state"] == "paused" and focus["elapsed_sec"] == 45
    assert preview(api,json.dumps(data)).status_code == 201
