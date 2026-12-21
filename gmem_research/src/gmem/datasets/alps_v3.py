"""AlpsBench loader for protocol gmem-3.0.

Input-only reads never open reference files. Gold projection reads only
value, label, and time_scope. The frozen split lock supplies placement.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from gmem.datasets.sources import SchemaError, SourceError, is_lfs_pointer
from gmem.state.schema_v3 import SchemaDrift, project_raw_item, uid_for

TASK_DIR = {"T1": "task1", "T2": "task2", "task1": "task1", "task2": "task2"}
TASK_NAME = {"task1": "T1", "task2": "T2", "T1": "T1", "T2": "T2"}


def _read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        raise SourceError(f"missing file: {path}")
    if is_lfs_pointer(path):
        raise SourceError(f"LFS pointer was not materialized: {path}")
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row, dict):
                raise SchemaError(f"{path}:{line_no} is not an object")
            rows.append(row)
    return rows


def track_dir(vendor: Path, split: str, task: str) -> Path:
    return Path(vendor) / "alps-v4" / "benchmark_data" / split / TASK_DIR[task]


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_split_lock(path: Path) -> list[dict]:
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not rows:
        raise SchemaError("split lock must be a non-empty list")
    seen = set()
    for row in rows:
        key = (row["split"], row["task"], row["benchmark_id"])
        if key in seen:
            raise SchemaError(f"duplicate split key {key}")
        seen.add(key)
        if row.get("group_id") in (None, "") or row.get("placement") in (None, ""):
            raise SchemaError(f"split row missing group or placement: {key}")
    return rows


def _turns(raw_turns, prefix: str) -> list[dict]:
    if not isinstance(raw_turns, list):
        raise SchemaError(f"{prefix} dialogue is not a list")
    turns = []
    for index, turn in enumerate(raw_turns):
        if not isinstance(turn, dict) or "role" not in turn or "text" not in turn:
            raise SchemaError(f"{prefix} turn {index} missing role or text")
        if not isinstance(turn["role"], str) or not isinstance(turn["text"], str):
            raise SchemaError(f"{prefix} turn {index} role/text is not text")
        turns.append(
            {
                "ref": f"{prefix}:{index:06d}",
                "role": turn["role"],
                "text": turn["text"],
                "source_turn_id": turn.get("turn_id", turn.get("utterance_index", turn.get("index"))),
                "begin": 0,
                "end": len(turn["text"]),
            }
        )
    return turns


def _index_inputs(vendor: Path, split: str, task: str) -> tuple[list[dict], dict]:
    rows = _read_jsonl(track_dir(vendor, split, task) / "model_input.jsonl")
    indexed = {}
    for row in rows:
        benchmark_id = row.get("benchmark_id")
        if not benchmark_id:
            raise SchemaError("input row missing benchmark_id")
        key = str(benchmark_id)
        if key in indexed:
            raise SchemaError(f"duplicate input id {split}|{task}|{key}")
        indexed[key] = row
    return rows, indexed


def load_inputs(vendor: Path, split: str, task: str, lock_rows: list[dict]) -> list[dict]:
    """Load model inputs only. Reference files are not opened."""
    task = TASK_NAME[task]
    ordered, indexed = _index_inputs(vendor, split, task)
    wanted = [row for row in lock_rows if row["split"] == split and row["task"] == task]
    if len(wanted) != len(ordered):
        raise SchemaError(f"{split} {task} lock count {len(wanted)} != input count {len(ordered)}")
    by_id = {row["benchmark_id"]: row for row in wanted}
    loaded = []
    for raw in ordered:
        benchmark_id = str(raw["benchmark_id"])
        lock = by_id.get(benchmark_id)
        if lock is None:
            raise SchemaError(f"input id not in split lock: {benchmark_id}")
        payload = raw.get("input")
        if not isinstance(payload, dict):
            raise SchemaError("input payload is not an object")
        uid = uid_for(split, task, benchmark_id)
        if task == "T1":
            dialogue = _turns(payload.get("dialogue"), "D")
            old_items = []
            old_dialogue = []
            new_dialogue = []
        else:
            memory = payload.get("memory")
            if not isinstance(memory, list):
                raise SchemaError("T2 input.memory is not a list")
            old_items = []
            flags = []
            for item in memory:
                wire, flag = project_raw_item(item)
                old_items.append(wire)
                flags.append(flag)
            dialogue = []
            old_dialogue = _turns(payload.get("old_dialogue"), "H")
            new_dialogue = _turns(payload.get("new_dialogue"), "N")
        record = {
            "uid": uid,
            "group_key": lock["group_id"],
            "split": split,
            "task": task,
            "placement": lock["placement"],
            "benchmark_id": benchmark_id,
            "session_id": raw.get("session_id") or "",
            "canonical_id": raw.get("canonical_id") or "",
            "old_items": old_items,
            "dialogue": dialogue,
            "old_dialogue": old_dialogue,
            "new_dialogue": new_dialogue,
        }
        if task == "T2":
            record["old_flags"] = flags
        loaded.append(record)
    return loaded


def load_gold(vendor: Path, split: str, task: str, inputs: list[dict]) -> dict[str, dict]:
    """Scorer-only gold. Validation callers must not use this function."""
    if split == "validation":
        raise SchemaError("validation references stay sealed")
    task = TASK_NAME[task]
    rows = _read_jsonl(track_dir(vendor, split, task) / "reference_output.jsonl")
    indexed = {}
    for row in rows:
        benchmark_id = row.get("benchmark_id")
        if not benchmark_id:
            raise SchemaError("reference row missing benchmark_id")
        key = str(benchmark_id)
        if key in indexed:
            raise SchemaError(f"duplicate reference id {split}|{task}|{key}")
        indexed[key] = row
    gold = {}
    for source in inputs:
        raw = indexed.get(source["benchmark_id"])
        if raw is None:
            raise SchemaError(f"missing reference for {source['benchmark_id']}")
        payload = raw.get("gold")
        if not isinstance(payload, dict):
            raise SchemaError("reference gold is not an object")
        if task == "T1":
            raw_items = payload.get("memory_items")
            if not isinstance(raw_items, list):
                raise SchemaError("T1 gold.memory_items is not a list")
        else:
            raw_items = payload.get("answer")
            if not isinstance(raw_items, list):
                raise SchemaError("T2 gold.answer is not a list")
        items = []
        flags = []
        raw_items_kept = []
        for item in raw_items:
            wire, flag = project_raw_item(item)
            items.append(wire)
            flags.append(flag)
            raw_items_kept.append(item)
        gold[source["uid"]] = {
            "uid": source["uid"],
            "items": items,
            "flags": flags,
            "raw_items": raw_items_kept,
        }
    if len(indexed) != len(inputs):
        raise SchemaError(f"{split} {task} reference count {len(indexed)} != input count {len(inputs)}")
    return gold


def public_dialogue(turns: list[dict]) -> list[list[str]]:
    return [[turn["role"], turn["text"]] for turn in turns]
