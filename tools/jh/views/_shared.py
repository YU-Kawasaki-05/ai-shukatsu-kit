"""Shared derivations for the views (SPEC §4).

Pure, deterministic helpers used by tracker / today / priorities.
No wall-clock, no I/O — everything is derived from ``ctx`` data so identical
``data/`` yields byte-identical views (SPEC §0.4).
"""

import json
import re

from ..util import local_date, parse_dt

# v2 tier (SPEC §2.1) -> the 3-tier scheme the legacy priorities shell renders
# (its CSS/JS only know ◎ / ○ / △). 🎫/🛡/✕ collapse to △; their glyph is kept
# in the card note so the distinction survives.
DISPLAY_TIER = {"◎": "◎", "○": "○", "🎫": "△", "🛡": "△", "✕": "△"}
_GLYPH_TIERS = {"🎫", "🛡", "✕"}
TIER_ORDER = ["◎", "○", "🎫", "🛡", "✕"]

_NOTE_PREFIXES = {
    "role": "職種:",
    "dl": "締切/時期(旧priorities dl):",
    "next_action": "[tracker] 次アクション:",
}


def display_name(c):
    return c.get("name") or c.get("id") or "?"


def display_tier(tier):
    return DISPLAY_TIER.get(tier, "△")


def tier_glyph(tier):
    """The 🎫/🛡/✕ marker to prepend to summaries (empty for ◎/○)."""
    return tier if tier in _GLYPH_TIERS else ""


def is_excluded(c):
    """tier ✕ == 受けない → excluded from the active priorities population."""
    return c.get("tier") == "✕"


def parse_note(note):
    """Split a migrated note into its labelled parts.

    The importer encodes ``職種:`` / ``締切/時期(旧priorities dl):`` / ``[tracker] 次アクション:``
    lines; everything else is the free descriptive text (the original
    priorities note). Missing labels degrade gracefully to "".
    """
    role = dl = next_action = ""
    desc = []
    for raw in (note or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith(_NOTE_PREFIXES["role"]):
            role = line[len(_NOTE_PREFIXES["role"]):].strip()
        elif line.startswith(_NOTE_PREFIXES["dl"]):
            dl = line[len(_NOTE_PREFIXES["dl"]):].strip()
        elif line.startswith(_NOTE_PREFIXES["next_action"]):
            next_action = line[len(_NOTE_PREFIXES["next_action"]):].strip()
        elif line.startswith("[tracker]"):
            continue  # other tracker-origin lines are noise for the views
        else:
            desc.append(line)
    return {"role": role, "dl": dl, "next_action": next_action,
            "desc": " ".join(desc)}


def _deadline_dt(d):
    try:
        dt, date_only = parse_dt(d["date"])
        return dt, date_only
    except (ValueError, KeyError, TypeError):
        return None, None


def nearest_deadline(c):
    """Earliest deadline as ``(dt, date_only, label, kind)`` or ``None``.

    "直近" = earliest by date (deterministic; ties broken by label).
    """
    best = None
    for d in c.get("deadlines") or []:
        if d.get("done"):  # 提出/完了済み締切は「直近」に含めない
            continue
        dt, date_only = _deadline_dt(d)
        if dt is None:
            continue
        key = (dt, str(d.get("label", "")))
        cand = (key, dt, date_only, d.get("label", ""), d.get("kind"))
        if best is None or cand[0] < best[0]:
            best = cand
    if best is None:
        return None
    return best[1], best[2], best[3], best[4]


def fmt_md(dt, date_only):
    """Compact ``M/D`` (or ``M/D H:MM`` for timed) in JST."""
    from ..util import JST

    local = dt.astimezone(JST)
    if date_only:
        return f"{local.month}/{local.day}"
    return f"{local.month}/{local.day} {local.hour}:{local.minute:02d}"


def short_deadline(c, cap=26):
    """Compact deadline string for cards: ``M/D label`` (nearest), else the
    migrated dl note line, else "". Truncated to ``cap`` chars."""
    nd = nearest_deadline(c)
    if nd:
        dt, date_only, label, _kind = nd
        s = f"{fmt_md(dt, date_only)} {label}".strip()
    else:
        s = parse_note(c.get("note")).get("dl", "")
    return truncate(s, cap)


def iso_deadline(c):
    """Full ``YYYY-MM-DD label`` of the nearest deadline (for markdown), or ""."""
    nd = nearest_deadline(c)
    if not nd:
        return parse_note(c.get("note")).get("dl", "")
    dt, _date_only, label, _kind = nd
    return f"{local_date(dt).isoformat()} {label}".strip()


def truncate(text, limit):
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def summary_line(c, limit=120):
    """One-line win_path / note(desc) / concerns summary (SPEC §4 priorities).

    Order: win_path → descriptive note → concerns, joined by ' / ', prefixed
    with the 🎫/🛡/✕ glyph so the collapsed tier keeps its marker.
    """
    pn = parse_note(c.get("note"))
    parts = []
    wp = (c.get("win_path") or "").strip()
    if wp:
        parts.append(wp)
    if pn["desc"] and pn["desc"] not in parts:
        parts.append(pn["desc"])
    concerns = (c.get("concerns") or "").strip()
    if concerns:
        parts.append(f"懸念:{concerns}")
    glyph = tier_glyph(c.get("tier"))
    body = " / ".join(parts) if parts else (pn["desc"] or "")
    if glyph:
        body = f"{glyph} {body}".strip()
    return truncate(body, limit)


def company_role(c):
    """Job-role line: the note's 職種 line, else stage, else ""."""
    return parse_note(c.get("note"))["role"] or (c.get("stage") or "").strip()


def company_next_action(c):
    """Next action: explicit next_action, else the note's [tracker] line."""
    na = (c.get("next_action") or "").strip()
    return na or parse_note(c.get("note"))["next_action"]


def escalation_days(config):
    """Sentinel escalation window in days (config, robust to both layouts)."""
    if isinstance(config, dict):
        sentinel = config.get("sentinel")
        if isinstance(sentinel, dict) and isinstance(
            sentinel.get("escalation_days"), (int, float)
        ):
            return int(sentinel["escalation_days"])
        if isinstance(config.get("escalation_days"), (int, float)):
            return int(config["escalation_days"])
    return 3


def js_json(obj):
    """Deterministic JSON for safe embedding inside a <script> block.

    ``ensure_ascii=False`` keeps Japanese readable; ``</`` is escaped so a
    stray ``</script>`` in data can never break out of the script element.
    """
    text = json.dumps(obj, ensure_ascii=False, indent=2)
    return text.replace("</", "<\\/")


WEEKDAYS = "月火水木金土日"  # ロケールに依らない固定の並び（date.weekday() の順）

_NAME_NOISE = ("株式会社", "有限会社", "合同会社", "（架空）", "(架空)")


def norm_company_name(name):
    """会社名の比較用の形。「株式会社」「（架空）」などと空白を外す。"""
    s = str(name or "")
    for noise in _NAME_NOISE:
        s = s.replace(noise, "")
    return "".join(s.split())


def short_name(c):
    """画面の一言に使う会社名の短い形（なければ表示名）。"""
    return norm_company_name(c.get("name")) or display_name(c)


def weekday_jp(d):
    return WEEKDAYS[d.weekday()]


_SAY_KEEP = re.compile(r"[^0-9A-Za-z_\-ー\u3041-\u3096\u30A1-\u30FA\u3400-\u4DBF\u4E00-\u9FFF々]")


def say_text(s, limit=60):
    """「送る一言」の部品（会社名・タスクの題・締切のラベル）を安全にする。

    スマホでコピーして Claude Code に送る命令になるので、英数字・ひらがな・カタカナ・
    漢字・長音「ー」・「_」「-」だけを残し、それ以外（空白・記号・/・!・バッククォート・改行）は
    消して、limit 字で切る。
    """
    return _SAY_KEEP.sub("", str(s or ""))[:limit]


def html_escape(text):
    return (
        str("" if text is None else text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def reference_date(ctx):
    """The data-derived reference date (latest event / JH_NOW), or None."""
    return local_date(ctx.reference_now) if ctx.reference_now else None


# --- deadline_status.next_check の派生表示 -----------------------

NEXT_CHECK_HORIZON_DAYS = 7


def due_next_checks(ctx, ref_date, horizon_days=NEXT_CHECK_HORIZON_DAYS):
    """coverage の next_check が「超過」または「horizon 日以内」の会社を返す。

    tasks.yaml を増殖させず build 時に導出する。対象外:
    lane=done／tier=✕／state=not_target（意図した見送り）／next_check なし／
    将来（horizon より先）。返り値は (nc_date, delta_days, company, ds) の
    決定的ソート済みリスト。ref_date が無いときは判定不能なので空。
    """
    if ref_date is None:
        return []
    rows = []
    for c in ctx.companies:
        if c.get("tier") == "✕" or c.get("lane") == "done":
            continue
        ds = c.get("deadline_status")
        if not isinstance(ds, dict):
            continue
        if ds.get("state") == "not_target":
            continue
        nc = ds.get("next_check")
        if not nc:
            continue
        try:
            nc_date = local_date(parse_dt(nc)[0])
        except (ValueError, TypeError):
            continue
        delta = (nc_date - ref_date).days
        if delta > horizon_days:
            continue  # 将来分はまだ出さない
        rows.append((nc_date, delta, c, ds))
    rows.sort(key=lambda x: (x[0], x[2].get("id", "")))
    return rows
