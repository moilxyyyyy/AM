#!/usr/bin/env python3
"""Summarize DINGO JSON-mode jsonl results without repairing outputs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def summarize(path: Path) -> dict:
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    n = len(rows)
    parses = sum(1 for r in rows if r.get("parses"))
    correct = sum(1 for r in rows if r.get("correct"))
    timeouts = sum(1 for r in rows if r.get("error_type") == "Timeout" or r.get("timeout"))
    exact = 0
    for r in rows:
        gold = r.get("gold_answer")
        gen = r.get("generated_json")
        try:
            if gold is not None and gen not in (None, "None"):
                exact += int(json.loads(gold) == json.loads(r.get("llm_response", "")))
        except Exception:
            pass
    return {
        "path": str(path),
        "n": n,
        "parse_success": parses,
        "parse_rate": None if n == 0 else parses / n,
        "schema_success": correct,
        "schema_rate": None if n == 0 else correct / n,
        "exact_success": exact,
        "exact_rate": None if n == 0 else exact / n,
        "timeouts": timeouts,
        "completion_rate": None if n == 0 else (n - timeouts) / n,
        "end_to_end_schema_rate": None if n == 0 else correct / n,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="+")
    args = parser.parse_args()
    reports = [summarize(Path(p)) for p in args.paths]
    print(json.dumps(reports, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
