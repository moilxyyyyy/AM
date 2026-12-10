"""Split an event stream into short chunks before it reaches the DLM."""

from __future__ import annotations

from typing import Any


def estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4)


def chunk_events(
    events: list[dict[str, Any]],
    max_tokens: int = 512,
) -> list[list[dict[str, Any]]]:
    if max_tokens < 1:
        raise ValueError("max_tokens must be positive")
    chunks: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    used = 0
    for event in events:
        cost = estimate_tokens(event.get("text", "")) + 8
        if current and used + cost > max_tokens:
            chunks.append(current)
            current = []
            used = 0
        current.append(event)
        used += cost
    if current:
        chunks.append(current)
    return chunks
