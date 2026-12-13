""" regression: R5 のうち住所・郵便番号は warn、機密語は error。

企業の所在地（勤務地）は重要な判断軸で data/ に正当に記録される。これを error に
すると `--strict` が恒久的に赤くなる。
一方でパスワード・受験ID・電話番号・calendar_id は追記専用ファイルに入ると
回収不能なので error のまま維持する。
"""

import unittest

from tools.jh.audit import _WARN_ONLY_SECRET_NAMES

from .helpers import cleanup, make_temp_root, run, write_company
from .test_audit import company_yaml


def findings(root):
    code, out, _ = run(root, "audit")
    return code, [l for l in out.splitlines() if l.startswith("[R5]")]


class TestR5Severity(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root()

    def tearDown(self):
        cleanup(self.root)

    def test_address_is_warn_not_error(self):
        write_company(
            self.root, "r5addr",
            company_yaml("r5addr", extra="note: |\n  本社所在地は兵庫県神戸市中央区港島南町1-17\n"),
        )
        _, lines = findings(self.root)
        hit = [l for l in lines if "address" in l]
        self.assertTrue(hit, "住所が検知されていない")
        self.assertTrue(all("warn" in l for l in hit), f"warnでない: {hit}")

    def test_address_does_not_block_strict(self):
        write_company(
            self.root, "r5addr2",
            company_yaml("r5addr2", extra="note: |\n  勤務地は東京都中央区京橋2-18\n"),
        )
        code, _, _ = run(self.root, "audit", "--strict", "--as-of", "2026-07-13")
        self.assertEqual(code, 0, "住所だけで --strict が失敗している")

    def test_keyword_is_still_error(self):
        write_company(
            self.root, "r5kw",
            # 値が続く形にする（語だけは検知しない契約になった）
            company_yaml("r5kw", extra="note: |\n  受験ID: 20280001\n"),
        )
        _, lines = findings(self.root)
        hit = [l for l in lines if "keyword" in l]
        self.assertTrue(hit, "機密語が検知されていない")
        self.assertTrue(all("ERROR" in l for l in hit), f"errorでない: {hit}")

    def test_keyword_blocks_strict(self):
        write_company(
            self.root, "r5kw2",
            # 値が続く形にする（語だけは検知しない契約になった）
            company_yaml("r5kw2", extra="note: |\n  password: hunter2xyz\n"),
        )
        code, _, _ = run(self.root, "audit", "--strict")
        self.assertEqual(code, 2, "機密語で --strict が止まっていない")

    def test_phone_is_still_error(self):
        write_company(
            self.root, "r5tel",
            company_yaml("r5tel", extra="note: |\n  連絡先 090-1234-5678\n"),
        )
        _, lines = findings(self.root)
        hit = [l for l in lines if "phone" in l]
        self.assertTrue(hit, "電話番号が検知されていない")
        self.assertTrue(all("ERROR" in l for l in hit), f"errorでない: {hit}")

    def test_warn_only_set_contents(self):
        """格下げ対象を明示的に固定する（増やすときはテストも直す）。"""
        self.assertEqual(_WARN_ONLY_SECRET_NAMES, {"address", "postal"})


class TestKeywordValueContext(unittest.TestCase):
    """ regression: 機密語は「値が続く場合のみ」error。

    語だけを拾っていた頃は、画面構成の説明（「ログイン画面(ID/PASSWORD)」）や
    方針の記述（「個別応募者ページ ID/パスワードは保存しない」）を漏洩と誤判定し、
    追記専用の data/events/ では訂正できないため CI が恒久的に赤だった。
    実データ7件すべてが誤検知だったことを確認して本人承認のうえ緩和した。
    """

    def setUp(self):
        self.root = make_temp_root()

    def tearDown(self):
        cleanup(self.root)

    def _keyword_lines(self, text):
        write_company(
            self.root, "r5kw",
            company_yaml("r5kw", extra=f"note: |\n  {text}\n"),
        )
        _, lines = findings(self.root)
        return [l for l in lines if "keyword" in l]

    def test_screen_description_is_not_a_leak(self):
        """画面構成の説明（ID/PASSWORD の語を含む）は漏洩ではない。"""
        self.assertEqual(
            [], self._keyword_lines("example.com/login/はログイン画面(ID/PASSWORD)・新規登録案内あり")
        )

    def test_policy_sentence_is_not_a_leak(self):
        """legacy イベント6件が該当した実際の文言。"""
        self.assertEqual([], self._keyword_lines("個別応募者ページ ID/パスワードは保存しない"))

    def test_bare_word_is_not_a_leak(self):
        self.assertEqual([], self._keyword_lines("パスワードを再設定する必要がある"))

    def test_value_after_colon_is_error(self):
        lines = self._keyword_lines("password: hunter2xyz")
        self.assertTrue(lines, "値が続くのに検知されていない")
        self.assertTrue(all("ERROR" in l or "error" in l for l in lines), f"errorでない: {lines}")

    def test_value_after_fullwidth_colon_is_error(self):
        self.assertTrue(self._keyword_lines("パスワード：abcd1234"), "全角コロンで検知されない")

    def test_value_after_equals_is_error(self):
        self.assertTrue(self._keyword_lines("PASSWORD=abcd1234"), "= で検知されない")

    def test_exam_id_with_value_is_error(self):
        self.assertTrue(self._keyword_lines("受験ID: 20280001"), "受験IDの値が検知されない")

    def test_separator_without_value_is_not_a_leak(self):
        """区切りだけで値が続かない行（表のヘッダ等）は漏洩ではない。"""
        self.assertEqual([], self._keyword_lines("パスワード:"))

    def test_masked_report_does_not_expose_the_value(self):
        """_mask は末尾2文字を残すため、マッチに値を含めると値が露出する。

        lookahead で値を確認するだけにしている理由の固定。
        """
        lines = self._keyword_lines("password: hunter2xyz")
        self.assertTrue(lines)
        for l in lines:
            self.assertNotIn("hunter", l, f"値がレポートに露出している: {l}")
            self.assertNotIn("xyz", l, f"値の一部がレポートに露出している: {l}")


class TestNonJsonlReportsCount(unittest.TestCase):
    """ regression: 非JSONLファイルの R5 報告に件数と行番号を出す。

    以前はパターン種別ごとに「1件目の存在」だけを告げ、件数も行番号も出さなかった。
    同じ種別が複数あると2件目以降が見えず、1件直して再監査したときに
    「消えた」と誤解しうる状態だった。
    """

    def setUp(self):
        self.root = make_temp_root()

    def tearDown(self):
        cleanup(self.root)

    def _lines(self, note):
        write_company(self.root, "r5cnt", company_yaml("r5cnt", extra=f"note: |\n{note}"))
        _, lines = findings(self.root)
        return [l for l in lines if "keyword" in l]

    def test_reports_count_of_multiple_hits(self):
        lines = self._lines("  password: aaa111\n  パスワード: bbb222\n  受験ID: ccc333\n")
        self.assertEqual(1, len(lines), f"種別ごと1件に集約されていない: {lines}")
        self.assertIn("x3", lines[0], f"件数が出ていない: {lines[0]}")

    def test_reports_first_line_number(self):
        lines = self._lines("  password: aaa111\n")
        self.assertTrue(lines)
        self.assertRegex(lines[0], r"first@L\d+", f"行番号が出ていない: {lines[0]}")

    def test_single_hit_still_reports_count_one(self):
        lines = self._lines("  password: aaa111\n")
        self.assertIn("x1", lines[0], f"1件でも件数を出すべき: {lines[0]}")

    def test_count_does_not_expose_the_value(self):
        lines = self._lines("  password: hunter2xyz\n  パスワード: secretval\n")
        for l in lines:
            self.assertNotIn("hunter", l)
            self.assertNotIn("secretval", l)
