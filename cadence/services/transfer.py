"""Versioned portable data, staged validation and consistent SQLite snapshots."""
import csv
import hashlib
import io
import json
import os
import sqlite3
import tempfile
from datetime import timedelta
from pathlib import Path

from flask import current_app

from ..common import Error, stamp, uid
from ..db import get_db, migrate
from . import tasks
from .recurrence import day

TABLES = ("categories", "tasks", "rules", "subtasks", "occurrences", "occ_subtasks", "events", "templates", "template_items", "template_runs", "focus_sessions", "focus_events", "countdowns", "reviews", "rest_days", "reminders")
CSV_TABLES = tuple(t for t in TABLES if t not in ("templates", "template_items", "template_runs", "reminders"))
OMITTED = ["Settings", "Routine templates", "Task reminder rules"]


def package(db, owner, snapshot=False):
    # The app has exactly one user. Still verify ownership before exporting.
    if db.execute("SELECT count(*) FROM users").fetchone()[0] != 1:
        raise Error("Portable export requires a single-user database.")
    data = {tab: [dict(r) for r in db.execute("SELECT * FROM " + tab + " ORDER BY " + ("seq" if tab == "events" else "id"))] for tab in TABLES}
    if snapshot:
        from .focus import elapsed
        for row in data["focus_sessions"]:
            if row["state"] == "running":
                row["elapsed_sec"] = elapsed(row)
                row["state"], row["active_since"] = "paused", None
    data["settings"] = [dict(db.execute("SELECT * FROM settings WHERE uid=?", (owner,)).fetchone())]
    return {"format": "cadence", "version": 1, "tables": data}


def encode(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def fingerprint(db, owner):
    return hashlib.sha256(encode(package(db, owner)).encode()).hexdigest()


def safe_cell(value):
    value = str(value or "")
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")) else value


def csv_dump(data):
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(["row_type", "id", "title", "payload"])
    for tab in CSV_TABLES:
        for row in data["tables"][tab]:
            writer.writerow([tab, safe_cell(row["id"]), safe_cell(row.get("title", row.get("name", ""))), encode(row)])
    return out.getvalue()


def decode(content, fmt):
    try:
        if fmt == "json":
            data = json.loads(content)
            if not isinstance(data, dict) or data.get("format") != "cadence" or data.get("version") != 1 or not isinstance(data.get("tables"), dict):
                raise ValueError("Expected a Cadence version 1 JSON export.")
            if set(data["tables"]) != set(TABLES) | {"settings"}:
                raise ValueError("JSON must contain every portable table.")
        elif fmt == "csv":
            tables = {tab: [] for tab in CSV_TABLES}
            reader = csv.DictReader(io.StringIO(content))
            if reader.fieldnames != ["row_type", "id", "title", "payload"]:
                raise ValueError("Use the documented Cadence CSV columns.")
            for row in reader:
                if row["row_type"] not in CSV_TABLES:
                    raise ValueError("Unknown CSV row type.")
                val = json.loads(row["payload"])
                if val.get("id") != row["id"]:
                    raise ValueError("CSV identifier and payload disagree.")
                tables[row["row_type"]].append(val)
            data = {"format": "cadence", "version": 1, "tables": tables}
        else:
            raise ValueError("Choose json or csv.")
        if any(not isinstance(v, list) for v in data["tables"].values()) or sum(len(v) for v in data["tables"].values()) > 50000:
            raise ValueError("Use at most 50,000 records.")
        return data
    except (ValueError, TypeError, KeyError, AttributeError, csv.Error) as err:
        raise Error("Invalid import: " + str(err)[:200])


def normalize(data, owner):
    for tab, rows in data["tables"].items():
        for row in rows:
            if not isinstance(row, dict):
                raise Error("Each imported record must be an object.")
            if "uid" in row:
                row["uid"] = owner
            if "id" in row:
                tasks.text(row["id"], 80)
            for key in ("ver", "sched_ver"):
                if key in row:
                    tasks.integer(row[key], 1, 2 ** 31 - 1)
            for key in ("date", "orig_date", "plan_date", "target_date", "anchor_date", "effective_date", "end_date"):
                if row.get(key):
                    day(row[key])
            for key in ("due_time", "local_time", "target_time", "quiet_start", "quiet_end"):
                if row.get(key):
                    tasks.time(row[key])
            for key in ("ct", "ut", "done_at", "started_at", "active_since", "ended_at", "at", "del_at", "archived_at"):
                if row.get(key):
                    from datetime import datetime
                    try:
                        if datetime.fromisoformat(row[key]).tzinfo is None:
                            raise ValueError()
                    except (ValueError, TypeError):
                        raise Error("Import timestamps must include a timezone.")
            if tab in ("tasks", "occurrences", "countdowns", "subtasks", "occ_subtasks"):
                tasks.text(row.get("title"))
            if tab in ("tasks", "occurrences"):
                tasks.enum(row.get("priority"), ("low", "normal", "high"))
                if row.get("est_min") is not None:
                    tasks.integer(row["est_min"], 1, 1440)
            if tab == "rules":
                tasks.validate_rule(row)
            if tab == "settings":
                if row.get("tz") != "Asia/Kolkata" or row.get("week_start") != 0:
                    raise Error("Import must use Asia/Kolkata and Monday-first weeks.")
            if tab == "focus_sessions":
                # Imported timers become paused snapshots; never run two timers.
                if row["state"] == "running":
                    row["state"], row["active_since"] = "paused", None
                tasks.integer(row.get("elapsed_sec"), 0, 10 ** 9)
                tasks.integer(row.get("goal_sec"), 60, 86400)
            if tab in ("events", "template_items", "template_runs"):
                for key, val in row.items():
                    if key.endswith("_json") and val is not None:
                        try:
                            json.loads(val)
                        except (ValueError, TypeError):
                            raise Error("Import contains invalid structured data.")
    return data


def load_rows(db, data):
    for tab in list(TABLES) + ["settings"]:
        if tab not in data["tables"]:
            continue
        allowed = {r[1] for r in db.execute("PRAGMA table_info(" + tab + ")")}
        for row in data["tables"][tab]:
            if set(row) - allowed:
                raise Error("Unexpected fields in " + tab + ".")
            # Event sequence is local to the database; append-only IDs are portable.
            row = {k: v for k, v in row.items() if not (tab == "events" and k == "seq")}
            tasks.insert(db, tab, row)


def validate(data, owner):
    # A separate full-schema database validates constraints without touching live data.
    with tempfile.TemporaryDirectory(prefix="cadence-import-") as tmp:
        db = sqlite3.connect(str(Path(tmp) / "stage.sqlite"), isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            for file in sorted(Path(__file__).parents[1].joinpath("migrations").glob("*.sql")):
                db.executescript(file.read_text())
            db.execute("INSERT INTO users(id,slot,name,pw_hash,ct) VALUES (?,1,'validation','unused',?)", (owner, stamp()))
            db.execute("BEGIN")
            load_rows(db, data)
            for row in data["tables"].get("tasks", []):
                tasks.validate(db, row, owner)
            for row in data["tables"].get("template_items", []):
                cfg = json.loads(row["task_json"])
                tasks.validate(db, cfg, owner)
                tasks.validate_rule(cfg.get("rule", {}))
            if db.execute("PRAGMA foreign_key_check").fetchone():
                raise Error("Import has missing relationships.")
        except (sqlite3.Error, KeyError, TypeError, ValueError) as err:
            raise Error("Import validation failed: " + str(err)[:160])
        finally:
            db.close()
    return data


def backup_dir():
    path = Path(current_app.config.get("BACKUP_DIR") or Path(current_app.instance_path) / "backups")
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


def backup(owner):
    id = uid()
    path = backup_dir() / (id + ".sqlite")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    dest = sqlite3.connect(str(path))
    try:
        get_db().backup(dest)
        if dest.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise Error("Backup failed its integrity check.")
        schema = dest.execute("SELECT max(version) FROM schema_migrations").fetchone()[0]
    finally:
        dest.close()
    checksum = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"id": id, "uid": owner, "file_key": path.name, "size": path.stat().st_size, "checksum": checksum, "state": "ready", "schema_ver": schema, "ct": stamp()}


def replace(db, data, owner):
    tables = set(data["tables"])
    # Push jobs refer to occurrence IDs; credentials remain local and never imported.
    db.execute("DELETE FROM push_jobs")
    db.execute("DELETE FROM reminders")
    for tab in reversed(TABLES):
        if tab in tables:
            db.execute("DELETE FROM " + tab)
    if "settings" in tables:
        db.execute("DELETE FROM settings WHERE uid=?", (owner,))
    load_rows(db, data)
    # Invalidate all client cursors while retaining operation deduplication records.
    db.execute("DELETE FROM changes")
    db.execute("UPDATE sync_state SET epoch=?,floor=0 WHERE id=1", (uid(),))
