from conftest import API

from cadence.db import get_db


def test_auth_and_csrf(app):
    client = app.test_client()
    assert client.get("/api/v1/tasks").status_code == 401
    assert client.post("/api/v1/auth/login", json={"name": "me", "password": "my private password"}).status_code == 403
    a = API(app)
    assert a.client.post("/api/v1/tasks", json={"title": "test"}).status_code == 403
    assert a.call("POST", "/tasks", {"title": "test"}, environ_overrides={"HTTP_ORIGIN": "https://evil.example"}).status_code == 403
    assert a.call("GET", "/auth/me").json["data"]["name"] == "me"


def test_wrong_password_throttled(app):
    a = API(app, login=False)
    for i in range(5):
        assert a.call("POST", "/auth/login", {"name": "me", "password": "wrong"}).status_code == 401
    assert a.call("POST", "/auth/login", {"name": "me", "password": "my private password"}).status_code == 429


def test_rotation_hashes_and_logout(app, api):
    old = api.client.get_cookie("cadence_session").value
    assert api.call("POST", "/auth/login", {"name": "me", "password": "my private password"}).status_code == 200
    # Rebootstrap after session rotation, as another tab would.
    api.token = api.client.get("/api/v1/auth/csrf").json["data"]["csrf_token"]
    assert api.client.get_cookie("cadence_session").value != old
    with app.app_context():
        hashes = [x[0] for x in get_db().execute("SELECT token_hash FROM sessions")]
        assert old not in hashes
        assert api.client.get_cookie("cadence_session").value not in hashes
    assert api.call("POST", "/auth/logout", {}).status_code == 200
    assert api.call("GET", "/tasks").status_code == 401


def test_password_revokes_other_sessions(app, api):
    other = API(app)
    res = api.call("PUT", "/auth/password", {"current_password": "my private password", "new_password": "new private password"})
    assert res.status_code == 200
    api.token = res.json["data"]["csrf_token"]
    assert other.call("GET", "/tasks").status_code == 401
    assert api.call("GET", "/tasks").status_code == 200


def test_security_headers_and_cli(app, api):
    res = api.call("GET", "/health")
    assert res.headers["Cache-Control"] == "no-store"
    assert "frame-ancestors 'none'" in res.headers["Content-Security-Policy"]
    assert app.test_cli_runner().invoke(args=["create-user", "--name", "another", "--password", "long enough password"]).exit_code != 0
    assert api.client.get("/today").status_code == 200
    assert api.client.get("/static/js/app.js").status_code == 200
