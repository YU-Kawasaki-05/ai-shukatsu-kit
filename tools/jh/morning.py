"""朝の報告（``notes/todos/morning/YYYY-MM-DD.json``）の検査・書き込み・読み取り。

書くのは ``jh morning --from`` だけ。書く前に :func:`check_morning` で形を確かめ、
文字列は切り、配列は10件までにそろえる。読み取り側（Store.load_morning）も同じ検査を通す。
"""

import json
import os
import tempfile

from .errors import ValidationError
from .util import local_date, parse_dt

TEXT_LIMIT = 200
BRIEF_LIMIT = 80
BRIEF_LINES = 3
LIST_LIMIT = 10

_INT_FIELDS = ("mails_read", "portals_checked", "portals_total")
# 配列の要素ごとの欄: (欄名, 文字列か文字列の配列か)
_ITEM_FIELDS = {
    "portal_failures": (("company", "s"), ("reason", "s")),
    "good_news": (("company", "s"), ("text", "s"), ("sub", "s")),
    "practice": (("company", "s"), ("when", "s"), ("title", "s"), ("question", "s"),
                 ("es_points", "l")),
    "decide": (("task_id", "s"), ("effort_you", "s"), ("effort_ai", "s"),
               ("recommend", "s"), ("why", "s")),
}


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _clip(s, limit=TEXT_LIMIT):
    return s if len(s) <= limit else s[:limit]


def check_morning(data):
    """(整えた辞書, エラーの一覧)。エラーがあるとき辞書は使わない。"""
    if not isinstance(data, dict):
        return None, ["morning: JSON のいちばん外側は {…} の形にしてください"]
    errors = []
    clean = {}

    ran_at = data.get("ran_at")
    if not isinstance(ran_at, str) or not ran_at.strip():
        errors.append("ran_at: 必須です（例 2027-01-12T06:02:00+09:00）")
    else:
        try:
            _dt, date_only = parse_dt(ran_at)
        except (ValueError, TypeError):
            errors.append(f"ran_at: 日時として読めません: {ran_at!r}")
        else:
            if date_only:
                errors.append("ran_at: 時刻までそろえてください")
            else:
                clean["ran_at"] = ran_at.strip()

    for key in _INT_FIELDS:
        v = data.get(key)
        if v is None:
            continue
        if not _is_int(v) or v < 0:
            errors.append(f"{key}: 0以上の整数にしてください")
        else:
            clean[key] = v
    if ("portals_checked" in clean and "portals_total" in clean
            and clean["portals_checked"] > clean["portals_total"]):
        errors.append("portals_checked: portals_total 以下にしてください")

    brief = data.get("brief")
    if brief is not None:
        if not isinstance(brief, list) or not all(isinstance(x, str) for x in brief):
            errors.append("brief: 文字列の配列にしてください")
        else:
            clean["brief"] = [_clip(x, BRIEF_LIMIT) for x in brief[:BRIEF_LINES]]

    for key, fields in _ITEM_FIELDS.items():
        raw = data.get(key)
        if raw is None:
            continue
        if not isinstance(raw, list):
            errors.append(f"{key}: 配列にしてください")
            continue
        items = []
        for i, item in enumerate(raw[:LIST_LIMIT]):
            if not isinstance(item, dict):
                errors.append(f"{key}[{i}]: {{…}} の形にしてください")
                continue
            out = {}
            for name, kind in fields:
                v = item.get(name)
                if v is None:
                    out[name] = [] if kind == "l" else ""
                elif kind == "s":
                    if not isinstance(v, str):
                        errors.append(f"{key}[{i}].{name}: 文字列にしてください")
                    else:
                        out[name] = _clip(v)
                else:
                    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                        errors.append(f"{key}[{i}].{name}: 文字列の配列にしてください")
                    else:
                        out[name] = [_clip(x) for x in v[:LIST_LIMIT]]
            items.append(out)
        clean[key] = items
    return clean, errors


def morning_filename(clean):
    return f"{local_date(parse_dt(clean['ran_at'])[0]).isoformat()}.json"


def write_morning(repo, clean):
    """一時ファイルに書いてから rename する。書いたパスを返す。"""
    d = repo.morning_dir
    d.mkdir(parents=True, exist_ok=True)
    target = d / morning_filename(clean)
    text = json.dumps(clean, ensure_ascii=False, indent=2) + "\n"
    fd, tmp = tempfile.mkstemp(dir=str(d), prefix=".morning-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, target)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return target


def load_morning_file(path):
    """1ファイルを読む。読めなければ ValueError。"""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(str(exc))
    clean, errors = check_morning(data)
    if errors:
        raise ValueError("; ".join(errors))
    return clean


def parse_input(raw):
    """``--from`` の中身（文字列）を検査して整える。ダメなら ValidationError。"""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValidationError(f"JSON として読めません: {exc}")
    clean, errors = check_morning(data)
    if errors:
        raise ValidationError(errors)
    return clean
