"""SPEC §5 R10 on the WP3 view set (view-series test).

Demonstrates the required behaviour: build → R10 green; a one-character hand
edit of a generated HTML view → R10 warns; rebuild → green again. Also confirms
R10 is a warning (never fails a non-strict/strict-on-warnings audit).
"""

import unittest

from tools.jh.audit import run_audit
from tools.jh.repo import Repo

from .helpers import cleanup, make_temp_root, run


def _r10(findings):
    return [f for f in findings if f.rule == "R10"]


class TestR10OnViews(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root()
        self.repo = Repo(self.root)
        run(self.root, "build")

    def tearDown(self):
        cleanup(self.root)

    def test_green_after_build(self):
        findings, _code, note = run_audit(self.repo)
        self.assertEqual(_r10(findings), [], [str(f) for f in findings])
        self.assertIn("R10 checked", note)

    def test_one_char_edit_of_today_warns(self):
        view = self.root / "notes" / "todos" / "today.html"
        view.write_text(view.read_text(encoding="utf-8") + " ", encoding="utf-8")
        findings, code, _ = run_audit(self.repo)
        r10 = _r10(findings)
        self.assertTrue(r10, "R10 should fire on a hand-edited view")
        self.assertTrue(any("today.html" in f.message for f in r10))
        # R10 is a warning: non-strict audit still exits 0.
        self.assertEqual(code, 0)
        self.assertTrue(all(f.severity == "warn" for f in r10))

    def test_rebuild_restores_green(self):
        view = self.root / "notes" / "todos" / "priorities.html"
        view.write_text(view.read_text(encoding="utf-8") + "<!-- x -->", encoding="utf-8")
        self.assertTrue(_r10(run_audit(self.repo)[0]))
        run(self.root, "build")
        self.assertEqual(_r10(run_audit(self.repo)[0]), [])


if __name__ == "__main__":
    unittest.main()
