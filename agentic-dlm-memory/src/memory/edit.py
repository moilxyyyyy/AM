"""Edit patches. Old rows are superseded, never deleted."""

from __future__ import annotations

from typing import Any

from memory.consolidate import latest_active_facts
from memory.schema import fact_key, norm_text


def active_memories(memories: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [memory for memory in memories if memory.get("status", "active") == "active"]


def operations_between(
    old_memories: list[dict[str, Any]],
    new_events: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Patch that brings the old store in line with assertions in new_events."""
    old_active = {
        (norm_text(memory["subject"]), norm_text(memory["relation"])): memory
        for memory in active_memories(old_memories)
    }
    operations: list[dict[str, Any]] = []
    for fact in latest_active_facts(new_events):
        key = (norm_text(fact["subject"]), norm_text(fact["relation"]))
        previous = old_active.get(key)
        sources = list(fact["source_event_ids"])
        if previous is None:
            operations.append(
                {
                    "op": "add",
                    "target_memory_id": fact["memory_id"],
                    "source_event_ids": sources,
                    "payload": fact,
                }
            )
            continue
        if fact_key(previous) == fact_key(fact):
            continue
        operations.append(
            {
                "op": "supersede",
                "target_memory_id": previous["memory_id"],
                "source_event_ids": sources,
                "payload": {"status": "superseded", "valid_to": fact["valid_from"]},
            }
        )
        added = dict(fact)
        added["memory_id"] = previous["memory_id"]
        added["version"] = int(previous["version"]) + 1
        added["links"] = [{"type": "contradicts", "target_id": previous["memory_id"]}]
        operations.append(
            {
                "op": "add",
                "target_memory_id": previous["memory_id"],
                "source_event_ids": sources,
                "payload": added,
            }
        )
    return operations


def operations_between_v2(
    old_memories: list[dict[str, Any]],
    new_events: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Minimal V2 patch. Payloads contain only type, subject, relation, and object."""
    old_active = {
        (norm_text(memory["subject"]), norm_text(memory["relation"])): memory
        for memory in active_memories(old_memories)
    }
    operations: list[dict[str, Any]] = []
    for fact in latest_active_facts(new_events):
        key = (norm_text(fact["subject"]), norm_text(fact["relation"]))
        sources = list(fact["source_event_ids"])
        content = {
            "type": fact["type"],
            "subject": fact["subject"],
            "relation": fact["relation"],
            "object": fact["object"],
        }
        previous = old_active.get(key)
        if previous is None:
            operations.append(
                {
                    "op": "add",
                    "target_memory_id": None,
                    "source_event_ids": sources,
                    "payload": content,
                }
            )
            continue
        if fact_key(previous) == fact_key(fact):
            continue
        operations.append(
            {
                "op": "supersede",
                "target_memory_id": previous["memory_id"],
                "source_event_ids": sources,
                "payload": {},
            }
        )
        operations.append(
            {
                "op": "add",
                "target_memory_id": previous["memory_id"],
                "source_event_ids": sources,
                "payload": content,
            }
        )
    return operations


def apply_operations(
    memories: list[dict[str, Any]],
    operations: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    result = [dict(memory) for memory in memories]

    def active_index(memory_id: str) -> int | None:
        for index, memory in enumerate(result):
            if memory["memory_id"] == memory_id and memory.get("status") == "active":
                return index
        return None

    for operation in operations:
        kind = operation.get("op")
        target = operation.get("target_memory_id")
        payload = operation.get("payload") or {}
        if kind in {"supersede", "deprecate"}:
            index = active_index(target)
            if index is None:
                continue
            result[index]["status"] = "superseded"
            if payload.get("valid_to") is not None:
                result[index]["valid_to"] = payload["valid_to"]
        elif kind == "add":
            result.append(dict(payload))
        elif kind == "update":
            index = active_index(target)
            if index is not None:
                result[index].update(payload)
        elif kind == "link":
            index = active_index(target)
            if index is not None:
                result[index].setdefault("links", []).append(dict(payload))
    return result
