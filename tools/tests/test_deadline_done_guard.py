""" regression: deadline-done の巻き添えを防ぎ、戻せるようにする。

`jh deadline-done <id> 人事面談` が2件にマッチした場合:
  ① 人事面談（オンライン）                              ← 閉じたかったもの
  ② 応募締切（…※人事面談とは別導線）                    ← 巻き添え
②は未応募のまま過ぎた取りこぼしだが「完了」となり、ビュー・ics・R3・締切時系列の
すべてから消える。ラベルの注記そのものがマッチの原因になる。
取りこぼしが静かに消えるのは目標（機会を逃さない）に反するため、複数マッチは既定で拒否する。
"""

import unittest

from .helpers import cleanup, make_temp_root, read_bytes, run


class TestDeadlineDoneGuard(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root()
        # 実際の事故と同じ形: 一方のラベルに他方を指す注記が入っている
        run(self.root, "deadline", "アルファ社", "2026-09-10T10:00:00+09:00",
            "--label", "人事面談（オンライン）", "--kind", "interview")
        run(self.root, "deadline", "アルファ社", "2026-09-09",
            "--label", "応募締切（※9/10人事面談とは別導線）", "--kind", "es")

    def tearDown(self):
        cleanup(self.root)

    def _open_labels(self):
        code, out, _ = run(self.root, "sql",
                           "SELECT label FROM deadlines WHERE company='アルファ社' AND done=0")
        return out

    def test_multiple_match_is_refused_by_default(self):
        code, _, err = run(self.root, "deadline-done", "アルファ社", "人事面談")
        self.assertEqual(1, code, "複数マッチが拒否されていない")
        self.assertIn("matched 2 open deadlines", err)
        # 拒否されたのだから、どちらも閉じていない
        self.assertIn("人事面談（オンライン）", self._open_labels())
        self.assertIn("応募締切", self._open_labels())

    def test_refusal_lists_the_candidates(self):
        """どれとどれがマッチしたのかを出さないと、利用者は直せない。"""
        _, _, err = run(self.root, "deadline-done", "アルファ社", "人事面談")
        self.assertIn("人事面談（オンライン）", err)
        self.assertIn("応募締切", err)

    def test_specific_match_still_works(self):
        code, _, _ = run(self.root, "deadline-done", "アルファ社", "2026-09-10")
        self.assertEqual(0, code)
        self.assertNotIn("人事面談（オンライン）", self._open_labels())
        self.assertIn("応募締切", self._open_labels(), "巻き添えで閉じている")

    def test_all_flag_allows_multiple(self):
        code, out, _ = run(self.root, "deadline-done", "アルファ社", "人事面談", "--all")
        self.assertEqual(0, code)
        self.assertNotIn("人事面談（オンライン）", self._open_labels())
        self.assertNotIn("応募締切（※9/10", self._open_labels())

    def test_single_match_is_unaffected(self):
        code, _, _ = run(self.root, "deadline-done", "アルファ社", "応募締切")
        self.assertEqual(0, code, "単独マッチが拒否されている")

    def test_undone_restores_a_deadline(self):
        run(self.root, "deadline-done", "アルファ社", "2026-09-09")
        self.assertNotIn("応募締切", self._open_labels())
        code, out, _ = run(self.root, "deadline-undone", "アルファ社", "2026-09-09",
                           "--reason", "取り違えだった")
        self.assertEqual(0, code, "戻せていない")
        self.assertIn("応募締切", self._open_labels(), "ビューに戻っていない")

    def test_undone_records_an_event(self):
        """正本を変えたのにイベントが残らないと履歴が乖離する。

        実際にこの失敗を踏んだ: `deadline_undone` を EVENT_TYPES に登録する前は
        `save_company()` の後で `append_event()` が検証エラーになり、
        **データだけ変わってイベントが残らなかった**。
        """
        run(self.root, "deadline-done", "アルファ社", "2026-09-09")
        run(self.root, "deadline-undone", "アルファ社", "2026-09-09", "--reason", "誤り")
        _, out, _ = run(self.root, "sql",
                        "SELECT type FROM events WHERE company='アルファ社' AND type='deadline_undone'")
        self.assertIn("deadline_undone", out, "deadline_undone イベントが記録されていない")

    def test_undone_refuses_multiple_by_default(self):
        run(self.root, "deadline-done", "アルファ社", "人事面談", "--all")
        code, _, err = run(self.root, "deadline-undone", "アルファ社", "人事面談")
        self.assertEqual(1, code, "戻す側も複数マッチを拒否すべき")
        self.assertIn("matched 2 done deadlines", err)

    def test_undone_errors_when_nothing_is_done(self):
        code, _, err = run(self.root, "deadline-undone", "アルファ社", "応募締切")
        self.assertEqual(1, code)
        self.assertIn("no done deadline", err)

    def test_restored_deadline_reappears_in_the_ics(self):
        """戻した締切がカレンダー（ics）に再登場する（消えたままにならない）。"""
        run(self.root, "deadline-done", "アルファ社", "2026-09-09")
        run(self.root, "deadline-undone", "アルファ社", "2026-09-09")
        run(self.root, "build")
        ics = read_bytes(self.root, "notes/todos/jobhunt.ics").decode("utf-8")
        self.assertIn("応募締切", ics, "戻したのにカレンダーに出ていない")
