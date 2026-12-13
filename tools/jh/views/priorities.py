"""priorities.html view (SPEC §4).

Legacy hand-authored shell (5-axis cards, lane/tier filters, ワクワク dot-click
localStorage editing) is frozen in ``_priorities_shell.SHELL``; only the
``DATA`` array is generated from ``data/companies/``. The shell's CSS/JS only
know ◎/○/△, so v2 tiers 🎫/🛡/✕ collapse to △ (glyph kept in the note) and
✕ becomes ``excluded`` (dropped from the active population, as the legacy view
did for 受けない candidates).
"""

from . import _shared as S
from ._priorities_shell import SHELL

OUTPUT_PATH = "notes/todos/priorities.html"


def _data_obj(c):
    axes = c.get("axes") or {}
    obj = {
        "n": c.get("id", ""),
        "role": S.company_role(c),
        "lane": c.get("lane", "waiting"),
        "dl": S.short_deadline(c),
        "w": axes.get("w", 3),
        "f": axes.get("f", 3),
        "m": axes.get("m", 3),
        "e": axes.get("e", 3),
        "r": axes.get("r", 3),
        "tier": S.display_tier(c.get("tier")),
        "note": S.summary_line(c),
    }
    if S.is_excluded(c):
        obj["excluded"] = True
    return obj


def generate(ctx):
    ref = S.reference_date(ctx)
    eyebrow = f"Candidate Priorities · {ref.isoformat()}" if ref else "Candidate Priorities"
    # Skip lane=done (completed selections are not prioritisation candidates).
    data = [_data_obj(c) for c in ctx.companies if c.get("lane") != "done"]

    html = SHELL
    html = html.replace("JH_HEADER_COMMENT", ctx.header())
    html = html.replace("JH_PRIORITIES_EYEBROW", S.html_escape(eyebrow))
    html = html.replace("JH_DATA_JSON", S.js_json(data))
    return {OUTPUT_PATH: html}
