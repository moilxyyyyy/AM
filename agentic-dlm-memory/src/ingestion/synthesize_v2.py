"""MemOps V2 simulator.

V1 generation is unchanged. V2 gold targets are drafts and minimal patches,
not full memory records.
"""

from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

from ingestion.synthesize import NOISE, RELATIONS, _other_value, _timestamp, split_of
from memory.consolidate import latest_active_facts
from memory.edit import operations_between_v2
from memory.patch_applier import apply_edit_patch
from memory.prompts import consolidate_prompt_v2, edit_prompt_v2
from memory.schema import dumps, fact_key, memory_to_draft
from memory.validator import validate_consolidation_output_v2, validate_edit_output_v2

SCHEMA_VERSION = "2.0"
DATASET_VERSION = "memops-v2.0"
SCENARIOS = (
    "replace_multi",
    "replace_single",
    "add_only",
    "add_and_replace",
    "noop_duplicate",
    "noop_noise",
)
TEXT_PREFIXES = ("", "Update: ", "Logged: ")
TRAIN_QUOTA_V2 = {"CONSOLIDATE": 1000, "EDIT": 1000}
FORBIDDEN_TARGET_KEYS = {
    "memory_id",
    "version",
    "valid_from",
    "valid_to",
    "confidence",
    "links",
    "status",
}


def assign_scenarios(ids_by_split: dict[str, list[str]], seed: int) -> dict[str, str]:
    """Round-robin inside each split so every split sees every scenario."""
    assigned: dict[str, str] = {}
    start = seed % len(SCENARIOS)
    for trajectory_ids in ids_by_split.values():
        for offset, trajectory_id in enumerate(sorted(trajectory_ids)):
            assigned[trajectory_id] = SCENARIOS[(start + offset) % len(SCENARIOS)]
    return assigned


def _slots(index: int) -> list[dict[str, Any]]:
    chosen = [RELATIONS[(index + offset) % len(RELATIONS)] for offset in range(4)]
    slots = []
    for slot_index, relation in enumerate(chosen):
        initial = relation["values"][(index + slot_index) % len(relation["values"])]
        updated = _other_value(relation["values"], initial, index + slot_index)
        slots.append({"relation": relation, "initial": initial, "updated": updated})
    return slots


def _assert_event(
    index: int,
    step: int,
    subject: str,
    trajectory_id: str,
    task_id: str,
    slot: dict[str, Any],
    value_name: str,
    template_name: str,
    seed: int,
) -> dict[str, Any]:
    relation = slot["relation"]
    obj = slot[value_name]
    text = TEXT_PREFIXES[(seed + index + step) % len(TEXT_PREFIXES)] + relation[template_name].format(
        s=subject, o=obj
    )
    return {
        "event_id": f"evt_{index:04d}_{step:03d}",
        "trajectory_id": trajectory_id,
        "timestamp": _timestamp(step),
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
        "text": text,
    }


def _noise_event(index: int, step: int, subject: str, trajectory_id: str, task_id: str) -> dict[str, Any]:
    return {
        "event_id": f"evt_{index:04d}_{step:03d}",
        "trajectory_id": trajectory_id,
        "timestamp": _timestamp(step),
        "actor": subject,
        "action": "observe",
        "observation": None,
        "result": "no_state_change",
        "task_id": task_id,
        "text": NOISE[(index + step) % len(NOISE)],
    }


def _plan(scenario: str) -> tuple[list[int], list[tuple[str, int | None, str | None, str | None]]]:
    if scenario == "replace_multi":
        return [0, 1, 2, 3], [
            ("fact", 0, "updated", "update"),
            ("fact", 1, "updated", "update"),
            ("noise", None, None, None),
        ]
    if scenario == "replace_single":
        return [0, 1, 2, 3], [
            ("fact", 0, "updated", "update"),
            ("fact", 1, "initial", "assert"),
            ("noise", None, None, None),
        ]
    if scenario == "add_only":
        return [0, 1, 2], [
            ("fact", 3, "initial", "assert"),
            ("fact", 0, "initial", "assert"),
            ("noise", None, None, None),
        ]
    if scenario == "add_and_replace":
        return [0, 1, 2], [
            ("fact", 0, "updated", "update"),
            ("fact", 3, "initial", "assert"),
            ("noise", None, None, None),
        ]
    if scenario == "noop_duplicate":
        return [0, 1, 2, 3], [
            ("fact", 0, "initial", "assert"),
            ("noise", None, None, None),
        ]
    if scenario == "noop_noise":
        return [0, 1, 2, 3], [
            ("noise", None, None, None),
            ("noise", None, None, None),
        ]
    raise ValueError(f"unknown scenario {scenario}")


def build_trajectory_v2(index: int, scenario: str, seed: int) -> dict[str, Any]:
    subject = f"user_{index:04d}"
    trajectory_id = f"traj_{index:04d}"
    task_id = f"task_{index:04d}"
    slots = _slots(index)
    old_slots, new_steps = _plan(scenario)
    events: list[dict[str, Any]] = []
    step = 0
    events.append(_noise_event(index, step, subject, trajectory_id, task_id))
    step += 1
    for slot_index in old_slots:
        events.append(
            _assert_event(index, step, subject, trajectory_id, task_id, slots[slot_index], "initial", "assert", seed)
        )
        step += 1
    old_count = len(events)
    for kind, slot_index, value_name, template_name in new_steps:
        if kind == "noise":
            events.append(_noise_event(index, step, subject, trajectory_id, task_id))
        else:
            events.append(
                _assert_event(
                    index,
                    step,
                    subject,
                    trajectory_id,
                    task_id,
                    slots[slot_index],
                    value_name,
                    template_name,
                    seed,
                )
            )
        step += 1
    old_events = events[:old_count]
    new_events = events[old_count:]
    old_memories = latest_active_facts(old_events)
    operations = operations_between_v2(old_memories, new_events)
    final_state = apply_edit_patch(old_memories, {"operations": operations}, new_events)
    return {
        "trajectory_id": trajectory_id,
        "subject": subject,
        "scenario_type": scenario,
        "events": events,
        "old_memories": old_memories,
        "new_events": new_events,
        "gold_memories": latest_active_facts(events),
        "operations": operations,
        "final_state": final_state,
    }


def _select_train(pairs: list[tuple[str, str]], quota: int, seed: int) -> tuple[set[str], bool]:
    grouped: dict[str, list[str]] = defaultdict(list)
    for trajectory_id, scenario in pairs:
        grouped[scenario].append(trajectory_id)
    if any(scenario not in grouped for scenario in SCENARIOS):
        return {trajectory_id for trajectory_id, _ in pairs}, False
    selected: dict[str, list[str]] = {}
    for scenario in SCENARIOS:
        ordered = sorted(grouped[scenario])
        rng = random.Random(f"{seed}:{scenario}")
        rng.shuffle(ordered)
        selected[scenario] = ordered
    total = sum(len(ids) for ids in selected.values())
    if total < quota:
        return {trajectory_id for ids in selected.values() for trajectory_id in ids}, False
    drop = total - quota
    while drop:
        scenario = max(SCENARIOS, key=lambda name: (len(selected[name]), name))
        if len(selected[scenario]) <= 1:
            return {trajectory_id for ids in selected.values() for trajectory_id in ids}, False
        selected[scenario].pop()
        drop -= 1
    kept = {trajectory_id for ids in selected.values() for trajectory_id in ids}
    return kept, len(kept) == quota


def generate_dataset_v2(
    n_trajectories: int = 1250,
    seed: int = 42,
    train_quota: dict[str, int] | None = None,
) -> dict[str, Any]:
    quota = dict(TRAIN_QUOTA_V2 if train_quota is None else train_quota)
    ids_by_split: dict[str, list[str]] = defaultdict(list)
    for index in range(n_trajectories):
        trajectory_id = f"traj_{index:04d}"
        ids_by_split[split_of(trajectory_id, seed)].append(trajectory_id)
    scenarios = assign_scenarios(ids_by_split, seed)
    split_before = {split: len(ids) for split, ids in sorted(ids_by_split.items())}
    consolidate_quota = int(quota.get("CONSOLIDATE", len(ids_by_split["train"])))
    edit_quota = int(quota.get("EDIT", len(ids_by_split["train"])))
    train_pairs = [(trajectory_id, scenarios[trajectory_id]) for trajectory_id in ids_by_split["train"]]
    selected, quota_met = _select_train(train_pairs, consolidate_quota, seed)
    if consolidate_quota != edit_quota or len(selected) != edit_quota:
        quota_met = False
    samples: list[dict[str, Any]] = []
    for index in range(n_trajectories):
        trajectory_id = f"traj_{index:04d}"
        split = split_of(trajectory_id, seed)
        if split == "train" and trajectory_id not in selected:
            continue
        trajectory = build_trajectory_v2(index, scenarios[trajectory_id], seed)
        consolidate = {
            "schema_version": SCHEMA_VERSION,
            "dataset_version": DATASET_VERSION,
            "sample_id": f"{split}_CONSOLIDATE_{trajectory_id}",
            "trajectory_id": trajectory_id,
            "split": split,
            "task": "CONSOLIDATE",
            "scenario_type": trajectory["scenario_type"],
            "events": trajectory["events"],
            "gold_memories": trajectory["gold_memories"],
            "prompt": consolidate_prompt_v2(trajectory["events"]),
            "target": dumps({"memories": [memory_to_draft(memory) for memory in trajectory["gold_memories"]]}),
        }
        edit = {
            "schema_version": SCHEMA_VERSION,
            "dataset_version": DATASET_VERSION,
            "sample_id": f"{split}_EDIT_{trajectory_id}",
            "trajectory_id": trajectory_id,
            "split": split,
            "task": "EDIT",
            "scenario_type": trajectory["scenario_type"],
            "old_memories": trajectory["old_memories"],
            "new_events": trajectory["new_events"],
            "gold_operations": trajectory["operations"],
            "gold_memories": trajectory["final_state"],
            "prompt": edit_prompt_v2(trajectory["old_memories"], trajectory["new_events"]),
            "target": dumps({"operations": trajectory["operations"]}),
        }
        samples.extend((consolidate, edit))
    samples.sort(key=lambda sample: sample["sample_id"])
    return {
        "samples": samples,
        "quota_met": quota_met,
        "seed": seed,
        "n_trajectories": n_trajectories,
        "train_quota": quota,
        "split_before_quota": split_before,
        "scenarios": scenarios,
    }


def _iter_keys(value: Any) -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            found.append(str(key))
            found.extend(_iter_keys(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(_iter_keys(child))
    return found


def validate_dataset_v2(dataset: dict[str, Any]) -> list[str]:
    """Return hard failures. An empty list means the gold set is internally consistent."""
    errors: list[str] = []
    samples = dataset["samples"]
    splits: dict[str, set[str]] = defaultdict(set)
    scenarios: dict[str, set[str]] = defaultdict(set)
    for sample in samples:
        splits[sample["split"]].add(sample["trajectory_id"])
        if sample["task"] == "EDIT":
            scenarios[sample["split"]].add(sample["scenario_type"])
        try:
            target = json.loads(sample["target"])
        except json.JSONDecodeError as exc:
            errors.append(f"{sample['sample_id']}: target is not JSON ({exc})")
            continue
        forbidden = FORBIDDEN_TARGET_KEYS & set(_iter_keys(target))
        if forbidden:
            errors.append(f"{sample['sample_id']}: target contains {sorted(forbidden)}")
        if sample["task"] == "CONSOLIDATE":
            draft_errors = validate_consolidation_output_v2(target, sample["events"])
            if draft_errors:
                errors.append(f"{sample['sample_id']}: {draft_errors[0]}")
            continue
        patch_errors = validate_edit_output_v2(target, sample["old_memories"], sample["new_events"])
        if patch_errors:
            errors.append(f"{sample['sample_id']}: {patch_errors[0]}")
            continue
        try:
            state = apply_edit_patch(sample["old_memories"], target, sample["new_events"])
        except Exception as exc:  # gold must apply; keep the dataset error specific
            errors.append(f"{sample['sample_id']}: gold patch failed to apply ({exc})")
            continue
        got = sorted(
            fact_key(memory)
            for memory in state
            if memory.get("status", "active") == "active"
        )
        expected = sorted(
            fact_key(memory)
            for memory in sample["gold_memories"]
            if memory.get("status", "active") == "active"
        )
        if got != expected:
            errors.append(f"{sample['sample_id']}: active facts diverged from gold final state")
        if sample["scenario_type"] in {"noop_duplicate", "noop_noise"} and target["operations"] != []:
            errors.append(f"{sample['sample_id']}: noop patch is not empty")
        if sample["scenario_type"] == "add_only" and any(op["op"] == "supersede" for op in target["operations"]):
            errors.append(f"{sample['sample_id']}: add_only contains supersede")
        if sample["scenario_type"] == "replace_single" and [op["op"] for op in target["operations"]] != [
            "supersede",
            "add",
        ]:
            errors.append(f"{sample['sample_id']}: replace_single is not one pair")
        if sample["scenario_type"] == "replace_multi" and sum(op["op"] == "supersede" for op in target["operations"]) < 2:
            errors.append(f"{sample['sample_id']}: replace_multi has fewer than two replacements")
    for left, right in (("train", "dev"), ("train", "test"), ("dev", "test")):
        if splits[left] & splits[right]:
            errors.append(f"trajectory overlap between {left} and {right}")
    for split, seen in scenarios.items():
        missing = [scenario for scenario in SCENARIOS if scenario not in seen]
        if missing:
            errors.append(f"{split} is missing scenarios {missing}")
    return errors


def write_dataset_v2(dataset: dict[str, Any], out_dir: str | Path) -> dict[str, Any]:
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

    train_count = write_messages(sft / "train.jsonl", "train")
    dev_count = write_messages(sft / "test.jsonl", "dev")
    counts: dict[str, int] = defaultdict(int)
    scenario_counts: dict[str, int] = defaultdict(int)
    kept_splits: dict[str, set[str]] = defaultdict(set)
    for sample in samples:
        counts[f"{sample['split']}:{sample['task']}"] += 1
        kept_splits[sample["split"]].add(sample["trajectory_id"])
        if sample["task"] == "EDIT":
            scenario_counts[f"{sample['split']}:{sample['scenario_type']}"] += 1
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "dataset_version": DATASET_VERSION,
        "seed": dataset["seed"],
        "n_trajectories": dataset["n_trajectories"],
        "quota_met": dataset["quota_met"],
        "train_quota": dataset["train_quota"],
        "train_messages": train_count,
        "dev_messages_as_test": dev_count,
        "held_out_from_sft": "test",
        "sft_test_file_split": "dev",
        "label_source": "program_state",
        "split_before_quota": dataset["split_before_quota"],
        "trajectory_counts": {split: len(ids) for split, ids in sorted(kept_splits.items())},
        "counts": dict(sorted(counts.items())),
        "scenario_counts": dict(sorted(scenario_counts.items())),
        "build_args": {
            "trajectories": dataset["n_trajectories"],
            "seed": dataset["seed"],
            "train_quota": dataset["train_quota"],
        },
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return manifest
