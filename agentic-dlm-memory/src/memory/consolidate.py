"""Collapse an event window to the latest supported facts."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from memory.schema import make_memory


def _runs(objects: list[str]) -> int:
    runs = 1
    for left, right in zip(objects, objects[1:]):
        if left != right:
            runs += 1
    return runs


def latest_active_facts(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the latest object of each (subject, relation).

    Evidence is only the trailing run of events that still state that object.
    An earlier mention of the same object, before a different value, is not evidence.
    """
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for event in events:
        if event.get("action") != "assert_fact":
            continue
        obs = event["observation"]
        groups[(obs["subject"], obs["relation"])].append(event)

    memories: list[dict[str, Any]] = []
    for subject, relation in sorted(groups):
        group = sorted(groups[(subject, relation)], key=lambda ev: (ev["timestamp"], ev["event_id"]))
        current = group[-1]["observation"]["object"]
        supporting: list[dict[str, Any]] = []
        for event in reversed(group):
            if event["observation"]["object"] != current:
                break
            supporting.append(event)
        supporting.reverse()
        obs = supporting[-1]["observation"]
        memories.append(
            make_memory(
                memory_id=f"mem_{subject}_{relation}",
                mem_type=obs["type"],
                subject=subject,
                relation=relation,
                obj=current,
                valid_from=supporting[0]["timestamp"],
                source_event_ids=[ev["event_id"] for ev in supporting],
                version=_runs([ev["observation"]["object"] for ev in group]),
            )
        )
    return memories


def raw_memories(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One memory per assertion, including stale values and repeated mentions."""
    memories = []
    for event in events:
        if event.get("action") != "assert_fact":
            continue
        obs = event["observation"]
        memories.append(
            make_memory(
                memory_id=f"raw_{event['event_id']}",
                mem_type=obs["type"],
                subject=obs["subject"],
                relation=obs["relation"],
                obj=obs["object"],
                valid_from=event["timestamp"],
                source_event_ids=[event["event_id"]],
                version=1,
            )
        )
    return memories
