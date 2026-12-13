"""`tools/portal_read.py` の `main()` が、ログインの例外に載った秘密を平文で出さないことの回帰テスト。

## 何を防ぐか
`main()` が `login(page, url, uid)` を try/finally だけで呼ぶと、Playwright がログインの途中で
例外を出したとき、その本文（Call log。`fill("<入力値>")` のようにパスワード欄へ入れた値が載ることがある）が
捕まらないままトレースバックとして標準エラーに出る。`portal_login_shared.py` では
`safe_login()` で同じ穴を塞いである。

## 守りたいこと
1. 秘密を含む例外で `main()` が 1 を返し、標準出力・標準エラー・保存ファイル（audit・json）のどこにも
   秘密（全体・前半・4〜8字の窓）が出ない。標準エラーは `error: [<名>] ログインの操作で失敗: <300字以内>`。
2. 秘密が300字の切れ目をまたぐ位置にあっても断片が残らない（scrub してから切り詰める順序）。
3. 失敗しても finally の後始末（audit の保存・context/browser の close）は今までどおり走る。
4. `--profile` のセッション再利用が失敗してログインへ落ちる経路（audit に残る例外文言）も、
   scrub してから切り詰める。
5. 成功時の動き（0 を返す・ログイン後の保存・audit・close）は変わらない。
6. `--hold` ループでページを読めなくなった例外の本文も、標準出力に出る前に scrub → 切り詰めの順で通る。

## このテストの作り方
- 実ブラウザ・実ネットワークには触れない。`sync_playwright` と `portal_check` の入口を偽物に差し替える。
- 秘密は**偽の値**を `portal_check.SECRET` に差し替えて使う。本物の `.env` の値は検証にも失敗メッセージにも出ない。
- 失敗時のメッセージに秘密が載らないよう、`main()` が投げた例外は型名だけ記録し、漏れの判定は真偽値だけで行う
  （`assertNotIn(SECRET, text)` は失敗時に text 全体を表示するので使わない）。
"""

import io
import json
import pathlib
import runpy
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from tools import portal_check, portal_read

FAKE_SECRET = "Zq7#Xv9-kR2!mLp4Tw8"  # 偽の値。窓（4〜8字）が通常の文言に偶然含まれない並びにしてある
KEY = "_test_portal_read_login_scrub"
LABEL = "テスト"
LOGIN_URL = "https://login.example.test/auth/login"
ERR_PREFIX = f"error: [{LABEL}] ログインの操作で失敗: "


def leaked(text: str) -> bool:
    """偽の秘密が、全体・前半・4〜8字の窓のいずれかの形で text に残っているか。

    真偽値だけを返す（assert の失敗メッセージに text や秘密を載せないため）。
    """
    if FAKE_SECRET in text:
        return True
    for w in range(4, 9):
        for i in range(len(FAKE_SECRET) - w + 1):
            if FAKE_SECRET[i:i + w] in text:
                return True
    return False


class FakePage:
    """--hold ループ用に、待機・本文取得を偽物にできる。

    wait_for_timeout(4000) は --hold ループの待機だけ（プローブは 2000）。1 回目に wait_error を投げ、
    2 回目に STOP を置いてループを止める（実時間は待たない）。
    """

    def __init__(self, goto_error=None, wait_error=None):
        self.url = LOGIN_URL
        self.goto_error = goto_error
        self.wait_error = wait_error
        self.out_dir = None
        self.hold_waits = 0
        self.handlers = {}

    def on(self, event, handler):
        self.handlers[event] = handler

    def goto(self, url, **kw):
        if self.goto_error is not None:
            raise self.goto_error

    def wait_for_timeout(self, ms):
        if ms != 4000:
            return
        self.hold_waits += 1
        if self.hold_waits == 1:
            if self.wait_error is not None:
                raise self.wait_error
        else:
            (self.out_dir / "STOP").write_text("", encoding="utf-8")

    def evaluate(self, script, arg=None):
        return "ページ本文"  # 本文の取得

    def title(self):
        return "ログイン後のページ"

    def query_selector(self, selector):
        return None


class FakeContext:
    def __init__(self, page):
        self.pages = [page]
        self._page = page
        self.closed = 0

    def new_page(self):
        return self._page

    def close(self):
        self.closed += 1


class FakeBrowser:
    def __init__(self, context):
        self._context = context
        self.closed = 0

    def new_context(self, **kw):
        return self._context

    def close(self):
        self.closed += 1


class FakeChromium:
    def __init__(self, browser, context):
        self._browser = browser
        self._context = context
        self.persistent_dirs = []

    def launch(self, **kw):
        return self._browser

    def launch_persistent_context(self, user_data_dir, **kw):
        self.persistent_dirs.append(user_data_dir)
        return self._context


class FakeSyncPlaywright:
    """`sync_playwright()` の呼び出し結果（`with ... as pw`）を兼ねる。"""

    def __init__(self, chromium):
        self.chromium = chromium

    def __call__(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class Result:
    pass


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = pathlib.Path(tmp.name)
        self.runs = 0
        self.out_dir = self.tmp / "out0"

    def run_main(self, login, extra_argv=(), judge=True, goto_error=None, via_script=False,
                 **page_kw):
        # 1 回の run_main ごとに新しい保存先を使う（前回の STOP を持ち越さない）
        self.runs += 1
        self.out_dir = self.tmp / f"out{self.runs}"
        page = FakePage(goto_error=goto_error, **page_kw)
        page.out_dir = self.out_dir
        context = FakeContext(page)
        browser = FakeBrowser(context)
        chromium = FakeChromium(browser, context)
        factory = FakeSyncPlaywright(chromium)
        saved = []

        def fake_save(pg, out, tag):
            saved.append(tag)
            return ""

        r = Result()
        r.page, r.context, r.browser, r.chromium, r.saved = page, context, browser, chromium, saved
        r.code, r.raised = None, None
        pw_mod = sys.modules["playwright.sync_api"]
        argv = ["portal_read.py", KEY, "--out", str(self.out_dir), *extra_argv]
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(portal_check, "SECRET", FAKE_SECRET), \
             mock.patch.dict(portal_check.PORTALS, {KEY: (LABEL, login, ())}), \
             mock.patch.object(portal_check, "_accounts",
                               return_value={KEY: {"login_url": LOGIN_URL, "user_id": "uid"}}), \
             mock.patch.object(portal_check, "_judge_logged_in", return_value=judge), \
             mock.patch.object(portal_check, "save", fake_save), \
             mock.patch.object(pw_mod, "sync_playwright", factory), \
             mock.patch.object(sys, "argv", argv), \
             redirect_stdout(out), redirect_stderr(err):
            try:
                if via_script:
                    # `if __name__ == "__main__": sys.exit(main())` の配線まで通す
                    runpy.run_path(portal_read.__file__, run_name="__main__")
                else:
                    r.code = portal_read.main()
            except SystemExit as e:
                r.raised, r.code = "SystemExit", e.code
            except BaseException as e:  # noqa: BLE001 - 例外本文に秘密が載りうるので型名だけ残す
                r.raised = type(e).__name__
        r.out, r.err = out.getvalue(), err.getvalue()
        files = [p for p in self.out_dir.rglob("*") if p.is_file()] if self.out_dir.exists() else []
        r.files = {str(p.relative_to(self.out_dir)): p.read_text(encoding="utf-8", errors="replace")
                   for p in files}
        r.audit_text = r.files.get("_audit.jsonl")
        return r

    def assert_no_leak(self, r, where=""):
        self.assertFalse(leaked(r.out), f"標準出力に秘密が残っている {where}")
        self.assertFalse(leaked(r.err), f"標準エラーに秘密が残っている {where}")
        for name, text in r.files.items():
            self.assertFalse(leaked(text), f"保存ファイル {name} に秘密が残っている {where}")


def boom_with_secret(page, url, uid):
    raise TimeoutError(f'Call log:\n  - waiting for fill("{FAKE_SECRET}") on input#password')


class TestDetector(unittest.TestCase):
    """漏れの判定器が空振りしないこと（これが甘いとほかのテストが全部素通りになる）。"""

    def test_detects_full_half_and_windows(self):
        self.assertTrue(leaked(FAKE_SECRET))
        self.assertTrue(leaked("a" + FAKE_SECRET[:len(FAKE_SECRET) // 2] + "b"))
        self.assertTrue(leaked("a" + FAKE_SECRET[5:9] + "b"))

    def test_benign_text_is_not_flagged(self):
        self.assertFalse(leaked(ERR_PREFIX + "TimeoutError: Call log: fill(\"***REDACTED***\") on input#password"))


class TestLoginFailure(Base):
    def test_returns_nonzero_and_hides_secret_everywhere(self):
        r = self.run_main(boom_with_secret)
        self.assertIsNone(r.raised, "main() が例外を外へ出した（トレースバックに本文が載る）")
        self.assertEqual(1, r.code)
        self.assertTrue(r.err.startswith(ERR_PREFIX), "標準エラーの書式が違う")
        self.assertIn("TimeoutError", r.err)
        self.assertIn("***REDACTED***", r.err, "scrub を通った痕跡が無い")
        self.assertNotIn("Traceback", r.err)
        self.assert_no_leak(r)

    def test_error_detail_is_at_most_300_chars(self):
        r = self.run_main(boom_with_secret)
        detail = r.err[len(ERR_PREFIX):].rstrip("\n")
        self.assertLessEqual(len(detail), 300)

    def test_script_entry_exits_nonzero(self):
        r = self.run_main(boom_with_secret, via_script=True)
        self.assertEqual("SystemExit", r.raised, "スクリプトとして実行したときに exit しない")
        self.assertEqual(1, r.code)
        self.assertTrue(r.err.startswith(ERR_PREFIX))
        self.assert_no_leak(r)

    def test_cleanup_still_runs_on_failure(self):
        r = self.run_main(boom_with_secret)
        self.assertEqual(1, r.context.closed, "失敗時に context が閉じられていない")
        self.assertEqual(1, r.browser.closed, "失敗時に browser が閉じられていない")
        self.assertIsNotNone(r.audit_text, "失敗時に _audit.jsonl が保存されていない")
        self.assertEqual([], r.saved, "ログイン失敗なのにトップ画面の保存まで進んだ")
        self.assertIn("dialog", r.page.handlers)
        self.assertIn("filechooser", r.page.handlers)

    def test_login_is_called_once_with_page_url_uid(self):
        calls = []

        def login(page, url, uid):
            calls.append((page, url, uid))
            raise RuntimeError("x")

        r = self.run_main(login)
        self.assertEqual(1, r.code)
        self.assertEqual([(r.page, LOGIN_URL, "uid")], calls)

    def test_secret_straddling_300_char_cut_leaves_no_fragment(self):
        """切り詰めを scrub より先にすると、切れ目にかかった前半が平文で残る（過去の監査の実例）。"""
        head = "RuntimeError: "  # safe_login が先頭に付ける「型名: 」
        for kept in range(4, len(FAKE_SECRET)):  # 300字目の手前に秘密の先頭 kept 文字が来る配置
            with self.subTest(kept=kept):
                pad = "x" * (300 - len(head) - kept)
                message = pad + FAKE_SECRET + "t" * 400

                def login(page, url, uid, message=message):
                    raise RuntimeError(message)

                r = self.run_main(login)
                self.assertIsNone(r.raised)
                self.assertEqual(1, r.code)
                detail = r.err[len(ERR_PREFIX):].rstrip("\n")
                self.assertEqual(300, len(detail), "切り詰めの境界を通っていない（テストの配置が崩れた）")
                # 置換後の文字列が切れ目にかかるので、置換語は途中まで残りうる（kept<14）
                self.assertIn("***R", detail, "秘密の位置に置換語が入っていない")
                self.assert_no_leak(r, f"(kept={kept})")

    def test_secret_in_cause_chain_and_multiple_occurrences(self):
        def login(page, url, uid):
            try:
                raise ValueError(f"inner {FAKE_SECRET}")
            except ValueError as inner:
                raise RuntimeError(f"outer {FAKE_SECRET} / {FAKE_SECRET}") from inner

        r = self.run_main(login)
        self.assertEqual(1, r.code)
        self.assert_no_leak(r)


class TestSessionProbeFallback(Base):
    """--profile でセッション再利用の確認に失敗し、通常のログインへ落ちる経路。"""

    def test_probe_error_in_audit_is_scrubbed_before_truncation(self):
        # 200字の切れ目に秘密の途中が来る例外で page.goto が失敗する
        kept = len(FAKE_SECRET) // 2
        message = "y" * (200 - kept) + FAKE_SECRET + "t" * 400
        calls = []

        def login(page, url, uid):
            calls.append(url)

        r = self.run_main(login, ["--profile", str(self.tmp / "profile")],
                          goto_error=RuntimeError(message))
        self.assertIsNone(r.raised)
        self.assertEqual(0, r.code)
        self.assertEqual([LOGIN_URL], calls, "プローブ失敗後に通常ログインへ落ちていない")
        self.assertIn("session_probe_failed", r.audit_text)
        self.assert_no_leak(r)

    def test_probe_failure_then_login_failure_is_still_handled(self):
        r = self.run_main(boom_with_secret, ["--profile", str(self.tmp / "profile")],
                          goto_error=RuntimeError("probe failed"))
        self.assertIsNone(r.raised)
        self.assertEqual(1, r.code)
        self.assertTrue(r.err.startswith(ERR_PREFIX))
        self.assertEqual(1, r.context.closed)
        self.assert_no_leak(r)


def audit_rows(r, action):
    return [row for row in (json.loads(l) for l in r.audit_text.splitlines())
            if row.get("action") == action]


class TestHoldLoop(Base):
    """--hold ループの標準出力に出る経路。偽の秘密は例外本文に入れる。"""

    ARGS = ["--hold", "5"]

    def test_page_read_error_is_scrubbed_before_truncation(self):
        prefix = "[hold] ページを読めなくなったので終了します: "
        for kept in range(4, len(FAKE_SECRET)):  # 120字目の手前に秘密の先頭 kept 文字が来る配置
            with self.subTest(kept=kept):
                message = "z" * (120 - kept) + FAKE_SECRET + "t" * 400
                r = self.run_main(lambda page, url, uid: None, self.ARGS,
                                  wait_error=RuntimeError(message))
                self.assertIsNone(r.raised)
                self.assertEqual(0, r.code)
                lines = [l for l in r.out.splitlines() if l.startswith(prefix)]
                self.assertEqual(1, len(lines), "終了メッセージが出ていない")
                detail = lines[0][len(prefix):]
                self.assertEqual(120, len(detail), "切り詰めの境界を通っていない（配置が崩れた）")
                self.assertIn("***R", detail)
                self.assert_no_leak(r, f"(kept={kept})")

    def test_normal_page_read_error_message_unchanged(self):
        r = self.run_main(lambda page, url, uid: None, self.ARGS,
                          wait_error=RuntimeError("Target page, context or browser has been closed"))
        self.assertEqual(0, r.code)
        self.assertIn("[hold] ページを読めなくなったので終了します: "
                      "Target page, context or browser has been closed\n", r.out)


class TestSuccessUnchanged(Base):
    def test_success_returns_zero_and_runs_normal_flow(self):
        calls = []

        def login(page, url, uid):
            calls.append((page, url, uid))

        r = self.run_main(login)
        self.assertIsNone(r.raised)
        self.assertEqual(0, r.code)
        self.assertEqual([(r.page, LOGIN_URL, "uid")], calls)
        self.assertEqual(1, len(r.saved), "ログイン後のトップ画面を保存していない")
        self.assertIn(f"[{LABEL}] logged_in=True", r.out)
        self.assertIn("保存先:", r.out)
        self.assertEqual("", r.err)
        self.assertEqual(1, r.context.closed)
        self.assertEqual(1, r.browser.closed)
        rows = [json.loads(line) for line in r.audit_text.splitlines()]
        logins = [row for row in rows if row.get("action") == "login"]
        self.assertEqual(1, len(logins))
        self.assertTrue(logins[0]["logged_in"])
        self.assert_no_leak(r)

    def test_script_entry_exits_zero_on_success(self):
        r = self.run_main(lambda page, url, uid: None, via_script=True)
        self.assertEqual("SystemExit", r.raised)
        self.assertEqual(0, r.code)

    def test_not_logged_in_still_stops_with_systemexit_message(self):
        # ログインの操作は成功したが画面がログイン成立と判定されない場合は、従来どおり SystemExit
        r = self.run_main(lambda page, url, uid: None, judge=False)
        self.assertEqual("SystemExit", r.raised)
        self.assertIn("ログインできていない", str(r.code))
        self.assertEqual([], r.saved)
        self.assertEqual(1, r.context.closed)
        self.assertEqual(1, r.browser.closed)

    def test_reused_session_skips_login(self):
        calls = []
        r = self.run_main(lambda page, url, uid: calls.append(url),
                          ["--profile", str(self.tmp / "profile")])
        self.assertEqual(0, r.code)
        self.assertEqual([], calls, "既存セッションを再利用できるのにログインした")
        self.assertIn("session_reused", r.audit_text)


if __name__ == "__main__":
    unittest.main()
