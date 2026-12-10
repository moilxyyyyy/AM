"""Diagnostic baselines.

structured_* methods read the simulator fields in the event log. They are a
ceiling for this synthetic schema, not a model and not the DLM.
"""

from __future__ import annotations

from typing import Any

from memory.consolidate import latest_active_facts, raw_memories
from memory.edit import apply_operations, operations_between
from memory.schema import make_memory
from retrieval.hybrid import tokenize


def structured_rule(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    episodes = [event for event in events if event.get("action") == "episode"]
    if not episodes:
        return latest_active_facts(events)
    errors = {event["observation"]["error"] for event in episodes}
    recoveries = {event["observation"]["recovery"] for event in episodes}
    if len(errors) != 1 or len(recoveries) != 1:
        return []
    error = episodes[0]["observation"]["error"]
    recovery = episodes[0]["observation"]["recovery"]
    subject = episodes[0]["actor"]
    return [
        make_memory(
            memory_id=f"mem_{subject}_recovery_rule",
            mem_type="causal_rule",
            subject=subject,
            relation="recovery_rule",
            obj=f"if '{error}' happens during submission, {recovery}",
            valid_from=episodes[0]["timestamp"],
            source_event_ids=[event["event_id"] for event in episodes],
        )
    ]


def stage1_prediction(method: str, sample: dict[str, Any]) -> list[dict[str, Any]]:
    events = sample["events"]
    if method == "no_memory":
        return []
    if method == "raw_store":
        return raw_memories(events)
    if method == "structured_latest":
        return latest_active_facts(events)
    if method == "structured_rule":
        return structured_rule(events)
    if method == "oracle":
        return sample["gold_memories"]
    raise KeyError(method)


def stage2_prediction(method: str, sample: dict[str, Any]) -> list[dict[str, Any]]:
    old = sample["old_memories"]
    new_events = sample["new_events"]
    if method == "no_edit":
        return []
    if method == "structured_edit":
        return operations_between(old, new_events)
    if method == "oracle":
        return sample["gold_operations"]
    raise KeyError(method)


def lexical_select(query: str, candidates: list[dict[str, Any]]) -> list[str]:
    query_tokens = set(tokenize(query))
    best_id = None
    best_score = -1
    for memory in candidates:
        text = " ".join(
            [
                str(memory.get("subject", "")),
                str(memory.get("relation", "")).replace("_", " "),
                str(memory.get("object", "")),
            ]
        )
        score = len(query_tokens & set(tokenize(text)))
        if score > best_score:
            best_score = score
            best_id = memory["memory_id"]
    if best_id is None or best_score <= 0:
        return []
    return [best_id]


def apply_predicted_edit(sample: dict[str, Any], operations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return apply_operations(sample["old_memories"], operations)
