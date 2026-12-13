""" regression: ``jh set`` でリスト型フィールド（flags）を更新できる。

修正前は ``jh set <id> flags=A,B`` が文字列を代入してスキーマ違反で落ち、
flags を CLI から設定する手段が存在しなかった（= R6 バイアス検査の警告を
jh 経由で解消できなかった）。
"""

import unittest

import yaml

from .helpers import cleanup, make_temp_root, run


def load_company(root, cid):
    return yaml.safe_load(
        (root / "data" / "companies" / f"{cid}.yaml").read_text(encoding="utf-8"))


class TestSetListFields(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root()

    def tearDown(self):
        cleanup(self.root)

    def test_flags_csv_becomes_list(self):
        code, _, err = run(self.root, "set", "アルファ社", "flags=勤務地要確認,配属要確認")
        self.assertEqual(code, 0, err)
        self.assertEqual(
            load_company(self.root, "アルファ社")["flags"],
            ["勤務地要確認", "配属要確認"],
        )

    def test_flags_single_value_is_still_a_list(self):
        code, _, err = run(self.root, "set", "アルファ社", "flags=海外駐在")
        self.assertEqual(code, 0, err)
        self.assertEqual(load_company(self.root, "アルファ社")["flags"], ["海外駐在"])

    def test_flags_empty_clears_to_empty_list(self):
        run(self.root, "set", "アルファ社", "flags=海外駐在")
        code, _, err = run(self.root, "set", "アルファ社", "flags=")
        self.assertEqual(code, 0, err)
        self.assertEqual(load_company(self.root, "アルファ社")["flags"], [])

    def test_flags_strips_whitespace_and_drops_blanks(self):
        code, _, err = run(self.root, "set", "アルファ社", "flags= 英語要準備 , ,配属要確認 ")
        self.assertEqual(code, 0, err)
        self.assertEqual(
            load_company(self.root, "アルファ社")["flags"],
            ["英語要準備", "配属要確認"],
        )

    def test_flags_accepts_json_array(self):
        """``flags=["A","B"]`` を試す人がいるため、
        JSON配列も受け付ける（従来は文字列扱いでスキーマ違反になっていた）。"""
        code, _, err = run(
            self.root, "set", "アルファ社", 'flags=["勤務地要確認", "海外駐在"]')
        self.assertEqual(code, 0, err)
        self.assertEqual(
            load_company(self.root, "アルファ社")["flags"],
            ["勤務地要確認", "海外駐在"],
        )

    def test_flags_json_empty_array(self):
        run(self.root, "set", "アルファ社", "flags=海外駐在")
        code, _, err = run(self.root, "set", "アルファ社", "flags=[]")
        self.assertEqual(code, 0, err)
        self.assertEqual(load_company(self.root, "アルファ社")["flags"], [])

    def test_flags_rejects_malformed_json_array(self):
        """``[`` で始まるのにJSONとして壊れている場合は黙って誤解釈せずエラーにする。"""
        code, _, err = run(self.root, "set", "アルファ社", 'flags=["壊れてる"')
        self.assertNotEqual(code, 0)
        self.assertIn("flags", err)

    def test_flags_rejects_non_string_elements(self):
        code, _, err = run(self.root, "set", "アルファ社", "flags=[1, 2]")
        self.assertNotEqual(code, 0)
        self.assertIn("flags", err)

    def test_scalar_fields_with_commas_are_not_split(self):
        """concerns 等のスカラは従来どおり。カンマで分割してはならない。"""
        code, _, err = run(
            self.root, "set", "アルファ社", "concerns=選考が速い,英語面接あり")
        self.assertEqual(code, 0, err)
        self.assertEqual(
            load_company(self.root, "アルファ社")["concerns"], "選考が速い,英語面接あり")

    def test_r6_warning_clears_once_flags_justify_the_low_tier(self):
        """m=5 かつ tier=🛡 は R6 warn。flags を入れると解消する。"""
        run(self.root, "set", "アルファ社", "tier=🛡")
        code, out, _ = run(self.root, "audit")
        self.assertEqual(code, 0)
        self.assertIn("R6", out)

        run(self.root, "set", "アルファ社", "flags=配属要確認")
        code, out, _ = run(self.root, "audit")
        self.assertEqual(code, 0)
        self.assertNotIn("R6", out)
