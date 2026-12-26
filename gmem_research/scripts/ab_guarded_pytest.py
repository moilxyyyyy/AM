"""Run the repository tests with historical artifact trees blocked from being opened.

Used for the path-migration regression: existing tests that would parse historical
review originals fail with ``GUARD`` instead of reading them. Those cases are
reported as not run, not as passed.
"""

import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BLOCKED = tuple(
    os.path.join(ROOT, *parts)
    for parts in (
        ("private_reviews",),
        ("experiment_artifacts", "v3_pilot42"),
        ("experiment_artifacts", "v3_h_exploratory_01"),
        ("experiment_artifacts", "_migration_backup"),
    )
)


def hook(event, args):
    if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
        path = os.path.abspath(os.fsdecode(args[0]))
        if path.startswith(BLOCKED):
            raise PermissionError(f"GUARD historical artifact open blocked: {path}")


if __name__ == "__main__":
    sys.addaudithook(hook)
    import pytest

    raise SystemExit(pytest.main(sys.argv[1:]))
