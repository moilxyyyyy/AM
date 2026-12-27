"""Corrected worker. Allows reading only this arm's locked plan file."""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticket", required=True)
    args = ap.parse_args(argv)
    ticket = json.loads(Path(args.ticket).read_text())
    root = Path(os.environ["FO_ROOT"])
    sys.path.insert(0, str(root / "gmem_research/src"))
    from gmem.fixv3_fo import guard
    from gmem.fixv3_fo.io_safe import write_json

    attempt = Path(ticket["out_dir"]).parent
    here = Path(__file__).resolve().parent
    plan = root / "experiment_artifacts/fixv3_fo_matched_01/panel" / f"{ticket['arm']}.jsonl"
    code = 20
    try:
        if ticket["phase"].startswith("train"):
            if Path(ticket["plan"]).resolve() != plan.resolve():
                raise RuntimeError("plan path is not this arm")
        guard.install(
            read=[Path(args.ticket), root / "gmem_research/configs/ab/fixv3_fo_matched.yaml",
                  root / "models/iLLaDA-8B-Instruct", root / "gmem_research/prompts",
                  root / "gmem_research/src/gmem", root / "gmem_research/src/gmem.egg-info",
                  root / "gmem_research/runs/v3_h_exploratory_01/dingo_hfill_v1/.venv",
                  root / ".local_runs/fixv3_fo_matched_01/proj",
                  root / "experiment_artifacts/ab_maskfix_12/audit/masks.jsonl",
                  root / "experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl",
                  root / ".local_runs/fixv3_fo_matched_01/train",
                  plan, here, attempt],
            write=[attempt, root / ".local_runs/fixv3_fo_matched_01/train" / ticket["arm"]],
            guarded=[root / "experiment_artifacts", root / "gmem_research/runs", root / "gmem_research/audits",
                     root / ".local_runs", root / "models"],
        )
        if ticket["phase"].startswith("train"):
            from gmem.fixv3_fo.train import train_arm
            rows = [json.loads(line) for line in plan.read_text().splitlines() if line]
            got = train_arm(root, ticket["arm"], rows, ticket["start_step"], ticket["end_step"],
                            Path(ticket["out_dir"]), root / ".local_runs/fixv3_fo_matched_01/train" / ticket["arm"])
        else:
            from gmem.fixv3_fo.infer import infer_arm
            got = infer_arm(root, ticket["arm"], Path(ticket["adapter"]), ticket["seqs"], Path(ticket["out_dir"]), ticket["endpoint_digest"])
        write_json(attempt / "result.json", {"status": "OK", "arm": ticket["arm"], "phase": ticket["phase"], "result": got, "guard": guard.snapshot()})
        code = 0
    except Exception:
        (attempt / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        code = 20
    return code


if __name__ == "__main__":
    sys.exit(main())
