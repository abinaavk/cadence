"""Conservative plain-text parser. Always returns an editable preview."""
import re
from datetime import timedelta

from ..common import today
from . import tasks


def parse(value):
    value = tasks.text(value, 500)
    title, warnings = value, []
    row = {"priority": "normal", "rule": {"kind": "none", "anchor_date": today().isoformat()}}
    cats = re.findall(r"(?<!\S)#([\w-]+)", title)
    priorities = re.findall(r"(?<!\S)!(high|normal|low)\b", title, re.I)
    if len(cats) > 1 or len(priorities) > 1:
        warnings.append("Several categories or priorities found; check the preview.")
    if cats:
        row["category_name"] = cats[0]
        title = re.sub(r"(?<!\S)#[\w-]+", "", title)
    if priorities:
        row["priority"] = priorities[0].lower()
        title = re.sub(r"(?<!\S)!(high|normal|low)\b", "", title, flags=re.I)
    times = list(re.finditer(r"\b(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*(am|pm)\b", title, re.I))
    if len(times) > 1:
        warnings.append("Several times found; the first is selected.")
    if times:
        tm = times[0]
        hour = int(tm[1]) % 12 + (12 if tm[3].lower() == "pm" else 0)
        row["due_time"] = str(hour).zfill(2) + ":" + (tm[2] or "00")
        title = re.sub(r"\b(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*(am|pm)\b", "", title, flags=re.I)
    if re.search(r"\btomorrow\b", title, re.I):
        row["rule"]["anchor_date"] = (today() + timedelta(days=1)).isoformat()
        title = re.sub(r"\btomorrow\b", "", title, flags=re.I)
    rules = re.findall(r"\b(daily|weekly|monthly|weekdays)\b", title, re.I)
    if len(rules) > 1:
        warnings.append("Several repeat words found; check the selected rule.")
    if rules:
        kind = rules[0].lower()
        row["rule"]["kind"] = kind
        if kind == "weekdays":
            row["rule"]["weekdays"] = 31
        if kind == "weekly":
            row["rule"]["weekdays"] = 1 << today().weekday()
        if kind == "monthly":
            row["rule"]["month_day"] = today().day
        title = re.sub(r"\b(daily|weekly|monthly|weekdays)\b", "", title, flags=re.I)
    if re.search(r"\b(every|next|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b|!\w+", title, re.I):
        warnings.append("Some scheduling words were kept in the title. Edit the repeat rule if needed.")
    row["title"] = tasks.text(" ".join(title.split()))
    row["title"] = row["title"][:1].upper() + row["title"][1:]
    row["cadence"] = {"none": "once", "weekly": "week", "monthly": "month"}.get(row["rule"]["kind"], "day")
    return {"task": row, "warnings": warnings, "source": value}
