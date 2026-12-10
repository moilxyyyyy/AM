"""V2 schema, patch application, dataset, and scoring tests."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evaluation.generative import score_generation, summarize
from ingestion.store import MemoryStore
from ingestion.synthesize_v2 import (
    SCENARIOS,
    FORBIDDEN_TARGET_KEYS,
    generate_dataset_v2,
    validate_dataset_v2,
    write_dataset_v2,
)
from memory.edit import apply_operations, operations_between
from memory.patch_applier import PatchApplyError, apply_edit_patch
from memory.prompts import consolidate_prompt, consolidate_prompt_v2, edit_prompt, edit_prompt_v2
from memory.schema import (
    MEMORY_SCHEMA,
    MEMORY_TYPES,
    dumps,
    make_memory,
    memory_id_for,
    memory_to_draft,
)
from memory.validator import (
    validate_consolidation_output_v2,
    validate_edit_output_v2,
    validate_memory,
    validate_memory_draft_v2,
    validate_output,
)


def _event(event_id, timestamp, subject="user_0001", relation="prefers_drink", obj="tea", action="assert_fact"):
    event = {
        "event_id": event_id,
        "trajectory_id": "traj_test",
        "timestamp": timestamp,
        "actor": subject,
        "action": action,
        "observation": None,
        "result": "recorded" if action == "assert_fact" else "no_state_change",
        "task_id": "task_test",
        "text": f"{subject} {relation} {obj}",
    }
    if action == "assert_fact":
        event["observation"] = {
            "subject": subject,
            "relation": relation,
            "object": obj,
            "type": "preference",
        }
    return event


def _draft(event_id="e1", obj="tea"):
    return {
        "type": "preference",
        "subject": "user_0001",
        "relation": "prefers_drink",
        "object": obj,
        "source_event_ids": [event_id],
    }


def _memory(obj="coffee", version=1, status="active", valid_from="2024-03-01T01:00:00", memory_id=None):
    return make_memory(
        memory_id=memory_id or "mem_user_0001_prefers_drink",
        mem_type="preference",
        subject="user_0001",
        relation="prefers_drink",
        obj=obj,
        valid_from=valid_from,
        source_event_ids=["e0"],
        version=version,
        status=status,
    )


def _add(obj="tea", event_id="e2", target=None):
    return {
        "op": "add",
        "target_memory_id": target,
        "source_event_ids": [event_id],
        "payload": {
            "type": "preference",
            "subject": "user_0001",
            "relation": "prefers_drink",
            "object": obj,
        },
    }


def _replace(obj="tea", event_id="e2", target="mem_user_0001_prefers_drink"):
    return [
        {
            "op": "supersede",
            "target_memory_id": target,
            "source_event_ids": [event_id],
            "payload": {},
        },
        _add(obj, event_id, target),
    ]


def test_v1_schema_and_prompts_still_work():
    memory = make_memory(
        memory_id="mem_user_0001_lives_in",
        mem_type="fact",
        subject="user_0001",
        relation="lives_in",
        obj="Shanghai",
        valid_from="2024-03-01T00:00:00",
        source_event_ids=["e1"],
    )
    assert memory["confidence"] == 1.0
    assert validate_memory(memory, {"e1"}) == []
    assert "memory_id" in MEMORY_SCHEMA["required"]
    prompt = edit_prompt([memory], [_event("e2", "2024-03-01T02:00:00")])
    assert "update|supersede|deprecate|link" in prompt
    assert "memories" in consolidate_prompt([_event("e1", "2024-03-01T01:00:00")])


def test_draft_schema_accepts_one_atomic_fact_and_rejects_bad_shapes():
    events = [_event("e1", "2024-03-01T01:00:00")]
    event_map = {events[0]["event_id"]: events[0]}
    assert validate_memory_draft_v2(_draft(), event_map) == []
    missing = dict(_draft())
    del missing["object"]
    extra = dict(_draft(), confidence=1)
    wrong_type = dict(_draft(), type="not-a-type")
    empty_subject = dict(_draft(), subject="")
    empty_sources = dict(_draft(), source_event_ids=[])
    assert validate_memory_draft_v2(missing, event_map)
    assert validate_memory_draft_v2(extra, event_map)
    assert validate_memory_draft_v2(wrong_type, event_map)
    assert validate_memory_draft_v2(empty_subject, event_map)
    assert validate_memory_draft_v2(empty_sources, event_map)
    assert memory_to_draft(_memory())["source_event_ids"] == ["e0"]
    assert set(memory_to_draft(_memory())) == {"type", "subject", "relation", "object", "source_event_ids"}


def test_v2_prompts_state_the_protocol():
    events = [_event("e1", "2024-03-01T01:00:00")]
    consolidate = consolidate_prompt_v2(events)
    assert '{"memories": []}' in consolidate
    for field in ("type", "subject", "relation", "object", "source_event_ids"):
        assert field in consolidate
    for name in MEMORY_TYPES:
        assert name in consolidate
    edit = edit_prompt_v2([_memory()], [_event("e2", "2024-03-01T02:00:00", obj="tea")])
    assert '"add"' in edit and '"supersede"' in edit
    assert "target_memory_id\": null" in edit or '"target_memory_id": null' in edit
    assert '"payload": {}' in edit
    assert '{"operations": []}' in edit
    assert "update|deprecate|link" not in edit


def test_consolidation_validator_checks_evidence_not_just_ids():
    good = [_event("e1", "2024-03-01T01:00:00")]
    assert validate_consolidation_output_v2({"memories": [_draft()]}, good) == []
    assert validate_consolidation_output_v2({"memories": []}, good) == []
    unknown = validate_consolidation_output_v2({"memories": [_draft("missing")]}, good)
    assert any("unknown event" in error for error in unknown)
    noise = [_event("n1", "2024-03-01T01:00:00", action="observe")]
    observed = validate_consolidation_output_v2({"memories": [_draft("n1")]}, noise)
    assert any("not an assert_fact" in error for error in observed)
    mismatched = validate_consolidation_output_v2({"memories": [_draft(obj="coffee")]}, good)
    assert any("does not support" in error for error in mismatched)


def test_edit_validator_accepts_add_and_replacement_and_rejects_bad_pairs():
    old = [_memory()]
    new = [_event("e2", "2024-03-01T02:00:00", obj="tea")]
    fresh = [_event("e2", "2024-03-01T02:00:00", relation="lives_in", obj="Shanghai")]
    fresh[0]["observation"]["type"] = "fact"
    add_new = _add("Shanghai", "e2")
    add_new["payload"] = {
        "type": "fact",
        "subject": "user_0001",
        "relation": "lives_in",
        "object": "Shanghai",
    }
    assert validate_edit_output_v2({"operations": [add_new]}, old, fresh) == []
    assert validate_edit_output_v2({"operations": _replace()}, old, new) == []
    assert validate_edit_output_v2({"operations": []}, old, new) == []

    isolated = validate_edit_output_v2({"operations": [_replace()[0]]}, old, new)
    assert any("isolated supersede" in error for error in isolated)
    isolated_add = validate_edit_output_v2({"operations": [_add("tea", "e2", "mem_user_0001_prefers_drink")]}, old, new)
    assert any("isolated add" in error for error in isolated_add)
    bad_target = _replace()
    bad_target[1]["target_memory_id"] = "mem_other"
    assert any("target" in error for error in validate_edit_output_v2({"operations": bad_target}, old, new))
    bad_sources = _replace()
    bad_sources[1]["source_event_ids"] = ["e9"]
    assert any("source_event_ids" in error for error in validate_edit_output_v2({"operations": bad_sources}, old, new))
    repeated = validate_edit_output_v2({"operations": [_replace()[0], _replace()[1], *_replace()]}, old, new)
    assert any("repeats" in error for error in repeated)
    unknown = _replace(target="mem_missing")
    assert any("unknown or inactive" in error for error in validate_edit_output_v2({"operations": unknown}, old, new))
    inactive = [_memory(status="superseded")]
    assert any("unknown or inactive" in error for error in validate_edit_output_v2({"operations": _replace()}, inactive, new))
    for op in ("update", "deprecate", "link"):
        rejected = validate_edit_output_v2(
            {"operations": [{"op": op, "target_memory_id": "mem_user_0001_prefers_drink", "source_event_ids": ["e2"], "payload": {}}]},
            old,
            new,
        )
        assert rejected
    same_time = [_event("e2", "2024-03-01T01:00:00", obj="tea")]
    assert any("valid_from" in error for error in validate_edit_output_v2({"operations": _replace()}, old, same_time))
    earlier = [_event("e2", "2024-03-01T00:00:00", obj="tea")]
    assert any("valid_from" in error for error in validate_edit_output_v2({"operations": _replace()}, old, earlier))


def test_patch_applier_versions_noop_and_replay():
    old = [
        _memory(),
        make_memory(
            memory_id="mem_user_0001_lives_in",
            mem_type="fact",
            subject="user_0001",
            relation="lives_in",
            obj="Shanghai",
            valid_from="2024-03-01T01:00:00",
            source_event_ids=["e0"],
        ),
    ]
    snapshot = json.dumps(old, sort_keys=True)
    new_fact = [_event("e2", "2024-03-01T02:00:00", relation="works_on", obj="the quarterly report")]
    new_fact[0]["observation"]["type"] = "state"
    add = {
        "op": "add",
        "target_memory_id": None,
        "source_event_ids": ["e2"],
        "payload": {
            "type": "state",
            "subject": "user_0001",
            "relation": "works_on",
            "object": "the quarterly report",
        },
    }
    added = apply_edit_patch(old, {"operations": [add]}, new_fact)
    created = next(memory for memory in added if memory["relation"] == "works_on")
    assert created["memory_id"] == memory_id_for("user_0001", "works_on")
    assert created["version"] == 1
    assert created["status"] == "active"
    assert created["confidence"] is None
    assert created["links"] == []
    assert json.dumps(old, sort_keys=True) == snapshot

    replaced = apply_edit_patch(old, {"operations": _replace()}, [_event("e2", "2024-03-01T02:00:00", obj="tea")])
    drink = [memory for memory in replaced if memory["memory_id"] == "mem_user_0001_prefers_drink"]
    assert [memory["version"] for memory in drink] == [1, 2]
    assert drink[0]["status"] == "superseded"
    assert drink[0]["valid_to"] == "2024-03-01T02:00:00"
    assert drink[1]["object"] == "tea" and drink[1]["version"] == 2
    home = next(memory for memory in replaced if memory["relation"] == "lives_in")
    assert home == old[1]

    noop = apply_edit_patch(old, {"operations": []}, [_event("n1", "2024-03-01T03:00:00", action="observe")])
    assert noop == old
    assert json.dumps(old, sort_keys=True) == snapshot

    replayed = apply_edit_patch(replaced, {"operations": _replace()}, [_event("e2", "2024-03-01T02:00:00", obj="tea")])
    assert [memory["version"] for memory in replayed if memory["memory_id"] == "mem_user_0001_prefers_drink"] == [1, 2]
    changed = json.loads(json.dumps(replaced))
    active = next(memory for memory in changed if memory["version"] == 2)
    active["object"] = "water"
    with pytest.raises(PatchApplyError):
        apply_edit_patch(changed, {"operations": _replace()}, [_event("e2", "2024-03-01T02:00:00", obj="tea")])
    with pytest.raises(PatchApplyError):
        apply_edit_patch(old, {"operations": [_replace()[0]]}, [_event("e2", "2024-03-01T02:00:00", obj="tea")])
    assert json.dumps(old, sort_keys=True) == snapshot


def test_normalized_id_collision_is_rejected():
    existing = make_memory(
        memory_id=memory_id_for("a b", "c"),
        mem_type="fact",
        subject="a b",
        relation="c",
        obj="one",
        valid_from="2024-03-01T01:00:00",
        source_event_ids=["e0"],
    )
    assert memory_id_for("a b", "c") == memory_id_for("a_b", "c")
    event = _event("e2", "2024-03-01T02:00:00", subject="a_b", relation="c", obj="two")
    event["observation"]["type"] = "fact"
    patch = {
        "operations": [
            {
                "op": "add",
                "target_memory_id": None,
                "source_event_ids": ["e2"],
                "payload": {"type": "fact", "subject": "a_b", "relation": "c", "object": "two"},
            }
        ]
    }
    with pytest.raises(PatchApplyError):
        apply_edit_patch([existing], patch, [event])
    assert existing["object"] == "one"


def test_sqlite_patch_commits_rolls_back_and_stores_null_confidence(tmp_path):
    store = MemoryStore(tmp_path / "memory.sqlite", tmp_path / "events.jsonl")
    old = [_memory()]
    store.add_memories(old)
    new = [_event("e2", "2024-03-01T02:00:00", obj="tea")]
    store.add_events(new)
    store.apply_patch({"operations": _replace()}, new)
    rows = store.all_memories()
    assert [(row["version"], row["status"], row["object"]) for row in rows] == [
        (1, "superseded", "coffee"),
        (2, "active", "tea"),
    ]
    assert rows[1]["confidence"] is None
    again = store.apply_patch({"operations": _replace()}, new)
    assert len(again) == 2
    assert len(store.all_memories()) == 2

    blocked = MemoryStore(tmp_path / "rollback.sqlite", tmp_path / "rollback.jsonl")
    blocked.add_memories([_memory()])
    blocked.conn.execute(
        """
        CREATE TRIGGER reject_insert BEFORE INSERT ON memories
        BEGIN
            SELECT RAISE(ABORT, 'boom');
        END
        """
    )
    before = blocked.all_memories()
    with pytest.raises(PatchApplyError):
        blocked.apply_patch({"operations": _replace()}, new)
    assert blocked.all_memories() == before
    store.close()
    blocked.close()


def test_v1_operation_shape_is_unchanged():
    old = [_memory()]
    new = [_event("e2", "2024-03-01T02:00:00", obj="tea")]
    ops = operations_between(old, new)
    assert ops[0]["op"] == "supersede"
    assert "status" in ops[0]["payload"]
    state = apply_operations(old, ops)
    assert any(memory.get("links") for memory in state)


def test_v2_dataset_is_reproducible_and_covers_scenarios(tmp_path):
    v1_manifest = ROOT / "data" / "memops_train" / "manifest.json"
    v1_before = v1_manifest.read_bytes()
    metrics = ROOT / "outputs" / "memops_dev" / "metrics.json"
    metrics_before = metrics.read_bytes() if metrics.exists() else None
    first = generate_dataset_v2(60, seed=42, train_quota={"CONSOLIDATE": 1, "EDIT": 1})
    second = generate_dataset_v2(60, seed=42, train_quota={"CONSOLIDATE": 1, "EDIT": 1})
    assert json.dumps(first["samples"], sort_keys=True) == json.dumps(second["samples"], sort_keys=True)

    dataset = generate_dataset_v2()
    assert dataset["quota_met"] is True
    assert dataset["split_before_quota"] == {"dev": 109, "test": 135, "train": 1006}
    errors = validate_dataset_v2(dataset)
    assert errors == []
    splits = {sample["split"] for sample in dataset["samples"]}
    assert splits == {"train", "dev", "test"}
    by_split: dict[str, set[str]] = {"train": set(), "dev": set(), "test": set()}
    counts: dict[str, int] = {}
    scenarios: dict[str, set[str]] = {"train": set(), "dev": set(), "test": set()}
    for sample in dataset["samples"]:
        by_split[sample["split"]].add(sample["trajectory_id"])
        counts[f"{sample['split']}:{sample['task']}"] = counts.get(f"{sample['split']}:{sample['task']}", 0) + 1
        if sample["task"] == "EDIT":
            scenarios[sample["split"]].add(sample["scenario_type"])
            target = json.loads(sample["target"])
            assert FORBIDDEN_TARGET_KEYS.isdisjoint(_keys(target))
            if sample["scenario_type"] in {"noop_duplicate", "noop_noise"}:
                assert target["operations"] == []
    assert by_split["train"].isdisjoint(by_split["dev"])
    assert by_split["train"].isdisjoint(by_split["test"])
    assert by_split["dev"].isdisjoint(by_split["test"])
    for split in ("train", "dev", "test"):
        assert scenarios[split] == set(SCENARIOS)
    assert counts["train:CONSOLIDATE"] == 1000
    assert counts["train:EDIT"] == 1000
    manifest = write_dataset_v2(dataset, tmp_path / "memops_v2")
    assert manifest["schema_version"] == "2.0"
    train_lines = (tmp_path / "memops_v2" / "sft" / "train.jsonl").read_text().splitlines()
    dev_lines = (tmp_path / "memops_v2" / "sft" / "test.jsonl").read_text().splitlines()
    assert len(train_lines) == 2000
    assert len(dev_lines) == counts["dev:CONSOLIDATE"] + counts["dev:EDIT"]
    sample_rows = [
        json.loads(line) for line in (tmp_path / "memops_v2" / "samples.jsonl").read_text().splitlines()
    ]
    assert any(row["split"] == "test" for row in sample_rows)
    dev_samples = [sample for sample in dataset["samples"] if sample["split"] == "dev"]
    written = [json.loads(line)["messages"][1]["content"] for line in dev_lines]
    assert written == [sample["target"] for sample in dev_samples]
    for content in written:
        assert FORBIDDEN_TARGET_KEYS.isdisjoint(_keys(json.loads(content)))
    assert v1_manifest.read_bytes() == v1_before
    if metrics_before is not None:
        assert metrics.read_bytes() == metrics_before


def _keys(value):
    found = set()
    if isinstance(value, dict):
        found.update(value)
        for child in value.values():
            found.update(_keys(child))
    elif isinstance(value, list):
        for child in value:
            found.update(_keys(child))
    return found


def test_v2_scorer_keeps_failures_and_rewards_gold():
    dataset = generate_dataset_v2(n_trajectories=12, seed=7, train_quota={"CONSOLIDATE": 1, "EDIT": 1})
    consolidate = next(sample for sample in dataset["samples"] if sample["task"] == "CONSOLIDATE")
    edit = next(
        sample
        for sample in dataset["samples"]
        if sample["task"] == "EDIT" and sample["gold_operations"]
    )
    noop = next(
        sample
        for sample in dataset["samples"]
        if sample["task"] == "EDIT" and sample["scenario_type"] == "noop_noise"
    )
    gold_consolidate = score_generation(consolidate, consolidate["target"])
    assert gold_consolidate["json_ok"] and gold_consolidate["schema_ok"]
    assert gold_consolidate["metrics"]["fact_f1"] == 1.0
    assert gold_consolidate["metrics"]["evidence_f1"] == 1.0
    gold_edit = score_generation(edit, edit["target"])
    assert gold_edit["metrics"]["strict_patch_exact_match"] == 1.0
    assert gold_edit["metrics"]["final_state_exact_match"] == 1.0
    assert gold_edit["metrics"]["final_active_fact_exact_match"] == 1.0
    gold_noop = score_generation(noop, noop["target"])
    report = summarize([gold_noop], {"split": "dev"})
    assert report["by_task"]["EDIT"]["no_op_accuracy"] == 1.0
    illegal = score_generation(edit, json.dumps({"operations": [_replace()[0]]}))
    assert illegal["schema_ok"] is False
    assert illegal["patch_errors"] == []
    assert illegal["metrics"]["strict_patch_exact_match"] == 0.0
    assert illegal["metrics"]["final_state_exact_match"] == 0.0
    broken = score_generation(consolidate, "this is not json")
    assert broken["json_ok"] is False
    summary = summarize([gold_consolidate, broken], {"split": "dev"})
    assert summary["by_task"]["CONSOLIDATE"]["n"] == 2
    assert summary["by_task"]["CONSOLIDATE"]["json_ok_rate"] == 0.5
    v1 = {
        "sample_id": "dev_CONSOLIDATE_legacy",
        "task": "CONSOLIDATE",
        "events": consolidate["events"],
        "gold_memories": consolidate["gold_memories"],
    }
    legacy = score_generation(v1, dumps({"memories": v1["gold_memories"]}))
    assert "evidence_f1" not in legacy["metrics"]
    assert validate_output({"memories": v1["gold_memories"]}, {event["event_id"] for event in v1["events"]}) == []
