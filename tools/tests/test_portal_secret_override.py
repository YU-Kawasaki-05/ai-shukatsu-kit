"""`portal_check.portal_secret` のテスト（会社ごとのPWの差し替え）。.env は読まずに差し替える。"""

import ast
import pathlib
import unittest
from unittest import mock

from tools import portal_check as pc

# import した時点の共通PW。setUp で取り直すと、復元が壊れたときに漏れた値を「共通」と思い込む
COMMON = pc.SECRET
TOOLS = pathlib.Path(pc.__file__).resolve().parent


class PortalSecret(unittest.TestCase):
    def setUp(self):
        self.common = COMMON
        pc._LEARNED_SECRETS.discard("alpha-only-pw")

    def tearDown(self):
        self.assertEqual(pc.SECRET, COMMON, "portal_secret が共通PWに戻していない")
        pc.SECRET = COMMON

    def _env(self, mapping):
        return mock.patch.object(pc, "_optional_password", side_effect=lambda k: mapping.get(k, ""))

    def test_override_is_used_only_inside(self):
        with self._env({"JOB_HUNT_PORTAL_PASSWORD_FOR_ALPHA": "alpha-only-pw"}):
            with pc.portal_secret("alpha"):
                self.assertEqual(pc.SECRET, "alpha-only-pw")
        self.assertEqual(pc.SECRET, self.common)

    def test_no_override_keeps_common(self):
        with self._env({}):
            with pc.portal_secret("beta"):
                self.assertEqual(pc.SECRET, self.common)
        self.assertEqual(pc.SECRET, self.common)

    def test_restored_after_exception(self):
        with self._env({"JOB_HUNT_PORTAL_PASSWORD_FOR_ALPHA": "alpha-only-pw"}):
            with self.assertRaises(RuntimeError):
                with pc.portal_secret("alpha"):
                    raise RuntimeError("login failed")
        self.assertEqual(pc.SECRET, self.common)

    def test_override_is_scrubbed_even_after_exit(self):
        with self._env({"JOB_HUNT_PORTAL_PASSWORD_FOR_ALPHA": "alpha-only-pw"}):
            with pc.portal_secret("alpha"):
                pass
        with self._env({}):
            self.assertNotIn("alpha-only-pw", pc.scrub("error: fill alpha-only-pw failed"))

    def test_key_is_uppercased_exactly(self):
        seen = []
        with mock.patch.object(pc, "_optional_password", side_effect=lambda k: seen.append(k) or ""):
            with pc.portal_secret("alpha_group"):
                pass
        self.assertIn("JOB_HUNT_PORTAL_PASSWORD_FOR_ALPHA_GROUP", seen)

    def test_login_functions_read_overridden_value(self):
        filled = {}
        page = mock.Mock()
        page.fill.side_effect = lambda sel, val: filled.__setitem__(sel, val)
        page.locator.return_value.count.return_value = 0
        with self._env({"JOB_HUNT_PORTAL_PASSWORD_FOR_ALPHA": "alpha-only-pw"}):
            with pc.portal_secret("alpha"):
                pc._login_email_password(page, "https://example.test", "uid", "#id", "#pw", "#go", settle_ms=0)
        self.assertEqual(filled["#pw"], "alpha-only-pw")


    def test_common_stays_scrubbed_while_overridden(self):
        with self._env({"JOB_HUNT_PORTAL_PASSWORD_FOR_ALPHA": "alpha-only-pw"}):
            with pc.portal_secret("alpha"):
                self.assertNotIn(COMMON, pc.scrub(f"x {COMMON} y"))


def _wrapped_by_portal_secret(path: pathlib.Path, callee: str) -> list[bool]:
    """path の中で callee(...) を呼んでいる所ごとに、with portal_secret(...) の内側かを返す。"""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == callee:
            cur, inside = node, False
            while cur in parents:
                cur = parents[cur]
                if isinstance(cur, ast.With) and any(
                        isinstance(i.context_expr, ast.Call) and getattr(i.context_expr.func, "id", "") == "portal_secret"
                        for i in cur.items):
                    inside = True
                    break
            out.append(inside)
    return out


class Wiring(unittest.TestCase):
    """3つのログイン経路が portal_secret の内側でログインしているか。"""

    def test_portal_check_main_login(self):
        found = _wrapped_by_portal_secret(TOOLS / "portal_check.py", "login")
        self.assertTrue(found, "portal_check.py に login(...) の呼び出しが無い")
        self.assertTrue(all(found))

    def test_portal_login_shared(self):
        found = _wrapped_by_portal_secret(TOOLS / "portal_login_shared.py", "safe_login")
        self.assertTrue(found)
        self.assertTrue(all(found))

    def test_portal_read(self):
        found = _wrapped_by_portal_secret(TOOLS / "portal_read.py", "safe_login")
        self.assertTrue(found)
        self.assertTrue(all(found))


if __name__ == "__main__":
    unittest.main()
