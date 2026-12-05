import click
from flask import current_app
from flask.cli import with_appcontext
from werkzeug.security import generate_password_hash

from .auth import password_text
from .common import Error, stamp, uid
from .db import migrate, tx
from .services.tasks import text


@click.command("init-db")
@with_appcontext
def init_db():
    migrate()
    click.echo("Database migrations applied.")


@click.command("create-user")
@click.option("--name", prompt="Username")
@click.password_option(confirmation_prompt=True)
@with_appcontext
def create_user(name, password):
    try:
        name, password = text(name, 80), password_text(password)
    except Error as err:
        raise click.ClickException(err.msg)
    hashed = generate_password_hash(password, method=current_app.config["PASSWORD_METHOD"])
    with tx() as db:
        if db.execute("SELECT 1 FROM users").fetchone():
            raise click.ClickException("The single user already exists.")
        id, at = uid(), stamp()
        db.execute("INSERT INTO users(id,slot,name,pw_hash,ct) VALUES (?,1,?,?,?)", (id, name, hashed, at))
        db.execute("INSERT INTO settings(uid,ct,ut) VALUES (?,?,?)", (id, at, at))
    click.echo("Account created.")


@click.command("backup")
@click.option("--retain", is_flag=True, help="Retain 14 recent daily and 8 weekly snapshots.")
@with_appcontext
def backup(retain):
    from datetime import datetime
    from .db import get_db
    from .services import tasks, transfer
    owner = get_db().execute("SELECT id FROM users").fetchone()
    if not owner:
        raise click.ClickException("Create the account first.")
    row = transfer.backup(owner[0])
    with tx() as db:
        tasks.insert(db, "backups", row)
    if retain:
        # Preserve one snapshot per day/week; overlapping sets are retained once.
        rows = get_db().execute("SELECT * FROM backups ORDER BY ct DESC,id").fetchall()
        days, weeks, keep = set(), set(), set()
        for item in rows:
            dt = datetime.fromisoformat(item["ct"])
            day_key, week_key = dt.date().isoformat(), dt.isocalendar()[:2]
            daily = day_key not in days and len(days) < 14
            weekly = week_key not in weeks and len(weeks) < 8
            if daily or weekly:
                keep.add(item["id"])
                if daily:
                    days.add(day_key)
                if weekly:
                    weeks.add(week_key)
        for item in rows:
            if item["id"] not in keep:
                (transfer.backup_dir() / item["file_key"]).unlink(missing_ok=True)
                get_db().execute("DELETE FROM backups WHERE id=?", (item["id"],))
    click.echo("Backup verified: " + str(transfer.backup_dir() / row["file_key"]) + " SHA256 " + row["checksum"])


@click.command("restore")
@click.argument("file", type=click.Path(exists=True, dir_okay=False))
@click.confirmation_option(prompt="App and reminder services must be stopped. Restore this database?")
@with_appcontext
def restore(file):
    import sqlite3
    from pathlib import Path
    from .db import close_db, get_db
    from .services import transfer
    src = sqlite3.connect(Path(file).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        expected = get_db().execute("SELECT max(version) FROM schema_migrations").fetchone()[0]
        if src.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or src.execute("SELECT max(version) FROM schema_migrations").fetchone()[0] != expected or src.execute("SELECT count(*) FROM users").fetchone()[0] != 1:
            raise click.ClickException("Backup integrity, schema or account check failed.")
        owner = get_db().execute("SELECT id FROM users").fetchone()
        snap = transfer.backup(owner[0]) if owner else None
        close_db()
        dest = sqlite3.connect(current_app.config["DATABASE"])
        try:
            src.backup(dest)
            dest.execute("DELETE FROM sessions")
            dest.execute("DELETE FROM backup_grants")
            dest.execute("UPDATE devices SET revoked_at=?", (stamp(),))
            dest.execute("UPDATE push_subs SET enabled=0")
            dest.execute("UPDATE sync_state SET epoch=?,floor=0 WHERE id=1", (uid(),))
            dest.execute("DELETE FROM changes")
            dest.commit()
        finally:
            dest.close()
        click.echo("Restored. Sessions/devices revoked; sign in and register browsers again.")
        if snap:
            click.echo("Pre-restore snapshot: " + str(transfer.backup_dir() / snap["file_key"]))
    except sqlite3.Error as err:
        raise click.ClickException("Restore validation failed: " + str(err))
    finally:
        src.close()


@click.command("generate-push-keys")
@click.option("--private-file", required=True, type=click.Path(dir_okay=False))
@with_appcontext
def push_keys(private_file):
    import base64
    import os
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key = ec.generate_private_key(ec.SECP256R1())
    raw = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    try:
        fd = os.open(private_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as out:
            out.write(raw)
    except OSError as err:
        raise click.ClickException("Could not create private key file: " + str(err))
    public = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    click.echo("CADENCE_VAPID_PUBLIC_KEY=" + base64.urlsafe_b64encode(public).decode().rstrip("="))
    click.echo("Private key saved with mode 0600. Set CADENCE_VAPID_PRIVATE_KEY to its absolute path.")


@click.command("prune-sync")
@with_appcontext
def prune_sync():
    from datetime import timedelta
    from .common import now
    with tx() as db:
        end = (now() - timedelta(days=30)).isoformat()
        floor = db.execute("SELECT coalesce(max(seq),0) FROM changes WHERE ct<?", (end,)).fetchone()[0]
        db.execute("DELETE FROM changes WHERE seq<=?", (floor,))
        db.execute("UPDATE sync_state SET floor=max(floor,?) WHERE id=1", (floor,))
    click.echo("Change feed pruned to 30 days; operation IDs remain for retry safety.")
