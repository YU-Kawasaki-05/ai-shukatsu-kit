"""portal_read.py の監査ログに共通PWが残らないことの回帰テスト。

監査ログを `json.dumps` してから文字列全体に `scrub()` を掛けると、共通PWに `"` や `\\` が
含まれるとき JSON エスケープで形が変わり、`str.replace(SECRET, ...)` が一致せず
**平文のまま書き出される**。記号を必須とするサイトは実在するので、記号入りPWは机上の想定ではない。

ここでは実PWを使わず、記号を含むダミーPWで同じ経路を再現する。
"""

import json
import unittest

from tools.portal_read import audit_lines
from tools.scrub_util import scrub_deep, shorten_deep

# 実際のPWは使わない。JSON でエスケープされる文字を意図的に含めてある。
DUMMY_PWS = (
    'Passw0rd"2026!',      # ダブルクォート
    'Pa\\ss\\word2026',    # バックスラッシュ
    'p\tass\nword',        # 制御文字
    'ふつうの記号なし2026',   # エスケープされない対照
)


def make_scrub(secret):
    return lambda text: text.replace(secret, "***REDACTED***") if secret else text


class TestAuditScrub(unittest.TestCase):
    def _audit_rows(self, pw):
        # main() が実際に積む形（ネスト・リストも混ぜる）
        return [
            {"action": "login", "url": f"https://x.example/login?pw={pw}",
             "title": "応募者ページ", "logged_in": True},
            {"action": "click", "query": "確認", "target": f"押した{pw}",
             "target_ctx": f"周辺{pw}", "reason": f"理由{pw}", "nth": 0},
            {"action": "abort", "before": f"a{pw}", "after": f"b{pw}",
             "nested": {"deep": [f"list{pw}", {"deeper": pw}]}},
            {"action": "goto", "url": f"https://x.example/{pw}"},
        ]

    def test_secret_never_survives_serialization(self):
        for pw in DUMMY_PWS:
            with self.subTest(pw=repr(pw)):
                scrub = make_scrub(pw)
                rows = self._audit_rows(pw)
                lines = [json.dumps(scrub_deep(r, scrub), ensure_ascii=False) for r in rows]
                blob = scrub("\n".join(lines))

                self.assertNotIn(pw, blob, "直列化後の文字列にPWが残っている")
                # 読み手が JSON として復元しても出てこないこと
                for line in blob.splitlines():
                    restored = json.dumps(json.loads(line), ensure_ascii=False)
                    self.assertNotIn(pw, restored, "json.loads で復元するとPWが出てくる")

    def test_old_order_would_have_leaked(self):
        """旧実装（直列化してから scrub）だと漏れることを固定しておく。

        これが落ちるようになったら、この回帰テスト自体が意味を失ったということ。
        """
        pw = 'Passw0rd"2026!'
        scrub = make_scrub(pw)
        rows = self._audit_rows(pw)
        old = scrub("\n".join(json.dumps(r, ensure_ascii=False) for r in rows))
        leaked = any(json.loads(line).get("url", "").endswith(pw)
                     or pw in json.dumps(json.loads(line), ensure_ascii=False)
                     for line in old.splitlines())
        self.assertTrue(leaked, "旧実装が漏らさないなら前提が変わっている")

    def test_scrub_must_run_before_truncation(self):
        """切り詰めを scrub より先に走らせると、共通PWが
        切り取り境界をまたいだときに**断片が平文で残る**。

        21文字のPWのうち20文字が復元可能な形で残りうる。
        """
        pw = 'S3cr3t"P@ss\\word!2026'
        scrub = make_scrub(pw)
        limit = 40
        # PW が limit の境界をまたぐように詰め物を置く
        row = {"error": "x" * (limit - len(pw) + 1) + pw}

        wrong = scrub_deep(shorten_deep(row, limit), scrub)   # 旧: 切ってから scrub
        right = shorten_deep(scrub_deep(row, scrub), limit)   # 現: scrub してから切る

        leaked = wrong["error"]
        self.assertIn(pw[:5], leaked, "前提が崩れている（境界をまたいでいない）")
        self.assertNotIn(pw[:5], right["error"],
                         "scrub を先に掛けてもPWの断片が残っている")
        self.assertNotIn(pw, right["error"])

    def test_audit_lines_keeps_the_required_order(self):
        """実際に監査ログを書く経路（audit_lines）が順序を守っていること。

        util 単体のテストだけだと、合成側で順序を入れ替えても気づけない。
        """
        pw = 'S3cr3t"P@ss\\word!2026'
        scrub = make_scrub(pw)
        limit = 40
        # ① 切り取り境界をまたぐ長い値 ② JSON エスケープされる文字を含む値
        rows = [{"error": "x" * (limit - len(pw) + 1) + pw},
                {"url": f"https://x.example/?pw={pw}"}]
        for line in audit_lines(rows, scrub, limit):
            self.assertNotIn(pw, line)
            for frag_len in (5, 8, 12):
                self.assertNotIn(pw[:frag_len], line,
                                 f"PWの先頭{frag_len}文字が残っている: {line}")
            restored = json.dumps(json.loads(line), ensure_ascii=False)
            self.assertNotIn(pw[:5], restored)

    def test_audit_lines_truncates_for_display(self):
        rows = [{"target": "あ" * 500}]
        line = audit_lines(rows, make_scrub("SEC"), 100)[0]
        self.assertIn("切り詰め", line)
        self.assertLess(len(json.loads(line)["target"]), 200)

    def test_dict_keys_are_scrubbed(self):
        """docstring が『再帰で構造的に防ぐ』と謳っている範囲を固定する。"""
        scrub = make_scrub("SEC")
        got = scrub_deep({"kSECk": "vSECv"}, scrub)
        self.assertEqual({"k***REDACTED***k": "v***REDACTED***v"}, got)

    def test_tuples_and_sets_are_traversed(self):
        scrub = make_scrub("SEC")
        self.assertEqual(["aSEC".replace("SEC", "***REDACTED***")],
                         scrub_deep(("aSEC",), scrub))
        self.assertEqual(["***REDACTED***"], scrub_deep(frozenset({"SEC"}), scrub))

    def test_nested_structures_are_fully_covered(self):
        scrub = make_scrub("SEC")
        blob = {"a": [{"b": ("SEC", {"cSEC": ["SEC"]})}]}
        self.assertNotIn("SEC", json.dumps(scrub_deep(blob, scrub), ensure_ascii=False))

    def test_non_string_values_survive(self):
        scrub = make_scrub("x")
        got = scrub_deep({"n": 1, "b": True, "none": None, "f": 1.5}, scrub)
        self.assertEqual(got, {"n": 1, "b": True, "none": None, "f": 1.5})


if __name__ == "__main__":
    unittest.main()
