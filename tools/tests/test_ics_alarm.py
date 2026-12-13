""" regression: ics の各締切に VALARM が付く。

修正前は VALARM が0件で、カレンダーに購読・インポートしても**通知が一切鳴らな
かった**（締切が「見えるだけ」で「知らせてくれない」）。これが取りこぼしの
構造的な原因だったため、相対トリガーのアラームを必ず出す。
"""

import unittest

from .helpers import cleanup, make_temp_root, read_bytes, run


def ics(root):
    return read_bytes(root, "notes/todos/jobhunt.ics").decode("utf-8")


def vevent_for(text, label):
    """label を含む VEVENT ブロックだけを取り出す。"""
    for block in text.split("BEGIN:VEVENT"):
        if label in block:
            return block
    return ""


class TestIcsAlarm(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root()

    def tearDown(self):
        cleanup(self.root)

    def test_timed_deadline_gets_day_and_hour_alarms(self):
        run(self.root, "deadline", "アルファ社", "2027-03-05T12:00:00+09:00",
            "--label", "アラーム時刻付", "--kind", "es")
        block = vevent_for(ics(self.root), "アラーム時刻付")
        self.assertIn("BEGIN:VALARM", block)
        self.assertIn("TRIGGER:-P1D", block)
        self.assertIn("TRIGGER:-PT3H", block)
        self.assertEqual(block.count("BEGIN:VALARM"), 2)

    def test_date_only_deadline_gets_three_day_and_one_day_alarms(self):
        run(self.root, "deadline", "アルファ社", "2027-03-06",
            "--label", "アラーム日付のみ", "--kind", "es")
        block = vevent_for(ics(self.root), "アラーム日付のみ")
        self.assertIn("TRIGGER:-P3D", block)
        self.assertIn("TRIGGER:-P1D", block)
        self.assertNotIn("TRIGGER:-PT3H", block)
        self.assertEqual(block.count("BEGIN:VALARM"), 2)

    def test_alarm_has_action_and_description(self):
        run(self.root, "deadline", "アルファ社", "2027-03-07",
            "--label", "アラーム内容", "--kind", "es")
        block = vevent_for(ics(self.root), "アラーム内容")
        self.assertIn("ACTION:DISPLAY", block)
        # DESCRIPTION は SUMMARY と同じ文言（通知に社名＋用件が出る）
        self.assertIn("DESCRIPTION:株式会社アルファ アラーム内容", block)

    def test_done_deadline_has_no_alarm(self):
        """完了済みはイベント自体が出ないのでアラームも出ない。"""
        run(self.root, "deadline", "アルファ社", "2027-03-08",
            "--label", "アラーム完了済", "--kind", "es")
        run(self.root, "deadline-done", "アルファ社", "アラーム完了済")
        self.assertNotIn("アラーム完了済", ics(self.root))

    def test_every_event_has_at_least_one_alarm(self):
        """フィクスチャ全件で VALARM 数 ≧ VEVENT 数×2 を保証する。"""
        run(self.root, "build")
        text = ics(self.root)
        n_events = text.count("BEGIN:VEVENT")
        n_alarms = text.count("BEGIN:VALARM")
        self.assertGreater(n_events, 0)
        self.assertEqual(n_alarms, n_events * 2)

    def test_alarms_are_deterministic(self):
        """相対トリガーのみ＝壁時計非依存。build2回でバイト一致。"""
        run(self.root, "build")
        first = read_bytes(self.root, "notes/todos/jobhunt.ics")
        run(self.root, "build")
        self.assertEqual(first, read_bytes(self.root, "notes/todos/jobhunt.ics"))
