#!/usr/bin/env python3
"""Draw a fixed 192-example MemOps V2 memorization subset from the train split."""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ingestion.synthesize_v2 import SCENARIOS


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def select_smoke(samples: list[dict], seed: int = 42, n_per_task: int = 96) -> list[dict]:
    """Return  n_per_task consolidation rows and n_per_task edit rows from train only."""
    if n_per_task % len(SCENARIOS) != 0:
        raise ValueError("edit quota must divide evenly across the six scenarios")
    per_scenario = n_per_task // len(SCENARIOS)
    train = [sample for sample in samples if sample.get("split") == "train"]
    consolidate = sorted(
        (sample for sample in train if sample.get("task") == "CONSOLIDATE"),
        key=lambda sample: sample["sample_id"],
    )
    edits: dict[str, list[dict]] = defaultdict(list)
    for sample in train:
        if sample.get("task") == "EDIT":
            edits[sample["scenario_type"]].append(sample)
    missing = [name for name in SCENARIOS if len(edits[name]) < per_scenario]
    if len(consolidate) < n_per_task or missing:
        raise ValueError(f"train split cannot fill the smoke quota; short scenarios: {missing}")
    rng = random.Random(seed)
    chosen = rng.sample(consolidate, n_per_task)
    for name in SCENARIOS:
        pool = sorted(edits[name], key=lambda sample: sample["sample_id"])
        chosen.extend(rng.sample(pool, per_scenario))
    chosen.sort(key=lambda sample: sample["sample_id"])
    return chosen


def write_smoke(samples: list[dict], out_dir: Path, seed: int, source: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=False)
    (out_dir / "samples.jsonl").write_text(
        "".join(json.dumps(sample, ensure_ascii=False) + "\n" for sample in samples),
        encoding="utf-8",
    )
    sft = out_dir / "sft"
    sft.mkdir()
    messages = [
        {
            "messages": [
                {"role": "user", "content": sample["prompt"]},
                {"role": "assistant", "content": sample["target"]},
            ]
        }
        for sample in samples
    ]
    payload = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in messages)
    (sft / "train.jsonl").write_text(payload, encoding="utf-8")
    (sft / "test.jsonl").write_text(payload, encoding="utf-8")
    scenario_counts: dict[str, int] = defaultdict(int)
    task_counts: dict[str, int] = defaultdict(int)
    for sample in samples:
        task_counts[sample["task"]] += 1
        if sample["task"] == "EDIT":
            scenario_counts[sample["scenario_type"]] += 1
    manifest = {
        "schema_version": "2.0",
        "dataset_version": "memops-v2.0",
        "evaluation_purpose": "intentional_overfit_smoke",
        "seed": seed,
        "source": str(source),
        "n": len(samples),
        "counts": dict(task_counts),
        "scenario_counts": dict(scenario_counts),
        "sample_ids": [sample["sample_id"] for sample in samples],
        "note": "train.jsonl and test.jsonl are the same 192 train rows. This is not a dev score.",
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=Path, default=ROOT / "data/memops_train_v2/samples.jsonl")
    parser.add_argument("--out", type=Path, default=ROOT / "data/memops_train_v2_smoke")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--n-per-task", type=int, default=96)
    args = parser.parse_args()
    if args.out.exists():
        existing = json.loads((args.out / "manifest.json").read_text(encoding="utf-8"))
        if existing.get("seed") == args.seed and existing.get("n") == args.n_per_task * 2:
            print(json.dumps({"reused": True, "n": existing["n"], "out": str(args.out)}))
            return
        raise SystemExit(f"{args.out} exists with a different smoke manifest")
    chosen = select_smoke(load_jsonl(args.samples), seed=args.seed, n_per_task=args.n_per_task)
    manifest = write_smoke(chosen, args.out, args.seed, args.samples)
    print(json.dumps({"n": manifest["n"], "counts": manifest["counts"], "scenario_counts": manifest["scenario_counts"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
