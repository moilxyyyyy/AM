"""Score model text against MemOps gold for consolidation and editing.

A sample that does not parse as JSON is scored as an empty prediction, so the
means include failures. json_ok_rate and schema_ok_rate are reported separately.
"""

from __future__ import annotations

from typing import Any

from evaluation.baselines import apply_predicted_edit
from evaluation.metrics import consolidation_metrics, edit_metrics, mean_metrics
from memory.validator import validate_output
from models.writers import extract_json


WRITING_TASKS = ("CONSOLIDATE", "EDIT", "ABSTRACT")


def _as_dicts(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def score_generation(sample: dict[str, Any], text: str) -> dict[str, Any]:
    task = sample["task"]
    record: dict[str, Any] = {
        "sample_id": sample["sample_id"],
        "task": task,
        "json_ok": False,
        "schema_ok": False,
        "schema_errors": [],
        "truncated": False,
        "text": text,
    }
    payload: dict[str, Any] | None = None
    try:
        parsed = extract_json(text)
        if isinstance(parsed, dict):
            payload = parsed
            record["json_ok"] = True
        else:
            record["schema_errors"] = ["top-level JSON value is not an object"]
    except (ValueError, TypeError) as exc:
        record["schema_errors"] = [str(exc)]

    if task in {"CONSOLIDATE", "ABSTRACT"}:
        known_ids = {event["event_id"] for event in sample["events"]}
        memories = _as_dicts((payload or {}).get("memories"))
        if payload is not None:
            errors = validate_output({"memories": memories}, known_ids)
            record["schema_errors"] = errors
            record["schema_ok"] = not errors
        record["metrics"] = consolidation_metrics(
            memories, sample["gold_memories"], len(sample["events"])
        )
        return record

    if task == "EDIT":
        known_ids = {event["event_id"] for event in sample["new_events"]}
        known_memories = {memory["memory_id"] for memory in sample["old_memories"]}
        operations = _as_dicts((payload or {}).get("operations"))
        if payload is not None:
            errors = validate_output({"operations": operations}, known_ids, known_memories)
            record["schema_errors"] = errors
            record["schema_ok"] = not errors
        try:
            state = apply_predicted_edit(sample, operations)
        except (KeyError, TypeError, ValueError):
            state = list(sample["old_memories"])
        record["metrics"] = edit_metrics(
            sample["old_memories"],
            operations,
            sample["gold_operations"],
            state,
            sample["gold_memories"],
            known_ids,
        )
        return record

    raise KeyError(task)


def summarize(rows: list[dict[str, Any]], meta: dict[str, Any]) -> dict[str, Any]:
    by_task: dict[str, Any] = {}
    for task in WRITING_TASKS:
        group = [row for row in rows if row["task"] == task]
        if not group:
            continue
        metric_rows = [row["metrics"] for row in group]
        by_task[task] = {
            "n": len(group),
            "json_ok_rate": sum(row["json_ok"] for row in group) / len(group),
            "schema_ok_rate": sum(row["schema_ok"] for row in group) / len(group),
            "truncated_rate": sum(bool(row.get("truncated")) for row in group) / len(group),
            **mean_metrics(metric_rows),
        }
    return {**meta, "n": len(rows), "by_task": by_task}
