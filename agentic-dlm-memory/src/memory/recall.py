"""Parse a recall answer into ids. Ranking itself lives in retrieval."""

from __future__ import annotations

from typing import Any


def selected_ids(payload: dict[str, Any]) -> list[str]:
    raw = payload.get("memory_ids") or []
    return [str(item) for item in raw]


def selected_sources(payload: dict[str, Any]) -> list[str]:
    raw = payload.get("source_event_ids") or []
    return [str(item) for item in raw]
