"""Repository root discovery and path layout (SPEC §1).

Root is found by walking up for ``.git`` (works for both a real repo and a
worktree, where ``.git`` is a file). ``JH_ROOT`` overrides discovery — used by
tests and reproducible builds; it does not change the on-disk layout.
"""

import os
from pathlib import Path

from .errors import JhError


def find_root(start=None):
    env = os.environ.get("JH_ROOT")
    if env:
        p = Path(env).expanduser().resolve()
        if not p.exists():
            raise JhError(f"JH_ROOT does not exist: {p}")
        return p
    p = Path(start or os.getcwd()).resolve()
    for cand in [p, *p.parents]:
        if (cand / ".git").exists():
            return cand
    raise JhError("repository root not found (no .git above cwd; set JH_ROOT)")


class Repo:
    """Path layout rooted at the repository root."""

    def __init__(self, root):
        self.root = Path(root).resolve()

    # -- write model (source of truth) --
    @property
    def data_dir(self):
        return self.root / "data"

    @property
    def companies_dir(self):
        return self.data_dir / "companies"

    @property
    def tasks_file(self):
        return self.data_dir / "tasks.yaml"

    @property
    def events_dir(self):
        return self.data_dir / "events"

    @property
    def config_file(self):
        return self.data_dir / "config.yaml"

    @property
    def morning_dir(self):
        return self.root / "notes" / "todos" / "morning"

    @property
    def cards_dir(self):
        return self.root / "notes" / "todos" / "承認待ち"

    @property
    def story_bank_file(self):
        return self.root / "assets" / "story-bank.yaml"

    # -- read model (disposable) --
    @property
    def build_dir(self):
        return self.root / "build"

    @property
    def index_db(self):
        return self.build_dir / "index.sqlite"

    @property
    def lock_file(self):
        return self.root / ".jh.lock"

    def company_file(self, cid):
        return self.companies_dir / f"{cid}.yaml"

    def events_file(self, year_month):
        return self.events_dir / f"{year_month}.jsonl"

    def rel(self, path):
        """Path relative to root as a POSIX string (for view output keys)."""
        return Path(path).as_posix()

    def resolve(self, rel_path):
        return self.root / rel_path
