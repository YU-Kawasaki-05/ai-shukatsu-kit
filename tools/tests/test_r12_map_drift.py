"""R12 戦略マップドリフト検知のテスト。

role-based-target-map.md の role value=◎ 行だけを対象に、
a) 正本に会社が無い b) 正本 tier が◎でない、を warn で報告する。
role value が ◎ 以外の行と、マップ自体が無い場合は対象外。
"""

import unittest

from tools.jh.audit import run_audit
from tools.jh.repo import Repo

from .helpers import cleanup, make_temp_root, write_company

AXES = "{w: 3, f: 3, m: 3, e: 3, r: 3}"

MAP_TEXT = """# 職種別マップ（テスト用）

| 記号 | 意味 |
|---|---|
| ◎ | 全力本命 |

| 企業 | 想定職種 | role value | repo | メモ |
|---|---|---|---|---|
| アルファ社 | SE | ◎ | 📁 | 正本も◎ → 警告なし |
| ベータ | コンサル | ◎ | 📁 | 正本は○ → 警告 |
| 幻影商事 | DX | ◎ | 🆕 | 正本に無い → 警告 |
| ガンマ社 | CS | ○ | 📁 | ◎以外は対象外 |
"""


def company_yaml(cid, tier, name=None):
    return (
        f"id: {cid}\nname: {name or cid}\ncluster: 3\ntier: '{tier}'\n"
        f"axes: {AXES}\nlane: waiting\n"
        + ("win_path: 'テスト用勝ち筋'\n" if tier == "◎" else "")
        + "deadline_status:\n  state: unpublished\n"
        "  checked: '2026-07-10'\n  next_check: '2026-12-01'\n"
        "  source: 公式\n"
    )


def r12_messages(root):
    findings, _code, _note = run_audit(Repo(root))
    return [str(f) for f in findings if f.rule == "R12"]


class TestR12MapDrift(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root(with_fixtures=False)
        (self.root / "data" / "events").mkdir(parents=True, exist_ok=True)
        (self.root / "data" / "tasks.yaml").write_text("[]\n", encoding="utf-8")
        write_company(self.root, "アルファ社", company_yaml("アルファ社", "◎"))
        write_company(self.root, "ベータ株式会社",
                      company_yaml("ベータ株式会社", "○", name="ベータ株式会社"))
        write_company(self.root, "ガンマ社", company_yaml("ガンマ社", "🛡"))
        self.map_path = self.root / "notes" / "career-strategy" / "role-based-target-map.md"
        self.map_path.parent.mkdir(parents=True, exist_ok=True)
        self.map_path.write_text(MAP_TEXT, encoding="utf-8")

    def tearDown(self):
        cleanup(self.root)

    def test_r12_fires_expected_rows_only(self):
        msgs = r12_messages(self.root)
        self.assertEqual(len(msgs), 2, msgs)
        self.assertTrue(any("ベータ" in m and "tier=○" in m for m in msgs), msgs)
        self.assertTrue(any("幻影商事" in m and "正本 data/companies に無い" in m
                            for m in msgs), msgs)
        # ◎一致（アルファ社）と role value=○（ガンマ社）は警告しない
        self.assertFalse(any("アルファ社" in m for m in msgs), msgs)
        self.assertFalse(any("ガンマ社" in m for m in msgs), msgs)

    def test_r12_is_warn_not_error(self):
        findings, code, _ = run_audit(Repo(self.root), strict=True)
        r12 = [f for f in findings if f.rule == "R12"]
        self.assertTrue(all(f.severity == "warn" for f in r12))

    def test_no_map_no_findings(self):
        self.map_path.unlink()
        self.assertEqual(r12_messages(self.root), [])


if __name__ == "__main__":
    unittest.main()
