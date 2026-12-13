"""URLパス判定（第一の軸）の回帰テスト。

ラベル文字列だけで安全性を判断する方式は、言い回しの網羅漏れで破られ続ける。
遷移先のパスはこちらが実測して固定できるので、そちらを第一の軸に置く。
判定表の雛形は `data/url_policies.example.yaml`（使うときは `url_policies.yaml` に名前を変え、
`--discover` で実測したパスだけを書く。推測で書かない）。
"""

import pathlib
import unittest

import yaml

import datetime

from tools.portal_read import (check_goto, goto_verdict, normalize_path,
                               observe_reason, path_matches, policy_freshness_warning,
                               url_verdict)

EXAMPLE_POLICY_FILE = pathlib.Path(__file__).resolve().parents[2] / "data" / "url_policies.example.yaml"
POLICIES = yaml.safe_load(EXAMPLE_POLICY_FILE.read_text(encoding="utf-8"))["platforms"]
IWEB = POLICIES["iweb"]
AXOL = POLICIES["axol"]

H = "https://mypage.example.test/example2028"
A = "https://axol.example.test/zw/s/example_28"


class TestUrlVerdict(unittest.TestCase):
    def assertLevel(self, want, dest, policy=IWEB, field="readable"):
        got, reason = url_verdict(dest, policy, field)
        self.assertEqual(want, got, f"{dest} -> {got} ({reason})")

    # --- i-web 型のパス（例。実在のサイトは --discover で実測する） ---
    def test_iweb_read_paths_allowed(self):
        for path in ("/applicant/top/index/pra/bhiici-abcd",
                     "/applicant/message/index/",
                     "/applicant/message/detail/msgcd/301",
                     "/applicant/contentsmenu/active",
                     "/applicant/esheet/index",
                     "/applicant/esheet/input/",
                     "/applicant/entry/regulationdisp/time/1788283963"):
            with self.subTest(path=path):
                self.assertLevel("allow", H + path)

    def test_iweb_forbidden_paths(self):
        for path in ("/applicant/event/index/",      # イベント申込
                     "/applicant/alter/preinp",      # 個人情報修正
                     "/applicant/password/inp",      # パスワード変更
                     "/applicant/mailstop/confirm",  # 情報配信停止
                     "/applicant/security/logout"):
            with self.subTest(path=path):
                self.assertLevel("deny", H + path)

    def test_iweb_input_screen_is_readable_but_not_clickable(self):
        """入力画面は「読んでよいが押してはいけない」。"""
        self.assertLevel("allow", H + "/applicant/esheet/input/", IWEB, "readable")
        self.assertLevel("deny", H + "/applicant/esheet/input/", IWEB, "clickable")

    def test_iweb_entry_prefix_is_not_blanket_forbidden(self):
        """起案時 /applicant/entry/ を丸ごと forbidden と推測したが、実測すると
        regulationdisp（会員規約の表示）は読み取りだった。推測で書かない実例。"""
        self.assertLevel("allow", H + "/applicant/entry/regulationdisp/time/1")

    # --- axol ---
    def test_axol_paths(self):
        self.assertLevel("allow", A + "/mypage/letter", AXOL)
        self.assertLevel("allow", A + "/mypage/letter/detail?seq=2159907", AXOL)
        self.assertLevel("allow", A + "/mypage/blog/129", AXOL)
        self.assertLevel("deny", A + "/mypage/ment", AXOL)     # 登録情報修正
        self.assertLevel("deny", A + "/mypage/com/95", AXOL)   # 選考ルート選択

    def test_axol_form_is_readable_not_clickable(self):
        self.assertLevel("allow", A + "/mypage/form", AXOL, "readable")
        self.assertLevel("deny", A + "/mypage/form", AXOL, "clickable")

    # --- 「判定できない」は「安全」ではない ---
    def test_unresolved_destination_is_unknown_not_allow(self):
        level, _ = url_verdict("", IWEB)
        self.assertEqual("unknown", level)

    def test_missing_policy_is_unknown_not_allow(self):
        level, _ = url_verdict(H + "/applicant/top/index", None)
        self.assertEqual("unknown", level)

    def test_unlisted_path_is_denied(self):
        self.assertLevel("deny", H + "/applicant/whatever/new")

    def test_company_prefix_does_not_break_matching(self):
        """パスの先頭には企業ごとの接頭辞が付く。先頭一致で書くとここで落ちる。

        i-web:  /example2028/applicant/top/...
        axol:   /zw/s/example_28/mypage/letter
        """
        self.assertLevel("allow", "https://mypage.example.test/example_newgrads28"
                                  "/applicant/top/index/pra/x", IWEB)
        self.assertLevel("allow", "https://axol.example.test/zw/s/example_28/mypage/letter", AXOL)
        self.assertLevel("deny", "https://axol.example.test/zw/s/example_28/mypage/ment", AXOL)

    def test_forbidden_beats_readable(self):
        pol = {"readable": ["/applicant/"], "forbidden": ["/applicant/event/"]}
        self.assertLevel("deny", H + "/applicant/event/index/", pol)


class TestSegmentBoundary(unittest.TestCase):
    """素朴な包含判定だと、方針エントリを接頭辞とする
    別パスにまで一致してしまう。**未レビューのパスへ allow が出る。**"""

    def test_prefix_of_a_segment_does_not_match(self):
        for path, entry in (
            ("/example2028/applicant/esheet/index_submit", "/applicant/esheet/index"),
            ("/zw/s/x/mypage/topsecretdelete", "/mypage/top"),
            ("/zw/s/x/mypage/formSubmitFinal", "/mypage/form"),
            ("/zw/s/x/mypage/mentaiko", "/mypage/ment"),
            ("/example2028/applicant/eventual/x", "/applicant/event/"),
        ):
            with self.subTest(path=path, entry=entry):
                self.assertFalse(path_matches(path, entry),
                                 f"{entry} が {path} に一致してはいけない")

    def test_exact_segment_and_children_match(self):
        for path, entry in (
            ("/example2028/applicant/esheet/index", "/applicant/esheet/index"),
            ("/example2028/applicant/esheet/index/", "/applicant/esheet/index"),
            ("/example2028/applicant/top/index/pra/tok", "/applicant/top/"),
            ("/zw/s/accenture_28/mypage/letter/detail", "/mypage/letter"),
            ("/example2028/applicant/security/logout", "/applicant/security/"),
        ):
            with self.subTest(path=path, entry=entry):
                self.assertTrue(path_matches(path, entry),
                                f"{entry} は {path} に一致すべき")

    def test_index_submit_is_denied_by_the_real_policy(self):
        """方針ファイルの実値で、未レビューの提出系パスが allow にならないこと。"""
        got, _ = url_verdict(H + "/applicant/esheet/index_submit", IWEB)
        self.assertEqual("deny", got)
        got, _ = url_verdict(A + "/mypage/topsecret", AXOL)
        self.assertEqual("deny", got)

    def test_empty_entry_never_matches(self):
        self.assertFalse(path_matches("/a/b", ""))
        self.assertFalse(path_matches("/a/b", "/"))


class TestGotoIsAlwaysStrict(unittest.TestCase):
    """`--goto` は URL軸が唯一の防波堤。

    `--click` はラベル軸＋URL軸の2枚で守られるが、`--goto` は1枚しかない。
    observe（既定）は「URL軸を観測モードにする」意味なので、`--goto` に適用すると
    唯一のゲートを外すことになる。実際、既定設定でパスワード変更・ログアウト・
    イベント申込のページへ遷移できていた。
    """

    HOST = "mypage.example.test"

    def allowed(self, dest, policy=IWEB):
        return goto_verdict(dest, policy, self.HOST)[0]

    def test_enforcement_ignores_url_gate_mode(self):
        """**モードに関わらず必ず止まること。** 既定の observe で素通りしていた。"""
        for mode in ("off", "observe", "strict"):
            for path in ("/applicant/password/input", "/applicant/security/logout",
                         "/applicant/event/index/"):
                with self.subTest(mode=mode, path=path):
                    audit = []
                    with self.assertRaises(SystemExit):
                        check_goto(H + path, IWEB, self.HOST, audit, mode)
                    self.assertTrue(any(a["action"] == "goto_gate" and not a["allowed"]
                                        for a in audit))

    def test_enforcement_lets_readable_through_in_every_mode(self):
        for mode in ("off", "observe", "strict"):
            with self.subTest(mode=mode):
                audit = []
                check_goto(H + "/applicant/message/index/", IWEB, self.HOST, audit, mode)
                self.assertTrue(audit[-1]["allowed"])

    def test_lookalike_host_with_readable_path_is_refused(self):
        """パスが readable でもホストが偽物なら拒否すること。

        ホスト判定を前方一致に戻すミューテーションは、パスが readable でないと
        「パスで落ちている」だけになり検知できない。
        """
        for netloc in ("mypage.example.test.evil.example.com",
                       "mypage.example.test@evil.example.com",
                       "mypage.example.testX.example.com"):
            with self.subTest(netloc=netloc):
                dest = f"https://{netloc}/example2028/applicant/message/index/"
                ok, why = goto_verdict(dest, IWEB, self.HOST)
                self.assertFalse(ok, f"偽ホストを通した: {dest} — {why}")

    def test_forbidden_paths_are_refused(self):
        for path in ("/applicant/password/input",
                     "/applicant/security/logout",
                     "/applicant/event/index/",
                     "/applicant/alter/preinput",
                     "/applicant/mailstop/confirm"):
            with self.subTest(path=path):
                self.assertFalse(self.allowed(H + path))

    def test_readable_paths_are_allowed(self):
        for path in ("/applicant/top/index/pra/x",
                     "/applicant/message/detail/msgcd/301",
                     "/applicant/esheet/index"):
            with self.subTest(path=path):
                self.assertTrue(self.allowed(H + path))

    def test_unlisted_path_is_refused_with_discover_hint(self):
        ok, why = goto_verdict(H + "/applicant/whatever/x", IWEB, self.HOST)
        self.assertFalse(ok)

    def test_no_policy_refuses_and_points_at_discover(self):
        """未記載サイトは goto できない（--discover で実測してから追記する運用）。"""
        ok, why = goto_verdict(H + "/applicant/top/index", None, self.HOST)
        self.assertFalse(ok)
        self.assertIn("--discover", why)

    def test_other_host_is_refused(self):
        self.assertFalse(self.allowed("https://mypage.example.test.evil.example.com/x"))
        self.assertFalse(self.allowed("https://mypage.example.test@evil.example.com/x"))
        self.assertFalse(self.allowed("https://evil.example.com/applicant/top/index"))

    def test_non_http_scheme_is_refused(self):
        for dest in ("file:///etc/passwd", "javascript:alert(1)",
                     "data:text/html,<b>x</b>"):
            with self.subTest(dest=dest):
                self.assertFalse(self.allowed(dest))


class TestDotSegments(unittest.TestCase):
    """ドットセグメントを解決しないと forbidden を迂回できる。"""

    HOST = "mypage.example.test"

    def test_dot_dot_traversal_into_forbidden_is_refused(self):
        for dest in (H + "/applicant/top/../event/index/",
                     H + "/applicant/message/../password/input",
                     H + "/applicant/top/./../security/logout",
                     H + "/applicant/top/../../example2028/applicant/event/index/"):
            with self.subTest(dest=dest):
                ok, why = goto_verdict(dest, IWEB, self.HOST)
                self.assertFalse(ok, f"迂回できてしまった: {dest} — {why}")

    def test_dot_segments_that_stay_inside_readable_are_allowed(self):
        ok, _ = goto_verdict(H + "/applicant/message/../message/index/", IWEB, self.HOST)
        self.assertTrue(ok)

    def test_encoded_separators_are_refused_as_undecidable(self):
        for dest in (H + "/applicant/top/%2e%2e/event/index/",
                     H + "/applicant/top%2fevent/index/",
                     H + "/applicant/top/%5c../event/"):
            with self.subTest(dest=dest):
                ok, why = goto_verdict(dest, IWEB, self.HOST)
                self.assertFalse(ok)

    def test_normalize_path_basics(self):
        self.assertEqual(("/a/c", None), normalize_path("/a/b/../c"))
        self.assertEqual(("/b", None), normalize_path("/a/../../b"))
        self.assertEqual(("/a/b", None), normalize_path("/a/./b/"))
        _, why = normalize_path("/a/%2e%2e/b")
        self.assertIsNotNone(why)


class TestPolicyFreshness(unittest.TestCase):
    """方針の鮮度警告（未検証・古い・日付が壊れている）。"""

    def test_stale_policy_warns(self):
        pol = {"verified": "2000-01-01"}
        self.assertIsNotNone(
            policy_freshness_warning(pol, datetime.date(2000, 9, 2)))

    def test_fresh_policy_is_silent(self):
        pol = {"verified": "2000-09-01"}
        self.assertIsNone(
            policy_freshness_warning(pol, datetime.date(2000, 9, 2)))

    def test_unverified_policy_warns(self):
        for pol in ({"verified": None}, {}, {"verified": ""}):
            with self.subTest(pol=pol):
                why = policy_freshness_warning(pol)
                self.assertIsNotNone(why)
                # 「日付を解釈できない」ではなく「未検証」と言うこと。
                # 分岐を消しても後段の例外で何か返るため、文面まで固定する。
                self.assertIn("未検証", why)
                self.assertIn("--discover", why)

    def test_broken_date_warns(self):
        self.assertIsNotNone(policy_freshness_warning({"verified": "きのう"}))

    def test_no_policy_is_silent(self):
        self.assertIsNone(policy_freshness_warning(None))

    def test_example_policy_is_unverified_until_the_reader_measures_it(self):
        """雛形の方針は verified が空で、使う前に「未検証」と警告が出る。

        実測（--discover）を通していない方針で allow を出さないための仕掛け。
        自分の方針ファイルには、実測した日を verified に入れる。
        """
        for name, pol in POLICIES.items():
            with self.subTest(platform=name):
                why = policy_freshness_warning(pol)
                self.assertIsNotNone(why)
                self.assertIn("未検証", why)


class TestPolicyFileIntegrity(unittest.TestCase):
    def test_clickable_is_subset_of_readable(self):
        """本番と同じ `path_matches` で確かめる。

        以前は `startswith` の素朴な前方一致で書いていた。現在のデータでは
        偽陽性は出ないが、**テストが本番と違う基準で「安全」と判定する**構造だった
        テスト側にだけ甘い基準を残さない。
        """
        for name, pol in POLICIES.items():
            with self.subTest(platform=name):
                for path in pol.get("clickable") or []:
                    self.assertTrue(
                        any(path_matches(path, r) for r in pol.get("readable") or []),
                        f"{name}: clickable {path} が readable に含まれない")

    def test_forbidden_does_not_overlap_clickable(self):
        for name, pol in POLICIES.items():
            with self.subTest(platform=name):
                for bad in pol.get("forbidden") or []:
                    for ok in pol.get("clickable") or []:
                        self.assertFalse(ok.startswith(bad),
                                         f"{name}: clickable {ok} が forbidden {bad} の配下")




class TestObserveReason(unittest.TestCase):
    """observe が出す「strict なら拒否していた」の理由文。

    would_block は「遷移先が deny」または「現在ページが clickable でない」の
    どちらでも真になる。理由を遷移先の判定だけにすると、readable に一致した
    遷移が『readable に一致（/mypage/form）』という理由で拒否予告され、
    読み手（AI）が「readable なのに拒否とはおかしい」と誤読する。
    本当の理由は「現在ページ /mypage/form が clickable でない」である。
    """

    def test_clickable_only_block_names_the_page_not_the_destination(self):
        why = observe_reason("allow", "readable に一致（/mypage/form）", False,
                             "/zw/s/example_28/mypage/form")
        self.assertIn("clickable でない", why)
        self.assertIn("/zw/s/example_28/mypage/form", why)
        self.assertNotIn("readable に一致", why,
                         "遷移先が allow なのに『readable に一致』を理由に出さない")

    def test_destination_deny_keeps_its_own_reason(self):
        why = observe_reason("deny", "forbidden に一致（/mypage/com/）", True, "/mypage/top")
        self.assertEqual("forbidden に一致（/mypage/com/）", why)
        self.assertNotIn("clickable でない", why)

    def test_both_reasons_are_shown_together(self):
        why = observe_reason("deny", "forbidden に一致（/mypage/com/）", False, "/mypage/form")
        self.assertIn("forbidden に一致（/mypage/com/）", why)
        self.assertIn("現在ページ /mypage/form は clickable でない", why)
        self.assertIn(" / ", why)

    def test_unknown_destination_reason_is_kept_only_when_deny(self):
        # unknown は would_block を立てないので理由も空でよい（clickable も True）
        self.assertEqual("", observe_reason("unknown", "方針に無い", True, "/mypage/top"))


if __name__ == "__main__":
    unittest.main()
