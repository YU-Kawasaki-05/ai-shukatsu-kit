""" regression: parallel ``--no-build`` writes must not lose updates.

Real subprocesses (not in-process ``main``) so the flock in ``tools/jh/lock``
is exercised across processes. On a native filesystem all N writes must
survive. If this test ever fails, the lost-update bug has regressed
in jh itself (sandboxed環境の喪失はここでは再現しない).
"""

import os
import subprocess
import sys
import unittest

import yaml

from .helpers import REPO_ROOT, cleanup, make_temp_root

N_TASKS = 8
N_DEADLINES = 6


class TestParallelWrites(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root()
        self.env = {**os.environ, "JH_ROOT": str(self.root)}

    def tearDown(self):
        cleanup(self.root)

    def _spawn(self, *argv):
        return subprocess.Popen(
            [sys.executable, "-m", "tools.jh", *argv],
            cwd=str(REPO_ROOT), env=self.env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

    def test_parallel_task_add_no_build(self):
        procs = [
            self._spawn("task", "add", "--id", f"conc-{i}",
                        "--title", f"並列テスト{i}", "--kind", "active",
                        "--no-build")
            for i in range(N_TASKS)
        ]
        codes = [p.wait(timeout=60) for p in procs]
        self.assertEqual(codes, [0] * N_TASKS)
        tasks = yaml.safe_load(
            (self.root / "data" / "tasks.yaml").read_text(encoding="utf-8"))
        got = sum(1 for t in tasks if str(t.get("id", "")).startswith("conc-"))
        self.assertEqual(got, N_TASKS, "parallel task adds lost updates ")

    def test_parallel_deadline_append_no_build(self):
        before = len(yaml.safe_load(
            (self.root / "data" / "companies" / "アルファ社.yaml")
            .read_text(encoding="utf-8")).get("deadlines") or [])
        procs = [
            self._spawn("deadline", "アルファ社", f"2027-03-{10 + i:02d}",
                        "--label", f"並列DL{i}", "--no-build")
            for i in range(N_DEADLINES)
        ]
        codes = [p.wait(timeout=60) for p in procs]
        self.assertEqual(codes, [0] * N_DEADLINES)
        after = len(yaml.safe_load(
            (self.root / "data" / "companies" / "アルファ社.yaml")
            .read_text(encoding="utf-8")).get("deadlines") or [])
        self.assertEqual(after - before, N_DEADLINES,
                         "parallel deadline appends lost updates ")


if __name__ == "__main__":
    unittest.main()
