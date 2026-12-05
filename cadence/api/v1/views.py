from datetime import timedelta

from flask import Blueprint, g, jsonify, request

from ...common import Error, today
from ...db import get_db
from ...services import views as svc
from ...services.recurrence import day

bp = Blueprint("views", __name__, url_prefix="/api/v1")


@bp.get("/views/today")
def daily():
    return jsonify(data=svc.daily(get_db(), g.user["id"], day(request.args.get("date", today().isoformat())), request.args))


@bp.get("/views/week")
def weekly():
    return jsonify(data=svc.weekly(get_db(), g.user["id"], day(request.args.get("start", today().isoformat())), request.args))


@bp.get("/views/month")
def monthly():
    return jsonify(data=svc.monthly(get_db(), g.user["id"], request.args.get("month", today().strftime("%Y-%m")), request.args))


@bp.get("/stats")
def stats():
    lo = day(request.args.get("from", (today() - timedelta(days=29)).isoformat()))
    hi = day(request.args.get("to", today().isoformat()))
    if hi < lo or (hi - lo).days > 365:
        raise Error("Use an ordered date range of at most 366 days.")
    return jsonify(data=svc.statistics(get_db(), g.user["id"], lo, hi, request.args))
