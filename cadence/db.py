import sqlite3
from contextlib import contextmanager
from pathlib import Path

from flask import current_app, g

from .common import stamp


def get_db():
    if "db" not in g:
        db = sqlite3.connect(current_app.config["DATABASE"], isolation_level=None, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA busy_timeout=5000")
        g.db = db
    return g.db


@contextmanager
def tx():
    db = get_db()
    # Lock before reading the base version; update and history commit together.
    db.execute("BEGIN IMMEDIATE")
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise


def close_db(err=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def migrate():
    db = get_db()
    db.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)")
    for p in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
        ver = int(p.stem.split("_")[0])
        if db.execute("SELECT 1 FROM schema_migrations WHERE version=?", (ver,)).fetchone():
            continue
        # executescript starts its own transaction; keep DDL and version atomic.
        try:
            db.executescript("BEGIN IMMEDIATE;\n" + p.read_text())
            db.execute("INSERT INTO schema_migrations VALUES (?,?)", (ver, stamp()))
            db.commit()
        except Exception:
            db.rollback()
            raise
