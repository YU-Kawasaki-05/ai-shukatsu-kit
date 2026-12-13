"""締切カバレッジ機能のE2E/監査テスト。

- CLI: deadline-status / deadline-edit / deadline-remove
- 監査 R11（各サブルール発火＋config severity 切替）
- 監査 R5 calendar_id 検知（非legacy=error / legacy=warn）
- coverage.md の群分け
"""

import unittest

import yaml

from tools.jh.audit import CI_BLOCKING_RULES, run_audit
from tools.jh.repo import Repo

from .helpers import cleanup, make_temp_root, read_bytes, run, write_company

AXES = "{w: 3, f: 3, m: 3, e: 3, r: 3}"
CAL_ID = "abcdefghijklmnopqrstuv0123"  # 26桁 [a-v0-9]


def company_yaml(cid, tier="○", lane="winter", next_action="次", extra=""):
    return (
        f"id: {cid}\nname: {cid}社\ncluster: 3\ntier: '{tier}'\n"
        f"axes: {AXES}\nlane: {lane}\nnext_action: '{next_action}'\n{extra}"
    )


def rules(findings):
    return {f.rule for f in findings}


class TestDeadlineStatusCli(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root()
        self.repo = Repo(self.root)

    def tearDown(self):
        cleanup(self.root)

    def _load(self, cid):
        return yaml.safe_load(
            (self.root / "data" / "companies" / f"{cid}.yaml").read_text(encoding="utf-8")
        )

    def test_status_set_confirmed(self):
        code, out, err = run(
            self.root, "deadline-status", "アルファ社", "confirmed",
            "--source", "公式ページ", "--checked", "2026-07-14", "--no-build",
        )
        self.assertEqual(code, 0, err)
        ds = self._load("アルファ社")["deadline_status"]
        self.assertEqual(ds["state"], "confirmed")
        self.assertEqual(ds["checked"], "2026-07-14")
        self.assertEqual(ds["source"], "公式ページ")

    def test_status_checked_defaults_to_today(self):
        run(self.root, "deadline-status", "ベータ社", "confirmed", "--no-build")
        ds = self._load("ベータ社")["deadline_status"]
        self.assertIn("checked", ds)  # 今日が入る（非決定値なので存在のみ検証）

    def test_status_access_required_requires_next_check(self):
        # next_check なしの access_required は検証エラー（exit 2）
        code, _, _ = run(
            self.root, "deadline-status", "アルファ社", "access_required",
            "--source", "応募者ページ", "--no-build",
        )
        self.assertEqual(code, 2)

    def test_status_records_event(self):
        run(self.root, "deadline-status", "ガンマ社", "not_target",
            "--reason", "通年のため見送り", "--decided-by", "本人", "--no-build")
        events = "".join(
            p.read_text(encoding="utf-8") for p in self.repo.events_dir.glob("*.jsonl")
        )
        self.assertIn("deadline_status_set", events)

    def test_edit_label_and_kind(self):
        code, _, err = run(
            self.root, "deadline-edit", "アルファ社", "2026-07-20",
            "--label", "ES提出（一般化）", "--kind", "es", "--no-build",
        )
        self.assertEqual(code, 0, err)
        dls = self._load("アルファ社")["deadlines"]
        hit = [d for d in dls if str(d["date"]).startswith("2026-07-20")]
        self.assertEqual(hit[0]["label"], "ES提出（一般化）")
        events = "".join(
            p.read_text(encoding="utf-8") for p in self.repo.events_dir.glob("*.jsonl")
        )
        self.assertIn("deadline_edit", events)

    def test_edit_no_match_is_error(self):
        code, _, err = run(
            self.root, "deadline-edit", "アルファ社", "存在しない", "--label", "x", "--no-build"
        )
        self.assertEqual(code, 1)
        self.assertIn("no deadline matching", err)

    def test_remove_by_label_preserves_old_value_in_event(self):
        code, out, err = run(self.root, "deadline-remove", "アルファ社", "ES締切", "--no-build")
        self.assertEqual(code, 0, err)
        dls = self._load("アルファ社")["deadlines"]
        self.assertFalse([d for d in dls if d.get("label") == "ES締切"])
        events = "".join(
            p.read_text(encoding="utf-8") for p in self.repo.events_dir.glob("*.jsonl")
        )
        self.assertIn("deadline_removed", events)
        self.assertIn("ES締切", events)  # payload.removed に旧値温存

    def test_remove_no_match_is_error(self):
        code, _, err = run(self.root, "deadline-remove", "アルファ社", "なし2099", "--no-build")
        self.assertEqual(code, 1)


class TestR11Coverage(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root()
        self.repo = Repo(self.root)

    def tearDown(self):
        cleanup(self.root)

    def audit(self, **kw):
        return run_audit(self.repo, **kw)

    def _r11(self, findings):
        return [f for f in findings if f.rule == "R11"]

    def test_a_unclassified(self):
        write_company(self.root, "unco", company_yaml("unco"))  # no deadline_status
        r11 = self._r11(self.audit()[0])
        self.assertTrue(any("未設定" in f.message for f in r11))

    def test_b_recheck_missing_next_check(self):
        write_company(
            self.root, "bco",
            company_yaml("bco", extra="deadline_status:\n  state: access_required\n  checked: '2026-07-13'\n"),
        )
        # R1 (schema) と R11 の両方が checked/next_check 欠落を捕捉する
        findings = self.audit()[0]
        self.assertIn("R11", rules(findings))
        self.assertTrue(any("checked/next_check" in f.message for f in self._r11(findings)))

    def test_c_access_required_without_task(self):
        write_company(
            self.root, "cco",
            company_yaml("cco", extra=(
                "deadline_status:\n  state: access_required\n  checked: '2026-07-13'\n"
                "  next_check: '2026-12-01'\n"
            )),
        )
        r11 = self._r11(self.audit()[0])
        self.assertTrue(any("本人確認タスク" in f.message for f in r11))

    def test_c_satisfied_when_open_task_exists(self):
        write_company(
            self.root, "cco2",
            company_yaml("cco2", extra=(
                "deadline_status:\n  state: access_required\n  checked: '2026-07-13'\n"
                "  next_check: '2026-12-01'\n"
            )),
        )
        tpath = self.root / "data" / "tasks.yaml"
        tpath.write_text(
            tpath.read_text(encoding="utf-8")
            + "- id: cco2-check\n  title: 確認\n  company: cco2\n  kind: active\n",
            encoding="utf-8",
        )
        r11 = self._r11(self.audit()[0])
        self.assertFalse(any("本人確認タスク" in f.message for f in r11))

    def test_d_confirmed_without_future_deadline(self):
        write_company(
            self.root, "dco",
            company_yaml("dco", extra="deadline_status:\n  state: confirmed\n  checked: '2026-07-13'\n"),
        )
        r11 = self._r11(self.audit()[0])
        self.assertTrue(any("未来の未完 deadline" in f.message for f in r11))

    def test_e_next_check_in_the_past(self):
        write_company(
            self.root, "eco",
            company_yaml("eco", extra=(
                "deadline_status:\n  state: unpublished\n  checked: '2026-01-01'\n"
                "  next_check: '2026-01-05'\n"
            )),
        )
        r11 = self._r11(self.audit()[0])
        self.assertTrue(any("基準日" in f.message for f in r11))

    def test_e_ref_date_is_as_of_not_frozen_at_last_event(self):
        """回帰テスト: 基準日はイベントログの最終tsではなく実行時（--as-of）。

        fixtureの最終イベントtsは2026-07-13。next_checkをそれより後（07-20）に
        設定した場合、旧ロジック（基準日=イベント最終ts固定）では絶対に「未来」
        判定のまま超過を検出できなかった（放置期間が長いほど警報が鳴らない
        構造的欠陥）。基準日をas_ofで進めれば正しく検出できることを確認する。
        """
        write_company(
            self.root, "eco2",
            company_yaml("eco2", extra=(
                "deadline_status:\n  state: unpublished\n  checked: '2026-07-01'\n"
                "  next_check: '2026-07-20'\n"
            )),
        )
        # 基準日がnext_checkより前 -> まだ超過していない
        r11_before = self._r11(self.audit(as_of="2026-07-15")[0])
        self.assertFalse(any("eco2" in f.message and "基準日" in f.message for f in r11_before))
        # 基準日がnext_checkより後（イベント最終ts 07-13 だけでは絶対に超えられない日付） -> 超過を検出
        r11_after = self._r11(self.audit(as_of="2026-08-01")[0])
        self.assertTrue(any("eco2" in f.message and "基準日 2026-08-01" in f.message for f in r11_after))

    def test_f_not_target_missing_reason(self):
        write_company(
            self.root, "fco",
            company_yaml("fco", extra="deadline_status:\n  state: not_target\n  checked: '2026-07-13'\n"),
        )
        findings = self.audit()[0]
        self.assertTrue(any("reason/decided_by" in f.message for f in self._r11(findings)))

    def test_default_severity_is_warn_and_does_not_block(self):
        write_company(self.root, "warnco", company_yaml("warnco"))
        findings, ci_code, _ = self.audit(ci=True)
        r11 = self._r11(findings)
        self.assertTrue(r11)
        self.assertTrue(all(f.severity == "warn" for f in r11))
        self.assertEqual(ci_code, 0)
        self.assertEqual(self.audit(strict=True, as_of="2026-07-13")[1], 0)  # warn-only strict passes
        self.assertNotIn("R11", CI_BLOCKING_RULES)

    def test_config_error_severity_blocks_strict_not_ci(self):
        write_company(self.root, "errco", company_yaml("errco"))
        cfg = self.root / "data" / "config.yaml"
        cfg.write_text(cfg.read_text(encoding="utf-8") + "\naudit:\n  coverage: error\n",
                       encoding="utf-8")
        findings, ci_code, _ = self.audit(ci=True)
        r11 = self._r11(findings)
        self.assertTrue(all(f.severity == "error" for f in r11))
        self.assertEqual(ci_code, 0, "R11 error は CI ブロッカーではない")
        self.assertEqual(self.audit(strict=True)[1], 2, "R11 error は strict をブロック")

    def test_excluded_and_done_are_ignored(self):
        write_company(self.root, "xco", company_yaml("xco", tier="✕"))
        write_company(self.root, "dco3", company_yaml("dco3", lane="done"))
        r11 = self._r11(self.audit()[0])
        self.assertFalse(any(f.message.startswith("xco") for f in r11))
        self.assertFalse(any(f.message.startswith("dco3") for f in r11))


class TestR5CalendarId(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root()
        self.repo = Repo(self.root)

    def tearDown(self):
        cleanup(self.root)

    def test_calendar_id_in_yaml_is_error(self):
        write_company(
            self.root, "calco",
            company_yaml("calco", extra=f"note: |\n  Calendar `{CAL_ID}`\n"),
        )
        findings = run_audit(self.repo)[0]
        r5 = [f for f in findings if f.rule == "R5" and "calendar_id" in f.message]
        self.assertTrue(r5, "26桁CalendarIDをcalendar_idとして検知")
        self.assertTrue(all(f.severity == "error" for f in r5))
        # CI ブロッカー（R5）に含まれ、--ci が赤になる
        self.assertEqual(run_audit(self.repo, ci=True)[1], 2)

    def test_calendar_id_in_legacy_is_warn(self):
        epath = self.root / "data" / "events" / "2026-07.jsonl"
        line = (
            '{"ts": "2026-07-05T00:00:00+09:00", "company": "アルファ社", '
            f'"type": "legacy", "payload": {{"raw": "旧行 Calendar {CAL_ID}"}}, "by": "migration"}}\n'
        )
        epath.write_text(epath.read_text(encoding="utf-8") + line, encoding="utf-8")
        findings = run_audit(self.repo)[0]
        r5 = [f for f in findings if f.rule == "R5" and "calendar_id" in f.message]
        self.assertTrue(r5)
        self.assertTrue(all(f.severity == "warn" for f in r5))
        self.assertEqual(run_audit(self.repo, ci=True)[1], 0)

    def test_short_id_not_flagged(self):
        write_company(
            self.root, "shortco",
            company_yaml("shortco", extra="note: |\n  部分ID p978rfmde9sifnroj17 のみ\n"),
        )
        findings = run_audit(self.repo)[0]
        self.assertFalse([f for f in findings if "calendar_id" in f.message])


class TestCoverageView(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root()

    def tearDown(self):
        cleanup(self.root)

    def _coverage(self):
        run(self.root, "build")
        return read_bytes(self.root, "notes/todos/coverage.md").decode("utf-8")

    def test_unclassified_and_periodic_groups(self):
        write_company(self.root, "newco", company_yaml("newco"))  # 未分類
        write_company(
            self.root, "pubco",
            company_yaml("pubco", extra=(
                "deadline_status:\n  state: unpublished\n  checked: '2026-07-13'\n"
                "  next_check: '2026-09-01'\n  source: 公式採用ページ\n"
            )),
        )
        text = self._coverage()
        # 未分類が先頭群に件数付きで出る
        self.assertIn("⚠️ 未分類", text)
        self.assertIn("newco社", text)
        # unpublished は③定期確認へ、次回確認日を表示
        self.assertIn("③ 定期確認", text)
        self.assertIn("2026-09-01", text)

    def test_digest_summary_counts(self):
        write_company(self.root, "acc",
                      company_yaml("acc", extra=(
                          "deadline_status:\n  state: access_required\n  checked: '2026-07-13'\n"
                          "  next_check: '2026-09-01'\n")))
        run(self.root, "build")
        digest = read_bytes(self.root, "notes/todos/digest.md").decode("utf-8")
        # フィクスチャの access_required(ベータ) + acc = 2、未分類 0
        self.assertIn("カバレッジ: 未分類0社 / 本人確認待ち2社", digest)


if __name__ == "__main__":
    unittest.main()
