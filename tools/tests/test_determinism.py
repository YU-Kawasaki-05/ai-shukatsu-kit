"""SPEC §7 (3): determinism — builds from identical data are byte-identical."""

import unittest

from .helpers import VIEW_PATHS, cleanup, make_temp_root, read_bytes, run


class TestDeterminism(unittest.TestCase):
    def test_double_build_same_root(self):
        root = make_temp_root()
        try:
            run(root, "build")
            first = {p: read_bytes(root, p) for p in VIEW_PATHS}
            run(root, "build")
            second = {p: read_bytes(root, p) for p in VIEW_PATHS}
            self.assertEqual(first, second)
        finally:
            cleanup(root)

    def test_two_independent_roots_identical(self):
        a = make_temp_root()
        b = make_temp_root()
        try:
            run(a, "build")
            run(b, "build")
            for p in VIEW_PATHS:
                self.assertEqual(
                    read_bytes(a, p), read_bytes(b, p),
                    f"{p} differs across independent roots",
                )
        finally:
            cleanup(a)
            cleanup(b)

    def test_ics_uses_crlf(self):
        root = make_temp_root()
        try:
            run(root, "build")
            raw = read_bytes(root, "notes/todos/jobhunt.ics")
            self.assertIn(b"\r\n", raw)
            self.assertTrue(raw.startswith(b"BEGIN:VCALENDAR\r\n"))
        finally:
            cleanup(root)

    def test_header_source_is_data_derived(self):
        root = make_temp_root()
        try:
            run(root, "build")
            digest = read_bytes(root, "notes/todos/digest.md").decode("utf-8")
            # latest event ts from fixtures, not wall clock
            self.assertIn("source: 2026-07-13T09:00:00+09:00", digest)
        finally:
            cleanup(root)


if __name__ == "__main__":
    unittest.main()
