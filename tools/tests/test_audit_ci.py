"""``jh audit --ci`` mode (SPEC §3 拡張, 統括承認 2026-07-13).

CI mode blocks a build only on R1/R2/R4/R5 errors; R3 (期限切れdeadline) は
運用課題として error 表示のまま exit 0 で通す。R5 の legacy 引用は per-finding
で warn に格下げ済みなのでブロックしない。

These tests live in a dedicated file (not appended to ``test_audit.py``) to
keep the CI-mode contract isolated. They cover both ``run_audit(ci=True)`` and
the CLI surface (``jh audit --ci``).
"""

import unittest

from tools.jh.audit import CI_BLOCKING_RULES, run_audit
from tools.jh.repo import Repo

from .helpers import cleanup, make_temp_root, run, write_company

AXES = "{w: 3, f: 3, m: 3, e: 3, r: 3}"


def company_yaml(cid, tier="○", lane="winter", axes=AXES, next_action="次アクション", extra=""):
    return (
        f"id: {cid}\nname: {cid}社\ncluster: 3\ntier: '{tier}'\n"
        f"axes: {axes}\nlane: {lane}\nnext_action: '{next_action}'\n{extra}"
    )


def rules(findings):
    return {f.rule for f in findings}


def errors_by_rule(findings, rule):
    return [f for f in findings if f.rule == rule and f.severity == "error"]


class TestAuditCiMode(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root()
        self.repo = Repo(self.root)

    def tearDown(self):
        cleanup(self.root)

    def audit(self, **kw):
        return run_audit(self.repo, **kw)

    # -- constant sanity -----------------------------------------------------
    def test_blocking_rules_exclude_r3(self):
        self.assertEqual(CI_BLOCKING_RULES, {"R1", "R2", "R4", "R5"})
        self.assertNotIn("R3", CI_BLOCKING_RULES)

    # -- baseline ------------------------------------------------------------
    def test_ci_clean_fixtures_pass(self):
        findings, code, _ = self.audit(ci=True, as_of="2026-07-13")
        self.assertEqual(findings, [], [str(f) for f in findings])
        self.assertEqual(code, 0)

    # -- R3 is displayed but never blocks CI --------------------------------
    def test_ci_r3_only_does_not_block(self):
        write_company(
            self.root, "r3co",
            company_yaml("r3co", extra="deadlines:\n- {date: '2026-01-01', label: 過去, kind: es}\n"),
        )
        findings, code, _ = self.audit(ci=True)
        self.assertTrue(errors_by_rule(findings, "R3"), "R3 error should still be reported")
        self.assertEqual(code, 0, "R3-only must not block CI")

    def test_strict_still_blocks_on_r3(self):
        # Regression guard: --ci differs from --strict precisely on R3.
        write_company(
            self.root, "r3co",
            company_yaml("r3co", extra="deadlines:\n- {date: '2026-01-01', label: 過去, kind: es}\n"),
        )
        _, ci_code, _ = self.audit(ci=True)
        _, strict_code, _ = self.audit(strict=True)
        self.assertEqual(ci_code, 0)
        self.assertEqual(strict_code, 2)

    # -- R1/R2/R4/R5 block CI ------------------------------------------------
    def test_ci_r1_blocks(self):
        write_company(self.root, "r1co", company_yaml("r1co").replace("cluster: 3", "cluster: 99"))
        findings, code, _ = self.audit(ci=True)
        self.assertIn("R1", rules(findings))
        self.assertEqual(code, 2)

    def test_ci_r2_blocks(self):
        write_company(
            self.root, "r2co",
            company_yaml("r2co", extra="links:\n  research: companies/missing/research.md\n"),
        )
        _, code, _ = self.audit(ci=True)
        self.assertEqual(code, 2)

    def test_ci_r4_blocks(self):
        write_company(self.root, "r4co", company_yaml("r4co", tier="◎"))
        findings, code, _ = self.audit(ci=True)
        self.assertIn("R4", rules(findings))
        self.assertEqual(code, 2)

    def test_ci_r5_new_leak_blocks(self):
        write_company(
            self.root, "r5co",
            company_yaml("r5co", extra="note: |\n  緊急連絡先 090-1234-5678\n"),
        )
        findings, code, _ = self.audit(ci=True)
        self.assertTrue(errors_by_rule(findings, "R5"))
        self.assertEqual(code, 2)

    # -- R5 legacy quote is a warn, so it must not block --------------------
    def test_ci_r5_legacy_quote_does_not_block(self):
        epath = self.root / "data" / "events" / "2026-07.jsonl"
        legacy_line = (
            '{"ts": "2026-07-05T00:00:00+09:00", "company": "アルファ社", '
            '"type": "legacy", "payload": {"raw": "旧tracker原文: 緊急連絡先 090-1234-5678"}, '
            '"by": "migration"}\n'
        )
        epath.write_text(epath.read_text(encoding="utf-8") + legacy_line, encoding="utf-8")
        findings, code, _ = self.audit(ci=True)
        r5 = [f for f in findings if f.rule == "R5"]
        self.assertTrue(r5, "legacy phone should be detected")
        self.assertTrue(all(f.severity == "warn" for f in r5), "legacy hit must be warn")
        self.assertEqual(code, 0, "legacy warn must not block CI")

    # -- warnings-only passes ------------------------------------------------
    def test_ci_warnings_only_pass(self):
        write_company(
            self.root, "r6co",
            company_yaml("r6co", tier="🛡", axes="{w: 3, f: 3, m: 5, e: 3, r: 3}"),
        )
        findings, code, _ = self.audit(ci=True)
        self.assertIn("R6", rules(findings))
        self.assertEqual(code, 0)

    # -- mixed: a blocking error alongside R3 still blocks -------------------
    def test_ci_r1_alongside_r3_blocks(self):
        write_company(self.root, "r1co", company_yaml("r1co").replace("cluster: 3", "cluster: 99"))
        write_company(
            self.root, "r3co",
            company_yaml("r3co", extra="deadlines:\n- {date: '2026-01-01', label: 過去, kind: es}\n"),
        )
        findings, code, _ = self.audit(ci=True)
        self.assertIn("R1", rules(findings))
        self.assertIn("R3", rules(findings))
        self.assertEqual(code, 2, "a real blocker must win even when R3 is also present")


class TestAuditCiCli(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root()

    def tearDown(self):
        cleanup(self.root)

    def test_cli_ci_r3_only_exit0_with_note(self):
        write_company(
            self.root, "r3co",
            company_yaml("r3co", extra="deadlines:\n- {date: '2026-01-01', label: 過去, kind: es}\n"),
        )
        code, out, _ = run(self.root, "audit", "--ci")
        self.assertEqual(code, 0)
        self.assertIn("[R3]", out)
        self.assertIn("非ブロック", out)

    def test_cli_ci_r1_exit2(self):
        write_company(self.root, "r1co", company_yaml("r1co").replace("cluster: 3", "cluster: 99"))
        code, out, _ = run(self.root, "audit", "--ci")
        self.assertEqual(code, 2)
        self.assertIn("FAILED (CI", out)

    def test_cli_ci_and_strict_mutually_exclusive(self):
        # argparse rejects the combination with SystemExit(2).
        with self.assertRaises(SystemExit) as ctx:
            run(self.root, "audit", "--ci", "--strict")
        self.assertEqual(ctx.exception.code, 2)

    # -- plain-mode summary must not hide errors --------------------
    def test_cli_plain_summary_names_errors(self):
        write_company(
            self.root, "r3co",
            company_yaml("r3co", extra="deadlines:\n- {date: '2026-01-01', label: 過去, kind: es}\n"),
        )
        code, out, _ = run(self.root, "audit")
        self.assertEqual(code, 0, "plain mode stays non-blocking")
        self.assertNotIn(
            "warnings only", out,
            "summary claimed 'warnings only' while R3 errors were present",
        )
        self.assertIn("error", out.rsplit("\n", 2)[-2])

    def test_cli_plain_summary_warn_only_unchanged(self):
        # A bare company has no deadline_status -> R11 warn only, no error.
        write_company(self.root, "warnco", company_yaml("warnco"))
        code, out, _ = run(self.root, "audit", "--as-of", "2026-07-13")
        self.assertEqual(code, 0)
        self.assertIn("[R11]", out)
        self.assertNotIn("ERROR", out)
        self.assertIn("warnings only (exit 0)", out)


if __name__ == "__main__":
    unittest.main()
