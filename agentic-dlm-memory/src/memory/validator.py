"""JSON schema, evidence, and edit checks. Invalid writes are rejected."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from memory.schema import (
    CONSOLIDATION_OUTPUT_SCHEMA_V2,
    EDIT_OUTPUT_SCHEMA_V2,
    MEMORY_CONTENT_SCHEMA,
    MEMORY_DRAFT_SCHEMA,
    MEMORY_SCHEMA,
    OPERATION_SCHEMA,
    norm_text,
)


def _schema_errors(instance: dict[str, Any], schema: dict[str, Any]) -> list[str]:
    try:
        import jsonschema
    except ImportError:
        return ["jsonschema is not installed"]
    validator = jsonschema.Draft202012Validator(schema)
    return [err.message for err in validator.iter_errors(instance)]


def validate_memory(
    memory: dict[str, Any],
    known_event_ids: set[str] | None = None,
) -> list[str]:
    errors = _schema_errors(memory, MEMORY_SCHEMA)
    sources = memory.get("source_event_ids") or []
    status = memory.get("status")
    if status == "active" and not sources:
        errors.append("active memory requires source_event_ids")
    if known_event_ids is not None:
        missing = [src for src in sources if src not in known_event_ids]
        if missing:
            errors.append(f"unknown source_event_ids: {missing}")
    return errors


def validate_operation(
    operation: dict[str, Any],
    known_event_ids: set[str] | None = None,
    known_memory_ids: set[str] | None = None,
) -> list[str]:
    errors = _schema_errors(operation, OPERATION_SCHEMA)
    sources = operation.get("source_event_ids") or []
    if not sources:
        errors.append("edit operation requires source_event_ids")
    if known_event_ids is not None:
        missing = [src for src in sources if src not in known_event_ids]
        if missing:
            errors.append(f"unknown source_event_ids: {missing}")
    op = operation.get("op")
    target = operation.get("target_memory_id")
    if op in {"update", "supersede", "deprecate", "link"} and known_memory_ids is not None:
        if target not in known_memory_ids:
            errors.append(f"unknown target_memory_id: {target}")
    if op == "add":
        payload = operation.get("payload") or {}
        errors.extend(f"payload.{err}" for err in validate_memory(payload, known_event_ids))
    return errors


def validate_output(
    payload: dict[str, Any],
    known_event_ids: set[str] | None = None,
    known_memory_ids: set[str] | None = None,
) -> list[str]:
    errors: list[str] = []
    if "memories" in payload:
        if not isinstance(payload["memories"], list):
            return ["memories must be a list"]
        for idx, memory in enumerate(payload["memories"]):
            for err in validate_memory(memory, known_event_ids):
                errors.append(f"memories[{idx}]: {err}")
    if "operations" in payload:
        if not isinstance(payload["operations"], list):
            return ["operations must be a list"]
        for idx, operation in enumerate(payload["operations"]):
            for err in validate_operation(operation, known_event_ids, known_memory_ids):
                errors.append(f"operations[{idx}]: {err}")
    if "memories" not in payload and "operations" not in payload and "memory_ids" not in payload:
        errors.append("payload has neither memories, operations, nor memory_ids")
    return errors


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _event_map(events: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {event["event_id"]: event for event in events if "event_id" in event}


def _support_error(event: dict[str, Any] | None, content: dict[str, Any], event_id: str) -> str | None:
    """Structured support check.

    Events that only have natural language, with no observation, are not treated
    as verified. Callers that pass support='unverified' get an explicit refusal
    instead of a false pass.
    """
    if event is None:
        return f"schema: unknown event id {event_id}"
    if event.get("action") != "assert_fact":
        return f"evidence: {event_id} is not an assert_fact event"
    observation = event.get("observation")
    if not isinstance(observation, dict):
        return f"evidence: semantic support cannot be confirmed by this validator for {event_id}"
    for field in ("type", "subject", "relation", "object"):
        if observation.get(field) != content.get(field):
            return f"evidence: {event_id} observation {field} does not support the fact"
    return None


def _draft_evidence_errors(
    draft: dict[str, Any],
    event_map: dict[str, dict[str, Any]],
    *,
    support: str,
) -> list[str]:
    errors: list[str] = []
    sources = draft.get("source_event_ids")
    if not isinstance(sources, list) or not sources:
        return errors
    if support == "unverified":
        return ["evidence: semantic support cannot be confirmed by this validator"]
    content = {
        "type": draft.get("type"),
        "subject": draft.get("subject"),
        "relation": draft.get("relation"),
        "object": draft.get("object"),
    }
    seen: set[str] = set()
    for event_id in sources:
        if not isinstance(event_id, str):
            errors.append("schema: source_event_ids must be strings")
            continue
        if event_id in seen:
            errors.append(f"schema: duplicate source event id {event_id}")
        seen.add(event_id)
        message = _support_error(event_map.get(event_id), content, event_id)
        if message:
            errors.append(message)
        else:
            stamp = _parse_time(event_map[event_id].get("timestamp"))
            if stamp is None:
                errors.append(f"evidence: unparsable timestamp on {event_id}")
    return errors


def validate_memory_draft_v2(
    draft: dict[str, Any],
    event_map: dict[str, dict[str, Any]],
    *,
    support: str = "structured",
) -> list[str]:
    if not isinstance(draft, dict):
        return ["schema: memory draft must be an object"]
    errors = [f"schema: {err}" for err in _schema_errors(draft, MEMORY_DRAFT_SCHEMA)]
    errors.extend(_draft_evidence_errors(draft, event_map, support=support))
    return errors


def validate_consolidation_output_v2(
    payload: dict[str, Any],
    events: list[dict[str, Any]],
    *,
    support: str = "structured",
) -> list[str]:
    if not isinstance(payload, dict):
        return ["schema: consolidation output must be an object"]
    if set(payload) != {"memories"}:
        return ["schema: consolidation output must contain only memories"]
    errors = [f"schema: {err}" for err in _schema_errors(payload, CONSOLIDATION_OUTPUT_SCHEMA_V2)]
    memories = payload.get("memories")
    if not isinstance(memories, list):
        return errors
    event_map = _event_map(events)
    seen: set[tuple[str, str]] = set()
    for index, draft in enumerate(memories):
        if not isinstance(draft, dict):
            errors.append(f"schema: memories[{index}] must be an object")
            continue
        for err in _draft_evidence_errors(draft, event_map, support=support):
            errors.append(f"memories[{index}]: {err}")
        key = (norm_text(draft.get("subject", "")), norm_text(draft.get("relation", "")))
        if key in seen:
            errors.append(f"schema: memories[{index}] repeats subject and relation {key}")
        if key != ("", ""):
            seen.add(key)
    return errors


def _active_by_id(old_memories: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for memory in old_memories:
        if memory.get("status", "active") == "active" and memory.get("memory_id"):
            found[memory["memory_id"]] = memory
    return found


def _content_errors(payload: Any) -> list[str]:
    if not isinstance(payload, dict):
        return ["schema: payload must be an object"]
    return [f"schema: {err}" for err in _schema_errors(payload, MEMORY_CONTENT_SCHEMA)]


def validate_edit_output_v2(
    payload: dict[str, Any],
    old_memories: list[dict[str, Any]],
    new_events: list[dict[str, Any]],
    *,
    support: str = "structured",
) -> list[str]:
    if not isinstance(payload, dict):
        return ["schema: edit output must be an object"]
    if set(payload) != {"operations"}:
        return ["schema: edit output must contain only operations"]
    errors = [f"schema: {err}" for err in _schema_errors(payload, EDIT_OUTPUT_SCHEMA_V2)]
    operations = payload.get("operations")
    if not isinstance(operations, list):
        return errors
    event_map = _event_map(new_events)
    active = _active_by_id(old_memories)
    seen_facts: set[tuple[str, str]] = set()
    index = 0
    while index < len(operations):
        operation = operations[index]
        if not isinstance(operation, dict):
            errors.append(f"schema: operations[{index}] must be an object")
            index += 1
            continue
        kind = operation.get("op")
        if kind not in {"add", "supersede"}:
            errors.append(f"schema: operations[{index}] op {kind!r} is not allowed")
            index += 1
            continue
        sources = operation.get("source_event_ids")
        if kind == "add" and operation.get("target_memory_id") is None:
            content_errors = _content_errors(operation.get("payload"))
            errors.extend(f"operations[{index}]: {err}" for err in content_errors)
            content = operation.get("payload") if isinstance(operation.get("payload"), dict) else {}
            errors.extend(
                f"operations[{index}]: {err}"
                for err in _draft_evidence_errors(
                    {**content, "source_event_ids": sources},
                    event_map,
                    support=support,
                )
            )
            key = (norm_text(content.get("subject", "")), norm_text(content.get("relation", "")))
            if key in seen_facts:
                errors.append(f"schema: operations[{index}] repeats subject and relation {key}")
            seen_facts.add(key)
            for memory in active.values():
                if (norm_text(memory.get("subject", "")), norm_text(memory.get("relation", ""))) == key:
                    errors.append(
                        f"schema: operations[{index}] adds a subject and relation that is already active"
                    )
                    break
            index += 1
            continue
        if kind == "add":
            errors.append(f"schema: operations[{index}] is an isolated add with a target")
            index += 1
            continue
        follower = operations[index + 1] if index + 1 < len(operations) else None
        if not isinstance(follower, dict) or follower.get("op") != "add":
            errors.append(f"schema: operations[{index}] is an isolated supersede")
            index += 1
            continue
        target = operation.get("target_memory_id")
        if operation.get("payload") != {}:
            errors.append(f"schema: operations[{index}] supersede payload must be empty")
        if follower.get("target_memory_id") != target:
            errors.append(f"schema: operations[{index}] target does not match the following add")
        if list(follower.get("source_event_ids") or []) != list(sources or []):
            errors.append(f"schema: operations[{index}] source_event_ids do not match the following add")
        current = active.get(target)
        if not isinstance(target, str) or not target:
            errors.append(f"schema: operations[{index}] supersede requires a target memory id")
        elif current is None:
            errors.append(f"schema: operations[{index}] unknown or inactive target {target}")
        content_errors = _content_errors(follower.get("payload"))
        errors.extend(f"operations[{index + 1}]: {err}" for err in content_errors)
        content = follower.get("payload") if isinstance(follower.get("payload"), dict) else {}
        if current is not None and content:
            if norm_text(content.get("subject", "")) != norm_text(current.get("subject", "")):
                errors.append(f"schema: operations[{index + 1}] subject does not match the target")
            if norm_text(content.get("relation", "")) != norm_text(current.get("relation", "")):
                errors.append(f"schema: operations[{index + 1}] relation does not match the target")
            if norm_text(content.get("object", "")) == norm_text(current.get("object", "")):
                errors.append(f"schema: operations[{index + 1}] object must change")
            if content.get("type") != current.get("type"):
                errors.append(f"schema: operations[{index + 1}] type does not match the target")
        errors.extend(
            f"operations[{index}]: {err}"
            for err in _draft_evidence_errors(
                {**content, "source_event_ids": sources},
                event_map,
                support=support,
            )
        )
        key = (norm_text(content.get("subject", "")), norm_text(content.get("relation", "")))
        if key in seen_facts:
            errors.append(f"schema: operations[{index}] repeats subject and relation {key}")
        seen_facts.add(key)
        if current is not None and isinstance(sources, list) and sources:
            stamps = []
            for event_id in sources:
                event = event_map.get(event_id)
                if event is None:
                    continue
                stamp = _parse_time(event.get("timestamp"))
                if stamp is not None:
                    stamps.append(stamp)
            old_stamp = _parse_time(current.get("valid_from"))
            if old_stamp is None:
                errors.append(f"evidence: unparsable valid_from on {target}")
            elif len(stamps) == len([event_id for event_id in sources if event_id in event_map]):
                if stamps and min(stamps) <= old_stamp:
                    errors.append(
                        f"evidence: operations[{index}] new value does not start after {target} valid_from"
                    )
        index += 2
    return errors
