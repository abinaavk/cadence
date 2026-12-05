from datetime import datetime, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

from flask import current_app

TZ = ZoneInfo("Asia/Kolkata")


class Error(Exception):
    def __init__(self, msg, code="invalid", status=400, fields=None):
        self.msg, self.code, self.status, self.fields = msg, code, status, fields or {}


def now():
    fn = current_app.config.get("CLOCK")
    return fn() if fn else datetime.now(timezone.utc)


def stamp():
    return now().isoformat()


def today():
    return now().astimezone(TZ).date()


def uid():
    return str(uuid4())
