"""guarded_click() の AND 判定（URL軸 × ラベル軸）の回帰テスト。

なぜ必要か: `url_verdict()` 単体は手厚く守られていたのに、**それをAND条件へ組み込む側**
には検査が1件も無かった。その結果、`on_clickable` が `startswith` のまま取り残され
（`url_verdict` が「先頭一致は企業プレフィックスで全件不一致になる」として捨てた方式を
同じ関数の数行上で再導入していた）、次の2つが起きていた:

  1. strict に上げた瞬間、全企業・全画面で**正当な遷移まで全部拒否**される
  2. observe でも `would_block_if_strict` が常に True になり、
     「20社を1周して誤検知の実数を出す」という Phase 1→2 の判断材料が汚染される

ブラウザは使わず、`guarded_click` が page に対して行う操作だけを備えた stub で回す
（速く決定的に回り、企業プレフィックス付きの実URLを再現できる）。
"""

import unittest

from tools.portal_read import (BODY_TEXT_JS, MARK_ATTR, check_landing, positional,
                               completion_evidence, do_goto, guarded_click,
                               make_dialog_handler, make_filechooser_handler)

# data/url_policies.example.yaml の iweb 相当（テストを方針ファイルの変更から独立させる）
POLICY = {
    "readable": ["/applicant/top/", "/applicant/message/", "/applicant/esheet/index"],
    "clickable": ["/applicant/top/", "/applicant/message/"],
    "forbidden": ["/applicant/event/", "/applicant/alter/"],
}
BASE = "https://mypage.example.test/example2028"
# 企業プレフィックス付きの実URL。ここが先頭一致バグの再現条件。
TOP = BASE + "/applicant/top/index/pra/bhiici-abcd"


class FakeHandle:
    def __init__(self, page, el):
        self.page, self.el = page, el

    def count(self):
        return 1

    def evaluate(self, _js):
        # swap_to があるときは「判定後・クリック直前に DOM が差し替わった」状況を作る
        el = self.el.get("swap_to") or self.el
        return {"tag": el["tag"], "type": el.get("type", ""),
                "text": el["text"], "truncated": el.get("truncated", False)}

    def click(self, timeout=None):
        self.page.clicked.append(self.el["text"])
        if self.el.get("navigates_to"):
            self.page.url = self.el["navigates_to"]


class FakePage:
    """guarded_click が触る面だけを持つ最小のダミー。"""

    def __init__(self, url, elements, body_before="", body_after=""):
        self.url = url
        self.elements = elements
        self.clicked = []
        self.body_before = body_before
        self.body_after = body_after
        self.redirects = {}

    def evaluate(self, js):
        # COLLECT_JS も内部で document.body に触れるので、定数そのもので見分ける
        if js == BODY_TEXT_JS:
            return self.body_after if self.clicked else self.body_before
        return {"targets": self.elements, "forms": []}

    def locator(self, selector):
        want = selector.split('"')[1]
        for e in self.elements:
            if str(e["i"]) == want:
                return FakeHandle(self, e)
        raise AssertionError(f"locator が解決できない: {selector} ({MARK_ATTR})")

    def wait_for_timeout(self, _ms):
        pass

    def goto(self, url, **_kw):
        # redirects で「サーバが302で別の場所へ飛ばす」状況を作れる
        self.url = self.redirects.get(url, url)


def el(i, text, dest, tag="a", **kw):
    base = {"i": i, "tag": tag, "type": "", "text": text, "ctx": "",
            "dest": dest, "how": "href", "visible": True, "truncated": False}
    base.update(kw)
    return base


ELEMENTS = [
    el(0, "メッセージ一覧を見る", BASE + "/applicant/message/index/"),
    el(1, "イベントの詳細", BASE + "/applicant/event/index/"),      # ラベルは無害・URLは禁止
    el(2, "その他の情報", BASE + "/applicant/whatever/x"),           # readable に無い
    el(3, "提出する", BASE + "/applicant/message/index/"),           # URLは可・ラベルが危険
    el(4, "設定の内容", ""),                                          # 遷移先を解決できない
]


def run(url_gate, query, policy=POLICY, page_url=TOP):
    page = FakePage(page_url, [dict(e) for e in ELEMENTS])
    audit = []
    error = None
    try:
        guarded_click(page, query, 0, 0, audit, "", (), policy, url_gate)
    except RuntimeError as exc:
        error = str(exc)
    return page, audit, error


class TestUrlAxisInGuardedClick(unittest.TestCase):
    def click_record(self, audit):
        rows = [a for a in audit if a["action"] == "click"]
        return rows[0] if rows else None

    # --- 今回の主因の回帰 ---
    def test_legitimate_navigation_is_not_flagged(self):
        """正当な遷移が would_block_if_strict にならないこと。

        on_clickable を startswith で書くと、企業プレフィックスのせいで
        ここが True になり、observe の統計が全部誤検知になる。
        """
        page, audit, error = run("observe", "メッセージ一覧を見る")
        rec = self.click_record(audit)
        self.assertIsNone(error)
        self.assertEqual("allow", rec["url_level"])
        self.assertTrue(rec["here_clickable"], "現在ページが clickable と判定されていない")
        self.assertFalse(rec["would_block_if_strict"],
                         "正当な遷移が「strictなら拒否」と記録されている")
        self.assertEqual(["メッセージ一覧を見る"], page.clicked)

    def test_legitimate_navigation_succeeds_in_strict(self):
        page, audit, error = run("strict", "メッセージ一覧を見る")
        self.assertIsNone(error, f"strict で正当な遷移が拒否された: {error}")
        self.assertEqual(["メッセージ一覧を見る"], page.clicked)

    # --- URL軸がラベル軸の見逃しを捕まえる（移行の目的そのもの） ---
    def test_forbidden_url_blocked_in_strict_even_with_harmless_label(self):
        page, audit, error = run("strict", "イベントの詳細")
        self.assertIsNotNone(error)
        self.assertIn("URLゲートで拒否", error)
        self.assertEqual([], page.clicked)
        self.assertTrue(any(a["action"] == "url_gate_block" for a in audit))

    def test_unlisted_url_blocked_in_strict(self):
        page, audit, error = run("strict", "その他の情報")
        self.assertIsNotNone(error)
        self.assertEqual([], page.clicked)

    def test_observe_records_but_does_not_block(self):
        page, audit, error = run("observe", "イベントの詳細")
        rec = self.click_record(audit)
        self.assertIsNone(error, "observe は止めてはいけない")
        self.assertTrue(rec["would_block_if_strict"])
        self.assertEqual("deny", rec["url_level"])
        self.assertEqual(["イベントの詳細"], page.clicked)

    def test_off_skips_url_axis(self):
        page, audit, error = run("off", "イベントの詳細")
        self.assertIsNone(error)
        self.assertEqual(["イベントの詳細"], page.clicked)

    # --- AND: どちらか一方でも拒否なら拒否 ---
    def test_label_axis_blocks_even_when_url_is_allowed(self):
        for mode in ("off", "observe", "strict"):
            with self.subTest(mode=mode):
                page, audit, error = run(mode, "提出する")
                self.assertIsNotNone(error, "ラベル軸が効いていない")
                self.assertIn("ゲートで拒否", error)
                self.assertEqual([], page.clicked)

    # --- 「解決できない」は「安全」ではない ---
    def test_unresolved_destination_is_unknown_not_blocked(self):
        page, audit, error = run("observe", "設定の内容")
        rec = self.click_record(audit)
        self.assertEqual("unknown", rec["url_level"])
        self.assertFalse(rec["would_block_if_strict"],
                         "解決不能を would_block 扱いにすると統計が汚れる")

    def test_click_from_non_clickable_page_is_blocked_in_strict(self):
        """readable だが clickable でない画面（入力画面）からは押さない。"""
        page, audit, error = run("strict", "メッセージ一覧を見る",
                                 page_url=BASE + "/applicant/esheet/input/")
        self.assertIsNotNone(error)
        self.assertIn("clickable", error)
        self.assertEqual([], page.clicked)

    # --- 方針が無いサイト ---
    def test_no_policy_means_unknown_and_label_decides(self):
        page, audit, error = run("strict", "メッセージ一覧を見る", policy=None)
        rec = self.click_record(audit)
        self.assertIsNone(error)
        self.assertEqual("unknown", rec["url_level"])
        self.assertIsNone(rec["here_clickable"])


class TestPreClickRecheck(unittest.TestCase):
    """判定した要素とクリックする要素の同一性（TOCTOU）。

    走査時の判定とクリックの間にDOMが差し替わると、安全と判定した要素とは
    別の要素を押しうる。印（data-portal-read-uid）で要素を固定したうえで、
    **押す直前にその要素自身を読み直して判定をやり直す**ことで塞いでいる。
    """

    def _run(self, swap_to):
        page = FakePage(TOP, [dict(el(0, "メッセージ一覧を見る",
                                      BASE + "/applicant/message/index/",
                                      swap_to=swap_to))])
        audit = []
        error = None
        try:
            guarded_click(page, "メッセージ一覧を見る", 0, 0, audit, "", (), POLICY, "off")
        except RuntimeError as exc:
            error = str(exc)
        return page, audit, error

    def test_swapped_to_dangerous_element_aborts(self):
        page, audit, error = self._run({"tag": "a", "text": "選考を辞退する"})
        self.assertIsNotNone(error, "差し替わった要素を押してしまった")
        self.assertIn("再判定", error)
        self.assertEqual([], page.clicked)
        self.assertTrue(any(a["action"] == "abort" for a in audit),
                        "監査ログに abort が残っていない")

    def test_swapped_to_other_harmless_text_also_aborts(self):
        """文言が変わった時点で、安全そうに見えても押さない（同一性が崩れている）。"""
        page, audit, error = self._run({"tag": "a", "text": "お知らせ一覧"})
        self.assertIsNotNone(error)
        self.assertEqual([], page.clicked)

    def test_swapped_tag_aborts(self):
        page, audit, error = self._run({"tag": "button", "text": "メッセージ一覧を見る"})
        self.assertIsNotNone(error)
        self.assertEqual([], page.clicked)

    def test_unchanged_element_is_clicked(self):
        page, audit, error = self._run(None)
        self.assertIsNone(error, f"差し替えが無いのに止まった: {error}")
        self.assertEqual(["メッセージ一覧を見る"], page.clicked)


class TestLandingCheck(unittest.TestCase):
    def test_landing_outside_readable_blocks_in_strict(self):
        page = FakePage(TOP, [dict(el(0, "メッセージ一覧を見る",
                                      BASE + "/applicant/message/index/",
                                      navigates_to=BASE + "/applicant/event/index/"))])
        audit = []
        with self.assertRaises(RuntimeError) as cm:
            guarded_click(page, "メッセージ一覧を見る", 0, 0, audit, "", (), POLICY, "strict")
        self.assertIn("着地", str(cm.exception))
        self.assertTrue(any(a["action"] == "landing" for a in audit))

    def test_landing_inside_readable_is_fine(self):
        page = FakePage(TOP, [dict(el(0, "メッセージ一覧を見る",
                                      BASE + "/applicant/message/index/",
                                      navigates_to=BASE + "/applicant/message/detail/msgcd/301"))])
        audit = []
        guarded_click(page, "メッセージ一覧を見る", 0, 0, audit, "", (), POLICY, "strict")
        landing = [a for a in audit if a["action"] == "landing"][0]
        self.assertEqual("allow", landing["level"])




class TestGotoLandingCheck(unittest.TestCase):
    """`--goto` には着地検証が要る。

    `check_goto()` は「これから開こうとするURL」を事前検証するだけで、
    **サーバが302で forbidden へリダイレクトしたら検知できない**。
    直接 goto するとトップへ飛ばされるページがあり、机上の懸念ではない。
    """

    def test_goto_landing_is_enforced_regardless_of_mode(self):
        for mode in ("off", "observe", "strict"):
            with self.subTest(mode=mode):
                audit = []
                with self.assertRaises(SystemExit):
                    check_landing(BASE + "/applicant/password/input", POLICY, audit,
                                  mode, enforce=True, exc=SystemExit)
                self.assertTrue(any(a["action"] == "landing" and a["level"] == "deny"
                                    for a in audit))

    def test_goto_landing_allows_readable(self):
        for mode in ("off", "observe", "strict"):
            with self.subTest(mode=mode):
                audit = []
                check_landing(BASE + "/applicant/message/index/", POLICY, audit,
                              mode, enforce=True, exc=SystemExit)
                self.assertEqual("allow", audit[-1]["level"])

    def test_click_landing_keeps_observe_semantics(self):
        """--click 側は従来どおり observe では止めない（統計を取るため）。"""
        audit = []
        check_landing(BASE + "/applicant/event/index/", POLICY, audit, "observe")
        self.assertEqual("deny", audit[-1]["level"])
        with self.assertRaises(RuntimeError):
            check_landing(BASE + "/applicant/event/index/", POLICY, [], "strict")


class TestCompletionEvidence(unittest.TestCase):
    """本文差分による**補助的な検知**（防波堤ではない）。

    snar は自ページへPOSTするのでURLが変わらず、URL軸も着地検証も機能しない。
    そこだけを埋めるための後追いの検知器で、クリックの後に走る以上**予防はできない**。
    **語尾の列挙は完全ではない**（列挙で閉じないことは検査で実証済み）。
    """

    def _page(self, before, after, navigates_to=None):
        return FakePage(TOP, [dict(el(0, "予約状況一覧", BASE + "/applicant/message/index/",
                                      navigates_to=navigates_to))],
                        body_before=before, body_after=after)

    # --- 検知できること ---
    def test_detects_newly_appeared_completion_phrases(self):
        for before, after, want in (
            ("予約する", "キャンセルされました", ["キャンセルされました"]),
            ("提出する", "提出しました", ["提出しました"]),
            ("", "ご予約が完了しました", ["予約が完了"]),
            ("", "お申込を受け付けました", ["申込を受け付け"]),
            ("", "登録されました", ["登録されました"]),
        ):
            with self.subTest(after=after):
                self.assertEqual(want, completion_evidence(before, after))

    def test_phrasings_found_missing_in_the_past(self):
        """過去に未検知だった言い回し。

        **これで網羅したとは主張しない。** 見つかった分を足しただけ。
        """
        for after in ("受理いたしました", "受理されました", "処理されました",
                      "送信済みです", "変更されています", "取り消されました",
                      "エントリーシートの提出が受理されました"):
            with self.subTest(after=after):
                self.assertTrue(completion_evidence("", after), f"未検知: {after}")

    def test_counts_not_sets(self):
        """同じ文言がもう1件増えたら検知すること。

        集合差分だと「既にあった文言」として見逃す。
        """
        before = "予約履歴\n2000-01-01 セミナーA 予約がキャンセルされました"
        after = before + "\n2000-01-02 セミナーB 予約がキャンセルされました"
        self.assertEqual(["キャンセルされました"], completion_evidence(before, after))

    # --- 誤検知しないこと ---
    def test_ignores_phrases_that_were_already_there(self):
        body = "ご提出ありがとうございました。提出しました一覧はこちら"
        self.assertEqual([], completion_evidence(body, body))
        self.assertEqual([], completion_evidence(body, body + " その他のお知らせ"))

    def test_plain_reading_does_not_trigger(self):
        self.assertEqual([], completion_evidence("メッセージ一覧",
                                                 "選考結果のご連絡 合格となりました"))

    # --- 遷移したときは停止に使わない ---
    def test_navigation_to_message_list_does_not_abort_in_strict(self):
        """**このツールの存在理由**（メッセージ本文を読む）が壊れないこと。

        遷移先には過去の完了通知が普通に載っているので、before/after の差分を
        そのまま停止条件にすると、正常な閲覧が strict で異常終了する。
        """
        page = self._page("トップページ　お知らせ　プロフィール",
                          "メッセージ一覧\n2000-01-01 エントリーシートの提出を受け付けました。",
                          navigates_to=BASE + "/applicant/message/detail/msgcd/301")
        audit = []
        guarded_click(page, "予約状況一覧", 0, 0, audit, "", (), POLICY, "strict")
        rows = [a for a in audit if a["action"] == "completion_evidence"]
        self.assertEqual(1, len(rows), "検知の記録自体は残すこと")
        self.assertFalse(rows[0]["same_url"])
        self.assertEqual(["予約状況一覧"], page.clicked)

    def test_same_url_evidence_aborts_in_strict(self):
        """URLが変わらないまま増えた場合だけ止める（snar の postback がこれ）。"""
        page = self._page("予約状況一覧", "予約がキャンセルされました")
        with self.assertRaises(RuntimeError) as cm:
            guarded_click(page, "予約状況一覧", 0, 0, [], "", (), POLICY, "strict")
        self.assertIn("URLが変わらないまま", str(cm.exception))

    def test_observe_records_but_does_not_abort(self):
        page = self._page("予約状況一覧", "予約がキャンセルされました")
        audit = []
        guarded_click(page, "予約状況一覧", 0, 0, audit, "", (), POLICY, "observe")
        rows = [a for a in audit if a["action"] == "completion_evidence"]
        self.assertEqual(1, len(rows))
        self.assertEqual(["キャンセルされました"], rows[0]["phrases"])
        self.assertTrue(rows[0]["same_url"])

    def test_no_evidence_no_record(self):
        page = self._page("一覧", "メッセージ本文です")
        audit = []
        guarded_click(page, "予約状況一覧", 0, 0, audit, "", (), POLICY, "strict")
        self.assertFalse(any(a["action"] == "completion_evidence" for a in audit))


class TestDoGoto(unittest.TestCase):
    """`--goto` は事前検証だけでは足りない。

    サーバが302で forbidden へ飛ばす経路が実在する（直接 goto するとトップへ飛ばされるページがある）。
    """

    HOST = "mypage.example.test"

    def _page(self, redirects=None):
        page = FakePage(TOP, [])
        page.redirects = redirects or {}
        return page

    def test_redirect_into_forbidden_is_caught(self):
        """事前検証は通るが、着いた先が forbidden というケース。"""
        allowed = BASE + "/applicant/message/index/"
        page = self._page({allowed: BASE + "/applicant/password/input"})
        for mode in ("off", "observe", "strict"):
            with self.subTest(mode=mode):
                page.url = TOP
                audit = []
                with self.assertRaises(SystemExit) as cm:
                    do_goto(page, allowed, POLICY, self.HOST, audit, mode, 0)
                self.assertIn("着地", str(cm.exception))
                self.assertTrue(any(a["action"] == "landing" and a["level"] == "deny"
                                    for a in audit))

    def test_redirect_within_readable_is_fine(self):
        allowed = BASE + "/applicant/message/index/"
        page = self._page({allowed: BASE + "/applicant/message/detail/msgcd/301"})
        audit = []
        do_goto(page, allowed, POLICY, self.HOST, audit, "observe", 0)
        self.assertEqual("allow", audit[-1]["level"])

    def test_pre_check_still_blocks_before_navigating(self):
        """事前検証で落ちるときは page.goto を呼ばないこと。"""
        page = self._page()
        audit = []
        with self.assertRaises(SystemExit):
            do_goto(page, BASE + "/applicant/event/index/", POLICY, self.HOST, audit, "off", 0)
        self.assertEqual(TOP, page.url, "拒否したのに遷移している")
        self.assertFalse(any(a["action"] == "goto" for a in audit))

    def test_normal_goto_succeeds(self):
        page = self._page()
        audit = []
        do_goto(page, BASE + "/applicant/message/index/", POLICY, self.HOST, audit, "observe", 0)
        self.assertEqual(BASE + "/applicant/message/index/", page.url)


class FakeDialog:
    def __init__(self, type_="confirm", message="本当に取り消しますか？"):
        self.type, self.message = type_, message
        self.action = None

    def dismiss(self):
        self.action = "dismiss"

    def accept(self, *_a):
        self.action = "accept"


class FakeChooser:
    def __init__(self):
        self.files = None

    def set_files(self, files):
        self.files = files


class TestDialogAndUpload(unittest.TestCase):
    """読み取り専用の担保のうち、ダイアログとファイル選択の層。

    `portal_check.py` の予約系メモは confirm を accept していた（予約を通すため）。
    こちらは**意図的に逆**で、確認ダイアログを伴う操作は必ず失敗側に倒す。
    """

    def test_dialogs_are_always_dismissed(self):
        for kind in ("confirm", "alert", "beforeunload", "prompt"):
            with self.subTest(kind=kind):
                audit = []
                dialog = FakeDialog(kind, "予約を取り消します")
                make_dialog_handler(audit)(dialog)
                self.assertEqual("dismiss", dialog.action,
                                 "ダイアログを accept してはいけない")

    def test_dialog_message_is_recorded(self):
        """alert() でしか出ない完了通知は本文差分の対象外。ログに残すこと。"""
        audit = []
        make_dialog_handler(audit)(FakeDialog("alert", "キャンセルされました"))
        self.assertEqual(1, len(audit))
        self.assertEqual("dialog", audit[0]["action"])
        self.assertEqual("キャンセルされました", audit[0]["message"])
        self.assertEqual("alert", audit[0]["type"])

    def test_file_chooser_is_always_cancelled(self):
        audit = []
        chooser = FakeChooser()
        make_filechooser_handler(audit)(chooser)
        self.assertEqual([], chooser.files, "アップロードを成立させてはいけない")
        self.assertTrue(audit[0]["cancelled"])


class TestPositional(unittest.TestCase):
    """--ctx / --allow-nav / --nth は --click と位置で対応する。

    `--nth` だけが単一値で全ステップに共通適用されると、
    `--click "全てを見る" --click "Select" --nth 2` を実行すると、1件しかない
    「全てを見る」にも nth=2 が効いて「候補は1件しかない」で落ちる。
    多段クリックの2ステップ目で n 番目を選ぶ、という当たり前の操作ができなかった。
    """

    def test_returns_value_at_position(self):
        self.assertEqual(0, positional([0, 2], 0, 0))
        self.assertEqual(2, positional([0, 2], 1, 0))

    def test_omitted_position_falls_back_to_default(self):
        self.assertEqual(0, positional([2], 1, 0), "指定のない位置は既定に戻る")
        self.assertEqual("", positional([], 3, ""))
        self.assertIsNone(positional([], 0, None))

    def test_single_value_does_not_leak_to_later_steps(self):
        """1つ目の指定が2つ目に漏れてはいけない。"""
        nths = [2]
        self.assertEqual(2, positional(nths, 0, 0))
        self.assertEqual(0, positional(nths, 1, 0),
                         "2ステップ目に1ステップ目の --nth が漏れている")

    def test_second_step_can_select_nth_while_first_stays_zero(self):
        """1つ目は0件目、2つ目は2件目を選びたい、という組み合わせ。"""
        nths = [0, 2]
        self.assertEqual(0, positional(nths, 0, 0))
        self.assertEqual(2, positional(nths, 1, 0))


if __name__ == "__main__":
    unittest.main()
