"""AlpsBench v4 public rows.

T1 keeps ``input.dialogue`` and ignores the duplicate ``sessions`` view.
T2 keeps memory and the two dialogues, and drops query, record_id, and metadata.
Missing attitude, time, and emotion fields become null. Label, value, and type
must already be present. Validation gold is not returned by the input loader.
"""

from __future__ import annotations

import json
from pathlib import Path

from gmem.datasets.sources import SchemaError, SourceError, is_lfs_pointer
from gmem.types import CANON_FIELDS

OPTIONAL_FIELDS = ("preference_attitude", "time_scope", "emotion")
REQUIRED_FIELDS = ("label", "value", "type")
TASK_NAMES = {"task1": "T1", "task2": "T2", "T1": "T1", "T2": "T2"}


def complete_item(item: dict) -> dict:
    if not isinstance(item, dict):
        raise SchemaError(f"memory item is not an object: {type(item).__name__}")
    missing = [field for field in REQUIRED_FIELDS if field not in item]
    if missing:
        raise SchemaError("missing required memory fields: " + ",".join(missing))
    completed = dict(item)
    for field in OPTIONAL_FIELDS:
        completed.setdefault(field, None)
    extra = [field for field in CANON_FIELDS if field not in completed]
    if extra:
        raise SchemaError("missing canonical fields: " + ",".join(extra))
    return completed


def _read_jsonl(path: Path) -> list[dict]:
    if is_lfs_pointer(path):
        raise SourceError(f"LFS pointer was not materialized: {path}")
    rows = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise SchemaError(f"{path}:{line_number} is not JSON") from exc
        if not isinstance(row, dict):
            raise SchemaError(f"{path}:{line_number} is not an object")
        rows.append(row)
    return rows


def _track_dir(vendor: Path, split: str, task: str) -> Path:
    name = {"T1": "task1", "T2": "task2"}.get(task, task)
    return vendor / "alps-v4" / "benchmark_data" / split / name


def load_inputs(vendor: Path, split: str, task: str) -> list[dict]:
    path = _track_dir(vendor, split, task) / "model_input.jsonl"
    return _read_jsonl(path)


def load_joined(vendor: Path, split: str, task: str) -> list[dict]:
    """Join input and reference rows. Used for dev and examples, not for validation selection."""
    track = _track_dir(vendor, split, task)
    inputs = _read_jsonl(track / "model_input.jsonl")
    references = _read_jsonl(track / "reference_output.jsonl")
    if len(inputs) != len(references):
        raise SchemaError(f"{split} {task} input/reference length mismatch")
    joined = []
    for index, (inp, ref) in enumerate(zip(inputs, references)):
        if inp.get("benchmark_id") != ref.get("benchmark_id"):
            raise SchemaError(f"{split} {task} id mismatch at row {index}")
        task_name = TASK_NAMES.get(inp.get("task"))
        if task_name != TASK_NAMES.get(task):
            raise SchemaError(f"unexpected task label {inp.get('task')}")
        gold = ref.get("gold")
        if not isinstance(gold, dict):
            raise SchemaError("reference gold is not an object")
        if task_name == "T1":
            raw_items = gold.get("memory_items")
            if not isinstance(raw_items, list):
                raise SchemaError("T1 gold.memory_items is not a list")
            memory = []
            target = [complete_item(item) for item in raw_items]
        else:
            raw_answer = gold.get("answer")
            if not isinstance(raw_answer, list):
                raise SchemaError("T2 gold.answer is not a list")
            raw_memory = inp.get("input", {}).get("memory")
            if not isinstance(raw_memory, list):
                raise SchemaError("T2 input.memory is not a list")
            memory = [complete_item(item) for item in raw_memory]
            target = [complete_item(item) for item in raw_answer]
        payload = inp.get("input")
        if not isinstance(payload, dict):
            raise SchemaError("input payload is not an object")
        joined.append(
            {
                "split": split,
                "task": task_name,
                "benchmark_id": inp["benchmark_id"],
                "session_id": inp.get("session_id") or "",
                "canonical_id": inp.get("canonical_id") or "",
                "input": payload,
                "memory": memory,
                "target": target,
                "provenance": "alps-v4",
            }
        )
    return joined


def reference_ids(vendor: Path, split: str, task: str) -> list[str]:
    """Read validation ids. Gold objects are not returned."""
    rows = _read_jsonl(_track_dir(vendor, split, task) / "reference_output.jsonl")
    ids = []
    for row in rows:
        benchmark_id = row.get("benchmark_id")
        if not benchmark_id:
            raise SchemaError("reference row missing benchmark_id")
        ids.append(str(benchmark_id))
    return ids


def writer_payload(row: dict) -> dict:
    payload = row["input"]
    if row["task"] == "T1":
        dialogue = payload.get("dialogue")
        if not isinstance(dialogue, list):
            raise SchemaError("T1 dialogue is not a list")
        return {"dialogue": dialogue}
    return {
        "memory": row["memory"],
        "old_dialogue": payload.get("old_dialogue") or [],
        "new_dialogue": payload.get("new_dialogue") or [],
    }
