"""Fact, edit, and retrieval metrics used by Stages 1-3."""

from __future__ import annotations

from collections import Counter
from typing import Any

from memory.edit import active_memories
from memory.schema import fact_key, norm_text


def _id_set(value: Any) -> set[Any]:
    if isinstance(value, str) or value is None:
        items = [] if value is None else [value]
    elif isinstance(value, list):
        items = value
    else:
        items = [value]
    frozen = []
    for item in items:
        frozen.append(_freeze(item))
    return set(frozen)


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
        fact_key(memory): _id_set(memory.get("source_event_ids")) for memory in gold_active
    }
    attributions = []
    for memory in pred_active:
        key = fact_key(memory)
        if key not in gold_sources:
            continue
        sources = _id_set(memory.get("source_event_ids"))
        if not sources:
            attributions.append(0.0)
        else:
            attributions.append(len(sources & gold_sources[key]) / len(sources))
    pred_source_union = set().union(*(_id_set(m.get("source_event_ids")) for m in pred_active)) if pred_active else set()
    gold_source_union = set().union(*(_id_set(m.get("source_event_ids")) for m in gold_active)) if gold_active else set()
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
        sources = _id_set(operation.get("source_event_ids"))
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


def evidence_pair_set(memories: list[dict[str, Any]]) -> set[tuple[tuple[str, str, str], str]]:
    pairs: set[tuple[tuple[str, str, str], str]] = set()
    for memory in memories:
        key = fact_key(memory)
        sources = memory.get("source_event_ids") or []
        if isinstance(sources, str):
            sources = [sources]
        for event_id in sources:
            pairs.add((key, _freeze(event_id)))
    return pairs


def consolidation_metrics_v2(
    predicted: list[dict[str, Any]],
    gold: list[dict[str, Any]],
    n_events: int,
    unsupported_facts: int,
) -> dict[str, float]:
    scores = consolidation_metrics(predicted, gold, n_events)
    evidence = _prf(evidence_pair_set(predicted), evidence_pair_set(gold))
    scores.update(
        {
            "evidence_precision": evidence["precision"],
            "evidence_recall": evidence["recall"],
            "evidence_f1": evidence["f1"],
            "unsupported_fact_rate": (
                unsupported_facts / len(predicted) if predicted else 0.0
            ),
        }
    )
    return scores


def _freeze(value: Any) -> Any:
    """Make model JSON hashable. Gold strings and numbers stay themselves."""
    if isinstance(value, dict):
        return tuple(sorted((str(key), _freeze(item)) for key, item in value.items()))
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _operation_identity(operation: dict[str, Any]) -> tuple[Any, ...]:
    payload = operation.get("payload") or {}
    if not isinstance(payload, dict):
        payload = {}
    sources = operation.get("source_event_ids") or []
    if not isinstance(sources, list):
        sources = [sources]
    return (
        _freeze(operation.get("op")),
        _freeze(operation.get("target_memory_id")),
        _freeze(sources),
        _freeze(payload),
    )


def _state_tuple(memory: dict[str, Any]) -> tuple[Any, ...]:
    sources = memory.get("source_event_ids") or []
    if not isinstance(sources, list):
        sources = [sources]
    return (
        _freeze(memory.get("memory_id")),
        _freeze(memory.get("version")),
        _freeze(memory.get("status")),
        _freeze(memory.get("type")),
        _freeze(memory.get("subject")),
        _freeze(memory.get("relation")),
        _freeze(memory.get("object")),
        _freeze(memory.get("valid_from")),
        _freeze(memory.get("valid_to")),
        _freeze(sources),
    )


def edit_metrics_v2(
    old_memories: list[dict[str, Any]],
    predicted_ops: list[dict[str, Any]],
    gold_ops: list[dict[str, Any]],
    predicted_state: list[dict[str, Any]],
    gold_state: list[dict[str, Any]],
    new_event_ids: set[str],
) -> dict[str, float]:
    """V1 edit metrics plus strict patch and final-state comparisons.

    update_exact_match stays the older bag-of-semantic-ops score.
    strict_patch_exact_match compares ordered op, target, source ids, and payload.
    final_state_exact_match ignores confidence and links.
    """
    scores = edit_metrics(
        old_memories,
        predicted_ops,
        gold_ops,
        predicted_state,
        gold_state,
        new_event_ids,
    )
    operations = _prf(
        set(_operation_identity(operation) for operation in predicted_ops),
        set(_operation_identity(operation) for operation in gold_ops),
    )
    pred_active = {fact_key(memory) for memory in active_memories(predicted_state)}
    gold_active = {fact_key(memory) for memory in active_memories(gold_state)}
    scores.update(
        {
            "operation_precision": operations["precision"],
            "operation_recall": operations["recall"],
            "operation_f1": operations["f1"],
            "strict_patch_exact_match": 1.0 if predicted_ops == gold_ops else 0.0,
            "final_active_fact_exact_match": 1.0 if pred_active == gold_active else 0.0,
            "final_state_exact_match": (
                1.0
                if sorted(_state_tuple(memory) for memory in predicted_state)
                == sorted(_state_tuple(memory) for memory in gold_state)
                else 0.0
            ),
        }
    )
    return scores


def mean_metrics(rows: list[dict[str, float]]) -> dict[str, float]:
    if not rows:
        return {}
    keys = rows[0].keys()
    return {key: sum(row[key] for row in rows) / len(rows) for key in keys}
