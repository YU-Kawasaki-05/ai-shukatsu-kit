"""Cross-process exclusion via flock on the repo ``.jh.lock`` (SPEC §3)."""

import fcntl
from contextlib import contextmanager


@contextmanager
def file_lock(path, exclusive=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
    f = open(path, "a+")
    try:
        fcntl.flock(f.fileno(), mode)
        yield
    finally:
        fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        f.close()
