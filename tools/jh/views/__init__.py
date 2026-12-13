"""Pluggable view generators (SPEC §4).

Each generator is ``fn(ctx: BuildContext) -> dict[str, str]`` mapping a
root-relative POSIX path to its full file content. ``GENERATORS`` is the
ordered registry consumed by :func:`tools.jh.build.generate_views`.

Every generator (digest, jobhunt.ics, tracker.md, today.html, priorities.html,
coverage.md) is registered here, so the full view set backs the
build and audit rule R10.
"""

from . import coverage, digest, ics, priorities, today, tracker

GENERATORS = [
    digest.generate,
    ics.generate,
    tracker.generate,
    today.generate,
    priorities.generate,
    coverage.generate,
]
