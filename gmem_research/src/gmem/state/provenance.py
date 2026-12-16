"""Fields a writer is allowed to see."""

from __future__ import annotations

import hashlib
import json

from gmem.types import HIDDEN_WRITER_FIELDS


class ProvenanceError(RuntimeError):
    pass


def writer_view(row: dict) -> dict:
    """Whitelist the model-visible payload.

    Gold, answers, question text, ids, and hidden evidence never pass through.
    """
    if not isinstance(row, dict):
        raise ProvenanceError("row must be an object")
    source = row.get("input", row)
    if not isinstance(source, dict):
        raise ProvenanceError("input must be an object")
    view = {}
    for key, value in source.items():
        if key in HIDDEN_WRITER_FIELDS or key.startswith("_"):
            continue
        view[key] = value
    return view


def assert_writer_clean(view: dict, sentinels: list[str]) -> None:
    blob = json.dumps(view, ensure_ascii=False, sort_keys=True)
    for sentinel in sentinels:
        if sentinel in blob:
            raise ProvenanceError(f"sentinel visible to writer: {sentinel}")


def write_hash(row: dict) -> str:
    view = writer_view(row)
    view.pop("question", None)
    view.pop("has_answer", None)
    payload = json.dumps(view, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def assert_trainable(rows: list[dict]) -> None:
    for row in rows:
        if row.get("provenance") == "fixture":
            raise ProvenanceError("fixture rows cannot enter training or reports")
