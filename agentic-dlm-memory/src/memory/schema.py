"""Versioned memory records and edit operations."""

from __future__ import annotations

import json
import re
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
EDIT_OPS_V2 = ("add", "supersede")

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
        "confidence": {
            "anyOf": [
                {"type": "number", "minimum": 0, "maximum": 1},
                {"type": "null"},
            ]
        },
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
        "confidence": None if confidence is None else float(confidence),
        "source_event_ids": list(source_event_ids),
        "links": list(links or []),
        "version": int(version),
        "status": status,
    }


def dumps(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


_ID_PIECE = re.compile(r"[^0-9A-Za-z_]")

MEMORY_CONTENT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["type", "subject", "relation", "object"],
    "properties": {
        "type": {"type": "string", "enum": list(MEMORY_TYPES)},
        "subject": {"type": "string", "minLength": 1},
        "relation": {"type": "string", "minLength": 1},
        "object": {"type": "string", "minLength": 1},
    },
}

_SOURCE_IDS_SCHEMA: dict[str, Any] = {
    "type": "array",
    "items": {"type": "string", "minLength": 1},
    "minItems": 1,
    "uniqueItems": True,
}

MEMORY_DRAFT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["type", "subject", "relation", "object", "source_event_ids"],
    "properties": {
        **MEMORY_CONTENT_SCHEMA["properties"],
        "source_event_ids": _SOURCE_IDS_SCHEMA,
    },
}

CONSOLIDATION_OUTPUT_SCHEMA_V2: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["memories"],
    "properties": {
        "memories": {"type": "array", "items": MEMORY_DRAFT_SCHEMA},
    },
}

EDIT_OPERATION_SCHEMA_V2: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["op", "target_memory_id", "source_event_ids", "payload"],
    "properties": {
        "op": {"type": "string", "enum": list(EDIT_OPS_V2)},
        "target_memory_id": {"type": ["string", "null"]},
        "source_event_ids": _SOURCE_IDS_SCHEMA,
        "payload": {"type": "object"},
    },
}

EDIT_OUTPUT_SCHEMA_V2: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["operations"],
    "properties": {
        "operations": {"type": "array", "items": EDIT_OPERATION_SCHEMA_V2},
    },
}


def memory_id_piece(value: str) -> str:
    """Stable id token. Characters outside [0-9A-Za-z_] become underscores."""
    return _ID_PIECE.sub("_", str(value).strip())


def memory_id_for(subject: str, relation: str) -> str:
    subject_piece = memory_id_piece(subject)
    relation_piece = memory_id_piece(relation)
    if not subject_piece or not relation_piece:
        raise ValueError(f"cannot derive a memory id from {(subject, relation)!r}")
    return f"mem_{subject_piece}_{relation_piece}"


def memory_to_draft(memory: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": memory["type"],
        "subject": memory["subject"],
        "relation": memory["relation"],
        "object": memory["object"],
        "source_event_ids": list(memory["source_event_ids"]),
    }
