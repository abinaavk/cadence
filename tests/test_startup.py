"""Regression checks for managed hosts with a protected release/home."""
from pathlib import Path

from cadence import create_app
from cadence.db import migrate


def test_external_database_needs_no_instance_directory(tmp_path, monkeypatch):
    db_path = tmp_path / "persistent.sqlite"

    def readonly(*args, **kwargs):
        raise PermissionError("release tree is read-only")

    monkeypatch.setattr(Path, "mkdir", readonly)
    app = create_app({"DATABASE": str(db_path), "PASSWORD_METHOD": "pbkdf2:sha256:1000"})
    with app.app_context():
        migrate()
    res = app.test_client().get("/api/v1/auth/csrf")
    assert res.status_code == 200
    assert res.json["data"]["csrf_token"]
    assert db_path.exists()


def test_managed_host_entry_points(tmp_path, monkeypatch):
    # Both imports must work even with no local writable instance directory.
    monkeypatch.setenv("CADENCE_DATABASE", str(tmp_path / "startup.sqlite"))
    from cadence.config import Config
    monkeypatch.setattr(Config, "DATABASE", str(tmp_path / "startup.sqlite"))
    import app
    import wsgi

    assert app.app is wsgi.app
    assert app.app.test_client().get("/api/v1/health").status_code == 200
