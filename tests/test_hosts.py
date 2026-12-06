"""Verify the public deployment host without accepting unrelated hosts."""
import runpy

import pytest


def test_public_hostname_login(app):
    client = app.test_client()
    url = "https://cadence.abinaavk.com"
    assert client.get("/login", base_url=url).status_code == 200
    res = client.get("/api/v1/auth/csrf", base_url=url)
    assert res.status_code == 200
    token = res.json["data"]["csrf_token"]
    res = client.post("/api/v1/auth/login", base_url=url,
                      json={"name": "me", "password": "my private password"},
                      headers={"X-CSRF-Token": token, "Origin": url})
    assert res.status_code == 200
    assert client.get("/api/v1/auth/me", base_url=url).json["data"]["name"] == "me"
    assert client.get("/today", base_url=url).status_code == 200
    token = res.json["data"]["csrf_token"]
    res = client.post("/api/v1/tasks", base_url=url, json={"title": "Rejected"},
                      headers={"X-CSRF-Token": token, "Origin": "https://evil.example"})
    assert res.status_code == 403


@pytest.mark.parametrize("host", ["evil.example", "cadence.abinaavk.com.evil.example", "other.abinaavk.com"])
def test_unrelated_hosts_rejected(app, host):
    for path in ("/login", "/api/v1/health", "/api/v1/auth/csrf"):
        res = app.test_client().get(path, base_url="https://" + host)
        assert res.status_code == 400
        assert res.json["error"]["code"] == "http_400"


def test_trusted_host_environment_replaces_defaults(app, monkeypatch):
    monkeypatch.setenv("CADENCE_TRUSTED_HOSTS", "planner.example.org,localhost,127.0.0.1")
    cfg = runpy.run_path("cadence/config.py")["Config"]
    app.config["TRUSTED_HOSTS"] = cfg.TRUSTED_HOSTS
    client = app.test_client()
    assert client.get("/api/v1/health", base_url="https://planner.example.org").status_code == 200
    assert client.get("/api/v1/health", base_url="https://cadence.abinaavk.com").status_code == 400
    assert client.get("/api/v1/health").status_code == 200
