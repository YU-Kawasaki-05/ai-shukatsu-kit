"""応募者ページのログイン方式（iweb / axol / snar / e2r / タレントパレット / メール＋パスワード型）と、
共通PW・.env の扱いのテスト。

守りたいこと:
1. PORTALS は配布時は空で、自分の会社を足して使う（実在の会社のキー・URL・ID を持たない）
2. 各ログイン関数が、決まった欄にだけ uid とPWを fill し、ログインボタンだけを押す。PWを print・例外に出さない
3. `_login_email_password` が、ログインボタンを strict=True で1回だけ押す（Google・LINE ログインを誤って押さない）
4. `.env` が無くても import できるが、ログインを始める入口（require_secret）では止まる（空のPWで試さない）
5. `_password` は .env のキーを完全一致で読む（JOB_HUNT_PORTAL_PASSWORD_OTHER が先にあっても誤読しない）
6. scrub は、ログインで読んだPWが .env から消えたあとも効く。.env が不正な UTF-8 でも例外を出さない

本物の .env は読まない。portal_check.py を一時ディレクトリへコピーし、その ROOT の .env だけを読ませる
（ROOT は __file__ から決まるので、コピーすれば差し替わる）。実ブラウザ・実ネットワークには触れない。
"""

import contextlib
import importlib.util
import io
import os
import pathlib
import shutil
import tempfile
import unittest
from unittest import mock

REAL_SRC = pathlib.Path(__file__).resolve().parent.parent / "portal_check.py"
COMMON_PW = "common-pw-for-test"

_counter = 0


def load_portal_check(env_text: str | None):
    """一時ディレクトリに portal_check.py をコピーし、そこの .env だけを読ませて import する。"""
    global _counter
    _counter += 1
    root = pathlib.Path(tempfile.mkdtemp(prefix="pc_login_test_"))
    (root / "tools").mkdir()
    shutil.copy(REAL_SRC, root / "tools" / "portal_check.py")
    if env_text is not None:
        (root / ".env").write_text(env_text, encoding="utf-8")
    spec = importlib.util.spec_from_file_location(f"_pc_login_copy_{_counter}", root / "tools" / "portal_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod._test_root = root
    return mod


class _Loc:
    def __init__(self, page, selector, n):
        self.page, self.selector, self.n = page, selector, n

    def count(self):
        return self.n

    @property
    def first(self):
        return self

    def click(self, **kw):
        self.page.clicked.append((self.selector, kw))


class FakePage:
    """ログイン関数が触る面だけを持つ最小のダミー。"""

    def __init__(self, form_present=True, marker_present=False, title=""):
        self.form_present = form_present
        self.marker_present = marker_present
        self._title = title
        self.url = "https://example.test/somewhere"
        self.filled, self.clicked, self.goto_calls, self.evaluated, self.pressed = {}, [], [], [], []

    def goto(self, url, **kw):
        self.goto_calls.append(url)

    def wait_for_timeout(self, ms):
        pass

    def wait_for_selector(self, selector, **kw):
        if not self.form_present:
            raise TimeoutError(f"waiting for {selector}")

    def title(self):
        return self._title

    def fill(self, selector, value):
        self.filled[selector] = value

    def click(self, selector, **kw):
        self.clicked.append((selector, kw))

    def evaluate(self, script, *a):
        self.evaluated.append(script)

    def locator(self, selector):
        if "form.submit" in selector:
            return _Loc(self, selector, 1)
        if selector == "a.loginBtn":
            return _Loc(self, selector, 0)
        return _Loc(self, selector, 1 if self.marker_present else 0)

    @property
    def keyboard(self):
        outer = self

        class K:
            def press(self, key):
                outer.pressed.append(key)
        return K()


class Base(unittest.TestCase):
    def setUp(self):
        self.pc = load_portal_check(f"JOB_HUNT_PORTAL_PASSWORD={COMMON_PW}\n")
        self.addCleanup(shutil.rmtree, self.pc._test_root, ignore_errors=True)


class TestPortalsAreEmptyByDefault(Base):
    def test_portals_is_empty(self):
        self.assertEqual({}, self.pc.PORTALS, "配布時の PORTALS は空（自分の会社を足して使う）")


class TestPlatformLogins(Base):
    UID = "someone@example.com"
    URL = "https://example.test/alpha/mypage"

    def _run(self, fn_name, **page_kw):
        page = FakePage(**page_kw)
        getattr(self.pc, fn_name)(page, self.URL, self.UID)
        return page

    def test_iweb(self):
        page = self._run("login_iweb")
        self.assertEqual({"input[name=gksid]": self.UID, "input[name=gkspw]": COMMON_PW}, page.filled)
        self.assertEqual(["() => loginSubmit()"], page.evaluated)
        self.assertEqual([], page.clicked)

    def test_axol(self):
        page = self._run("login_axol")
        self.assertEqual({"input[name=id]": self.UID, "input[name=password]": COMMON_PW}, page.filled)
        self.assertEqual(1, len(page.clicked))
        self.assertIn("name=submit", page.clicked[0][0])

    def test_snar(self):
        page = self._run("login_snar")
        self.assertEqual({"input[name=id]": self.UID, "input[name=password]": COMMON_PW}, page.filled)
        self.assertEqual(["a[onclick*='form.submit']"], [c[0] for c in page.clicked])

    def test_snar_stops_during_maintenance(self):
        with self.assertRaises(RuntimeError):
            self._run("login_snar", title="メンテナンス中")

    def test_e2r(self):
        page = self._run("login_e2r")
        self.assertEqual({"input[name=userid]": self.UID, "input[name=password]": COMMON_PW}, page.filled)
        self.assertEqual(1, len(page.clicked))

    def test_talentp(self):
        page = self._run("login_talentp")
        self.assertEqual({"input#UserAccount": self.UID, "input#Password": COMMON_PW}, page.filled)
        self.assertEqual(["button[type=submit]"], [c[0] for c in page.clicked])

    def test_login_does_not_print_or_return_the_password(self):
        for fn_name in ("login_iweb", "login_axol", "login_snar", "login_e2r", "login_talentp"):
            with self.subTest(fn=fn_name):
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    ret = getattr(self.pc, fn_name)(FakePage(), self.URL, self.UID)
                self.assertIsNone(ret)
                self.assertFalse(COMMON_PW in out.getvalue() or COMMON_PW in err.getvalue())

    def test_failure_message_of_our_own_exceptions_has_no_password(self):
        class BoomPage(FakePage):
            def click(self, selector, **kw):
                raise RuntimeError(f"click failed on {selector}")

        with self.assertRaises(RuntimeError) as cm:
            self.pc.login_talentp(BoomPage(), self.URL, self.UID)
        self.assertFalse(COMMON_PW in str(cm.exception))


class TestServiceLogins(Base):
    """就活サービス向けの関数。欄・ボタンの selector と、PW の読み方（共通PWだけ）を固定する。"""

    UID = "someone@example.com"
    CASES = {
        "login_brcampus": ("input#email", "input#password", "ログイン"),
        "login_bizreach_campus": ("input#email", "input#password", "ログイン"),
        "login_typeshukatsu": ("input[name=_USR_MAIL]", "input[name=_USR_PASS]", "ログインする"),
        "login_offerbox": ("input[name=LOGINID]", "input[name=PASSWORD]", "ログイン"),
        "login_gaishi": ("input[type=email]", "input[type=password]", "ログインする"),
        "login_openwork": ("input#_username", "input#_password", "button#log_in"),
        "login_labbase": ("input[name=email]", "input[name=password]", "ログイン"),
    }

    def test_each_fills_uid_and_common_pw_and_clicks_once_strict(self):
        for fn_name, (email_sel, pw_sel, btn) in self.CASES.items():
            with self.subTest(fn=fn_name):
                page = FakePage()
                getattr(self.pc, fn_name)(page, "https://example.test/login", self.UID)
                self.assertEqual({email_sel: self.UID, pw_sel: COMMON_PW}, page.filled)
                self.assertEqual(1, len(page.clicked))
                selector, kw = page.clicked[0]
                self.assertTrue(kw.get("strict"))
                self.assertIn(btn, selector)

    def test_per_service_password_override_is_used(self):
        with mock.patch.object(self.pc, "_optional_password",
                               side_effect=lambda k: "svc-pw" if k.endswith("_FOR_ALPHA") else ""):
            with self.pc.portal_secret("alpha"):
                page = FakePage()
                self.pc.login_offerbox(page, "https://example.test/login", self.UID)
        self.assertEqual("svc-pw", page.filled["input[name=PASSWORD]"])

    def test_gaishi_uses_exact_span_match(self):
        page = FakePage()
        self.pc.login_gaishi(page, "https://example.test/login", self.UID)
        self.assertIn(":text-is('ログインする')", page.clicked[0][0])


class TestEmailPasswordLogin(Base):
    """専用のログイン関数を自分で書くときの土台 `_login_email_password`。"""

    UID = "someone@example.com"

    def _login(self, page, logged_in_sel=None):
        self.pc._login_email_password(page, "https://example.test/login", self.UID, "input[name=email]",
                                      "input[name=password]", "button[type=submit]:text-is('ログイン')",
                                      settle_ms=0, logged_in_sel=logged_in_sel)

    def test_fills_and_clicks_once_strict(self):
        page = FakePage()
        self._login(page)
        self.assertEqual({"input[name=email]": self.UID, "input[name=password]": COMMON_PW}, page.filled)
        self.assertEqual(1, len(page.clicked))
        selector, kw = page.clicked[0]
        self.assertTrue(kw.get("strict"), "複数該当なら押さずに例外にする（SNS ログインを押さない）")
        self.assertIn(":text-is('ログイン')", selector)

    def test_already_logged_in_page_is_not_an_error(self):
        page = FakePage(form_present=False, marker_present=True)
        self._login(page, logged_in_sel="a[href='/logout']")
        self.assertEqual({}, page.filled)
        self.assertEqual([], page.clicked)

    def test_no_form_and_no_marker_raises_without_filling(self):
        page = FakePage(form_present=False, marker_present=False)
        with self.assertRaises(RuntimeError):
            self._login(page, logged_in_sel="a[href='/logout']")
        self.assertEqual({}, page.filled)

    def test_no_form_and_no_marker_selector_raises(self):
        with self.assertRaises(RuntimeError):
            self._login(FakePage(form_present=False))


class TestSecretFromEnv(unittest.TestCase):
    def test_import_works_without_env_but_require_secret_stops(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("JOB_HUNT_PORTAL_PASSWORD", None)
            pc = load_portal_check(None)
            self.addCleanup(shutil.rmtree, pc._test_root, ignore_errors=True)
            self.assertEqual("", pc.SECRET)
            with self.assertRaises(SystemExit):
                pc.require_secret()

    def test_require_secret_passes_when_set(self):
        pc = load_portal_check(f"JOB_HUNT_PORTAL_PASSWORD={COMMON_PW}\n")
        self.addCleanup(shutil.rmtree, pc._test_root, ignore_errors=True)
        pc.require_secret()
        self.assertEqual(COMMON_PW, pc.SECRET)

    def test_key_match_is_exact_not_prefix(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("JOB_HUNT_PORTAL_PASSWORD", None)
            pc = load_portal_check("JOB_HUNT_PORTAL_PASSWORD_OTHER=other-pw\nJOB_HUNT_PORTAL_PASSWORD=" + COMMON_PW + "\n")
            self.addCleanup(shutil.rmtree, pc._test_root, ignore_errors=True)
            self.assertEqual(COMMON_PW, pc.SECRET)
            self.assertEqual("other-pw", pc._password("JOB_HUNT_PORTAL_PASSWORD_OTHER"))

    def test_only_a_longer_key_is_not_read_as_the_common_password(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("JOB_HUNT_PORTAL_PASSWORD", None)
            pc = load_portal_check("JOB_HUNT_PORTAL_PASSWORD_OTHER=other-pw\n")
            self.addCleanup(shutil.rmtree, pc._test_root, ignore_errors=True)
            self.assertEqual("", pc.SECRET)


class TestScrub(Base):
    def test_common_password_is_scrubbed(self):
        self.assertEqual("x ***REDACTED*** y", self.pc.scrub(f"x {COMMON_PW} y"))

    def test_learned_secret_is_scrubbed_even_after_env_is_gone(self):
        self.pc._LEARNED_SECRETS.add("learned-pw")
        (self.pc._test_root / ".env").unlink()
        self.assertNotIn("learned-pw", self.pc.scrub("a learned-pw b"))
        self.assertNotIn(COMMON_PW, self.pc.scrub(f"a {COMMON_PW} b"))

    def test_invalid_utf8_env_does_not_break_scrub(self):
        (self.pc._test_root / ".env").write_bytes(b"JOB_HUNT_PORTAL_PASSWORD_FOR_X=\xff\xfe\n")
        self.assertEqual("x ***REDACTED*** y", self.pc.scrub(f"x {COMMON_PW} y"))

    def test_overlapping_passwords_leave_no_fragment(self):
        pc = load_portal_check("JOB_HUNT_PORTAL_PASSWORD=abc\n")
        self.addCleanup(shutil.rmtree, pc._test_root, ignore_errors=True)
        pc._LEARNED_SECRETS.add("abcdef")
        self.assertEqual("***REDACTED***", pc.scrub("abcdef"))


if __name__ == "__main__":
    unittest.main()
