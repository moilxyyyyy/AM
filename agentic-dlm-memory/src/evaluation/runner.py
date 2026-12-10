"""Run Stages 1-3 on MemOps samples and write a metric file."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from evaluation.baselines import (
    apply_predicted_edit,
    lexical_select,
    stage1_prediction,
    stage2_prediction,
)
from evaluation.metrics import (
    consolidation_metrics,
    edit_metrics,
    evidence_prf,
    mean_metrics,
    mrr,
    ndcg_at_k,
    recall_at_k,
)
from ingestion.chunking import chunk_events
from ingestion.store import MemoryStore
from memory.validator import validate_memory, validate_operation
from retrieval.hybrid import HybridRetriever, memory_document


STAGE1_METHODS = ("no_memory", "raw_store", "structured_latest", "oracle")
ABSTRACT_METHODS = ("no_memory", "structured_rule", "oracle")
STAGE2_METHODS = ("no_edit", "structured_edit", "oracle")


def _mean_by_method(buckets: dict[str, list[dict[str, float]]]) -> dict[str, Any]:
    return {
        method: {"n": len(rows), **mean_metrics(rows)} for method, rows in buckets.items()
    }


def run_evaluation(
    samples: list[dict[str, Any]],
    out_dir: str | Path,
    embedder: Any | None = None,
    top_k: int = 8,
) -> dict[str, Any]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    store = MemoryStore(out / "memory.sqlite", out / "events.jsonl")
    seen: set[str] = set()
    n_chunks = 0
    for sample in samples:
        events = sample.get("events") or []
        fresh = [event for event in events if event["event_id"] not in seen]
        seen.update(event["event_id"] for event in fresh)
        store.add_events(fresh)
        if fresh:
            n_chunks += len(chunk_events(fresh, max_tokens=512))
    consolidate_samples = [sample for sample in samples if sample["task"] == "CONSOLIDATE"]
    for sample in consolidate_samples:
        store.add_memories(sample["gold_memories"])

    stage1: dict[str, list[dict[str, float]]] = {method: [] for method in STAGE1_METHODS}
    gold_errors = 0
    known_ids = store.event_ids()
    for sample in consolidate_samples:
        for memory in sample["gold_memories"]:
            if validate_memory(memory, known_ids):
                gold_errors += 1
        for method in STAGE1_METHODS:
            predicted = stage1_prediction(method, sample)
            stage1[method].append(
                consolidation_metrics(predicted, sample["gold_memories"], len(sample["events"]))
            )

    abstract_rows: dict[str, list[dict[str, float]]] = {method: [] for method in ABSTRACT_METHODS}
    for sample in samples:
        if sample["task"] != "ABSTRACT":
            continue
        for memory in sample["gold_memories"]:
            if validate_memory(memory, {event["event_id"] for event in sample["events"]}):
                gold_errors += 1
        for method in ABSTRACT_METHODS:
            predicted = stage1_prediction(method, sample)
            abstract_rows[method].append(
                consolidation_metrics(predicted, sample["gold_memories"], len(sample["events"]))
            )

    stage2: dict[str, list[dict[str, float]]] = {method: [] for method in STAGE2_METHODS}
    for sample in samples:
        if sample["task"] != "EDIT":
            continue
        known_memories = {memory["memory_id"] for memory in sample["old_memories"]}
        new_ids = {event["event_id"] for event in sample["new_events"]}
        for operation in sample["gold_operations"]:
            if validate_operation(operation, new_ids, known_memories):
                gold_errors += 1
        for method in STAGE2_METHODS:
            operations = stage2_prediction(method, sample)
            state = apply_predicted_edit(sample, operations)
            stage2[method].append(
                edit_metrics(
                    sample["old_memories"],
                    operations,
                    sample["gold_operations"],
                    state,
                    sample["gold_memories"],
                    new_ids,
                )
            )

    pool_docs = []
    pool_sources: dict[str, set[str]] = {}
    for sample in consolidate_samples:
        for memory in sample["gold_memories"]:
            pool_docs.append({"id": memory["memory_id"], "text": memory_document(memory)})
            pool_sources[memory["memory_id"]] = set(memory["source_event_ids"])
    retriever = HybridRetriever(pool_docs, embedder=embedder, use_faiss=embedder is not None)
    modes = ["bm25"]
    if embedder is not None:
        modes.extend(["dense", "hybrid"])
    retrieval: dict[str, list[dict[str, float]]] = {mode: [] for mode in modes}
    retrieval["lexical_select"] = []
    retrieval["oracle"] = []
    by_query: dict[str, dict[str, list[dict[str, float]]]] = {}
    for sample in samples:
        if sample["task"] != "RECALL":
            continue
        gold = set(sample["gold_memory_ids"])
        gold_sources = set(sample["gold_source_ids"])
        query_type = sample.get("query_type", "all")
        by_query.setdefault(query_type, {mode: [] for mode in list(retrieval)})
        for mode in modes:
            ranked = retriever.search(sample["query"], k=top_k, mode=mode)
            top_sources: set[str] = set()
            if ranked:
                top_sources = pool_sources.get(ranked[0], set())
            evidence = evidence_prf(top_sources, gold_sources)
            row = {
                "recall@1": recall_at_k(ranked, gold, 1),
                "recall@5": recall_at_k(ranked, gold, 5),
                "recall@8": recall_at_k(ranked, gold, 8),
                "mrr": mrr(ranked, gold),
                "ndcg@8": ndcg_at_k(ranked, gold, 8),
                "evidence_precision": evidence["precision"],
                "evidence_recall": evidence["recall"],
            }
            retrieval[mode].append(row)
            by_query[query_type].setdefault(mode, []).append(row)
        selected = lexical_select(sample["query"], sample["candidates"])
        selected_sources: set[str] = set()
        if selected:
            selected_sources = pool_sources.get(selected[0], set())
        evidence = evidence_prf(selected_sources, gold_sources)
        select_row = {
            "recall@1": recall_at_k(selected, gold, 1),
            "recall@5": recall_at_k(selected, gold, 5),
            "recall@8": recall_at_k(selected, gold, 8),
            "mrr": mrr(selected, gold),
            "ndcg@8": ndcg_at_k(selected, gold, 8),
            "evidence_precision": evidence["precision"],
            "evidence_recall": evidence["recall"],
        }
        retrieval["lexical_select"].append(select_row)
        by_query[query_type].setdefault("lexical_select", []).append(select_row)
        oracle_row = {
            "recall@1": 1.0,
            "recall@5": 1.0,
            "recall@8": 1.0,
            "mrr": 1.0,
            "ndcg@8": 1.0,
            "evidence_precision": 1.0,
            "evidence_recall": 1.0,
        }
        retrieval["oracle"].append(oracle_row)
        by_query[query_type].setdefault("oracle", []).append(oracle_row)

    store.close()
    report = {
        "n_samples": len(samples),
        "n_events_stored": len(seen),
        "n_chunks": n_chunks,
        "gold_validation_errors": gold_errors,
        "dense_backend": retriever.backend,
        "stage1_consolidation": _mean_by_method(stage1),
        "abstract": _mean_by_method(abstract_rows),
        "stage2_editing": _mean_by_method(stage2),
        "stage3_recall": _mean_by_method(retrieval),
        "stage3_by_query_type": {
            query_type: _mean_by_method(rows) for query_type, rows in sorted(by_query.items())
        },
        "notes": {
            "structured_methods": (
                "structured_latest, structured_edit, and structured_rule read simulator fields. "
                "They check the metric pipeline. They are not DLM or AR results."
            ),
            "stage4": "not started; text DLM gains are the precondition",
            "stage5": "not started; needs LongMemEval-V2, AMA-Bench, or MemoryArena",
        },
    }
    (out / "metrics.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return report
