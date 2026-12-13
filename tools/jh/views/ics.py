"""jobhunt.ics view (SPEC §4).

Every deadline becomes a VEVENT. UID = id+date (stable => deterministic).
DTSTAMP is data-derived (reference instant), never the wall clock, to preserve
build determinism. Timed deadlines are emitted in UTC; date-only deadlines as
all-day events. RFC5545 line folding is intentionally omitted (see OPERATIONS.md) — long multibyte lines are accepted by common parsers.
"""

import re
from datetime import timedelta, timezone

from ..util import local_date, parse_dt

OUTPUT_PATH = "notes/todos/jobhunt.ics"

CRLF = "\r\n"
_FALLBACK_DTSTAMP = "20200101T000000Z"


def _escape(text):
    if text is None:
        return ""
    return (
        str(text)
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def _uid_token(raw_date):
    return re.sub(r"[^0-9A-Za-z]", "", str(raw_date))


def _dtstamp(ctx):
    if ctx.reference_now is not None:
        return ctx.reference_now.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return _FALLBACK_DTSTAMP


def generate(ctx):
    stamp = _dtstamp(ctx)
    events = []
    for c in ctx.companies:
        for d in c.get("deadlines") or []:
            if d.get("done"):  # 完了済みはカレンダーに出さない
                continue
            try:
                dt, date_only = parse_dt(d["date"])
            except (ValueError, KeyError, TypeError):
                continue
            events.append((local_date(dt), c.get("id", ""), d.get("label", ""), dt, date_only, c, d))
    events.sort(key=lambda x: (x[0], x[1], x[2]))

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//job-hunt OS v2//jh build//JA",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:就活締切",
        "X-WR-CALDESC:" + _escape(ctx.header(comment_open="", comment_close="").strip()),
    ]
    for _ddate, cid, label, dt, date_only, c, d in events:
        lines.extend(_vevent(cid, label, dt, date_only, c, d, stamp))
    lines.append("END:VCALENDAR")
    return {OUTPUT_PATH: CRLF.join(lines) + CRLF}


def _vevent(cid, label, dt, date_only, c, d, stamp):
    raw_date = d.get("date")
    uid = f"{cid}-{_uid_token(raw_date)}@jobhunt"
    name = c.get("name") or cid
    kind = d.get("kind") or "other"
    summary = _escape(f"{name} {label}".strip())
    desc = _escape(f"kind: {kind} / company: {cid}")
    out = ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{stamp}"]
    if date_only:
        day = local_date(dt)
        out.append(f"DTSTART;VALUE=DATE:{day.strftime('%Y%m%d')}")
        out.append(f"DTEND;VALUE=DATE:{(day + timedelta(days=1)).strftime('%Y%m%d')}")
    else:
        start = dt.astimezone(timezone.utc)
        end = start + timedelta(hours=1)
        out.append(f"DTSTART:{start.strftime('%Y%m%dT%H%M%SZ')}")
        out.append(f"DTEND:{end.strftime('%Y%m%dT%H%M%SZ')}")
    out.append(f"SUMMARY:{summary}")
    out.append(f"DESCRIPTION:{desc}")
    out.extend(_valarms(summary, date_only))
    out.append("END:VEVENT")
    return out


# 締切を「見えるだけ」から「知らせてくれる」へ。
# 相対トリガーのみを使うので壁時計に依存せず、build の決定性は保たれる。
# 日付のみの締切は当日0:00がDTSTARTになるため、前日通知では遅い場面がある
# （例: 12:00締切がラベルにしか書かれていないケース）→ 3日前を足す。
_ALARMS_DATE_ONLY = ("-P3D", "-P1D")
_ALARMS_TIMED = ("-P1D", "-PT3H")


def _valarms(summary, date_only):
    out = []
    for trigger in _ALARMS_DATE_ONLY if date_only else _ALARMS_TIMED:
        out.extend(
            [
                "BEGIN:VALARM",
                "ACTION:DISPLAY",
                f"DESCRIPTION:{summary}",
                f"TRIGGER:{trigger}",
                "END:VALARM",
            ]
        )
    return out
