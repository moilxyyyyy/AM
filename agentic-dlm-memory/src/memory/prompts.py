"""Task-tagged prompts. The model sees text, not the simulator's hidden fields."""

from __future__ import annotations

from typing import Any

from memory.schema import MEMORY_TYPES, dumps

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


def _active_edit_view(memory: dict[str, Any]) -> dict[str, Any]:
    return {
        "memory_id": memory["memory_id"],
        "version": memory["version"],
        "type": memory["type"],
        "subject": memory["subject"],
        "relation": memory["relation"],
        "object": memory["object"],
        "valid_from": memory["valid_from"],
        "source_event_ids": memory["source_event_ids"],
    }


def consolidate_prompt_v2(events: list[dict[str, Any]]) -> str:
    types = ", ".join(f'"{item}"' for item in MEMORY_TYPES)
    return (
        "[CONSOLIDATE]\n"
        "Write the current semantic memory drafts for this event window. "
        "Keep only the latest value of each subject and relation. "
        "Drop chatter that does not state a durable fact.\n"
        "Return one JSON object and nothing else. "
        "The only top-level key is \"memories\".\n"
        "Each memory draft has exactly these fields:\n"
        "- type: string, one of "
        f"{types}\n"
        "- subject: non-empty string\n"
        "- relation: non-empty string\n"
        "- object: non-empty string\n"
        "- source_event_ids: non-empty array of unique event ids copied from the input. "
        "Every cited event must state that same subject, relation, object, and type.\n"
        "Do not emit memory_id, version, valid_from, valid_to, status, confidence, or links.\n"
        "One draft is one atomic fact. Merge repeated support for the same fact into one draft.\n"
        "Example: {\"memories\": [{\"type\": \"preference\", \"subject\": \"user_0999\", "
        "\"relation\": \"prefers_drink\", \"object\": \"barley tea\", "
        "\"source_event_ids\": [\"evt_0999_010\"]}]}\n"
        "If the window supports no durable fact, return {\"memories\": []}.\n"
        "Events:\n"
        f"{_event_lines(events)}"
    )


def edit_prompt_v2(old_memories: list[dict[str, Any]], new_events: list[dict[str, Any]]) -> str:
    public = [
        _active_edit_view(memory)
        for memory in old_memories
        if memory.get("status", "active") == "active"
    ]
    return (
        "[EDIT]\n"
        "Write the smallest patch that updates the memory store from the new events. "
        "Return one JSON object and nothing else. The only top-level key is \"operations\".\n"
        "The only allowed operations are \"add\" and \"supersede\".\n"
        "Each operation has exactly these fields:\n"
        "- op: \"add\" or \"supersede\"\n"
        "- target_memory_id: null for a brand-new fact; otherwise the active memory id being replaced\n"
        "- source_event_ids: non-empty array of unique event ids from the new events\n"
        "- payload: an object\n"
        "A new fact is one add with target_memory_id null. "
        "payload has type, subject, relation, and object, and nothing else. "
        "Example: {\"operations\": [{\"op\": \"add\", \"target_memory_id\": null, "
        "\"source_event_ids\": [\"evt_001\"], \"payload\": {\"type\": \"preference\", "
        "\"subject\": \"user_0001\", \"relation\": \"prefers_drink\", \"object\": \"coffee\"}}]}\n"
        "A changed fact is a supersede immediately followed by an add. "
        "Both operations use the same target_memory_id and the same source_event_ids. "
        "The supersede payload is {}. The add payload keeps the same subject and relation "
        "and changes object.\n"
        "Example: {\"operations\": ["
        "{\"op\": \"supersede\", \"target_memory_id\": \"mem_user_0001_prefers_drink\", "
        "\"source_event_ids\": [\"evt_002\"], \"payload\": {}}, "
        "{\"op\": \"add\", \"target_memory_id\": \"mem_user_0001_prefers_drink\", "
        "\"source_event_ids\": [\"evt_002\"], \"payload\": {\"type\": \"preference\", "
        "\"subject\": \"user_0001\", \"relation\": \"prefers_drink\", \"object\": \"tea\"}}]}\n"
        "If the new events only repeat a known fact, describe an unrelated tool action, "
        "or confirm a value without changing it, return {\"operations\": []}.\n"
        "Do not emit memory_id, version, valid_from, valid_to, status, confidence, or links "
        "inside a payload. Do not delete rows.\n"
        f"Old memories:\n{dumps(public)}\n"
        "New events:\n"
        f"{_event_lines(new_events)}"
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
