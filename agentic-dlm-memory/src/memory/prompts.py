"""Task-tagged prompts. The model sees text, not the simulator's hidden fields."""

from __future__ import annotations

from typing import Any

from memory.schema import dumps

RULES = (
    "Return one JSON object and nothing else. "
    "Do not invent a fact that the events do not support. "
    "If evidence is missing, use status \"uncertain\" or return no memory for that claim. "
    "Every active memory needs source_event_ids copied from the input event ids."
)


def _event_lines(events: list[dict[str, Any]]) -> str:
    lines = []
    for event in events:
        lines.append(f"{event['event_id']}\t{event['timestamp']}\t{event['text']}")
    return "\n".join(lines)


def _public_memory(memory: dict[str, Any]) -> dict[str, Any]:
    return {
        "memory_id": memory["memory_id"],
        "type": memory["type"],
        "subject": memory["subject"],
        "relation": memory["relation"],
        "object": memory["object"],
        "valid_from": memory["valid_from"],
        "valid_to": memory["valid_to"],
        "status": memory["status"],
        "version": memory["version"],
        "source_event_ids": memory["source_event_ids"],
    }


def consolidate_prompt(events: list[dict[str, Any]]) -> str:
    return (
        "[CONSOLIDATE]\n"
        "Write the current structured memories for this event window. "
        "Keep only the latest value of each subject and relation, and drop chatter "
        "that does not state a durable fact.\n"
        f"{RULES}\n"
        "Output shape: {\"memories\": [...]} .\n"
        "Events:\n"
        f"{_event_lines(events)}"
    )


def edit_prompt(old_memories: list[dict[str, Any]], new_events: list[dict[str, Any]]) -> str:
    public = [_public_memory(memory) for memory in old_memories if memory.get("status") == "active"]
    return (
        "[EDIT]\n"
        "Update the memory store from the new events. "
        "Emit the smallest patch. Use supersede plus add when a value changes. "
        "Leave unaffected memories out of the patch. Do not delete rows.\n"
        f"{RULES}\n"
        "Output shape: {\"operations\": [{\"op\": \"add|update|supersede|deprecate|link\", "
        "\"target_memory_id\": \"...\", \"source_event_ids\": [...], \"payload\": {...}}]} .\n"
        f"Old memories:\n{dumps(public)}\n"
        "New events:\n"
        f"{_event_lines(new_events)}"
    )


def recall_prompt(query: str, candidates: list[dict[str, Any]]) -> str:
    public = [_public_memory(memory) for memory in candidates]
    return (
        "[RECALL]\n"
        "Choose the candidate memories that answer the query. "
        "Return their memory ids and the source event ids that support the answer. "
        "If none of the candidates are relevant, return empty lists.\n"
        f"{RULES}\n"
        "Output shape: {\"memory_ids\": [...], \"source_event_ids\": [...]} .\n"
        f"Query: {query}\n"
        f"Candidates:\n{dumps(public)}"
    )


def abstract_prompt(events: list[dict[str, Any]]) -> str:
    return (
        "[ABSTRACT]\n"
        "Read the repeated episodes and write one transferable causal rule. "
        "Cite every episode that supports the rule.\n"
        f"{RULES}\n"
        "Output shape: {\"memories\": [...]} with type \"causal_rule\".\n"
        "Episodes:\n"
        f"{_event_lines(events)}"
    )
