"""tracker.md view (SPEC §4).

Selection-stage definitions (static text) + pipeline table (lane active/now) +
未応募 grouped by tier (◎→○→🎫→🛡→✕) + 完了 (lane done). The long event
history table is intentionally excluded — events/ + digest own history.
"""

from . import _shared as S

OUTPUT_PATH = "tracker.md"

# Static block, verbatim from the legacy tracker.md head (SPEC §4).
STAGE_DEFINITION = """## 選考ステージ定義

| ステージ | 内容 | 次に必要なもの |
|---|---|---|
| 情報収集 | 企業・部門・インターン情報を調査中 | research.md / questions.md の整備 |
| 応募準備 | 応募予定で設問・締切を確認中 | ES設問、締切、提出物の確認 |
| ES作成中 | 提出書類を作成中 | entries/ にバージョン付きで保存 |
| ES提出済み | ES提出済み、Webテスト等の前後 | 適性検査・次ステップ確認 |
| Webテスト/適性検査 | Webテスト・適性検査対応中/完了 | 結果待ち、必要なら対策記録 |
| 書類選考中 | 書類・適性検査の結果待ち | 結果確認 |
| GD/グループワーク | GD・グループワーク予定/完了 | 振り返り、次面接準備 |
| ケース/筆記 | ケース面接・筆記試験予定/完了 | 振り返り、次面接準備 |
| 一次面接 | 一次面接予定/完了 | interview/prep.md、面接ログ |
| 二次面接 | 二次面接予定/完了 | interview/prep.md、面接ログ |
| 最終面接 | 最終面接予定/完了 | interview/prep.md、面接ログ |
| インターン参加 | インターン参加予定/参加中/完了 | 参加ログ、早期選考確認 |
| 早期選考案内 | インターン後などの早期選考案内 | 応募意思決定、締切確認 |
| 内定 | 内定獲得 | 条件確認、承諾/辞退判断 |
| 不合格 | 選考終了 | 振り返り、次に活かす点 |
| 辞退 | 自分から辞退 | 理由記録 |"""

_TIER_LABELS = {
    "◎": "◎ 本命", "○": "○ メイン", "🎫": "🎫 宝くじ（受かれば激変）",
    "🛡": "🛡 低工数保険", "✕": "✕ 除外・受けない",
}


def _cell(text):
    """Escape a value for a Markdown table cell (pipes / newlines)."""
    return (str("" if text is None else text)
            .replace("\n", " ").replace("|", "\\|").strip())


def generate(ctx):
    ref = S.reference_date(ctx)
    basis = ref.isoformat() if ref else "データ由来"
    lines = [ctx.header(), "", "# 応募管理", "", f"最終更新: {basis}", "",
             "> AUTO-GENERATED: 正本は `data/`。編集は `jh` CLI 経由で。", "",
             "---", "", STAGE_DEFINITION, "", "---", ""]

    lines += _pipeline_section(ctx)
    lines += ["", "---", ""]
    lines += _backlog_section(ctx)
    lines += ["", "---", ""]
    lines += _done_section(ctx)
    lines.append("")
    return {OUTPUT_PATH: "\n".join(lines) + "\n"}


def _sorted(companies):
    return sorted(companies, key=lambda c: c.get("id", ""))


def _pipeline_section(ctx):
    rows = _sorted([c for c in ctx.companies if c.get("lane") in ("active", "now")])
    out = ["## 選考パイプライン（進行中）", ""]
    if not rows:
        out.append("進行中の選考はありません。")
        return out
    out += ["| 企業 | ステージ | 次アクション | 直近締切 | 更新 |",
            "|---|---|---|---|---|"]
    for c in rows:
        out.append("| " + " | ".join([
            _cell(S.display_name(c)),
            _cell(c.get("stage") or "—"),
            _cell(S.company_next_action(c) or "—"),
            _cell(S.iso_deadline(c) or "—"),
            _cell(c.get("updated") or "—"),
        ]) + " |")
    return out


def _backlog_section(ctx):
    out = ["## 未応募（Tier別）", ""]
    backlog = [c for c in ctx.companies if c.get("lane") in ("autumn", "winter", "waiting")]
    any_rows = False
    for tier in S.TIER_ORDER:
        group = _sorted([c for c in backlog if c.get("tier") == tier])
        if not group:
            continue
        any_rows = True
        out += [f"### {_TIER_LABELS.get(tier, tier)}（{len(group)}社）", "",
                "| 企業 | 職種 | 勝ち筋・懸念・メモ | 次アクション | 締切/時期 |",
                "|---|---|---|---|---|"]
        for c in group:
            out.append("| " + " | ".join([
                _cell(S.display_name(c)),
                _cell(S.company_role(c) or "—"),
                _cell(S.summary_line(c) or "—"),
                _cell(S.company_next_action(c) or "—"),
                _cell(S.short_deadline(c) or "—"),
            ]) + " |")
        out.append("")
    if not any_rows:
        out.append("未応募候補はありません。")
    return out


def _done_section(ctx):
    rows = _sorted([c for c in ctx.companies if c.get("lane") == "done"])
    out = ["## 完了", ""]
    if not rows:
        out.append("完了した応募はありません。")
        return out
    out += ["| 企業 | ステージ | メモ |", "|---|---|---|"]
    for c in rows:
        out.append("| " + " | ".join([
            _cell(S.display_name(c)),
            _cell(c.get("stage") or "—"),
            _cell(S.summary_line(c, 100) or "—"),
        ]) + " |")
    return out
