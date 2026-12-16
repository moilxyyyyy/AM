"""E0 audit. Capacity is chosen on fit only. Validation gold is not a feature."""

from __future__ import annotations

import json
from pathlib import Path

from gmem.datasets.alps import load_inputs, load_joined, reference_ids, writer_payload
from gmem.datasets.groups import assign_splits, build_groups, normalize_text
from gmem.datasets.sources import SchemaError
from gmem.state.canonical import canon
from gmem.state.multiset import make_delta

EXPECTED_ROWS = {"examples": 2, "dev": 454, "validation": 454}


def _dialogue_text(row: dict) -> str:
    payload = writer_payload(row)
    parts = []
    for key in ("dialogue", "old_dialogue", "new_dialogue"):
        for turn in payload.get(key) or []:
            if isinstance(turn, dict):
                parts.append(f"{turn.get('role', '')}: {turn.get('text', '')}")
    return "\n".join(parts)


def load_corpus(vendor: Path) -> dict:
    summary_path = vendor / "alps-v4" / "benchmark_data" / "artifacts" / "build_summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    if summary.get("dataset_version") != "v4":
        raise SchemaError(f"dataset_version is {summary.get('dataset_version')}")

    rows = []
    counts = {}
    for split in ("examples", "dev", "validation"):
        for task in ("T1", "T2"):
            inputs = load_inputs(vendor, split, task)
            ids = reference_ids(vendor, split, task)
            counts[f"{split}_{task}"] = {"inputs": len(inputs), "references": len(ids)}
            if len(inputs) != EXPECTED_ROWS[split] or len(ids) != EXPECTED_ROWS[split]:
                raise SchemaError(f"unexpected row count for {split} {task}: {len(inputs)}/{len(ids)}")
            if [row["benchmark_id"] for row in inputs] != ids:
                raise SchemaError(f"input and reference ids differ for {split} {task}")
            if split != "validation":
                rows.extend(load_joined(vendor, split, task))
            else:
                # Input-side fields only. Gold stays in the reference file.
                for row in inputs:
                    rows.append(
                        {
                            "split": "validation",
                            "task": task,
                            "benchmark_id": row["benchmark_id"],
                            "session_id": row.get("session_id") or "",
                            "canonical_id": row.get("canonical_id") or "",
                            "input": row.get("input") or {},
                            "memory": [],
                            "target": [],
                            "provenance": "alps-v4-input-only",
                        }
                    )

    dev_rows = [row for row in rows if row["split"] == "dev"]
    replay_failures = []
    for row in dev_rows:
        old = [] if row["task"] == "T1" else row["memory"]
        try:
            make_delta(old, row["target"], canon)
        except Exception as exc:
            replay_failures.append({"id": row["benchmark_id"], "task": row["task"], "error": str(exc)})
    blocked, conflict_pairs = _cross_split_conflicts(rows)
    assignment = assign_splits(rows, blocked_groups=blocked)
    fit_ids = {row_id for row_id, place in assignment.placement.items() if place == "fit"}
    fit_rows = [row for row in dev_rows if f"dev|{row['task']}|{row['benchmark_id']}" in fit_ids]
    for row in rows:
        if row["split"] == "validation" and (row["target"] or row["memory"]):
            raise SchemaError("validation gold entered the audit corpus")
    return {
        "rows": rows,
        "dev_rows": dev_rows,
        "fit_rows": fit_rows,
        "counts": counts,
        "replay_checked": len(dev_rows),
        "replay_failures": replay_failures,
        "conflict_pairs": conflict_pairs,
        "blocked": blocked,
        "assignment": assignment,
        "dataset_version": summary.get("dataset_version"),
    }


def _grams(text: str) -> set[str] | None:
    tokens = normalize_text(text).split()
    if len(tokens) < 50:
        return None
    return {" ".join(tokens[i : i + 5]) for i in range(len(tokens) - 4)}


def _cross_split_conflicts(rows: list[dict]) -> tuple[set[str], list[dict]]:
    """Isolate dev groups whose long text nearly duplicates a validation group."""
    group_of = build_groups(rows)
    by_group: dict[str, list[dict]] = {}
    for row in rows:
        by_group.setdefault(group_of[f"{row['split']}|{row['task']}|{row['benchmark_id']}"], []).append(row)
    grams = {}
    split_of = {}
    for key, members in by_group.items():
        text = "\n".join(_dialogue_text(row) for row in members)
        grams[key] = _grams(text)
        split_of[key] = {row["split"] for row in members}
    blocked = set()
    pairs = []
    dev_keys = [key for key, splits in split_of.items() if "dev" in splits and grams[key]]
    val_keys = [key for key, splits in split_of.items() if "validation" in splits and grams[key]]
    for dev_key in dev_keys:
        for val_key in val_keys:
            union = grams[dev_key] | grams[val_key]
            if not union:
                continue
            score = len(grams[dev_key] & grams[val_key]) / len(union)
            if score >= 0.85:
                blocked.add(dev_key)
                pairs.append({"dev_group": dev_key, "validation_group": val_key, "jaccard": round(score, 4)})
    return blocked, pairs
