"""Fact, edit, and retrieval metrics used by Stages 1-3."""

from __future__ import annotations

from collections import Counter
from typing import Any

from memory.edit import active_memories
from memory.schema import fact_key, norm_text


def _f1(precision: float, recall: float) -> float:
    if precision + recall == 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)


def _prf(predicted: set[Any], gold: set[Any]) -> dict[str, float]:
    true_positive = len(predicted & gold)
    precision = true_positive / len(predicted) if predicted else (1.0 if not gold else 0.0)
    recall = true_positive / len(gold) if gold else 1.0
    return {"precision": precision, "recall": recall, "f1": _f1(precision, recall)}


def consolidation_metrics(
    predicted: list[dict[str, Any]],
    gold: list[dict[str, Any]],
    n_events: int,
) -> dict[str, float]:
    pred_active = active_memories(predicted)
    gold_active = active_memories(gold)
    pred_keys = {fact_key(memory) for memory in pred_active}
    gold_keys = {fact_key(memory) for memory in gold_active}
    scores = _prf(pred_keys, gold_keys)
    gold_sources = {
        fact_key(memory): set(memory.get("source_event_ids") or []) for memory in gold_active
    }
    attributions = []
    for memory in pred_active:
        key = fact_key(memory)
        if key not in gold_sources:
            continue
        sources = set(memory.get("source_event_ids") or [])
        if not sources:
            attributions.append(0.0)
        else:
            attributions.append(len(sources & gold_sources[key]) / len(sources))
    pred_source_union = set().union(*(set(m.get("source_event_ids") or []) for m in pred_active)) if pred_active else set()
    gold_source_union = set().union(*(set(m.get("source_event_ids") or []) for m in gold_active)) if gold_active else set()
    n_pred = len(pred_active)
    unique = len(pred_keys)
    return {
        "fact_precision": scores["precision"],
        "fact_recall": scores["recall"],
        "fact_f1": scores["f1"],
        "evidence_attribution_accuracy": (
            sum(attributions) / len(attributions) if attributions else 0.0
        ),
        "event_coverage": (
            len(pred_source_union & gold_source_union) / len(gold_source_union)
            if gold_source_union
            else 1.0
        ),
        "redundancy": (1.0 - unique / n_pred) if n_pred else 0.0,
        "compression_ratio": n_pred / n_events if n_events else 0.0,
    }


def _semantic_op(operation: dict[str, Any]) -> tuple[str, ...]:
    kind = operation.get("op", "")
    if kind in {"supersede", "deprecate"}:
        return (kind, str(operation.get("target_memory_id", "")))
    payload = operation.get("payload") or {}
    return (
        kind,
        norm_text(payload.get("subject", "")),
        norm_text(payload.get("relation", "")),
        norm_text(payload.get("object", "")),
    )


def edit_metrics(
    old_memories: list[dict[str, Any]],
    predicted_ops: list[dict[str, Any]],
    gold_ops: list[dict[str, Any]],
    predicted_state: list[dict[str, Any]],
    gold_state: list[dict[str, Any]],
    new_event_ids: set[str],
) -> dict[str, float]:
    pred_keys = {fact_key(memory) for memory in active_memories(predicted_state)}
    gold_keys = {fact_key(memory) for memory in active_memories(gold_state)}
    old_keys = {fact_key(memory) for memory in active_memories(old_memories)}
    unchanged = old_keys & gold_keys
    stale = old_keys - gold_keys
    unchanged_hit = len(unchanged & pred_keys)
    stale_hit = len(stale & pred_keys)
    exact = Counter(_semantic_op(op) for op in predicted_ops) == Counter(
        _semantic_op(op) for op in gold_ops
    )
    unsupported = 0
    for operation in predicted_ops:
        sources = set(operation.get("source_event_ids") or [])
        if not sources or not sources <= new_event_ids:
            unsupported += 1
    changes = 0
    resolved = 0
    old_by_id = {memory["memory_id"]: memory for memory in old_memories}
    gold_adds = [op for op in gold_ops if op.get("op") == "add"]
    for operation in gold_ops:
        if operation.get("op") != "supersede":
            continue
        previous = old_by_id.get(operation["target_memory_id"])
        if previous is None:
            continue
        replacement = next(
            (
                op
                for op in gold_adds
                if norm_text(op["payload"]["subject"]) == norm_text(previous["subject"])
                and norm_text(op["payload"]["relation"]) == norm_text(previous["relation"])
            ),
            None,
        )
        if replacement is None:
            continue
        changes += 1
        new_key = fact_key(replacement["payload"])
        old_key = fact_key(previous)
        if new_key in pred_keys and old_key not in pred_keys:
            resolved += 1
    return {
        "update_exact_match": 1.0 if exact else 0.0,
        "conflict_resolution_accuracy": (resolved / changes) if changes else 1.0,
        "stale_fact_rate": (stale_hit / len(stale)) if stale else 0.0,
        "unchanged_fact_retention": (unchanged_hit / len(unchanged)) if unchanged else 1.0,
        "unsupported_edit_rate": unsupported / len(predicted_ops) if predicted_ops else 0.0,
        "fact_f1": _prf(pred_keys, gold_keys)["f1"],
    }


def recall_at_k(ranked: list[str], gold: set[str], k: int) -> float:
    if not gold:
        return 1.0
    return len(set(ranked[:k]) & gold) / len(gold)


def mrr(ranked: list[str], gold: set[str]) -> float:
    for index, doc_id in enumerate(ranked):
        if doc_id in gold:
            return 1.0 / (index + 1)
    return 0.0


def ndcg_at_k(ranked: list[str], gold: set[str], k: int) -> float:
    dcg = 0.0
    for index, doc_id in enumerate(ranked[:k]):
        if doc_id in gold:
            dcg += 1.0 / np_log2(index + 2)
    ideal_hits = min(len(gold), k)
    idcg = sum(1.0 / np_log2(index + 2) for index in range(ideal_hits))
    if idcg == 0:
        return 0.0
    return dcg / idcg


def np_log2(value: int) -> float:
    import math

    return math.log2(value)


def evidence_prf(predicted: set[str], gold: set[str]) -> dict[str, float]:
    return _prf(predicted, gold)


def mean_metrics(rows: list[dict[str, float]]) -> dict[str, float]:
    if not rows:
        return {}
    keys = rows[0].keys()
    return {key: sum(row[key] for row in rows) / len(rows) for key in keys}
