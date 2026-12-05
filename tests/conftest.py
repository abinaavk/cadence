from datetime import datetime, timezone

import pytest
from werkzeug.security import generate_password_hash

from cadence import create_app
from cadence.db import migrate, tx


@pytest.fixture
def app(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.sqlite"), "COOKIE_SECURE": False,
                      "PASSWORD_METHOD": "pbkdf2:sha256:1000", "CLOCK": lambda: datetime(2026, 12, 7, 4, tzinfo=timezone.utc)})
    with app.app_context():
        migrate()
        migrate()  # Ordered migrations are safe to repeat.
        with tx() as db:
            db.execute("INSERT INTO users(id,slot,name,pw_hash,ct) VALUES ('user',1,'me',?,'2026-12-01T00:00:00+00:00')", (generate_password_hash("my private password", method=app.config["PASSWORD_METHOD"]),))
            db.execute("INSERT INTO settings(uid,ct,ut) VALUES ('user','2026-12-01T00:00:00+00:00','2026-12-01T00:00:00+00:00')")
    return app


class API:
    def __init__(self, app, login=True):
        self.client = app.test_client()
        self.token = self.client.get("/api/v1/auth/csrf").json["data"]["csrf_token"]
        if login:
            res = self.call("POST", "/auth/login", {"name": "me", "password": "my private password"})
            assert res.status_code == 200
            self.token = res.json["data"]["csrf_token"]

    def call(self, method, path, data=None, **kw):
        return self.client.open("/api/v1" + path, method=method, json=data, headers={"X-CSRF-Token": self.token}, **kw)

    def create(self, **kw):
        data = {"title": "Physics revision", "rule": {"kind": "none", "anchor_date": "2026-12-07"}}
        data.update(kw)
        res = self.call("POST", "/tasks", data)
        assert res.status_code == 201, res.json
        return res.json["data"]

    def rows(self, lo="2026-12-07", hi="2026-12-13", **kw):
        qs = {"from": lo, "to": hi, "limit": 200, **kw}
        res = self.call("GET", "/occurrences", query_string=qs)
        assert res.status_code == 200, res.json
        return res.json["data"]


@pytest.fixture
def api(app):
    return API(app)
