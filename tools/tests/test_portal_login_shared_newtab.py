"""`tools/portal_login_shared.py` の `--new-tab` 分岐の回帰テスト。

実ブラウザ・実CDP接続には触れず、
`sync_playwright()` と `tools.portal_check` の該当関数をフェイクに差し替えて
`main()` を実プロセスなしで走らせ、`context.pages` の扱いだけを検証する。

## 守りたい分岐（`tools/portal_login_shared.py` の該当箇所）
    host = urllib.parse.urlparse(url).netloc
    page = None if args.new_tab else next(
        (p for p in context.pages if urllib.parse.urlparse(p.url).netloc == host), None)
    if page is None:
        page = context.new_page()

- `--new-tab` を付けたとき: 既存の同ホストのタブがあっても無視し、必ず `context.new_page()` で
  新規ページを作る。
- 付けないとき: 既存の同ホストのタブがあればそれを再利用し、`context.new_page()` を呼ばない。

本体コードは変更していない（切り出しは不要だった。`main()` の局所importを
`unittest.mock.patch` で差し替えるだけで、分岐そのものを実行させて検証できる）。
"""

import io
import sys
import types
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest import mock

from tools import portal_login_shared
from tools import portal_check


class FakePage:
    """main() がログイン後に触る面（set_default_timeout/bring_to_front/title）だけを持つ。"""

    def __init__(self, url):
        self.url = url
        self.default_timeout = None
        self.brought_to_front = False

    def set_default_timeout(self, ms):
        self.default_timeout = ms

    def bring_to_front(self):
        self.brought_to_front = True

    def title(self):
        return "fake title"


class FakeContext:
    def __init__(self, pages):
        self.pages = list(pages)
        self.new_page_calls = 0

    def new_page(self):
        self.new_page_calls += 1
        page = FakePage("about:blank")
        self.pages.append(page)
        return page


class FakeBrowser:
    def __init__(self, contexts):
        self.contexts = contexts


class FakeChromium:
    def __init__(self, browser):
        self._browser = browser

    def connect_over_cdp(self, endpoint, **kw):
        return self._browser


class FakePlaywrightCM:
    """`with sync_playwright() as pw:` の pw に相当。"""

    def __init__(self, browser):
        self.chromium = FakeChromium(browser)


class FakeSyncPlaywrightFactory:
    """`sync_playwright()` 呼び出し自体（コンテキストマネージャを返す）。"""

    def __init__(self, browser):
        self._browser = browser

    def __call__(self):
        return self

    def __enter__(self):
        return FakePlaywrightCM(self._browser)

    def __exit__(self, *exc):
        return False


LOGIN_URL = "https://mypage.example.test/Auth/Login/alpha"
HOST = "mypage.example.test"
FAKE_KEY = "_test_new_tab_portal"


class TestNewTabFlag(unittest.TestCase):
    def setUp(self):
        self.login_calls = []

        def fake_login(page, url, uid):
            self.login_calls.append(page)

        # main() は関数内で `from tools.portal_check import PORTALS, _accounts,
        # _judge_logged_in, scrub` を毎回実行するので、呼び出し前に
        # tools.portal_check 側の属性を差し替えておけば main() から見える。
        self._portals_patch = mock.patch.dict(
            portal_check.PORTALS,
            {FAKE_KEY: ("テスト用ポータル", fake_login, ())},
        )
        self._portals_patch.start()

        self._accounts_patch = mock.patch.object(
            portal_check, "_accounts",
            return_value={FAKE_KEY: {"login_url": LOGIN_URL, "user_id": "u"}},
        )
        self._accounts_patch.start()

        self._judge_patch = mock.patch.object(
            portal_check, "_judge_logged_in", return_value=True)
        self._judge_patch.start()

        # playwright.sync_api.sync_playwright を実プロセスなしのフェイクに差し替える。
        self._playwright_module = sys.modules.get("playwright.sync_api")
        assert self._playwright_module is not None, "playwright.sync_api が import 済みでない"

    def tearDown(self):
        self._portals_patch.stop()
        self._accounts_patch.stop()
        self._judge_patch.stop()

    def _run_main(self, existing_pages, extra_argv):
        context = FakeContext(existing_pages)
        browser = FakeBrowser(contexts=[context])
        factory = FakeSyncPlaywrightFactory(browser)
        argv = ["portal_login_shared.py", FAKE_KEY] + extra_argv
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(self._playwright_module, "sync_playwright", factory), \
             mock.patch.object(sys, "argv", argv), \
             redirect_stdout(out), redirect_stderr(err):
            code = portal_login_shared.main()
        return code, context, out.getvalue(), err.getvalue()

    def test_reuses_existing_tab_when_new_tab_not_given(self):
        existing = FakePage(LOGIN_URL)
        other_host = FakePage("https://unrelated.example.com/x")
        code, context, out, err = self._run_main([other_host, existing], [])

        self.assertEqual(0, code, err)
        self.assertEqual(0, context.new_page_calls, "既存タブがあるのに新規ページを作った")
        self.assertEqual(2, len(context.pages), "タブ数が変わってはいけない")
        self.assertEqual([existing], self.login_calls, "同ホストの既存タブでログインしていない")

    def test_creates_new_tab_when_new_tab_given_even_if_existing_matches(self):
        existing = FakePage(LOGIN_URL)
        code, context, out, err = self._run_main([existing], ["--new-tab"])

        self.assertEqual(0, code, err)
        self.assertEqual(1, context.new_page_calls, "--new-tab なのに新規ページを作っていない")
        self.assertEqual(2, len(context.pages))
        self.assertEqual(1, len(self.login_calls))
        self.assertIsNot(existing, self.login_calls[0],
                          "--new-tab なのに既存タブを再利用した")

    def test_creates_new_tab_when_no_existing_match_regardless_of_flag(self):
        unrelated = FakePage("https://unrelated.example.com/x")
        code, context, out, err = self._run_main([unrelated], [])

        self.assertEqual(0, code, err)
        self.assertEqual(1, context.new_page_calls)
        self.assertEqual(2, len(context.pages))


if __name__ == "__main__":
    unittest.main()
