"""Plot hooks. Charts are built only from locked row files, never from a dry-run."""

from __future__ import annotations


def require_rows(rows: list[dict]) -> list[dict]:
    if any(row.get("dry_run") for row in rows):
        raise RuntimeError("dry-run output cannot be plotted as a result")
    return rows
