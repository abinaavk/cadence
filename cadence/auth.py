import hashlib
import secrets
from datetime import timedelta

from flask import Blueprint, current_app, g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from .common import Error, now, stamp, uid
from .db import get_db, tx
from .services.tasks import body_obj, text

bp = Blueprint("auth", __name__, url_prefix="/api/v1/auth")


def digest(val):
    return hashlib.sha256(val.encode()).hexdigest()


def load_auth():
    g.user, g.sess = None, None
    token = request.cookies.get("cadence_session", "")
    if not token:
        return
    row = get_db().execute("SELECT * FROM sessions WHERE token_hash=? AND expires_at>?", (digest(token), stamp())).fetchone()
    if row:
        g.sess = dict(row)
        if row["uid"]:
            user = get_db().execute("SELECT * FROM users WHERE id=? AND auth_ver=?", (row["uid"], row["auth_ver"])).fetchone()
            if user:
                g.user = dict(user)


def require_user():
    if not g.user:
        raise Error("Please sign in.", "unauthorized", 401)
    return g.user["id"]


def csrf():
    val = request.headers.get("X-CSRF-Token", "")
    if not g.sess or not val or not secrets.compare_digest(digest(val), g.sess["csrf_hash"]):
        raise Error("Refresh the page and try again.", "csrf", 403)
    origin = request.headers.get("Origin")
    if origin and origin != request.host_url.rstrip("/"):
        raise Error("Cross-origin writes are not allowed.", "csrf", 403)


def cookies(res, token, val, age):
    for key, value in (("cadence_session", token), ("cadence_csrf", val)):
        res.set_cookie(key, value, max_age=age, secure=current_app.config["COOKIE_SECURE"], httponly=True, samesite="Strict", path="/")
    return res


def new_session(db, user=None):
    token, val, id = secrets.token_urlsafe(32), secrets.token_urlsafe(32), uid()
    age = current_app.config["SESSION_HOURS"] * 3600 if user else current_app.config["ANON_MINUTES"] * 60
    db.execute("DELETE FROM sessions WHERE expires_at<=?", (stamp(),))
    db.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?,?)", (id, user["id"] if user else None, digest(token), digest(val), user["auth_ver"] if user else None, (now() + timedelta(seconds=age)).isoformat(), stamp()))
    return token, val, age


@bp.get("/csrf")
def bootstrap():
    val = request.cookies.get("cadence_csrf", "")
    if g.sess and (not g.sess["uid"] or g.user) and val and secrets.compare_digest(digest(val), g.sess["csrf_hash"]):
        return jsonify(data={"csrf_token": val})
    with tx() as db:
        if g.sess:
            db.execute("DELETE FROM sessions WHERE id=?", (g.sess["id"],))
        token, val, age = new_session(db)
    return cookies(jsonify(data={"csrf_token": val}), token, val, age)


@bp.post("/login")
def login():
    req = body_obj(request.get_json())
    name = text(req.get("name"), 80)
    pw = req.get("password")
    if not isinstance(pw, str) or not 1 <= len(pw) <= 128:
        raise Error("Enter your password.")
    key = digest(request.remote_addr or "unknown")
    fail = False
    with tx() as db:
        row = db.execute("SELECT * FROM login_attempts WHERE key=? AND reset_at>?", (key, stamp())).fetchone()
        if row and row["failures"] >= 5:
            raise Error("Too many attempts. Try again in 15 minutes.", "throttled", 429)
        user = db.execute("SELECT * FROM users WHERE name=?", (name,)).fetchone()
        good = check_password_hash(user["pw_hash"] if user else current_app.config["DUMMY_HASH"], pw)
        if not user or not good:
            n = row["failures"] + 1 if row else 1
            end = row["reset_at"] if row else (now() + timedelta(minutes=15)).isoformat()
            db.execute("INSERT OR REPLACE INTO login_attempts VALUES (?,?,?)", (key, n, end))
            fail = True
        else:
            db.execute("DELETE FROM login_attempts WHERE key=?", (key,))
            db.execute("DELETE FROM sessions WHERE id=?", (g.sess["id"],))
            token, val, age = new_session(db, user)
    if fail:
        raise Error("Username or password is incorrect.", "login_failed", 401)
    return cookies(jsonify(data={"name": user["name"], "csrf_token": val}), token, val, age)


@bp.get("/me")
def me():
    require_user()
    return jsonify(data={"id": g.user["id"], "name": g.user["name"]})


@bp.post("/logout")
def logout():
    require_user()
    with tx() as db:
        db.execute("DELETE FROM sessions WHERE id=?", (g.sess["id"],))
    res = jsonify(data={"signed_out": True})
    res.delete_cookie("cadence_session", path="/")
    res.delete_cookie("cadence_csrf", path="/")
    # The client clears personal IndexedDB after this response. Browser storage
    # deletion here can block on its open connection and stall that cleanup.
    res.headers["Clear-Site-Data"] = '"cache"'
    return res


@bp.put("/password")
def password():
    owner = require_user()
    req = body_obj(request.get_json())
    cur = text(req.get("current_password"), 128)
    pw = password_text(req.get("new_password"))
    if not check_password_hash(g.user["pw_hash"], cur):
        raise Error("Current password is incorrect.", "login_failed", 401)
    hashed = generate_password_hash(pw, method=current_app.config["PASSWORD_METHOD"])
    with tx() as db:
        db.execute("UPDATE users SET pw_hash=?,auth_ver=auth_ver+1 WHERE id=?", (hashed, owner))
        db.execute("DELETE FROM sessions WHERE uid=?", (owner,))
        user = db.execute("SELECT * FROM users WHERE id=?", (owner,)).fetchone()
        token, val, age = new_session(db, user)
    return cookies(jsonify(data={"csrf_token": val}), token, val, age)


def password_text(val):
    if not isinstance(val, str) or not 12 <= len(val) <= 128:
        raise Error("Use a password between 12 and 128 characters.")
    return val
