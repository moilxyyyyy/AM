#!/usr/bin/env python3
"""Build MemOps-Train from the simulator."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ingestion.synthesize import TRAIN_QUOTA, generate_dataset, write_dataset


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "memops_train")
    parser.add_argument("--trajectories", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    dataset = generate_dataset(
        n_trajectories=args.trajectories,
        seed=args.seed,
        train_quota=TRAIN_QUOTA,
    )
    manifest = write_dataset(dataset, args.out)
    print(manifest)


if __name__ == "__main__":
    main()
