#!/usr/bin/env python3
"""Print Stage 1-3 metric tables."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def table(title: str, block: dict) -> None:
    print(f"\n{title}")
    methods = list(block)
    if not methods:
        print("(empty)")
        return
    metrics = [key for key in block[methods[0]] if key != "n"]
    header = ["method", "n", *metrics]
    print(" | ".join(header))
    print(" | ".join("---" for _ in header))
    for method in methods:
        row = block[method]
        cells = [method, str(row.get("n", ""))]
        for key in metrics:
            value = row.get(key)
            cells.append(f"{value:.3f}" if isinstance(value, float) else str(value))
        print(" | ".join(cells))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("metrics", type=Path)
    args = parser.parse_args()
    report = json.loads(args.metrics.read_text(encoding="utf-8"))
    print(f"samples={report['n_samples']} events={report['n_events_stored']} "
          f"gold_errors={report['gold_validation_errors']} backend={report['dense_backend']}")
    table("Stage 1 consolidation", report["stage1_consolidation"])
    table("Abstract rules", report["abstract"])
    table("Stage 2 editing", report["stage2_editing"])
    table("Stage 3 recall", report["stage3_recall"])
    for query_type, block in report.get("stage3_by_query_type", {}).items():
        table(f"Stage 3 / {query_type}", block)
    print("\n" + report["notes"]["structured_methods"])


if __name__ == "__main__":
    main()
