"""coverage.md view (SPEC §4).

全候補（tier≠✕ かつ lane≠done）を締切確認状態ごとに4群+未分類へ分けて表示する。
「調べただけで応募判断を忘れる／見送りと見落としを混同する」を防ぐカバレッジ一覧。

各社は deadline_status.state を主キーに 1 群へ割り当てる（未分類を最優先で先頭表示）。
lane=active/now でも state が access_required 等なら、行動の律速である確認先の群
（②本人確認 / ③定期確認）へ入れる。純粋な active/now の進行案件は state=confirmed
として①に入る。純粋・決定的な導出のみで、実時刻には依存しない（SPEC §0.4）。
"""

from . import _shared as S

OUTPUT_PATH = "notes/todos/coverage.md"

# group key -> (見出し, ...) 表示順は下記 _GROUP_ORDER で固定。
_GROUP_HEADINGS = {
    "unclassified": "⚠️ 未分類（deadline_status 無し）",
    "act_now": "① 今すぐ提出・選考対応",
    "self_check": "② 本人確認が必要",
    "periodic": "③ 定期確認（AI・公式）",
    "waived": "④ 意図した見送り・次回待ち",
}
_GROUP_ORDER = ["unclassified", "act_now", "self_check", "periodic", "waived"]

_TABLE_HEAD = [
    "| 会社 | tier | 状態 | 締切/次回確認 | 確認先 | 次アクション | 見送り理由 |",
    "|---|---|---|---|---|---|---|",
]


def _status(c):
    ds = c.get("deadline_status")
    return ds if isinstance(ds, dict) else None


def _state(c):
    ds = _status(c)
    return ds.get("state") if ds else None


def population(companies):
    """カバレッジ対象 = tier≠✕ かつ lane≠done。"""
    return [c for c in companies if c.get("tier") != "✕" and c.get("lane") != "done"]


def coverage_counts(companies):
    """(未分類数, 本人確認待ち=access_required数) — digest サマリと共有。"""
    pop = population(companies)
    unclassified = sum(1 for c in pop if not _state(c))
    access_required = sum(1 for c in pop if _state(c) == "access_required")
    return unclassified, access_required


def _group_of(c):
    st = _state(c)
    if not st:
        return "unclassified"
    if st == "access_required":
        return "self_check"
    if st in ("unpublished", "closed"):
        return "periodic"
    if st == "not_target":
        return "waived"
    return "act_now"  # confirmed


def _cell(text):
    return (str("" if text is None else text)
            .replace("\n", " ").replace("|", "\\|").strip()) or "—"


def _when(c, st):
    if st == "confirmed":
        return S.iso_deadline(c) or "—"
    ds = _status(c) or {}
    return ds.get("next_check") or "—"


def _row(c):
    st = _state(c)
    ds = _status(c) or {}
    return "| " + " | ".join([
        _cell(S.display_name(c)),
        _cell(c.get("tier")),
        _cell(st or "未分類"),
        _cell(_when(c, st)),
        _cell(ds.get("source")),
        _cell(S.company_next_action(c)),
        _cell(ds.get("reason")),
    ]) + " |"


def generate(ctx):
    ref = S.reference_date(ctx)
    basis = ref.isoformat() if ref else "データ由来"
    pop = population(ctx.companies)
    groups = {k: [] for k in _GROUP_ORDER}
    for c in sorted(pop, key=lambda x: x.get("id", "")):
        groups[_group_of(c)].append(c)

    lines = [ctx.header(), "", f"# 締切カバレッジ（基準日: {basis}）", ""]
    lines.append(f"全候補 {len(pop)}社（tier≠✕・lane≠done）。未分類を最優先で確認する。")
    lines.append("")
    for key in _GROUP_ORDER:
        rows = groups[key]
        lines.append(f"## {_GROUP_HEADINGS[key]}（{len(rows)}社）")
        lines.append("")
        if not rows:
            lines.append("（なし）")
            lines.append("")
            continue
        lines += _TABLE_HEAD
        for c in rows:
            lines.append(_row(c))
        lines.append("")
    return {OUTPUT_PATH: "\n".join(lines) + "\n"}
