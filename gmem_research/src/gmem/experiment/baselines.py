"""Dev baselines scored by the pinned AlpsBench metrics and the local state F1."""

from __future__ import annotations

import json
from pathlib import Path

from gmem.datasets.alps import _read_jsonl, _track_dir, complete_item
from gmem.evaluation.passthrough import load_official_metrics
from gmem.state.canonical import canon
from gmem.state.multiset import make_delta, official_state_f1


def _gold_items(task: str, reference: dict) -> list[dict]:
    gold = reference.get("gold") or {}
    if task == "T1":
        return list(gold.get("memory_items") or [])
    return list(gold.get("answer") or [])


def score_dev(vendor: Path, dev_rows: list[dict]) -> dict:
    official = load_official_metrics(vendor)
    version = getattr(official, "SCORING_POLICY", {})
    empty_rows = []
    copy_rows = []
    roundtrip = {"checked": 0, "failures": []}
    mismatches = []
    for task, official_task in (("T1", "task1"), ("T2", "task2")):
        references = _read_jsonl(_track_dir(vendor, "dev", task) / "reference_output.jsonl")
        by_id = {row["benchmark_id"]: row for row in references}
        rows = [row for row in dev_rows if row["task"] == task]
        for row in rows:
            reference = by_id[row["benchmark_id"]]
            gold = [complete_item(item) for item in _gold_items(task, reference)]
            empty_pred = {"prediction": []}
            empty_official = official.score_prediction_row(
                task=official_task, prediction=empty_pred, reference=reference
            )
            empty_local = official_state_f1([], gold, canon)
            if abs(empty_local - float(empty_official["f1"])) > 1e-6:
                mismatches.append({"id": row["benchmark_id"], "task": task, "arm": "empty"})
            empty_rows.append(
                {
                    "benchmark_id": row["benchmark_id"],
                    "task": task,
                    "official_f1": empty_official["f1"],
                    "local_f1": empty_local,
                }
            )
            old = [] if task == "T1" else row["memory"]
            try:
                make_delta(old, row["target"], canon)
                roundtrip["checked"] += 1
            except Exception as exc:
                roundtrip["failures"].append({"id": row["benchmark_id"], "task": task, "error": str(exc)})
            if task != "T2":
                continue
            copy_pred = {"prediction": row["memory"]}
            copy_official = official.score_prediction_row(
                task=official_task, prediction=copy_pred, reference=reference
            )
            copy_local = official_state_f1(row["memory"], gold, canon)
            if abs(copy_local - float(copy_official["f1"])) > 1e-6:
                mismatches.append({"id": row["benchmark_id"], "task": task, "arm": "copy_old"})
            copy_rows.append(
                {
                    "benchmark_id": row["benchmark_id"],
                    "task": task,
                    "official_f1": copy_official["f1"],
                    "local_f1": copy_local,
                }
            )

    def mean(rows: list[dict], key: str) -> float | None:
        if not rows:
            return None
        return sum(float(row[key]) for row in rows) / len(rows)

    summary = {
        "scorer": "alps-v4 src/benchmark/metrics.py",
        "scoring_policy": version,
        "empty": {
            "T1": {"n": sum(row["task"] == "T1" for row in empty_rows), "official_f1": mean([row for row in empty_rows if row["task"] == "T1"], "official_f1")},
            "T2": {"n": sum(row["task"] == "T2" for row in empty_rows), "official_f1": mean([row for row in empty_rows if row["task"] == "T2"], "official_f1")},
        },
        "copy_old": {
            "T2": {"n": len(copy_rows), "official_f1": mean(copy_rows, "official_f1")},
        },
        "truth_roundtrip": {
            "checked": roundtrip["checked"],
            "failures": len(roundtrip["failures"]),
            "ok": roundtrip["checked"] == len(dev_rows) and not roundtrip["failures"],
        },
        "official_local_mismatches": len(mismatches),
        "mismatch_ids": mismatches[:20],
    }
    return {
        "empty_rows": empty_rows,
        "copy_rows": copy_rows,
        "roundtrip": roundtrip,
        "summary": summary,
    }
