"""Shared test helpers.

Temp roots live under ``<repo>/build/.jhtest/`` (gitignored) so tests never
write outside the worktree. Each temp root gets ``JH_ROOT`` pointed at it and
is driven through the real CLI ``main`` in-process.
"""

import contextlib
import io
import os
import shutil
import tempfile
from pathlib import Path

from tools.jh.cli import main

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parents[1]
FIXTURES = TESTS_DIR / "fixtures"
GOLDEN = TESTS_DIR / "golden"
VIEW_PATHS = [
    "tracker.md",
    "notes/todos/today.html",
    "notes/todos/priorities.html",
    "notes/todos/digest.md",
    "notes/todos/jobhunt.ics",
    "notes/todos/coverage.md",
]

_TMP_BASE = REPO_ROOT / "build" / ".jhtest"


def make_temp_root(with_fixtures=True):
    _TMP_BASE.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(dir=str(_TMP_BASE)))
    if with_fixtures:
        for item in FIXTURES.iterdir():
            dest = root / item.name
            if item.is_dir():
                shutil.copytree(item, dest)
            else:
                shutil.copy2(item, dest)
    return root


def cleanup(root):
    shutil.rmtree(root, ignore_errors=True)


def run(root, *argv):
    """Invoke the CLI in-process. Returns (exit_code, stdout, stderr)."""
    old = os.environ.get("JH_ROOT")
    os.environ["JH_ROOT"] = str(root)
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(argv))
    finally:
        if old is None:
            os.environ.pop("JH_ROOT", None)
        else:
            os.environ["JH_ROOT"] = old
    return code, out.getvalue(), err.getvalue()


def write_company(root, cid, yaml_text):
    path = root / "data" / "companies" / f"{cid}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml_text, encoding="utf-8")


def read_bytes(root, rel):
    return (root / rel).read_bytes()
