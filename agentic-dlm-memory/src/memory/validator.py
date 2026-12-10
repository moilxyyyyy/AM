"""JSON schema, evidence, and edit checks. Invalid writes are rejected."""

from __future__ import annotations

from typing import Any

from memory.schema import MEMORY_SCHEMA, OPERATION_SCHEMA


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
