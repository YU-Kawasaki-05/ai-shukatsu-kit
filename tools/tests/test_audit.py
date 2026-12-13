"""SPEC §7 (4): each audit rule R1–R10 fires, plus strict exit-code behaviour."""

import unittest

from tools.jh.audit import run_audit
from tools.jh.repo import Repo

from .helpers import cleanup, make_temp_root, run, write_company

AXES = "{w: 3, f: 3, m: 3, e: 3, r: 3}"


def company_yaml(cid, tier="○", lane="winter", axes=AXES, next_action="次", extra=""):
    return (
        f"id: {cid}\nname: {cid}社\ncluster: 3\ntier: '{tier}'\n"
        f"axes: {axes}\nlane: {lane}\nnext_action: '{next_action}'\n{extra}"
    )


def rules(findings):
    return {f.rule for f in findings}


class TestAudit(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root()
        self.repo = Repo(self.root)

    def tearDown(self):
        cleanup(self.root)

    def audit(self, **kw):
        return run_audit(self.repo, **kw)

    def test_clean_fixtures(self):
        findings, code, _ = self.audit(as_of="2026-07-13")
        self.assertEqual(findings, [], [str(f) for f in findings])
        self.assertEqual(code, 0)

    def test_r1_schema(self):
        write_company(self.root, "r1co", company_yaml("r1co").replace("cluster: 3", "cluster: 99"))
        self.assertIn("R1", rules(self.audit()[0]))

    def test_r2_reference_integrity(self):
        write_company(
            self.root, "r2co",
            company_yaml("r2co", extra="links:\n  research: companies/missing/research.md\n"),
        )
        self.assertIn("R2", rules(self.audit()[0]))

    def test_r2_task_company_missing(self):
        # append a task referencing a non-existent company
        tpath = self.root / "data" / "tasks.yaml"
        tpath.write_text(
            tpath.read_text(encoding="utf-8")
            + "- id: ghost-task\n  title: 幽霊\n  company: 存在しない社\n  kind: active\n",
            encoding="utf-8",
        )
        self.assertIn("R2", rules(self.audit()[0]))

    def test_r2_task_company_dash_is_no_company_sentinel(self):
        # CLAUDE.md / jh チートシート:「会社なしは id に `-`」。R2 が誤検知しないことを確認する
        # (CLI-xxx: 2026-10-23 巡回で priority-decision-material-1025 / effective-deadline-mechanism
        # の company: '-' が R2 error として誤検知されていた)。
        tpath = self.root / "data" / "tasks.yaml"
        tpath.write_text(
            tpath.read_text(encoding="utf-8")
            + "- id: no-company-task\n  title: 会社に紐づかないタスク\n  company: '-'\n  kind: active\n",
            encoding="utf-8",
        )
        self.assertNotIn("R2", rules(self.audit()[0]))

    def test_r3_expired_deadline_stage_empty(self):
        write_company(
            self.root, "r3co",
            company_yaml("r3co", extra="deadlines:\n- {date: '2026-01-01', label: 過去, kind: es}\n"),
        )
        self.assertIn("R3", rules(self.audit()[0]))

    def test_r3_ref_date_is_as_of_not_frozen_at_last_event(self):
        """回帰テスト: R3もR11と同じ基準日ロジックを共有する。

        fixtureの最終イベントtsは2026-07-13。締切をそれより後（07-20）に
        設定した場合、基準日をas_ofで進めれば正しく「経過済み」を検出できる
        （旧ロジックではイベント最終ts固定のため絶対に検出できなかった）。
        """
        write_company(
            self.root, "r3co2",
            company_yaml("r3co2", extra="deadlines:\n- {date: '2026-07-20', label: 中間, kind: es}\n"),
        )
        findings_before = self.audit(as_of="2026-07-15")[0]
        self.assertNotIn("R3", rules(findings_before))
        findings_after = self.audit(as_of="2026-08-01")[0]
        self.assertIn("R3", rules(findings_after))

    def test_r4_maru_without_winpath(self):
        write_company(self.root, "r4co", company_yaml("r4co", tier="◎"))
        self.assertIn("R4", rules(self.audit()[0]))

    def test_r5_secret_scan(self):
        write_company(
            self.root, "r5co",
            company_yaml("r5co", extra="note: |\n  緊急連絡先 090-1234-5678\n"),
        )
        self.assertIn("R5", rules(self.audit()[0]))

    def test_r5_keyword(self):
        # 語だけの出現は漏洩ではないため、値が続く形で検知を確認する
        # （「受験IDは控えておくこと」のような方針の記述は検知しない。
        #  その不検知は test_r5_severity.TestKeywordValueContext が固定している）。
        write_company(
            self.root, "r5kw",
            company_yaml("r5kw", extra="note: |\n  受験ID: 20280001\n"),
        )
        self.assertIn("R5", rules(self.audit()[0]))

    def test_r5_postal_requires_context(self):
        """数値レンジ（年収900-1200万）を郵便番号と誤検知しない。"""
        write_company(
            self.root, "r5range",
            company_yaml("r5range", extra="note: |\n  FDEは中途専用で想定年収900-1200万\n"),
        )
        self.assertNotIn("R5", rules(self.audit()[0]))

    def test_r5_postal_with_address_context(self):
        """住所文脈がある行の 3-4 桁ハイフン列は郵便番号として検知し続ける。"""
        write_company(
            self.root, "r5addr",
            company_yaml("r5addr", extra="note: |\n  住所 104-0045 に郵送\n"),
        )
        self.assertIn("R5", rules(self.audit()[0]))

    def test_r5_postal_with_marker(self):
        """〒付きは文脈語がなくても検知する。"""
        write_company(
            self.root, "r5mark",
            company_yaml("r5mark", extra="note: |\n  〒104-0045\n"),
        )
        self.assertIn("R5", rules(self.audit()[0]))

    def test_r6_bias(self):
        write_company(
            self.root, "r6co",
            company_yaml("r6co", tier="🛡", axes="{w: 3, f: 3, m: 5, e: 3, r: 3}"),
        )
        self.assertIn("R6", rules(self.audit()[0]))

    def test_r7_now_without_next_action(self):
        write_company(self.root, "r7co", company_yaml("r7co", lane="now", next_action=""))
        self.assertIn("R7", rules(self.audit()[0]))

    def test_r8_duplicate_company_id(self):
        write_company(self.root, "dupA", company_yaml("dupco"))
        write_company(self.root, "dupB", company_yaml("dupco"))
        self.assertIn("R8", rules(self.audit()[0]))

    def test_r9_event_orphan_company(self):
        epath = self.root / "data" / "events" / "2026-07.jsonl"
        epath.write_text(
            epath.read_text(encoding="utf-8")
            + '{"ts":"2026-07-13T10:00:00+09:00","company":"ゴースト社","type":"note","by":"agent"}\n',
            encoding="utf-8",
        )
        self.assertIn("R9", rules(self.audit()[0]))

    def test_r10_default_detects_hand_edit(self):
        # WP3: R10 runs by default now that all views are registered.
        run(self.root, "build")
        self.assertNotIn("R10", rules(self.audit()[0]))  # build直後は緑
        p = self.root / "notes" / "todos" / "digest.md"
        p.write_text(p.read_text(encoding="utf-8") + "手編集\n", encoding="utf-8")
        self.assertIn("R10", rules(self.audit()[0]))  # 手編集でwarn
        run(self.root, "build")  # 再buildで復元
        self.assertNotIn("R10", rules(self.audit()[0]))

    def test_strict_fails_on_error_rule(self):
        write_company(self.root, "r1co", company_yaml("r1co").replace("cluster: 3", "cluster: 99"))
        _, code, _ = self.audit(strict=True)
        self.assertEqual(code, 2)

    def test_strict_passes_on_warning_only(self):
        write_company(
            self.root, "r6co",
            company_yaml("r6co", tier="🛡", axes="{w: 3, f: 3, m: 5, e: 3, r: 3}"),
        )
        _, code, _ = self.audit(strict=True, as_of="2026-07-13")
        self.assertEqual(code, 0)

    def test_nonstrict_never_fails(self):
        write_company(self.root, "r1co", company_yaml("r1co").replace("cluster: 3", "cluster: 99"))
        _, code, _ = self.audit(strict=False)
        self.assertEqual(code, 0)

    def test_cli_invalid_as_of_reports_error_not_traceback(self):
        code, out, err = run(self.root, "audit", "--as-of", "not-a-date")
        self.assertEqual(code, 1)
        self.assertIn("error: invalid --as-of date", err)
        self.assertNotIn("Traceback", err)

    def test_cli_valid_as_of_passes_through(self):
        code, _, _ = run(self.root, "audit", "--as-of", "2026-07-13")
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
