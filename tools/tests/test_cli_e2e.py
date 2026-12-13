"""SPEC §7 (2): CLI E2E on fixtures (company add/set/deadline/event + reads)."""

import unittest

from tools.jh import yamlio
from tools.jh.repo import Repo

from .helpers import cleanup, make_temp_root, run


class TestCliE2E(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root()
        self.repo = Repo(self.root)

    def tearDown(self):
        cleanup(self.root)

    def _load(self, cid):
        return yamlio.load(self.repo.company_file(cid))

    def test_full_sequence(self):
        code, _, err = run(
            self.root,
            "company", "add", "デルタ社",
            "--name", "デルタ株式会社",
            "--cluster", "3", "--tier", "◎", "--lane", "now",
            "--axes", "4,4,5,3,4", "--win-path", "勝ち筋",
            "--no-build",
        )
        self.assertEqual(code, 0, err)

        self.assertEqual(run(self.root, "set", "デルタ社", "stage=一次面接", "axes.w=5", "--no-build")[0], 0)
        self.assertEqual(
            run(self.root, "deadline", "デルタ社", "2026-07-30T14:00:00+09:00",
                "--label", "一次面接", "--kind", "interview", "--no-build")[0],
            0,
        )
        self.assertEqual(
            run(self.root, "event", "デルタ社", "note", "--note", "接触", "--payload", "ch=li",
                "--no-build")[0],
            0,
        )
        self.assertEqual(run(self.root, "build")[0], 0)

        data = self._load("デルタ社")
        self.assertEqual(data["stage"], "一次面接")
        self.assertEqual(data["axes"]["w"], 5)
        self.assertEqual(len(data["deadlines"]), 1)
        self.assertEqual(data["deadlines"][0]["kind"], "interview")

        # deadline_set + note events landed in the month file
        events = list(self.repo.events_dir.glob("*.jsonl"))
        self.assertTrue(events)
        text = "".join(p.read_text(encoding="utf-8") for p in events)
        self.assertIn("deadline_set", text)
        self.assertIn("接触", text)

    def test_submit_and_result(self):
        run(self.root, "submit", "アルファ社", "--type", "ES", "--question", "自己PR",
            "--file", "companies/アルファ社/entries/es_v2.md", "--chars", "400", "--no-build")
        data = self._load("アルファ社")
        self.assertEqual(data["documents"][-1]["result"], "待ち")

        run(self.root, "result", "アルファ社", "通過", "--stage", "二次面接", "--no-build")
        data = self._load("アルファ社")
        self.assertEqual(data["stage"], "二次面接")
        self.assertEqual(data["documents"][-1]["result"], "通過")

    def test_task_lifecycle(self):
        self.assertEqual(
            run(self.root, "task", "add", "--id", "x1", "--title", "T", "--company", "アルファ社",
                "--due", "2026-08-01", "--effort", "2h", "--no-build")[0],
            0,
        )
        self.assertEqual(run(self.root, "task", "set", "x1", "priority=high", "--no-build")[0], 0)
        self.assertEqual(run(self.root, "task", "done", "x1", "--no-build")[0], 0)
        tasks = yamlio.load(self.repo.tasks_file)
        t = next(t for t in tasks if t["id"] == "x1")
        self.assertEqual(t["kind"], "done")
        self.assertEqual(t["priority"], "high")

    def test_validation_error_exit_code_2(self):
        code, _, _ = run(self.root, "company", "add", "badco", "--name", "B",
                         "--cluster", "99", "--tier", "○", "--no-build")
        self.assertEqual(code, 2)

    def test_set_invalid_value_rejected(self):
        code, _, _ = run(self.root, "set", "アルファ社", "cluster=abc", "--no-build")
        self.assertEqual(code, 2)

    def test_duplicate_company_rejected(self):
        code, _, _ = run(self.root, "company", "add", "アルファ社", "--name", "X",
                         "--cluster", "1", "--tier", "○", "--no-build")
        self.assertEqual(code, 1)

    def test_build_generates_views(self):
        run(self.root, "build")
        for rel in ("notes/todos/digest.md", "notes/todos/jobhunt.ics"):
            self.assertTrue((self.root / rel).exists(), rel)
        self.assertTrue(self.repo.index_db.exists())


if __name__ == "__main__":
    unittest.main()
