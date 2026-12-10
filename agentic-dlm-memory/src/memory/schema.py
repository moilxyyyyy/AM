"""Versioned memory records and edit operations."""

from __future__ import annotations

import json
from typing import Any

MEMORY_TYPES = (
    "fact",
    "preference",
    "event",
    "procedure",
    "state",
    "causal_rule",
)
MEMORY_STATUSES = ("active", "superseded", "uncertain")
EDIT_OPS = ("add", "update", "supersede", "deprecate", "link")

MEMORY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "memory_id",
        "type",
        "subject",
        "relation",
        "object",
        "valid_from",
        "valid_to",
        "confidence",
        "source_event_ids",
        "links",
        "version",
        "status",
    ],
    "properties": {
        "memory_id": {"type": "string", "minLength": 1},
        "type": {"type": "string", "enum": list(MEMORY_TYPES)},
        "subject": {"type": "string", "minLength": 1},
        "relation": {"type": "string", "minLength": 1},
        "object": {"type": "string", "minLength": 1},
        "valid_from": {"type": "string"},
        "valid_to": {"type": ["string", "null"]},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "source_event_ids": {"type": "array", "items": {"type": "string"}},
        "links": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["type", "target_id"],
                "properties": {
                    "type": {"type": "string", "minLength": 1},
                    "target_id": {"type": "string", "minLength": 1},
                },
            },
        },
        "version": {"type": "integer", "minimum": 1},
        "status": {"type": "string", "enum": list(MEMORY_STATUSES)},
    },
}

OPERATION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["op", "target_memory_id", "source_event_ids", "payload"],
    "properties": {
        "op": {"type": "string", "enum": list(EDIT_OPS)},
        "target_memory_id": {"type": "string", "minLength": 1},
        "source_event_ids": {"type": "array", "items": {"type": "string"}},
        "payload": {"type": "object"},
    },
}


def norm_text(value: Any) -> str:
    return " ".join(str(value).strip().lower().split())


def fact_key(memory: dict[str, Any]) -> tuple[str, str, str]:
    return (
        norm_text(memory.get("subject", "")),
        norm_text(memory.get("relation", "")),
        norm_text(memory.get("object", "")),
    )


def make_memory(
    *,
    memory_id: str,
    mem_type: str,
    subject: str,
    relation: str,
    obj: str,
    valid_from: str,
    source_event_ids: list[str],
    version: int = 1,
    status: str = "active",
    valid_to: str | None = None,
    confidence: float = 1.0,
    links: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    return {
        "memory_id": memory_id,
        "type": mem_type,
        "subject": subject,
        "relation": relation,
        "object": obj,
        "valid_from": valid_from,
        "valid_to": valid_to,
        "confidence": float(confidence),
        "source_event_ids": list(source_event_ids),
        "links": list(links or []),
        "version": int(version),
        "status": status,
    }


def dumps(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
