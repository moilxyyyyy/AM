#!/usr/bin/env python3
"""Evaluate Stage 1-3 baselines on one MemOps split."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evaluation.runner import run_evaluation


def load_samples(path: Path, split: str) -> list[dict]:
    samples = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            sample = json.loads(line)
            if split == "all" or sample["split"] == split:
                samples.append(sample)
    return samples


def maybe_embedder(model_path: str | None):
    if not model_path:
        return None
    path = Path(model_path)
    if not path.exists():
        print(f"embedding model not found, BM25 only: {path}")
        return None
    from retrieval.hybrid import BgeM3Embedder

    return BgeM3Embedder(str(path))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=Path, default=ROOT / "data" / "memops_train" / "samples.jsonl")
    parser.add_argument("--split", default="dev", choices=["train", "dev", "test", "all"])
    parser.add_argument("--out", type=Path, default=ROOT / "outputs" / "memops_dev")
    parser.add_argument("--embedder", default="/data/lxy/agent_memory/models/bge-m3")
    parser.add_argument("--top-k", type=int, default=8)
    args = parser.parse_args()
    samples = load_samples(args.samples, args.split)
    if not samples:
        raise SystemExit(f"no samples for split {args.split} in {args.samples}")
    report = run_evaluation(
        samples,
        args.out,
        embedder=maybe_embedder(args.embedder),
        top_k=args.top_k,
    )
    print(json.dumps({
        "stage1": report["stage1_consolidation"],
        "stage2": report["stage2_editing"],
        "abstract": report["abstract"],
        "stage3": report["stage3_recall"],
        "backend": report["dense_backend"],
        "gold_validation_errors": report["gold_validation_errors"],
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
