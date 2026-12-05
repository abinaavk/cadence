from flask import Blueprint, g, redirect, render_template, request, send_from_directory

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


@bp.get("/sw.js")
def service_worker():
    res = send_from_directory("static", "sw.js", max_age=0)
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
