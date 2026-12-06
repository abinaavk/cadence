import sqlite3
from pathlib import Path

from flask import Flask, g, jsonify, request
from werkzeug.exceptions import HTTPException
from werkzeug.security import generate_password_hash

from .common import Error
from .config import Config


def create_app(cfg=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)
    if cfg:
        app.config.update(cfg)
    if not app.config["DATABASE"]:
        # Production may use a read-only release tree and an external database.
        Path(app.instance_path).mkdir(mode=0o700, parents=True, exist_ok=True)
        app.config["DATABASE"] = str(Path(app.instance_path) / "cadence.sqlite")
    app.config["DUMMY_HASH"] = generate_password_hash("invalid-account-password", method=app.config["PASSWORD_METHOD"])
    from . import auth, cli, db, pages
    from .api.v1 import bp
    app.teardown_appcontext(db.close_db)
    app.cli.add_command(cli.init_db)
    app.cli.add_command(cli.create_user)
    for cmd in (cli.backup, cli.restore, cli.push_keys, cli.prune_sync):
        app.cli.add_command(cmd)
    if app.config["PROXY_HOPS"]:
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=0, x_port=0, x_prefix=0)
    app.register_blueprint(auth.bp)
    app.register_blueprint(bp)
    from .api.v1.views import bp as views_bp
    app.register_blueprint(views_bp)
    from .api.v1.sync import bp as sync_bp
    from .api.v1.push import bp as push_bp
    from .api.v1.extras import bp as extras_bp
    from .api.v1.transfer import bp as transfer_bp
    app.register_blueprint(transfer_bp)
    app.register_blueprint(extras_bp)
    app.register_blueprint(sync_bp)
    app.register_blueprint(push_bp)
    app.register_blueprint(pages.bp)
    from .assets import init_assets
    init_assets(app)

    @app.before_request
    def guard():
        if request.path.startswith(("/static/", "/assets/")) or request.path == "/api/v1/health":
            g.user, g.sess = None, None
            return
        auth.load_auth()
        if request.path.startswith("/api/v1/"):
            if request.path not in ("/api/v1/auth/login", "/api/v1/auth/csrf"):
                auth.require_user()
            if request.method not in ("GET", "HEAD", "OPTIONS"):
                auth.csrf()

    @app.after_request
    def headers(res):
        res.headers["X-Content-Type-Options"] = "nosniff"
        res.headers["Referrer-Policy"] = "same-origin"
        res.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        res.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if not request.path.startswith("/static/") and not (request.path.startswith("/assets/") and res.status_code in (200, 304)):
            res.headers["Cache-Control"] = "no-store"
        if app.config["COOKIE_SECURE"]:
            res.headers["Strict-Transport-Security"] = "max-age=31536000"
        return res

    @app.errorhandler(Error)
    def domain_error(err):
        return jsonify(error={"code": err.code, "message": err.msg, "fields": err.fields}), err.status

    @app.errorhandler(HTTPException)
    def http_error(err):
        return jsonify(error={"code": "http_" + str(err.code), "message": err.description, "fields": {}}), err.code

    @app.errorhandler(sqlite3.IntegrityError)
    def constraint(err):
        app.logger.info("Database constraint rejected a write: %s", err)
        return jsonify(error={"code": "constraint", "message": "This change conflicts with an existing item.", "fields": {}}), 409

    @app.errorhandler(500)
    def server_error(err):
        return jsonify(error={"code": "server_error", "message": "Something went wrong. Please try again.", "fields": {}}), 500

    return app
