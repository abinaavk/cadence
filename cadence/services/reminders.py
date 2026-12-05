"""Persistent, leased reminder delivery; independent of Gunicorn workers."""
import json
from datetime import datetime, time, timedelta, timezone

from flask import current_app

from ..common import TZ, now, stamp, uid
from ..db import get_db, tx
from . import tasks


def quiet(dt, start, end):
    if not start or not end or start == end:
        return dt
    local = dt.astimezone(TZ)
    value = local.strftime("%H:%M")
    inside = start <= value < end if start < end else value >= start or value < end
    if not inside:
        return dt
    target = local.date() + timedelta(days=1 if start > end and value >= start else 0)
    return datetime.combine(target, time.fromisoformat(end), TZ).astimezone(timezone.utc)


def plan(db):
    users = db.execute("SELECT uid,quiet_start,quiet_end FROM settings").fetchall()
    for user in users:
        tasks.ensure(db, user["uid"], now().astimezone(TZ).date(), now().astimezone(TZ).date() + timedelta(days=2))
    rows = db.execute("""SELECT o.id AS oid,o.plan_date,o.due_time,r.*,s.id AS sid,u.quiet_start,u.quiet_end
        FROM reminders r JOIN tasks t ON t.id=r.tid JOIN occurrences o ON o.tid=t.id
        JOIN settings u ON u.uid=t.uid JOIN push_subs s ON s.uid=t.uid
        JOIN devices d ON d.id=s.device_id
        WHERE r.enabled=1 AND r.del_at IS NULL AND t.archived_at IS NULL
        AND o.status='pending' AND s.enabled=1 AND d.revoked_at IS NULL
        AND o.plan_date BETWEEN ? AND ?""", ((now().astimezone(TZ).date() - timedelta(days=1)).isoformat(), (now().astimezone(TZ).date() + timedelta(days=2)).isoformat())).fetchall()
    valid = set()
    for row in rows:
        tm = row["local_time"] or row["due_time"]
        if not tm:
            continue
        due = datetime.combine(datetime.fromisoformat(row["plan_date"]).date(), time.fromisoformat(tm), TZ) - timedelta(minutes=row["lead_min"])
        due = quiet(due, row["quiet_start"], row["quiet_end"]).astimezone(timezone.utc).isoformat()
        key = (row["oid"], row["sid"], row["id"], due)
        valid.add(key)
        db.execute("INSERT OR IGNORE INTO push_jobs(id,oid,sub_id,reminder_id,due_at,state) VALUES(?,?,?,?,?,'pending')", (uid(), *key))
    for job in db.execute("SELECT * FROM push_jobs WHERE state IN ('pending','sending')").fetchall():
        if (job["oid"], job["sub_id"], job["reminder_id"], job["due_at"]) not in valid:
            db.execute("UPDATE push_jobs SET state='cancelled',lease_until=NULL WHERE id=?", (job["id"],))


def send(sub, payload):
    fn = current_app.config.get("PUSH_SENDER")
    if fn:
        return fn(sub, payload)
    from pywebpush import webpush
    return webpush(subscription_info={"endpoint": sub["endpoint"], "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]}},
                   data=json.dumps(payload), vapid_private_key=current_app.config["VAPID_PRIVATE_KEY"],
                   vapid_claims={"sub": current_app.config["VAPID_SUBJECT"]}, ttl=300, timeout=10)


def tick():
    with tx() as db:
        plan(db)
        db.execute("UPDATE push_jobs SET state='pending',lease_until=NULL WHERE state='sending' AND lease_until<=?", (stamp(),))
        job = db.execute("SELECT * FROM push_jobs WHERE state='pending' AND due_at<=? AND (next_try_at IS NULL OR next_try_at<=?) ORDER BY due_at LIMIT 1", (stamp(), stamp())).fetchone()
        if not job:
            return False
        job = dict(job)
        if datetime.fromisoformat(job["due_at"]) < now() - timedelta(hours=24):
            db.execute("UPDATE push_jobs SET state='expired' WHERE id=?", (job["id"],))
            return True
        lease = (now() + timedelta(seconds=90)).isoformat()
        db.execute("UPDATE push_jobs SET state='sending',attempts=attempts+1,lease_until=? WHERE id=?", (lease, job["id"]))
        sub = dict(db.execute("SELECT * FROM push_subs WHERE id=?", (job["sub_id"],)).fetchone())
        occ = dict(db.execute("SELECT * FROM occurrences WHERE id=?", (job["oid"],)).fetchone())
    try:
        send(sub, {"title": "Time for a little progress", "body": occ["title"], "tag": "cadence-" + job["oid"], "url": "/today"})
    except Exception as err:
        status = getattr(getattr(err, "response", None), "status_code", None)
        with tx() as db:
            if status in (404, 410):
                db.execute("UPDATE push_subs SET enabled=0 WHERE id=?", (sub["id"],))
            state = "failed" if job["attempts"] >= 4 or status in (400, 401, 403, 404, 410) else "pending"
            db.execute("UPDATE push_jobs SET state=?,next_try_at=?,lease_until=NULL,error=? WHERE id=? AND lease_until=?", (state, (now() + timedelta(seconds=min(3600, 60 * 2 ** job["attempts"]))).isoformat(), "Delivery failed" + (" (" + str(status) + ")" if status else ""), job["id"], lease))
    else:
        with tx() as db:
            db.execute("UPDATE push_jobs SET state='sent',sent_at=?,lease_until=NULL,error=NULL WHERE id=? AND lease_until=?", (stamp(), job["id"], lease))
    return True
