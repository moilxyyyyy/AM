"""Score model text against MemOps gold for consolidation and editing.

A sample that does not parse as JSON is scored as an empty prediction, so the
means include failures. json_ok_rate and schema_ok_rate are reported separately.
"""

from __future__ import annotations

from typing import Any

from evaluation.baselines import apply_predicted_edit
from evaluation.metrics import (
    consolidation_metrics,
    consolidation_metrics_v2,
    edit_metrics,
    edit_metrics_v2,
    mean_metrics,
)
from memory.patch_applier import PatchApplyError, apply_edit_patch
from memory.validator import (
    _support_error,
    validate_consolidation_output_v2,
    validate_edit_output_v2,
    validate_output,
)
from models.writers import extract_json


WRITING_TASKS = ("CONSOLIDATE", "EDIT", "ABSTRACT")


def _as_dicts(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _split_errors(errors: list[str]) -> tuple[list[str], list[str]]:
    schema_errors = [error for error in errors if "evidence:" not in error]
    evidence_errors = [error for error in errors if "evidence:" in error]
    return schema_errors, evidence_errors


def _unsupported_drafts(drafts: list[dict[str, Any]], events: list[dict[str, Any]]) -> int:
    event_map = {event["event_id"]: event for event in events if "event_id" in event}
    unsupported = 0
    for draft in drafts:
        sources = draft.get("source_event_ids") or []
        if not sources:
            unsupported += 1
            continue
        content = {
            "type": draft.get("type"),
            "subject": draft.get("subject"),
            "relation": draft.get("relation"),
            "object": draft.get("object"),
        }
        if any(_support_error(event_map.get(event_id), content, event_id) for event_id in sources):
            unsupported += 1
    return unsupported


def score_generation_v2(sample: dict[str, Any], text: str) -> dict[str, Any]:
    task = sample["task"]
    record: dict[str, Any] = {
        "sample_id": sample["sample_id"],
        "task": task,
        "schema_version": "2.0",
        "json_ok": False,
        "schema_ok": False,
        "schema_errors": [],
        "evidence_errors": [],
        "patch_errors": [],
        "truncated": False,
        "text": text,
        "gold_noop": task == "EDIT" and not sample.get("gold_operations"),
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

    if task == "CONSOLIDATE":
        events = sample["events"]
        memories = payload.get("memories") if isinstance(payload, dict) else None
        drafts = memories if isinstance(memories, list) and all(isinstance(item, dict) for item in memories) else []
        if payload is not None:
            errors = validate_consolidation_output_v2(payload, events)
            record["schema_errors"], record["evidence_errors"] = _split_errors(errors)
            record["schema_ok"] = not errors
        record["metrics"] = consolidation_metrics_v2(
            drafts,
            [memory for memory in sample["gold_memories"] if isinstance(memory, dict)],
            len(events),
            _unsupported_drafts(drafts, events),
        )
        return record

    if task == "EDIT":
        new_events = sample["new_events"]
        known_ids = {event["event_id"] for event in new_events}
        operations = payload.get("operations") if isinstance(payload, dict) else None
        parsed_ops = (
            operations if isinstance(operations, list) and all(isinstance(item, dict) for item in operations) else []
        )
        state = [dict(memory) for memory in sample["old_memories"]]
        if payload is not None:
            errors = validate_edit_output_v2(payload, sample["old_memories"], new_events)
            record["schema_errors"], record["evidence_errors"] = _split_errors(errors)
            record["schema_ok"] = not errors
            if record["schema_ok"]:
                try:
                    state = apply_edit_patch(sample["old_memories"], payload, new_events)
                except PatchApplyError as exc:
                    record["patch_errors"] = list(exc.errors)
                    record["schema_ok"] = False
                    state = [dict(memory) for memory in sample["old_memories"]]
        record["metrics"] = edit_metrics_v2(
            sample["old_memories"],
            parsed_ops,
            sample["gold_operations"],
            state,
            sample["gold_memories"],
            known_ids,
        )
        record["noop_correct"] = bool(record["gold_noop"] and record["schema_ok"] and parsed_ops == [])
        return record

    raise KeyError(task)


def score_generation(sample: dict[str, Any], text: str) -> dict[str, Any]:
    if sample.get("schema_version") == "2.0":
        return score_generation_v2(sample, text)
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
        if task == "EDIT":
            noop_rows = [row for row in group if row.get("gold_noop")]
            if noop_rows:
                by_task[task]["no_op_accuracy"] = (
                    sum(bool(row.get("noop_correct")) for row in noop_rows) / len(noop_rows)
                )
    return {**meta, "n": len(rows), "by_task": by_task}
