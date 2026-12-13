""" regression: ``jh deadline-done`` marks deadlines done and all
views / ics / digest / R3 exclude them."""

import unittest

import yaml

from .helpers import cleanup, make_temp_root, read_bytes, run


class TestDeadlineDone(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root()

    def tearDown(self):
        cleanup(self.root)

    def test_done_excluded_everywhere(self):
        # 追加 → ics に載る
        code, _, _ = run(
            self.root, "deadline", "アルファ社", "2027-01-15",
            "--label", "UI001テスト提出物", "--kind", "es",
        )
        self.assertEqual(code, 0)
        self.assertIn("UI001テスト提出物".encode(),
                      read_bytes(self.root, "notes/todos/jobhunt.ics"))

        # done → yaml に done: true、ics から消える
        code, out, _ = run(self.root, "deadline-done", "アルファ社", "UI001テスト")
        self.assertEqual(code, 0)
        self.assertIn("deadline done:", out)
        data = yaml.safe_load(
            (self.root / "data" / "companies" / "アルファ社.yaml").read_text(
                encoding="utf-8"))
        hit = [d for d in data["deadlines"] if d.get("label") == "UI001テスト提出物"]
        self.assertTrue(hit and hit[0].get("done") is True)
        self.assertNotIn("UI001テスト提出物".encode(),
                         read_bytes(self.root, "notes/todos/jobhunt.ics"))

        # SQLite索引にも done=1
        code, out, _ = run(
            self.root, "sql",
            "SELECT done FROM deadlines WHERE label='UI001テスト提出物'")
        self.assertEqual(code, 0)
        self.assertIn("1", out)

    def test_done_excluded_from_r3(self):
        # R3は「期限切れ かつ stage空(or停滞タスク)」で発火する。
        # stage未設定の新会社に過去締切を付けて発火→doneで消えることを確認。
        run(self.root, "company", "add", "R3テスト社", "--name", "R3テスト社",
            "--cluster", "1", "--tier", "○", "--no-build")
        run(self.root, "deadline", "R3テスト社", "2026-01-05",
            "--label", "UI001過去締切", "--kind", "other")
        _, out, _ = run(self.root, "audit")
        self.assertIn("2026-01-05", out)  # R3 (stage is empty) が拾う
        code, _, _ = run(self.root, "deadline-done", "R3テスト社", "2026-01-05")
        self.assertEqual(code, 0)
        _, out, _ = run(self.root, "audit")
        self.assertNotIn("2026-01-05", out)

    def test_no_match_is_error(self):
        code, _, err = run(self.root, "deadline-done", "アルファ社", "存在しない照合語")
        self.assertEqual(code, 1)
        self.assertIn("no open deadline", err)


if __name__ == "__main__":
    unittest.main()
