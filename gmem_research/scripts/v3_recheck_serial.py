"""Recompute serial future-slot checks from private canvas traces."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from gmem.experiment.private_root import require_private_root

def resolve_run_dir(raw: str) -> Path:
    path = Path(raw)
    if path.is_absolute() or str(path).startswith("runs/"):
        return path
    return Path("runs") / raw


def future_ok(block: dict, mask_id: int) -> bool:
    ids = block["input_ids"]
    slots = block["slots"]
    serial = block["serial"]
    x = list(ids)
    for step in serial["trace"]:
        for pos in step["committed_positions"]:
            # The public recheck only needs to know the slot was filled; the private
            # final ids are applied below when available.
            pass
        reached = max(step["active_slots"])
        future = [i for j, slot in enumerate(slots) if j > reached for i in slot]
        # Replay using final serial ids is insufficient mid-run, so use committed set.
        committed = set()
        for prev in serial["trace"]:
            committed.update(prev["committed_positions"])
            if prev is step:
                break
        if any(ids[i] != mask_id or i in committed for i in future):
            return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    parser.add_argument("--config", default="configs/v3/base.yaml")
    args = parser.parse_args()
    run_dir = resolve_run_dir(args.run)
    config = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    private = require_private_root(config, run_dir.name, create=False) / "e1"
    public_root = run_dir / "E1"
    report = {}
    for role, mask_id in (("illada", 5), ("dream", None)):
        path = private / f"canvas_trace_{role}.json"
        if not path.is_file():
            report[role] = {"status": "missing"}
            continue
        raw = json.loads(path.read_text(encoding="utf-8"))
        if mask_id is None:
            # Dream mask id is stored as the initial slot token.
            first = raw["canvas"][0]["result"]["raw"][0]
            mask_id = first["input_ids"][first["slots"][0][0]]
        bad = 0
        checked = 0
        for item in raw["canvas"]:
            for block in item["result"].get("raw", []):
                checked += 1
                if not future_ok(block, mask_id):
                    bad += 1
        report[role] = {"checked": checked, "future_slot_violations": bad, "ok": bad == 0}
        public_path = public_root / f"real_{role}.json"
        if public_path.is_file():
            public = json.loads(public_path.read_text(encoding="utf-8"))
            public["canvas"]["serial_future_mask_recheck"] = report[role]
            public_path.write_text(json.dumps(public, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
