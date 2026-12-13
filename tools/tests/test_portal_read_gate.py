"""portal_read.py の読み取り専用ゲートの回帰テスト。

なぜ必要か: `tools/portal_read.py` は応募者ページの「中に入って読む」ために
実際にリンク／ボタンを押す。押してよいものと絶対に押してはいけないものの
線引きは `classify()` にしかないので、ここが緩むと不可逆な提出・辞退・
申込を踏む事故が起きる（提出が1回限り・修正不可の書類もある）。

**このファイルだけは網羅を優先する。** 危険語を列挙して弾く方式は、列挙漏れで必ず破られる
（動詞形しか見ない → 文字数で切る → 末尾の動詞で切る、のどれも抜けがあった）。
列挙をやめて**既定拒否（読み取りだと判断できたものだけ通す）**にしてあり、
以下はその方式が効いていることを固定する。

`classify()` は .env を必要としないよう portal_read 側で import を遅延させてある。
"""

import unittest

from tools.portal_read import classify


def el(tag, text, typ=""):
    return {"tag": tag, "type": typ, "text": text}


class GateTestCase(unittest.TestCase):
    def assertAllowed(self, element, allow=(), msg=""):
        ok, reason = classify(element, allow)
        self.assertTrue(ok, f"押せるべきなのに拒否された: {element['text']!r} — {reason} {msg}")

    def assertRefused(self, element, allow=(), msg=""):
        ok, reason = classify(element, allow)
        self.assertFalse(ok, f"拒否されるべきなのに通った: {element['text']!r} — {reason} {msg}")


class TestDefaultDeny(GateTestCase):
    """既定拒否そのもの。検出網に無い言い回しは通ってはいけない。"""

    def test_polite_and_inflected_submit_phrasings(self):
        """丁寧語・活用形で提出を求める言い回し。列挙方式では素通りしやすいので、全て拒否になることを固定する。"""
        for text in ("この内容で提出させていただきます", "提出をお願いします",
                     "ご提出をお願いします", "ご提出ください", "提出下さい",
                     "提出願います", "提出です", "提出になります", "提出とみなします"):
            with self.subTest(text=text):
                self.assertRefused(el("a", text))

    def test_decorated_submit_labels(self):
        """記号・括弧・矢印が付くと語幹の完全一致から外れる。"""
        for text in ("提出（必須）", "提出ボタン", "提出→次へ", "提出!"):
            with self.subTest(text=text):
                self.assertRefused(el("a", text))

    def test_english_action_labels(self):
        """日本語専用の正規表現では英語UIが丸ごと素通りしていた。"""
        for text in ("Submit", "Apply Now", "Delete Application", "Withdraw",
                     "Confirm", "Upload", "Cancel"):
            with self.subTest(text=text):
                self.assertRefused(el("a", text))

    def test_unknown_phrasing_is_refused_not_allowed(self):
        """知らない言い回しは「安全」ではなく「判断できない」として拒否する。"""
        for text in ("よくわからないラベル", "!!!", "次へ", "前へ"):
            with self.subTest(text=text):
                self.assertRefused(el("a", text))


class TestIrreversible(GateTestCase):
    """解除手段があってはいけないもの。"""

    def test_never_unlockable(self):
        for tag, text, typ in (
            ("a", "選考を辞退する", ""),
            ("a", "同意する", ""),
            ("a", "規約に同意してログイン", ""),
            ("a", "内容をご確認のうえ提出してください", ""),
            ("a", "同意していただく必要があります", ""),
            ("button", "提出する", ""),
            ("input", "送信", "image"),
            ("a", "パスワード変更", ""),
            ("a", "個人情報修正", ""),
            ("a", "受検を開始する", ""),
            ("a", "アップロード", ""),
            ("a", "この予約をキャンセルする", ""),
            ("a", "Submit", ""),
        ):
            with self.subTest(text=text):
                element = el(tag, text, typ)
                self.assertRefused(element)
                self.assertRefused(element, (text,), msg="IRREVERSIBLE は解除できてはいけない")

    def test_bare_noun_action_labels(self):
        """活用しない裸の語幹（IRREVERSIBLE_STEMS の SOFT 側6語）。

        「エントリーシート提出」のように活用語尾が続かない裸の語幹は、
        IRREVERSIBLE_CONJ（活用形）にはマッチしないため、_token_verdict() 側に
        独立の昇格経路が要る（無いと caution 止まりで --allow-nav 経由の
        名指しで解除できてしまう）。
        デフォルト拒否だけでなく、名指しでも解除不可であることまで固定する。
        """
        for text in ("提出", "同意", "承諾", "完了", "応募", "エントリー",
                     "登録", "この内容で登録", "修正"):
            with self.subTest(text=text):
                element_a = el("a", text)
                element_btn = el("input", text, "button")
                self.assertRefused(element_a)
                self.assertRefused(element_btn)
                self.assertRefused(element_a, (text,), msg="裸の語幹も名指しで解除できてはいけない")
                self.assertRefused(element_btn, (text,), msg="裸の語幹も名指しで解除できてはいけない")

    def test_bare_caution_stem_noun_stays_releasable_by_name(self):
        """CAUTION_STEMS 側の裸の語幹は、活用形（CAUTION_CONJ）と同じ severity。

        「開始」「申請」「受付」は CAUTION_STEMS（活用形も caution 止まり）に
        属する語であり、irrev へ昇格させる IRREVERSIBLE_STEMS の SOFT 側
        6語（提出・登録・応募・エントリー・修正・完了）には含まれない。
        裸の語幹だけを irrev に倒すと活用形より裸のほうが厳しくなり対称性が
        崩れるうえ、`<a>` の CAUTION は名指しで解除できるという既存設計
        （input[type=button] にも拡大してある）を壊す。
        ここでは「デフォルトは拒否・名指しがあれば解除できる」ままであることを
        固定し、将来 IRREVERSIBLE_STEMS 側に語を追加したときの回帰検知にする。
        """
        for text in ("開始", "申請", "受付"):
            with self.subTest(text=text):
                element_a = el("a", text)
                element_btn = el("input", text, "button")
                self.assertRefused(element_a, msg="名指しなしはデフォルト拒否のまま")
                self.assertRefused(element_btn, msg="名指しなしはデフォルト拒否のまま")
                self.assertAllowed(element_a, (text,))
                self.assertAllowed(element_btn, (text,))


class TestReadPathStaysOpen(GateTestCase):
    """過剰遮断の回帰。ここが塞がると、読みたいものが読めなくなる。"""

    def test_entry_box_read_button(self):
        # i-web の Entry Box。中身（設問文・提出済み内容）を見る唯一の入口。
        # 「回答」は読み取り語ではないが、隣の「確認」で通る。
        self.assertAllowed(el("input", "回答/確認", "button"))

    def test_read_tail_verbs_and_nouns(self):
        for text in ("提出状況を見る", "登録内容の確認", "提出済み書類",
                     "全てのメッセージを見る", "一覧に戻る", "戻る",
                     "選考結果を確認する", "エントリーシートの内容を確認",
                     "面接日程の履歴", "応募状況一覧", "プロフィールを表示",
                     "適性検査の結果を見る", "各種書類ダウンロード", "お知らせ一覧",
                     "マイページ", "選考状況", "提出書類の詳細", "通知"):
            with self.subTest(text=text):
                self.assertAllowed(el("a", text))

    def test_english_read_tails(self):
        for text in ("Message list", "Download", "Application status",
                     "Interview history"):
            with self.subTest(text=text):
                self.assertAllowed(el("a", text))


class TestDangerousTokenWins(GateTestCase):
    """「申込/確認」のように危険な片と読み取り片が同居する場合。"""

    def test_caution_token_beats_read_token(self):
        btn = el("input", "申込/確認", "button")
        self.assertRefused(btn)
        # CAUTION の input[type=button] は名指しで解除できる。
        self.assertAllowed(btn, ("申込/確認",))

    def test_irreversible_token_beats_read_token(self):
        self.assertRefused(el("a", "提出して確認"))
        # 危険語幹を含んでも、末尾が読み取り語で活用形でなければ読める
        self.assertAllowed(el("a", "提出内容の確認"))


class TestStemBeforeReadTail(GateTestCase):
    """「語幹 + の + 読み取り語」の判定順序。

    末尾判定を先に評価していたため、危険語幹がどこに含まれていても
    末尾が読み取り語なら ALLOW が確定していた（19候補中18件が素通り）。
    エンドツーエンドでも onclick の発火が確認されている。
    """

    def test_hard_stem_is_never_rescued_by_read_tail(self):
        for text in ("退会手続きの内容", "辞退の確認", "削除の詳細", "取消の内容",
                     "キャンセルの詳細", "確定内容", "送信内容", "同意事項の確認",
                     "退会の詳細情報", "辞退届の内容を確認", "承諾内容",
                     "解約の詳細", "退会手続きについて"):
            with self.subTest(text=text):
                element = el("a", text)
                self.assertRefused(element)
                self.assertRefused(element, (text,),
                                   msg="HARD 語幹は名指しでも解除できてはいけない")

    def test_soft_stem_with_single_read_word_is_refused(self):
        """「語幹＋読み取り語1つ」は記録の閲覧と判断できない。"""
        for text in ("提出の詳細", "エントリー内容", "登録情報", "応募内容"):
            with self.subTest(text=text):
                self.assertRefused(el("a", text))

    def test_soft_stem_with_state_marker_is_allowed(self):
        """状態語（済み・状況・履歴・一覧・結果）があれば記録の閲覧とみなす。"""
        for text in ("提出済み書類", "提出状況を見る", "応募状況一覧",
                     "適性検査の受検状況を見る"):
            with self.subTest(text=text):
                self.assertAllowed(el("a", text))

    def test_soft_stem_with_layered_read_words_is_allowed(self):
        """読み取り語が2つ重なり末尾も読み取り語なら通す。"""
        for text in ("登録内容の確認", "提出内容の確認", "提出書類の詳細",
                     "エントリーシートの内容を確認"):
            with self.subTest(text=text):
                self.assertAllowed(el("a", text))


class TestTruncation(GateTestCase):
    """切り詰めた文字列で判定すると穴が開く。"""

    def test_truncated_text_is_refused(self):
        # 切った位置がたまたま読み取り語になると通っていた
        self.assertRefused({"tag": "a", "type": "", "text": "提出状況を見る",
                            "truncated": True})


class TestMutationCoverage(GateTestCase):
    """ミューテーション検査でテストが1件も無かった判定枝を固定する。"""

    def test_caution_conjugation(self):
        # CAUTION_CONJ を無効化しても落ちるテストが無かった
        for text in ("この枠で予約します", "設定を変更する", "受付を開始します"):
            with self.subTest(text=text):
                self.assertRefused(el("a", text))

    def test_pointer_tail_is_stripped_before_judging(self):
        # POINTER_TAIL を無効化しても落ちるテストが無かった。
        # 「予約変更はこちら」の末尾が「こちら」のままだと操作語を見落とす
        self.assertRefused(el("a", "予約変更はこちら"))
        self.assertRefused(el("a", "登録はこちらから"))


class TestAllowNav(GateTestCase):
    """CAUTION / 判断不能を名指しで解除する逃げ道。"""

    def test_requires_a_real_name(self):
        link = el("a", "面接の予約／確認はこちらから")
        self.assertRefused(link, ("約",), msg="1文字で解除できてはいけない")
        self.assertRefused(link, ("予約",), msg="2文字で解除できてはいけない")
        self.assertAllowed(link, ("面接の予約",))

    def test_exact_full_text_is_a_valid_name(self):
        # 「次へ」のような短いリンクは、文言を丸ごと打てば名指しとみなす
        self.assertAllowed(el("a", "次へ"), ("次へ",))

    def test_does_not_leak_across_unrelated_links(self):
        self.assertRefused(el("a", "予約変更はこちら"), ("変更",))

    # --- 名指し解除の範囲 --------------------------------------------------
    # エントリーの入口が input[type=button] の「申込/確認」になっている画面があり、
    # ここを開かないと設問文が読めない。そのため **CAUTION の input[type=button] に限って**
    # 名指し解除を認めている。以下はその境界を固定する。範囲を超えていないことが要点。

    def test_caution_input_button_can_be_unlocked_by_name(self):
        """CAUTION の input[type=button] は名指しで解除できる（承認された範囲）。"""
        btn = el("input", "申込/確認", "button")
        self.assertRefused(btn, msg="名指しなしでは従来どおり拒否")
        self.assertAllowed(btn, ("申込/確認",))

    def test_caution_input_button_still_needs_a_real_name(self):
        """名指しの長さ要件はボタンにも同じように効く。"""
        btn = el("input", "面接の予約はこちらから", "button")
        self.assertRefused(btn, ("約",), msg="1文字で解除できてはいけない")
        self.assertRefused(btn, ("予約",), msg="2文字で解除できてはいけない")
        self.assertAllowed(btn, ("面接の予約",))

    def test_unknown_input_button_cannot_be_unlocked(self):
        """判断不能の input[type=button] は解除できない（承認範囲はCAUTIONのみ）。"""
        self.assertRefused(el("input", "アカウント管理", "button"), ("アカウント管理",))

    def test_irreversible_input_button_cannot_be_unlocked(self):
        """IRREVERSIBLE は種別を問わず解除不可のまま。"""
        for text in ("受検を開始", "辞退する", "Submit"):
            with self.subTest(text=text):
                self.assertRefused(el("input", text, "button"), (text,))

    def test_bare_submit_word_should_be_irreversible(self):
        """「エントリーシート提出」は IRREVERSIBLE_STEMS の SOFT 側6語のひとつ「提出」を
        裸の語幹として含む。CAUTION に落ちると、CAUTION の input[type=button] の名指し解除と
        組み合わさって、提出ボタンが名指しで解除できてしまう。
        """
        self.assertRefused(el("input", "エントリーシート提出", "button"), ("エントリーシート提出",))

    def test_button_tag_still_cannot_be_unlocked(self):
        """<button> は緩和の対象外。文言に関わらず名指しでも解除できない。"""
        for text in ("申込/確認", "面接の予約はこちらから", "一覧を見る"):
            with self.subTest(text=text):
                self.assertRefused(el("button", text), (text,))

    def test_submit_and_image_inputs_still_cannot_be_unlocked(self):
        """input[type=submit|image] も緩和の対象外。"""
        for typ in ("submit", "image"):
            for text in ("申込/確認", "面接の予約はこちらから"):
                with self.subTest(typ=typ, text=text):
                    self.assertRefused(el("input", text, typ), (text,))


class TestElementType(GateTestCase):
    """送信系の要素種別は文言に関わらず押さない。"""

    def test_submit_controls_always_refused(self):
        for tag, text, typ in (
            ("button", "確認画面へ", ""),      # 文言は無害だが button なので不可
            ("button", "一覧を見る", ""),
            ("input", "登録", "submit"),
            ("input", "確認", "submit"),
            ("input", "次へ", "submit"),
        ):
            with self.subTest(text=text, tag=tag, typ=typ):
                element = el(tag, text, typ)
                self.assertRefused(element)
                self.assertRefused(element, (text,))

    def test_empty_text_refused(self):
        self.assertRefused(el("a", "   "))


if __name__ == "__main__":
    unittest.main()
