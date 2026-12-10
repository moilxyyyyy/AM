"""MemOps-Train simulator.

Public benchmarks are not used as training targets. Fact, edit, and rule labels
are computed from the program state.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

from memory.consolidate import latest_active_facts
from memory.edit import apply_operations, operations_between
from memory.prompts import abstract_prompt, consolidate_prompt, edit_prompt, recall_prompt
from memory.schema import dumps, make_memory

RELATIONS: list[dict[str, Any]] = [
    {
        "relation": "prefers_drink",
        "type": "preference",
        "values": ["coffee", "tea", "barley tea", "sparkling water"],
        "direct": "What drink does {s} prefer?",
        "partial": "{s} mentioned a drink preference.",
        "associative": "Which beverage is associated with {s}?",
        "assert": "{s} said they prefer {o} as their drink.",
        "update": "{s} corrected that they now prefer {o} as their drink.",
    },
    {
        "relation": "prefers_cuisine",
        "type": "preference",
        "values": ["Sichuan", "Cantonese", "Italian", "Japanese"],
        "direct": "What cuisine does {s} prefer?",
        "partial": "{s} mentioned a cuisine preference.",
        "associative": "Which food style is associated with {s}?",
        "assert": "{s} said they prefer {o} food.",
        "update": "{s} corrected that they now prefer {o} food.",
    },
    {
        "relation": "lives_in",
        "type": "fact",
        "values": ["Shanghai", "Beijing", "Shenzhen", "Hangzhou"],
        "direct": "Which city does {s} live in?",
        "partial": "{s} mentioned a home city.",
        "associative": "Where is {s} based?",
        "assert": "{s} said they live in {o}.",
        "update": "{s} moved and now lives in {o}.",
    },
    {
        "relation": "works_on",
        "type": "state",
        "values": ["the quarterly report", "the client invoice", "the slide deck", "the data audit"],
        "direct": "What is {s} working on?",
        "partial": "{s} mentioned a current work item.",
        "associative": "Which task is currently assigned to {s}?",
        "assert": "{s} is working on {o}.",
        "update": "{s} switched and is now working on {o}.",
    },
    {
        "relation": "uses_tool",
        "type": "procedure",
        "values": ["the calendar", "the browser", "the editor", "the terminal"],
        "direct": "Which tool does {s} use?",
        "partial": "{s} mentioned a tool they use.",
        "associative": "What instrument does {s} rely on for the task?",
        "assert": "{s} uses {o} for the task.",
        "update": "{s} stopped the previous tool and now uses {o}.",
    },
    {
        "relation": "allergic_to",
        "type": "fact",
        "values": ["peanuts", "shellfish", "pollen", "dust"],
        "direct": "What is {s} allergic to?",
        "partial": "{s} mentioned an allergy.",
        "associative": "Which allergen affects {s}?",
        "assert": "{s} said they are allergic to {o}.",
        "update": "{s} corrected the allergy record to {o}.",
    },
]

ABSTRACTS = [
    {"error": "missing attachment", "recovery": "attach the file and resubmit"},
    {"error": "stale credentials", "recovery": "refresh the token and retry"},
    {"error": "locked record", "recovery": "request edit access and retry"},
    {"error": "empty required field", "recovery": "fill the required field and resubmit"},
]
EPISODE_TASKS = ["quarterly report", "client invoice", "slide deck"]
NOISE = [
    "The weather is clear and no task state changed.",
    "The agent opened the dashboard and closed it without edits.",
    "A notification arrived and was dismissed.",
    "Network latency was normal and no record was written.",
]
SCHEDULE = [
    ("noise", None),
    ("old", 0),
    ("old", 1),
    ("mention", 2),
    ("mention", 3),
    ("new", 0),
    ("noise", None),
    ("new", 1),
    ("mention", 2),
    ("new", 0),
    ("mention", 3),
    ("new", 1),
]
QUERY_TYPES = ("direct", "partial", "associative")
TRAIN_QUOTA = {
    "CONSOLIDATE": 500,
    "EDIT": 600,
    "RECALL": 500,
    "ABSTRACT": 400,
}


def split_of(trajectory_id: str, seed: int) -> str:
    digest = hashlib.sha256(f"{seed}:{trajectory_id}".encode()).hexdigest()
    bucket = int(digest[:8], 16) % 100
    if bucket < 80:
        return "train"
    if bucket < 90:
        return "dev"
    return "test"


def _timestamp(index: int) -> str:
    return f"2024-03-01T{index:02d}:00:00"


def _other_value(values: list[str], current: str, salt: int) -> str:
    for offset in range(1, len(values) + 1):
        candidate = values[(salt + offset) % len(values)]
        if candidate != current:
            return candidate
    raise RuntimeError("relation needs two distinct values")


def _build_trajectory(index: int) -> dict[str, Any]:
    subject = f"user_{index:04d}"
    trajectory_id = f"traj_{index:04d}"
    task_id = f"task_{index:04d}"
    chosen = [RELATIONS[(index + offset) % len(RELATIONS)] for offset in range(4)]
    slots = []
    for slot_index, relation in enumerate(chosen):
        initial = relation["values"][(index + slot_index) % len(relation["values"])]
        updated = _other_value(relation["values"], initial, index + slot_index)
        slots.append(
            {
                "relation": relation,
                "initial": initial,
                "updated": updated,
                "changes": slot_index < 2,
            }
        )

    events: list[dict[str, Any]] = []
    restated: set[int] = set()
    for step, (kind, slot_index) in enumerate(SCHEDULE):
        event_id = f"evt_{index:04d}_{step:03d}"
        timestamp = _timestamp(step)
        if kind == "noise":
            events.append(
                {
                    "event_id": event_id,
                    "trajectory_id": trajectory_id,
                    "timestamp": timestamp,
                    "actor": subject,
                    "action": "observe",
                    "observation": None,
                    "result": "no_state_change",
                    "task_id": task_id,
                    "text": NOISE[(index + step) % len(NOISE)],
                }
            )
            continue
        slot = slots[slot_index]
        relation = slot["relation"]
        if kind == "new":
            obj = slot["updated"]
            template = relation["assert"] if slot_index in restated else relation["update"]
            restated.add(slot_index)
        else:
            obj = slot["initial"]
            template = relation["assert"]
        events.append(
            {
                "event_id": event_id,
                "trajectory_id": trajectory_id,
                "timestamp": timestamp,
                "actor": subject,
                "action": "assert_fact",
                "observation": {
                    "subject": subject,
                    "relation": relation["relation"],
                    "object": obj,
                    "type": relation["type"],
                },
                "result": "recorded",
                "task_id": task_id,
                "text": template.format(s=subject, o=obj),
            }
        )

    cut = next(pos for pos, (kind, _) in enumerate(SCHEDULE) if kind == "new")
    old_events = events[:cut]
    new_events = events[cut:]
    old_memories = latest_active_facts(old_events)
    gold_memories = latest_active_facts(events)
    operations = operations_between(old_memories, new_events)

    rule = ABSTRACTS[index % len(ABSTRACTS)]
    episodes = []
    for episode_index, task_name in enumerate(EPISODE_TASKS):
        episode_id = f"evt_{index:04d}_ep{episode_index}"
        episodes.append(
            {
                "event_id": episode_id,
                "trajectory_id": trajectory_id,
                "timestamp": _timestamp(20 + episode_index),
                "actor": subject,
                "action": "episode",
                "observation": {
                    "error": rule["error"],
                    "recovery": rule["recovery"],
                    "task_name": task_name,
                },
                "result": "recovered",
                "task_id": f"{task_id}_abstract",
                "text": (
                    f"{subject} tried to submit the {task_name}, "
                    f"hit the error '{rule['error']}', then recovered by {rule['recovery']}."
                ),
            }
        )
    rule_memory = make_memory(
        memory_id=f"mem_{subject}_recovery_rule",
        mem_type="causal_rule",
        subject=subject,
        relation="recovery_rule",
        obj=f"if '{rule['error']}' happens during submission, {rule['recovery']}",
        valid_from=episodes[0]["timestamp"],
        source_event_ids=[episode["event_id"] for episode in episodes],
    )
    query_slot = index % 4
    query_relation = slots[query_slot]["relation"]
    query_type = QUERY_TYPES[index % len(QUERY_TYPES)]
    query = query_relation[query_type].format(s=subject)
    gold_recall = next(
        memory for memory in gold_memories if memory["relation"] == query_relation["relation"]
    )
    return {
        "trajectory_id": trajectory_id,
        "subject": subject,
        "events": events,
        "old_events": old_events,
        "new_events": new_events,
        "old_memories": old_memories,
        "gold_memories": gold_memories,
        "operations": operations,
        "episodes": episodes,
        "rule_memory": rule_memory,
        "query": query,
        "query_type": query_type,
        "gold_recall": gold_recall,
    }


def _sample_shell(trajectory: dict[str, Any], task: str, split: str) -> dict[str, Any]:
    return {
        "sample_id": f"{split}_{task}_{trajectory['trajectory_id']}",
        "task": task,
        "trajectory_id": trajectory["trajectory_id"],
        "split": split,
    }


def _recall_candidates(
    sample_pool: list[dict[str, Any]],
    gold: dict[str, Any],
    rng: random.Random,
    k: int = 7,
) -> list[dict[str, Any]]:
    """Gold, the same person's other facts, then people from the same split.

    Same-person facts share the subject token, so a query has to use the
    relation, not just the name.
    """
    same_person = [
        memory
        for memory in sample_pool
        if memory["subject"] == gold["subject"] and memory["memory_id"] != gold["memory_id"]
    ]
    others = [memory for memory in sample_pool if memory["subject"] != gold["subject"]]
    rng.shuffle(others)
    chosen = [gold, *same_person, *others[: max(0, k - len(same_person))]]
    rng.shuffle(chosen)
    return chosen


def generate_dataset(
    n_trajectories: int = 1000,
    seed: int = 42,
    train_quota: dict[str, int] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    quota = TRAIN_QUOTA if train_quota is None else train_quota
    trajectories = [_build_trajectory(index) for index in range(n_trajectories)]
    by_split: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for trajectory in trajectories:
        by_split[split_of(trajectory["trajectory_id"], seed)].append(trajectory)

    samples: list[dict[str, Any]] = []
    for split, group in by_split.items():
        pool = [memory for trajectory in group for memory in trajectory["gold_memories"]]
        for trajectory in group:
            consolidate = _sample_shell(trajectory, "CONSOLIDATE", split)
            consolidate["events"] = trajectory["events"]
            consolidate["gold_memories"] = trajectory["gold_memories"]
            consolidate["prompt"] = consolidate_prompt(trajectory["events"])
            consolidate["target"] = dumps({"memories": trajectory["gold_memories"]})
            samples.append(consolidate)

            edit = _sample_shell(trajectory, "EDIT", split)
            edit["events"] = trajectory["events"]
            edit["old_memories"] = trajectory["old_memories"]
            edit["new_events"] = trajectory["new_events"]
            edit["gold_operations"] = trajectory["operations"]
            edit["gold_memories"] = apply_operations(
                trajectory["old_memories"], trajectory["operations"]
            )
            edit["prompt"] = edit_prompt(trajectory["old_memories"], trajectory["new_events"])
            edit["target"] = dumps({"operations": trajectory["operations"]})
            samples.append(edit)

            rng = random.Random(f"{seed}:{trajectory['trajectory_id']}:recall")
            candidates = _recall_candidates(pool, trajectory["gold_recall"], rng)
            recall = _sample_shell(trajectory, "RECALL", split)
            recall["query"] = trajectory["query"]
            recall["query_type"] = trajectory["query_type"]
            recall["candidates"] = candidates
            recall["gold_memory_ids"] = [trajectory["gold_recall"]["memory_id"]]
            recall["gold_source_ids"] = list(trajectory["gold_recall"]["source_event_ids"])
            recall["prompt"] = recall_prompt(trajectory["query"], candidates)
            recall["target"] = dumps(
                {
                    "memory_ids": recall["gold_memory_ids"],
                    "source_event_ids": recall["gold_source_ids"],
                }
            )
            samples.append(recall)

            abstract = _sample_shell(trajectory, "ABSTRACT", split)
            abstract["events"] = trajectory["episodes"]
            abstract["gold_memories"] = [trajectory["rule_memory"]]
            abstract["prompt"] = abstract_prompt(trajectory["episodes"])
            abstract["target"] = dumps({"memories": [trajectory["rule_memory"]]})
            samples.append(abstract)

    kept: list[dict[str, Any]] = []
    train_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for sample in samples:
        if sample["split"] == "train":
            train_groups[sample["task"]].append(sample)
        else:
            kept.append(sample)
    rng = random.Random(seed)
    quota_met = True
    for task, group in train_groups.items():
        group = sorted(group, key=lambda sample: sample["sample_id"])
        rng.shuffle(group)
        limit = quota.get(task, len(group))
        if len(group) < limit:
            quota_met = False
            kept.extend(group)
        else:
            kept.extend(group[:limit])
    kept.sort(key=lambda sample: sample["sample_id"])
    return {"samples": kept, "quota_met": quota_met, "seed": seed, "n_trajectories": n_trajectories}


def write_dataset(dataset: dict[str, Any], out_dir: str | Path) -> dict[str, Any]:
    out = Path(out_dir)
    sft = out / "sft"
    sft.mkdir(parents=True, exist_ok=True)
    samples = dataset["samples"]
    with (out / "samples.jsonl").open("w", encoding="utf-8") as handle:
        for sample in samples:
            handle.write(json.dumps(sample, ensure_ascii=False, sort_keys=True) + "\n")

    def write_messages(path: Path, split: str) -> int:
        count = 0
        with path.open("w", encoding="utf-8") as handle:
            for sample in samples:
                if sample["split"] != split:
                    continue
                row = {
                    "messages": [
                        {"role": "user", "content": sample["prompt"]},
                        {"role": "assistant", "content": sample["target"]},
                    ]
                }
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                count += 1
        return count

    # The trainer's eval split is dev. The test split stays out of SFT.
    train_count = write_messages(sft / "train.jsonl", "train")
    dev_count = write_messages(sft / "test.jsonl", "dev")
    counts: dict[str, int] = defaultdict(int)
    for sample in samples:
        counts[f"{sample['split']}:{sample['task']}"] += 1
    manifest = {
        "seed": dataset["seed"],
        "n_trajectories": dataset["n_trajectories"],
        "quota_met": dataset["quota_met"],
        "train_messages": train_count,
        "dev_messages_as_test": dev_count,
        "counts": dict(sorted(counts.items())),
        "label_source": "program_state",
        "held_out_from_sft": "test",
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return manifest
