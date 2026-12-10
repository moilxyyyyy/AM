"""Apply a V2 edit patch to versioned memory records.

The model patch is not trusted. Validation runs before any new state is
returned. A patch that has already been applied is replayed without creating
another version. A patch that only partly matches the current state is rejected.
"""

from __future__ import annotations

import copy
from datetime import datetime
from typing import Any

from memory.schema import make_memory, memory_id_for, norm_text
from memory.validator import validate_edit_output_v2


class PatchApplyError(ValueError):
    def __init__(self, errors: str | list[str]) -> None:
        if isinstance(errors, str):
            errors = [errors]
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))


def _parse_time(value: Any) -> datetime:
    if not isinstance(value, str):
        raise PatchApplyError(f"unparsable timestamp {value!r}")
    try:
        return datetime.fromisoformat(value)
    except ValueError as exc:
        raise PatchApplyError(f"unparsable timestamp {value!r}") from exc


def _earliest_stamp(event_ids: list[str], events: list[dict[str, Any]]) -> str:
    by_id = {event["event_id"]: event for event in events}
    stamps = [( _parse_time(by_id[event_id]["timestamp"]), by_id[event_id]["timestamp"]) for event_id in event_ids]
    return min(stamps)[1]


def _active_rows(memories: list[dict[str, Any]], memory_id: str) -> list[dict[str, Any]]:
    return [
        memory
        for memory in memories
        if memory.get("memory_id") == memory_id and memory.get("status") == "active"
    ]


def _expected_record(
    *,
    memory_id: str,
    version: int,
    content: dict[str, Any],
    source_event_ids: list[str],
    valid_from: str,
) -> dict[str, Any]:
    return make_memory(
        memory_id=memory_id,
        mem_type=content["type"],
        subject=content["subject"],
        relation=content["relation"],
        obj=content["object"],
        valid_from=valid_from,
        source_event_ids=list(source_event_ids),
        version=version,
        status="active",
        valid_to=None,
        confidence=None,
        links=[],
    )


def _same_record(left: dict[str, Any], right: dict[str, Any]) -> bool:
    fields = (
        "memory_id",
        "version",
        "status",
        "type",
        "subject",
        "relation",
        "object",
        "valid_from",
        "valid_to",
        "confidence",
        "links",
    )
    if any(left.get(field) != right.get(field) for field in fields):
        return False
    return list(left.get("source_event_ids") or []) == list(right.get("source_event_ids") or [])


def _walk_changes(payload: dict[str, Any]) -> list[tuple[str, dict[str, Any], dict[str, Any] | None]]:
    operations = payload.get("operations")
    if not isinstance(operations, list):
        raise PatchApplyError("edit output must contain an operations list")
    changes: list[tuple[str, dict[str, Any], dict[str, Any] | None]] = []
    index = 0
    while index < len(operations):
        operation = operations[index]
        if not isinstance(operation, dict):
            raise PatchApplyError(f"operations[{index}] must be an object")
        if operation.get("op") == "add" and operation.get("target_memory_id") is None:
            changes.append(("add", operation, None))
            index += 1
            continue
        if operation.get("op") == "supersede":
            follower = operations[index + 1] if index + 1 < len(operations) else None
            if not isinstance(follower, dict) or follower.get("op") != "add":
                raise PatchApplyError(f"operations[{index}] is an isolated supersede")
            changes.append(("replace", operation, follower))
            index += 2
            continue
        raise PatchApplyError(f"operations[{index}] is not a V2 add or supersede pair")
    return changes


def _classify_change(
    memories: list[dict[str, Any]],
    kind: str,
    operation: dict[str, Any],
    follower: dict[str, Any] | None,
    new_events: list[dict[str, Any]],
) -> str:
    if kind == "add":
        content = operation.get("payload") or {}
        memory_id = memory_id_for(content["subject"], content["relation"])
        for memory in memories:
            if memory.get("memory_id") == memory_id and (
                memory.get("subject") != content["subject"] or memory.get("relation") != content["relation"]
            ):
                return "conflict"
        versions = [memory for memory in memories if memory.get("memory_id") == memory_id]
        if not versions:
            return "pending"
        expected = _expected_record(
            memory_id=memory_id,
            version=1,
            content=content,
            source_event_ids=list(operation["source_event_ids"]),
            valid_from=_earliest_stamp(list(operation["source_event_ids"]), new_events),
        )
        active = _active_rows(memories, memory_id)
        if len(versions) == 1 and len(active) == 1 and _same_record(active[0], expected):
            return "applied"
        return "conflict"

    assert follower is not None
    target = operation["target_memory_id"]
    content = follower.get("payload") or {}
    versions = [memory for memory in memories if memory.get("memory_id") == target]
    active = _active_rows(memories, target)
    if len(active) != 1:
        return "conflict"
    current = active[0]
    valid_from = _earliest_stamp(list(operation["source_event_ids"]), new_events)
    expected = _expected_record(
        memory_id=target,
        version=int(current["version"]),
        content=content,
        source_event_ids=list(operation["source_event_ids"]),
        valid_from=valid_from,
    )
    predecessor = next(
        (memory for memory in versions if int(memory["version"]) == int(current["version"]) - 1),
        None,
    )
    if (
        _same_record(current, expected)
        and predecessor is not None
        and predecessor.get("status") == "superseded"
        and predecessor.get("valid_to") == valid_from
    ):
        return "applied"
    same_identity = norm_text(current.get("subject", "")) == norm_text(content.get("subject", "")) and norm_text(
        current.get("relation", "")
    ) == norm_text(content.get("relation", ""))
    already_closed = any(
        memory.get("status") == "superseded" and memory.get("valid_to") == valid_from for memory in versions
    )
    if same_identity and current.get("object") != content.get("object") and not already_closed:
        return "pending"
    return "conflict"


def _assert_no_collision(memories: list[dict[str, Any]], subject: str, relation: str, memory_id: str) -> None:
    for memory in memories:
        if memory.get("memory_id") != memory_id:
            continue
        if memory.get("subject") != subject or memory.get("relation") != relation:
            raise PatchApplyError(
                f"memory id collision for {memory_id}: existing {(memory.get('subject'), memory.get('relation'))} "
                f"vs {(subject, relation)}"
            )


def _apply_changes(
    memories: list[dict[str, Any]],
    changes: list[tuple[str, dict[str, Any], dict[str, Any] | None]],
    new_events: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    result = memories
    for kind, operation, follower in changes:
        sources = list(operation["source_event_ids"])
        valid_from = _earliest_stamp(sources, new_events)
        if kind == "add":
            content = operation["payload"]
            memory_id = memory_id_for(content["subject"], content["relation"])
            _assert_no_collision(result, content["subject"], content["relation"], memory_id)
            if _active_rows(result, memory_id):
                raise PatchApplyError(f"{memory_id} already has an active version")
            result.append(
                _expected_record(
                    memory_id=memory_id,
                    version=1,
                    content=content,
                    source_event_ids=sources,
                    valid_from=valid_from,
                )
            )
            continue
        assert follower is not None
        target = operation["target_memory_id"]
        active = _active_rows(result, target)
        if len(active) != 1:
            raise PatchApplyError(f"{target} does not have one active version")
        current = active[0]
        content = follower["payload"]
        if current.get("subject") != content["subject"] or current.get("relation") != content["relation"]:
            raise PatchApplyError(f"{target} identity does not match the replacement")
        versions = [int(memory["version"]) for memory in result if memory.get("memory_id") == target]
        current["status"] = "superseded"
        current["valid_to"] = valid_from
        result.append(
            _expected_record(
                memory_id=target,
                version=max(versions) + 1,
                content=content,
                source_event_ids=sources,
                valid_from=valid_from,
            )
        )
    return result


def apply_edit_patch(
    old_memories: list[dict[str, Any]],
    payload: dict[str, Any],
    new_events: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return the full versioned store after payload. old_memories is not modified."""
    original = copy.deepcopy(old_memories)
    if isinstance(payload, dict) and payload.get("operations") == [] and set(payload) == {"operations"}:
        return original
    try:
        changes = _walk_changes(payload) if isinstance(payload, dict) else None
    except PatchApplyError:
        changes = None
    labels: list[str] | None = None
    if changes is not None:
        try:
            labels = [_classify_change(original, *change, new_events) for change in changes]
        except PatchApplyError as exc:
            raise PatchApplyError(exc.errors) from exc
        except (KeyError, TypeError, ValueError):
            labels = None
        if labels is not None and labels and all(label == "applied" for label in labels):
            return original
        if labels is not None and (
            any(label == "conflict" for label in labels)
            or (any(label == "applied" for label in labels) and any(label == "pending" for label in labels))
        ):
            raise PatchApplyError("patch conflicts with the current memory state")
    errors = validate_edit_output_v2(payload, original, new_events)
    if errors:
        raise PatchApplyError(errors)
    assert changes is not None
    try:
        return _apply_changes(original, changes, new_events)
    except PatchApplyError:
        raise
    except (KeyError, TypeError, ValueError) as exc:
        raise PatchApplyError(str(exc)) from exc
