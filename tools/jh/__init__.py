"""jh — job-hunt OS v2 CLI kernel.

Write model = ``data/`` (YAML/JSONL, git-mergeable source of truth).
Read model  = ``build/index.sqlite`` (disposable, rebuilt deterministically).

Entry points: ``python3 -m tools.jh <cmd>`` and ``bin/jh``.
"""

SCHEMA_VERSION = "2.0"
