"""Source pins, LFS pointer rejection, and AlpsBench row checks."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

PINNED = {
    "AlpsBench": "9930dc7c86aefc17b6833838b87453368807789c",
    "MultiWOZ2.4": "6807c1d85f547fcaae10494d26991d2d37c90a63",
    "dllm": "ca176752fbceec49c6b4777a2c18ae88e4eb10ed",
    "Dream": "31f94a60d187e3fd481fee3bbc2c732eb94a879c",
}

FORBIDDEN_PATH_PARTS = ("hidden", "private_gold")
LFS_PREFIX = "version https://git-lfs.github.com/spec/v1"


class SourceError(RuntimeError):
    pass


class SchemaError(ValueError):
    pass


def assert_sha(actual: str, expected: str) -> None:
    if actual != expected:
        raise SourceError(f"sha mismatch: got {actual} expected {expected}")


def is_lfs_pointer(path: Path) -> bool:
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")[:180]
    except OSError as exc:
        raise SourceError(str(exc)) from exc
    return text.startswith(LFS_PREFIX)


def require_materialized(path: Path) -> None:
    if is_lfs_pointer(path):
        raise SourceError(f"LFS pointer was not materialized: {path}")


def assert_public_path(path: Path) -> None:
    parts = {part.lower() for part in path.parts}
    if parts & set(FORBIDDEN_PATH_PARTS):
        raise SourceError(f"refusing hidden or private gold path: {path}")


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _require(row: dict, *keys: str) -> None:
    missing = [key for key in keys if key not in row]
    if missing:
        raise SchemaError(f"missing columns: {','.join(missing)}")


def validate_alps_row(row: dict) -> dict:
    _require(row, "split", "task", "benchmark_id", "input", "gold")
    if not isinstance(row["input"], dict) or not isinstance(row["gold"], dict):
        raise SchemaError("input and gold must be objects")
    task = row["task"]
    if task == "T1":
        _require(row["input"], "dialogue")
        _require(row["gold"], "memory_items")
        if not isinstance(row["gold"]["memory_items"], list):
            raise SchemaError("gold.memory_items must be a list")
    elif task == "T2":
        _require(row["input"], "memory", "old_dialogue", "new_dialogue")
        if "answer" not in row["gold"]:
            raise SchemaError("T2 missing gold.answer")
        if not isinstance(row["input"]["memory"], list):
            raise SchemaError("T2 input.memory must be a list of objects")
    else:
        raise SchemaError(f"unknown task {task}")
    if row["benchmark_id"] in ("", None):
        raise SchemaError("empty benchmark_id")
    return row


def validate_alps_rows(rows: list[dict]) -> list[dict]:
    """Empty collections are legal. Duplicate joint keys are not.

    The same benchmark_id may appear once in each task. A repeated
    (split, task, benchmark_id) is an error.
    """
    if not rows:
        return []
    seen = set()
    for row in rows:
        validate_alps_row(row)
        key = (row["split"], row["task"], row["benchmark_id"])
        if key in seen:
            raise SchemaError(f"duplicate id: {key}")
        seen.add(key)
    return rows


def dumps_public(row: dict) -> str:
    return json.dumps(
        {key: value for key, value in row.items() if key != "gold"},
        ensure_ascii=False,
        sort_keys=True,
        default=str,
    )
