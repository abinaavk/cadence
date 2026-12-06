import json
from pathlib import Path

from flask import Blueprint, Response, abort, current_app, g, redirect, render_template, request, send_from_directory, url_for

from .common import stamp, today

bp = Blueprint("pages", __name__)


@bp.get("/")
def index():
    return redirect("/today" if g.user else "/login")


@bp.get("/login")
def login():
    return redirect("/today") if g.user else render_template("login.html")


@bp.get("/today")
@bp.get("/week")
@bp.get("/month")
@bp.get("/stats")
@bp.get("/settings")
@bp.get("/routines")
def home():
    if not g.user:
        return redirect("/login")
    return render_template("today.html", date=today().isoformat(), view=request.path.strip("/"), server_time=stamp())


@bp.get("/assets/<ver>/<path:filename>")
def asset(ver, filename):
    if ver != current_app.config["ASSET_VERSION"]:
        abort(404)
    res = send_from_directory(current_app.static_folder, filename, max_age=31536000)
    res.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return res


@bp.get("/sw.js")
def service_worker():
    ver = current_app.config["ASSET_VERSION"]
    assets = ["/offline", "/manifest.webmanifest"] + [
        url_for("pages.asset", ver=ver, filename=name) for name in current_app.config["SHELL_ASSETS"]]
    src = (Path(current_app.static_folder) / "sw.js").read_text()
    src = src.replace("__BUILD__", ver).replace("__ASSETS__", json.dumps(assets))
    res = Response(src, mimetype="text/javascript")
    res.headers["Service-Worker-Allowed"] = "/"
    return res


@bp.get("/manifest.webmanifest")
def manifest():
    return send_from_directory("static", "manifest.webmanifest", mimetype="application/manifest+json")


@bp.get("/offline")
def offline():
    # This public shell contains no personal data or username.
    g.user = None
    return render_template("today.html", date=today().isoformat(), view="today", offline=True, server_time=stamp())
