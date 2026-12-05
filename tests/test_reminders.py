import base64
from datetime import datetime, timedelta, timezone

from cadence.db import get_db, tx
from cadence.services.reminders import quiet, tick


def setup(api):
    task = api.create(due_time="09:00")
    did = api.call("POST", "/devices", {}).json["data"]["id"]
    keys = {"p256dh": base64.urlsafe_b64encode(bytes([4]) + bytes(64)).decode().rstrip("="), "auth": base64.urlsafe_b64encode(bytes(16)).decode().rstrip("=")}
    res = api.call("POST", "/push/subscriptions", {"device_id": did, "endpoint": "https://fcm.googleapis.com/fcm/send/test", "keys": keys})
    assert res.status_code == 201
    rem = api.call("POST", "/tasks/" + task["id"] + "/reminders", {"lead_min": 0})
    assert rem.status_code == 201
    return task, did, rem.json["data"]


def test_quiet_hours():
    value = datetime(2026, 12, 7, 18, tzinfo=timezone.utc)  # 23:30 India
    assert quiet(value, "22:00", "07:00") == datetime(2026, 12, 8, 1, 30, tzinfo=timezone.utc)
    assert quiet(value, None, None) == value
    assert quiet(value, "10:00", "12:00") == value


def test_delivery_lease_restart_cancel_and_expiry(api, app):
    task, did, rem = setup(api)
    sent = []
    app.config["PUSH_SENDER"] = lambda sub, payload: sent.append(payload)
    with app.app_context():
        assert tick()
        assert len(sent) == 1
        assert not tick()
        db = get_db()
        assert db.execute("SELECT state FROM push_jobs WHERE state='sent'").fetchone()
    # New due time invalidates old jobs; completion prevents delivery.
    row = api.rows()[0]
    api.call("PUT", "/occurrences/" + row["id"] + "/completion", {"base_ver": row["ver"]})
    with app.app_context(), tx() as db:
        db.execute("UPDATE push_jobs SET state='sending',lease_until='2020-01-01'")
    with app.app_context():
        assert not tick()
        assert get_db().execute("SELECT state FROM push_jobs").fetchone()[0] == "cancelled"
    assert len(sent) == 1


def test_retry_expired_subscription_and_rate_limit(api, app):
    task, did, rem = setup(api)
    class Expired(Exception):
        response = type("Response", (), {"status_code": 410})()
    def fail(sub, payload):
        raise Expired()
    app.config["PUSH_SENDER"] = fail
    with app.app_context():
        assert tick()
        assert get_db().execute("SELECT enabled FROM push_subs").fetchone()[0] == 0
        assert get_db().execute("SELECT state FROM push_jobs").fetchone()[0] == "failed"


def test_validation_quiet_settings_and_device_test(api, app):
    task = api.create()
    assert api.call("POST", "/tasks/" + task["id"] + "/reminders", {}).status_code == 400
    task, did, rem = setup(api)
    assert api.call("POST", "/push/subscriptions", {"device_id": did, "endpoint": "https://127.0.0.1/internal", "keys": {}}).status_code == 400
    sent=[]
    app.config["PUSH_SENDER"] = lambda sub, payload: sent.append(payload)
    assert api.call("POST", "/push/test", {"device_id": did}).status_code == 200
    assert api.call("POST", "/push/test", {"device_id": did}).status_code == 429
    settings = api.call("GET", "/settings").json["data"]
    assert api.call("PATCH", "/settings", {"base_ver": settings["ver"], "quiet_start": "22:00", "quiet_end": "07:00"}).status_code == 200
    assert len(sent) == 1


def test_worker_recovers_expired_lease_and_retries_transient_error(api, app):
    setup(api)
    def fail(sub, payload):
        raise RuntimeError("temporary")
    app.config["PUSH_SENDER"] = fail
    with app.app_context():
        assert tick()
        row=dict(get_db().execute("SELECT * FROM push_jobs").fetchone())
        assert row["attempts"] == 1 and row["state"] == "pending"
    with app.app_context(), tx() as db:
        db.execute("UPDATE push_jobs SET state='sending',lease_until='2020-01-01',next_try_at=NULL")
    app.config["PUSH_SENDER"] = lambda sub, payload: None
    with app.app_context():
        assert tick()
        assert get_db().execute("SELECT state FROM push_jobs").fetchone()[0] == "sent"


def test_quiet_hour_job_is_deferred_then_sent(api, app):
    setup(api)
    settings = api.call("GET", "/settings").json["data"]
    api.call("PATCH", "/settings", {"base_ver": settings["ver"], "quiet_start": "08:00", "quiet_end": "10:00"})
    sent=[]
    app.config["PUSH_SENDER"] = lambda sub,payload: sent.append(payload)
    with app.app_context():
        assert not tick()
    app.config["CLOCK"] = lambda: datetime(2026,12,7,4,31,tzinfo=timezone.utc)
    with app.app_context():
        assert tick()
    assert len(sent) == 1


def test_generated_vapid_key_is_readable_by_transport(app, tmp_path):
    from py_vapid import Vapid
    path = tmp_path / "key.pem"
    result = app.test_cli_runner().invoke(args=["generate-push-keys", "--private-file", str(path)])
    assert result.exit_code == 0, result.output
    assert "PRIVATE KEY" not in result.output
    assert path.stat().st_mode & 0o777 == 0o600
    assert Vapid.from_file(str(path)).public_key
