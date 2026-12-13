"""SPEC §7 (5): golden comparison for every generated view.

digest.md / jobhunt.ics / tracker.md / today.html / priorities.html / coverage.md。
"""

import unittest

from .helpers import GOLDEN, cleanup, make_temp_root, read_bytes, run

GOLDEN_VIEWS = {
    "notes/todos/digest.md": "digest.md",
    "notes/todos/jobhunt.ics": "jobhunt.ics",
    "tracker.md": "tracker.md",
    "notes/todos/today.html": "today.html",
    "notes/todos/priorities.html": "priorities.html",
    "notes/todos/coverage.md": "coverage.md",
}


class TestGoldenViews(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root()
        run(self.root, "build")

    def tearDown(self):
        cleanup(self.root)

    def test_all_views_match_golden(self):
        for rel, golden in GOLDEN_VIEWS.items():
            with self.subTest(view=rel):
                expected = (GOLDEN / golden).read_bytes()
                actual = read_bytes(self.root, rel)
                self.assertEqual(actual, expected, f"{rel} drifted from golden")

    def test_no_leftover_shell_tokens(self):
        for rel in ("notes/todos/today.html", "notes/todos/priorities.html"):
            text = read_bytes(self.root, rel).decode("utf-8")
            self.assertNotIn("JH_", text, f"{rel} has an unfilled JH_ token")


if __name__ == "__main__":
    unittest.main()
