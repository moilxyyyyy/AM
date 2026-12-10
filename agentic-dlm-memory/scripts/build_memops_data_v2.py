#!/usr/bin/env python3
"""Build MemOps V2. This script never writes the V1 data or outputs directories."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ingestion.synthesize_v2 import generate_dataset_v2, validate_dataset_v2, write_dataset_v2

FORBIDDEN = (
    (ROOT / "data" / "memops_train").resolve(),
    (ROOT / "outputs").resolve(),
)


def _refuses(path: Path) -> bool:
    resolved = path.resolve()
    for blocked in FORBIDDEN:
        if resolved == blocked or blocked in resolved.parents:
            return True
    return False


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "memops_train_v2")
    parser.add_argument("--trajectories", type=int, default=1250)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if _refuses(args.out):
        raise SystemExit(f"refusing to write {args.out}; V1 data and outputs stay untouched")
    if args.out.exists():
        if not args.force:
            raise SystemExit(f"{args.out} already exists; pass --force to rebuild")
        shutil.rmtree(args.out)
    dataset = generate_dataset_v2(n_trajectories=args.trajectories, seed=args.seed)
    errors = validate_dataset_v2(dataset)
    if not dataset["quota_met"]:
        errors.append("train quota was not met")
    if errors:
        preview = "\n".join(errors[:20])
        raise SystemExit(f"V2 dataset failed validation ({len(errors)} errors)\n{preview}")
    manifest = write_dataset_v2(dataset, args.out)
    print(manifest)


if __name__ == "__main__":
    main()
