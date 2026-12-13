"""deadline_status.next_check の build 時派生表示のテスト。

tasks.yaml を増殖させず、digest.md の専用セクションに「超過」「7日以内」の next_check が現れること、
「将来」「lane=done」「not_target」は現れないことを検証する。
基準日は JH_NOW ではなく最新イベント ts 由来（決定性維持）のため、
イベントを 2026-07-20 に固定して相対日付を制御する。
"""

import unittest

from .helpers import cleanup, make_temp_root, read_bytes, run, write_company

AXES = "{w: 3, f: 3, m: 3, e: 3, r: 3}"


def company_yaml(cid, lane="waiting", state="unpublished", next_check=None,
                 tier="○", extra=""):
    ds = [f"  state: {state}", '  checked: "2026-07-10"', "  source: 公式採用ページ"]
    if next_check:
        ds.append(f'  next_check: "{next_check}"')
    if state == "not_target":
        ds.append("  reason: テスト用の見送り")
        ds.append("  decided_by: 本人")
    body = (
        f"id: {cid}\nname: {cid}\ncluster: 3\ntier: '{tier}'\naxes: {AXES}\n"
        f"lane: {lane}\nnext_action: '確認'\ndeadline_status:\n"
        + "\n".join(ds) + f"\n{extra}"
    )
    return body


class TestNextCheckDerivedViews(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root()
        # 基準日を 2026-07-20 に固定するイベントを追記
        ev = self.root / "data" / "events" / "2026-07.jsonl"
        ev.parent.mkdir(parents=True, exist_ok=True)
        with ev.open("a", encoding="utf-8") as f:
            f.write(
                '{"ts":"2026-07-20T09:00:00+09:00","company":null,'
                '"type":"note","payload":{},"note":"基準日固定","by":"agent"}\n'
            )
        # 超過（7/18 < 7/20）
        write_company(self.root, "超過社",
                      company_yaml("超過社", next_check="2026-07-18"))
        # 7日以内（7/24）
        write_company(self.root, "今週社",
                      company_yaml("今週社", next_check="2026-07-24"))
        # 将来（8/15 > 7/27）→ 非表示
        write_company(self.root, "将来社",
                      company_yaml("将来社", next_check="2026-08-15"))
        # lane=done → 非表示
        write_company(self.root, "完了社",
                      company_yaml("完了社", lane="done", next_check="2026-07-18"))
        # not_target → 非表示
        write_company(self.root, "見送り社",
                      company_yaml("見送り社", state="not_target",
                                   next_check="2026-07-18"))
        code, out, err = run(self.root, "build")
        self.assertEqual(code, 0, msg=err or out)

    def tearDown(self):
        cleanup(self.root)

    def test_digest_section(self):
        digest = read_bytes(self.root, "notes/todos/digest.md").decode("utf-8")
        self.assertIn("次回確認の期限", digest)
        self.assertIn("超過社", digest)
        self.assertIn("⚠️ D+2 2026-07-18 超過社", digest)
        self.assertIn("今週社", digest)
        self.assertNotIn("将来社", digest)
        self.assertNotIn("完了社", digest)
        self.assertNotIn("見送り社", digest)

    def test_derived_rows_are_not_written_to_tasks_yaml(self):
        # 派生の表示は tasks.yaml に書き込まれない（表示専用）
        tasks_yaml = read_bytes(self.root, "data/tasks.yaml").decode("utf-8")
        self.assertNotIn("next-check--", tasks_yaml)

    def test_determinism_with_derived_rows(self):
        first = read_bytes(self.root, "notes/todos/digest.md")
        code, out, err = run(self.root, "build")
        self.assertEqual(code, 0, msg=err or out)
        self.assertEqual(first, read_bytes(self.root, "notes/todos/digest.md"))


if __name__ == "__main__":
    unittest.main()
