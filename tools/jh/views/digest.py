"""digest.md view (SPEC §4).

Upcoming deadlines within 14 days (⚠️ within 3 days) + expired incomplete
tasks + a capacity warning. All windows are relative to ``ctx.reference_now``
(data-derived), so the output is deterministic.
"""

import re
from datetime import timedelta

from ..util import local_date, parse_dt
from .coverage import coverage_counts

OUTPUT_PATH = "notes/todos/digest.md"

_HOURS_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:h|hr|hours?|時間)", re.IGNORECASE)
_MINS_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:m|min|mins?|分)", re.IGNORECASE)


def _parse_effort_hours(effort):
    """Parse a free-text effort into hours, or None if not numeric."""
    if not effort or not isinstance(effort, str):
        return None
    total = 0.0
    matched = False
    for m in _HOURS_RE.finditer(effort):
        total += float(m.group(1))
        matched = True
    for m in _MINS_RE.finditer(effort):
        total += float(m.group(1)) / 60.0
        matched = True
    return round(total, 2) if matched else None


def _display_name(c):
    return c.get("name") or c.get("id") or "?"


def _fmt_hours(h):
    return f"{h:g}h"


def generate(ctx):
    ref = ctx.reference_now
    ref_date = local_date(ref) if ref else None
    lines = [ctx.header(), ""]
    basis = ref_date.isoformat() if ref_date else "不明"
    lines.append(f"# ダイジェスト（基準日: {basis}）")
    lines.append("")

    unclassified, access_required = coverage_counts(ctx.companies)
    lines.append(f"カバレッジ: 未分類{unclassified}社 / 本人確認待ち{access_required}社")
    lines.append("")

    lines.append("## 締切（今後14日）")
    lines.extend(_upcoming_section(ctx, ref_date))
    lines.append("")

    lines.append("## 次回確認の期限（coverage next_check・）")
    lines.extend(_next_check_section(ctx, ref_date))
    lines.append("")

    lines.append("## 期限切れ・未完タスク")
    lines.extend(_expired_tasks_section(ctx, ref_date))
    lines.append("")

    lines.append("## キャパ警告")
    lines.extend(_capacity_section(ctx, ref_date))
    lines.append("")

    return {OUTPUT_PATH: "\n".join(lines) + "\n"}


def _upcoming_section(ctx, ref_date):
    rows = []
    for c in ctx.companies:
        for d in c.get("deadlines") or []:
            if d.get("done"):  # 完了済みは表示しない
                continue
            try:
                dt, _ = parse_dt(d["date"])
            except (ValueError, KeyError, TypeError):
                continue
            ddate = local_date(dt)
            delta = (ddate - ref_date).days if ref_date else None
            if ref_date is not None and not (0 <= delta <= 14):
                continue
            rows.append((ddate, c.get("id", ""), d.get("label", ""), delta, c, d))
    rows.sort(key=lambda x: (x[0], x[1], x[2]))
    if not rows:
        return ["- なし"]
    out = []
    for ddate, _cid, label, delta, c, d in rows:
        mark = "⚠️ " if (delta is not None and delta <= 3) else ""
        dn = f"D-{delta} " if delta is not None else ""
        kind = d.get("kind")
        ksuffix = f" ({kind})" if kind else ""
        out.append(
            f"- {mark}{dn}{ddate.isoformat()} {_display_name(c)}: {label}{ksuffix}"
        )
    return out


def _next_check_section(ctx, ref_date):
    """coverage の next_check が超過・7日以内の会社を行動として出す。"""
    from . import _shared as S

    rows = S.due_next_checks(ctx, ref_date)
    if not rows:
        return ["- なし"]
    out = []
    for nc_date, delta, c, ds in rows:
        if delta < 0:
            mark, dn = "⚠️ ", f"D+{-delta} "
        else:
            mark, dn = ("⚠️ " if delta <= 3 else ""), f"D-{delta} "
        state = ds.get("state", "?")
        source = (ds.get("source") or "").strip()
        src = f" 確認先={source}" if source else ""
        out.append(
            f"- {mark}{dn}{nc_date.isoformat()} {_display_name(c)}"
            f" (state={state}){src}"
        )
    return out


def _expired_tasks_section(ctx, ref_date):
    if ref_date is None:
        return ["- なし"]
    rows = []
    for t in ctx.tasks:
        if t.get("kind") == "done" or not t.get("due"):
            continue
        try:
            dt, _ = parse_dt(t["due"])
        except (ValueError, TypeError):
            continue
        due_date = local_date(dt)
        if due_date >= ref_date:
            continue
        overdue = (ref_date - due_date).days
        rows.append((due_date, t.get("id", ""), overdue, t))
    rows.sort(key=lambda x: (x[0], x[1]))
    if not rows:
        return ["- なし"]
    out = []
    for due_date, _tid, overdue, t in rows:
        comp = f" [{t['company']}]" if t.get("company") else ""
        out.append(f"- {due_date.isoformat()} (D+{overdue}) {t.get('title', '')}{comp}")
    return out


def _capacity_section(ctx, ref_date):
    capacity = (ctx.config.get("capacity") or {}) if isinstance(ctx.config, dict) else {}
    weekly = capacity.get("weekly_hours")

    week_tasks = []
    for t in ctx.tasks:
        if t.get("kind") == "done":
            continue
        if ref_date is None or not t.get("due"):
            continue
        try:
            dt, _ = parse_dt(t["due"])
        except (ValueError, TypeError):
            continue
        due_date = local_date(dt)
        if ref_date <= due_date <= ref_date + timedelta(days=7):
            week_tasks.append(t)

    efforts = [_parse_effort_hours(t.get("effort")) for t in week_tasks]
    all_numeric = week_tasks and all(x is not None for x in efforts)

    out = []
    if isinstance(weekly, (int, float)):
        out.append(f"- 週次可処分時間: {_fmt_hours(weekly)}")
    else:
        out.append("- 週次可処分時間: 未設定（config.yaml capacity.weekly_hours）")

    if all_numeric:
        total = round(sum(efforts), 2)
        verdict = "⚠️ 超過" if isinstance(weekly, (int, float)) and total > weekly else "OK"
        out.append(f"- 今週タスクeffort合計: {_fmt_hours(total)}（{len(week_tasks)}件）→ {verdict}")
    else:
        out.append(
            f"- 今週の未完タスク: {len(week_tasks)}件（effort数値化不能のため件数ベース）"
        )
    return out
