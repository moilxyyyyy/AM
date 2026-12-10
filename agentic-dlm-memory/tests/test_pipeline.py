"""Pipeline tests for the synthetic memory benchmark."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evaluation.baselines import stage1_prediction, stage2_prediction
from evaluation.generative import score_generation, summarize
from evaluation.metrics import consolidation_metrics, edit_metrics
from evaluation.runner import run_evaluation
from ingestion.chunking import chunk_events
from ingestion.store import MemoryStore
from ingestion.synthesize import _build_trajectory, generate_dataset
from memory.consolidate import latest_active_facts
from memory.edit import active_memories, apply_operations
from memory.latent import LatentMemoryModel
from memory.schema import fact_key, make_memory
from memory.validator import validate_memory
from retrieval.hybrid import HybridRetriever, rrf


def _event(event_id, timestamp, subject, relation, obj, mem_type="preference"):
    return {
        "event_id": event_id,
        "trajectory_id": "traj_test",
        "timestamp": timestamp,
        "actor": subject,
        "action": "assert_fact",
        "observation": {
            "subject": subject,
            "relation": relation,
            "object": obj,
            "type": mem_type,
        },
        "result": "recorded",
        "task_id": "task_test",
        "text": f"{subject} {relation} {obj}",
    }


def test_latest_fact_drops_stale_and_keeps_trailing_evidence():
    events = [
        _event("e1", "2024-03-01T01:00:00", "user_0001", "prefers_drink", "coffee"),
        _event("e2", "2024-03-01T02:00:00", "user_0001", "prefers_drink", "tea"),
        _event("e3", "2024-03-01T03:00:00", "user_0001", "prefers_drink", "tea"),
        {
            "event_id": "n1",
            "timestamp": "2024-03-01T04:00:00",
            "action": "observe",
            "text": "no change",
        },
    ]
    facts = latest_active_facts(events)
    assert [(fact["subject"], fact["relation"], fact["object"]) for fact in facts] == [
        ("user_0001", "prefers_drink", "tea")
    ]
    assert facts[0]["source_event_ids"] == ["e2", "e3"]
    assert facts[0]["version"] == 2


def test_edit_patch_replaces_value_and_keeps_the_rest():
    old = [
        make_memory(
            memory_id="mem_user_0001_prefers_drink",
            mem_type="preference",
            subject="user_0001",
            relation="prefers_drink",
            obj="coffee",
            valid_from="2024-03-01T01:00:00",
            source_event_ids=["e1"],
        ),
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
    new_events = [
        _event("e2", "2024-03-01T02:00:00", "user_0001", "prefers_drink", "tea"),
    ]
    sample = {
        "old_memories": old,
        "new_events": new_events,
        "gold_operations": stage2_prediction(
            "structured_edit",
            {"old_memories": old, "new_events": new_events, "gold_operations": []},
        ),
    }
    ops = sample["gold_operations"]
    assert [op["op"] for op in ops] == ["supersede", "add"]
    state = apply_operations(old, ops)
    active = {fact_key(memory) for memory in active_memories(state)}
    assert ("user_0001", "prefers_drink", "tea") in active
    assert ("user_0001", "prefers_drink", "coffee") not in active
    assert ("user_0001", "lives_in", "shanghai") in active
    metrics = edit_metrics(old, ops, ops, state, state, {"e2"})
    assert metrics["update_exact_match"] == 1.0
    assert metrics["unchanged_fact_retention"] == 1.0
    assert metrics["stale_fact_rate"] == 0.0
    assert metrics["unsupported_edit_rate"] == 0.0


def test_raw_store_is_less_precise_than_latest_value():
    trajectory = _build_trajectory(0)
    raw = stage1_prediction("raw_store", {"events": trajectory["events"]})
    latest = stage1_prediction("structured_latest", {"events": trajectory["events"]})
    raw_scores = consolidation_metrics(raw, trajectory["gold_memories"], len(trajectory["events"]))
    latest_scores = consolidation_metrics(
        latest, trajectory["gold_memories"], len(trajectory["events"])
    )
    assert latest_scores["fact_f1"] == 1.0
    assert latest_scores["redundancy"] == 0.0
    assert raw_scores["fact_precision"] < latest_scores["fact_precision"]
    assert raw_scores["redundancy"] > 0.0
    drink = next(memory for memory in trajectory["gold_memories"] if memory["relation"] == "prefers_drink")
    assert drink["object"] == "tea"
    source_text = " ".join(
        event["text"]
        for event in trajectory["events"]
        if event["event_id"] in set(drink["source_event_ids"])
    )
    assert "tea" in source_text
    assert "coffee" not in source_text


def test_validator_rejects_active_memory_without_evidence():
    memory = make_memory(
        memory_id="mem_x",
        mem_type="fact",
        subject="user_0001",
        relation="lives_in",
        obj="Shanghai",
        valid_from="2024-03-01T00:00:00",
        source_event_ids=[],
    )
    errors = validate_memory(memory, {"e1"})
    assert any("source_event_ids" in error for error in errors)
    memory["source_event_ids"] = ["missing"]
    memory["status"] = "active"
    assert any("unknown source" in error for error in validate_memory(memory, {"e1"}))


def test_store_appends_events_once(tmp_path: Path):
    store = MemoryStore(tmp_path / "memory.sqlite", tmp_path / "events.jsonl")
    event = _event("e1", "2024-03-01T01:00:00", "user_0001", "prefers_drink", "tea")
    assert store.add_events([event]) == 1
    assert store.add_events([event]) == 0
    store.add_memories(latest_active_facts([event]))
    assert len(store.active_memories()) == 1
    store.close()
    lines = (tmp_path / "events.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["event_id"] == "e1"


def test_bm25_ranks_the_named_person_first():
    retriever = HybridRetriever(
        [
            {"id": "a", "text": "user_0001 prefers drink tea"},
            {"id": "b", "text": "user_0002 prefers drink coffee"},
        ],
        embedder=None,
        use_faiss=False,
    )
    assert retriever.search("What drink does user_0001 prefer?", k=1, mode="bm25") == ["a"]


def test_rrf_promotes_the_document_both_lists_rank_first():
    assert rrf([["a", "b", "c"], ["a", "c", "b"]])[0] == "a"


def test_chunks_respect_the_token_budget():
    events = [{"text": "word " * 400} for _ in range(3)]
    chunks = chunk_events(events, max_tokens=300)
    assert len(chunks) == 3


def test_synthetic_split_and_labels_hold():
    dataset = generate_dataset(
        n_trajectories=40,
        seed=1,
        train_quota={task: 3 for task in ("CONSOLIDATE", "EDIT", "RECALL", "ABSTRACT")},
    )
    by_split: dict[str, set[str]] = {"train": set(), "dev": set(), "test": set()}
    for sample in dataset["samples"]:
        by_split[sample["split"]].add(sample["trajectory_id"])
        assert sample["prompt"].startswith(f"[{sample['task']}]")
        assert "observation" not in sample["prompt"]
        if sample["task"] == "CONSOLIDATE":
            assert latest_active_facts(sample["events"]) == sample["gold_memories"]
        if sample["task"] == "EDIT":
            applied = {
                fact_key(memory)
                for memory in active_memories(
                    apply_operations(sample["old_memories"], sample["gold_operations"])
                )
            }
            assert applied == {fact_key(memory) for memory in latest_active_facts(sample["events"])}
            assert sample["gold_operations"]
        if sample["task"] == "RECALL":
            assert sample["gold_memory_ids"][0] in {memory["memory_id"] for memory in sample["candidates"]}
            subjects = {memory["subject"] for memory in sample["candidates"]}
            assert len(subjects) > 1
    assert by_split["train"].isdisjoint(by_split["dev"])
    assert by_split["train"].isdisjoint(by_split["test"])
    assert by_split["dev"].isdisjoint(by_split["test"])
    train_counts: dict[str, int] = {}
    for sample in dataset["samples"]:
        if sample["split"] == "train":
            train_counts[sample["task"]] = train_counts.get(sample["task"], 0) + 1
    assert set(train_counts) == {"CONSOLIDATE", "EDIT", "RECALL", "ABSTRACT"}
    assert all(count == 3 for count in train_counts.values())


def test_dev_pipeline_separates_direct_and_associative_recall(tmp_path: Path):
    dataset = generate_dataset(
        n_trajectories=240,
        seed=2,
        train_quota={task: 1 for task in ("CONSOLIDATE", "EDIT", "RECALL", "ABSTRACT")},
    )
    dev = [sample for sample in dataset["samples"] if sample["split"] == "dev"]
    report = run_evaluation(dev, tmp_path / "run", embedder=None)
    assert report["gold_validation_errors"] == 0
    assert report["stage1_consolidation"]["structured_latest"]["fact_f1"] == pytest.approx(1.0)
    assert report["stage1_consolidation"]["oracle"]["fact_f1"] == pytest.approx(1.0)
    assert report["stage1_consolidation"]["no_memory"]["fact_f1"] == pytest.approx(0.0)
    assert (
        report["stage1_consolidation"]["raw_store"]["fact_precision"]
        < report["stage1_consolidation"]["structured_latest"]["fact_precision"]
    )
    assert report["stage2_editing"]["structured_edit"]["update_exact_match"] == pytest.approx(1.0)
    assert report["stage2_editing"]["structured_edit"]["stale_fact_rate"] == pytest.approx(0.0)
    assert report["stage2_editing"]["no_edit"]["stale_fact_rate"] == pytest.approx(1.0)
    assert report["abstract"]["structured_rule"]["fact_f1"] == pytest.approx(1.0)
    direct = report["stage3_by_query_type"]["direct"]["bm25"]
    associative = report["stage3_by_query_type"]["associative"]["bm25"]
    assert direct["n"] >= 4
    assert associative["n"] >= 4
    assert direct["recall@1"] > associative["recall@1"]
    assert (tmp_path / "run" / "memory.sqlite").exists()
    assert (tmp_path / "run" / "events.jsonl").exists()


def test_latent_stage_stays_closed():
    with pytest.raises(RuntimeError):
        LatentMemoryModel()


def test_gold_generation_text_scores_as_valid():
    trajectory = _build_trajectory(0)
    consolidate = {
        "sample_id": "dev_CONSOLIDATE_traj_0000",
        "task": "CONSOLIDATE",
        "events": trajectory["events"],
        "gold_memories": trajectory["gold_memories"],
    }
    from memory.schema import dumps

    parsed = score_generation(consolidate, dumps({"memories": trajectory["gold_memories"]}))
    assert parsed["json_ok"] and parsed["schema_ok"]
    assert parsed["metrics"]["fact_f1"] == pytest.approx(1.0)
    edit = {
        "sample_id": "dev_EDIT_traj_0000",
        "task": "EDIT",
        "old_memories": trajectory["old_memories"],
        "new_events": trajectory["new_events"],
        "gold_operations": trajectory["operations"],
        "gold_memories": apply_operations(trajectory["old_memories"], trajectory["operations"]),
    }
    parsed_edit = score_generation(edit, dumps({"operations": trajectory["operations"]}))
    assert parsed_edit["json_ok"] and parsed_edit["schema_ok"]
    assert parsed_edit["metrics"]["update_exact_match"] == pytest.approx(1.0)
    assert parsed_edit["metrics"]["stale_fact_rate"] == pytest.approx(0.0)
    broken = score_generation(consolidate, "not json")
    assert not broken["json_ok"]
    assert broken["metrics"]["fact_f1"] == pytest.approx(0.0)
    report = summarize([parsed, broken], {"split": "dev"})
    assert report["by_task"]["CONSOLIDATE"]["json_ok_rate"] == pytest.approx(0.5)
