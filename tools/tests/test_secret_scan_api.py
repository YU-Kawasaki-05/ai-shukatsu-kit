""" regression: 秘匿検査の公開API `scan_text_for_secrets`。

CI（.github/workflows/sentinel.yml）が `for name, pat in _SECRET_PATTERNS` と
2要素でアンパックしていたため、 で3要素パターンを追加した瞬間に
`ValueError: too many values to unpack` で6日連続（2026-07-28〜08-03）CIが
落ちた。パターンの要素数が変わっても外部呼び出しが壊れないことを担保する。
"""

import unittest

from tools.jh.audit import _SECRET_PATTERNS, scan_text_for_secrets


class TestScanTextForSecrets(unittest.TestCase):
    def test_detects_keyword_across_multiple_lines(self):
        # 語だけでは検知しない契約になったため値が続く行にする。
        # このテストの目的は「複数行を行単位で走査できる」ことの確認。
        text = "1行目は無害\nパスワード: hunter2xyz\n3行目も無害"
        hits = scan_text_for_secrets(text)
        self.assertTrue(any(name == "keyword" for name, _ in hits))

    def test_clean_text_returns_empty(self):
        self.assertEqual(scan_text_for_secrets("締切一覧\n8月9日 応募締切\n以上"), [])

    def test_context_pattern_respects_same_line_context(self):
        """3要素パターン（郵便番号）は同一行に住所文脈が要る。"""
        # 文脈なし = 数値レンジ → 検知しない
        self.assertEqual(
            [n for n, _ in scan_text_for_secrets("想定年収900-1200万")], []
        )
        # 同一行に住所文脈あり → 検知する
        self.assertIn(
            "postal", [n for n, _ in scan_text_for_secrets("住所 104-0045 に郵送")]
        )
        # 文脈語が別の行にある場合は検知しない（行単位走査であることの担保）
        self.assertEqual(
            [n for n, _ in scan_text_for_secrets("住所\n900-1200")], []
        )

    def test_returns_matched_text_not_match_object(self):
        hits = scan_text_for_secrets("〒104-0045")
        self.assertTrue(hits)
        for name, matched in hits:
            self.assertIsInstance(name, str)
            self.assertIsInstance(matched, str)

    def test_survives_patterns_of_mixed_arity(self):
        """2要素と3要素が混在していても例外を出さない（これが回帰の本体）。"""
        arities = {len(entry) for entry in _SECRET_PATTERNS}
        self.assertIn(2, arities)
        self.assertIn(3, arities, "3要素パターンが無いと回帰条件を再現できない")
        scan_text_for_secrets("任意のテキスト\n複数行\n")  # 例外が出なければ良い

    def test_naive_two_tuple_unpack_would_fail(self):
        """CIがやっていた誤用が実際に壊れることを明示的に固定する。"""
        with self.assertRaises(ValueError):
            for _name, _pat in _SECRET_PATTERNS:  # noqa: B007
                pass
