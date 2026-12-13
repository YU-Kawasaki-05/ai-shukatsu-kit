"""Time helpers. All wall-clock times are JST (SPEC §3)."""

from datetime import date, datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))


def now_jst():
    """Current instant as a JST-aware datetime."""
    return datetime.now(JST)


def now_iso():
    """Current instant as JST ISO8601 with seconds precision."""
    return now_jst().isoformat(timespec="seconds")


def today_ymd():
    """Current JST date as ``YYYY-MM-DD``."""
    return now_jst().strftime("%Y-%m-%d")


def parse_dt(value):
    """Parse a date-only or datetime string.

    Returns ``(datetime, is_date_only)``. Naive datetimes are assumed JST.
    Raises ``ValueError`` on unparseable input.

    Note: ``datetime.fromisoformat`` accepts a bare ``YYYY-MM-DD`` in Python
    3.10, so date-only inputs are detected by the absence of a time separator
    rather than by a parse failure.
    """
    s = str(value).strip()
    if "T" not in s and " " not in s and ":" not in s:
        d = date.fromisoformat(s)  # validates YYYY-MM-DD; raises ValueError otherwise
        return datetime(d.year, d.month, d.day, tzinfo=JST), True
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=JST)
    return dt, False


def local_date(dt):
    """JST calendar date of an aware datetime."""
    return dt.astimezone(JST).date()


def ymd(dt):
    return dt.astimezone(JST).strftime("%Y-%m-%d")
