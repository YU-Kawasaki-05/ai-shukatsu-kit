"""watch_urls フィールドと R14 監査。

`portal=not_applicable` の会社は企業応募者ページが存在せず、登録しても募集告知
メールが来ない（外部ATS直接応募で完結する）。求人が黙って増減するため、
求人一覧URLの定期巡回が唯一の検出手段になる。

このフィールドが無かった間、監視先URLは deadline_status.source と concerns の
自由文にしかなく、正規表現で抽出を2回試して2回とも異なる誤った結果を出した
（1回目は10社を「URLなし」と誤判定、2回目は別の10社を「不明」に落とした）。
だから**スキーム付き絶対URLのみ**を受け付け、判断が付かないものは空のまま
R14 に警告させる。
"""

import unittest

import yaml

from .helpers import cleanup, make_temp_root, run, write_company
from .test_audit import company_yaml


def load(root, cid):
    return yaml.safe_load(
        (root / "data" / "companies" / f"{cid}.yaml").read_text(encoding="utf-8"))


def r14(root):
    _, out, _ = run(root, "audit")
    return [l for l in out.splitlines() if l.startswith("[R14]")]


NA = "portal: not_applicable\n"


class TestWatchUrls(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root()

    def tearDown(self):
        cleanup(self.root)

    def test_absent_defaults_to_empty_in_index(self):
        """未指定なら索引では空配列として引ける（None ではない）。"""
        run(self.root, "build")
        code, out, _ = run(
            self.root, "sql", "SELECT watch_urls FROM companies WHERE id='アルファ社'")
        self.assertEqual(code, 0)
        self.assertIn("[]", out)

    def test_set_single_url(self):
        code, _, err = run(
            self.root, "set", "アルファ社", "watch_urls=https://example.com/jobs")
        self.assertEqual(code, 0, err)
        self.assertEqual(load(self.root, "アルファ社")["watch_urls"],
                         ["https://example.com/jobs"])

    def test_set_multiple_urls_csv(self):
        code, _, err = run(
            self.root, "set", "アルファ社",
            "watch_urls=https://a.example/jobs,https://b.example/careers")
        self.assertEqual(code, 0, err)
        self.assertEqual(load(self.root, "アルファ社")["watch_urls"],
                         ["https://a.example/jobs", "https://b.example/careers"])

    def test_http_is_allowed(self):
        code, _, err = run(self.root, "set", "アルファ社", "watch_urls=http://legacy.example")
        self.assertEqual(code, 0, err)

    def test_rejects_url_without_scheme(self):
        """実際に誤抽出を招いた形（herp.careers/v1/x）を拒否する。"""
        code, _, err = run(self.root, "set", "アルファ社", "watch_urls=herp.careers/v1/x")
        self.assertNotEqual(code, 0)
        self.assertIn("watch_urls", err)

    def test_rejects_japanese_text(self):
        """concerns から拾いかねない日本語（例年10月）を拒否する。"""
        code, _, err = run(self.root, "set", "アルファ社", "watch_urls=例年10月")
        self.assertNotEqual(code, 0)
        self.assertIn("watch_urls", err)

    def test_rejects_when_one_of_several_is_invalid(self):
        code, _, err = run(
            self.root, "set", "アルファ社",
            "watch_urls=https://ok.example,herp.careers/v1/ng")
        self.assertNotEqual(code, 0)
        self.assertIn("herp.careers/v1/ng", err)

    def test_field_order_is_after_portal(self):
        run(self.root, "set", "アルファ社",
            "portal=not_applicable", "watch_urls=https://example.com")
        keys = list(load(self.root, "アルファ社").keys())
        self.assertLess(keys.index("portal"), keys.index("watch_urls"))
        self.assertLess(keys.index("watch_urls"), keys.index("win_path"))

    def test_r14_fires_when_not_applicable_and_empty(self):
        write_company(self.root, "w14a", company_yaml("w14a", extra=NA))
        self.assertTrue([h for h in r14(self.root) if "w14a" in h])

    def test_r14_silent_when_urls_present(self):
        write_company(self.root, "w14b",
                      company_yaml("w14b", extra=NA + "watch_urls: [https://x.example]\n"))
        self.assertEqual([h for h in r14(self.root) if "w14b" in h], [])

    def test_r14_ignores_other_portal_states(self):
        """not_registered は空でも発火しない（応募者ページ通知が来るため）。"""
        write_company(self.root, "w14c",
                      company_yaml("w14c", extra="portal: not_registered\n"))
        self.assertEqual([h for h in r14(self.root) if "w14c" in h], [])

    def test_r14_ignores_excluded_and_done(self):
        write_company(self.root, "w14d", company_yaml("w14d", tier="✕", extra=NA))
        write_company(self.root, "w14e", company_yaml("w14e", lane="done", extra=NA))
        hits = r14(self.root)
        self.assertEqual([h for h in hits if "w14d" in h or "w14e" in h], [])

    def test_r14_is_warn_not_error(self):
        write_company(self.root, "w14f", company_yaml("w14f", extra=NA))
        self.assertTrue(all("warn" in h for h in r14(self.root)))
        code, _, _ = run(self.root, "audit", "--strict", "--as-of", "2026-07-13")
        self.assertEqual(code, 0, "R14 が --strict を止めている")
