#!/usr/bin/env python3
"""Side diagnostic: V3 AD FILL at S=128. Not part of locked EXP2."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from gmem.config import load_config
from gmem.experiment.h_explore import load_tokenizers, sha_bytes
from gmem.experiment.h_explore_eval import EVAL_BANNER, load_inner_dev_t2
from gmem.experiment.h_explore_eval_generate import generate_dlm_fill
from gmem.experiment.h_explore_eval_run import (
    _load_peft,
    _parse_fill_slots,
    _plan_ok_both,
    _read_jsonl,
)
from gmem.experiment.private_root import require_private_root
from gmem.manifests import write_json

STEPS = 128
ARM = "illada_v3"
SCHEMA = "value_label_time_scope"
DEVICE = "cuda:0"
BANNER = (
    "EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — SIDE_DIAGNOSTIC — "
    "S128_NOT_IN_EXP2_LOCK — NOT_FOR_FORMAL_CLAIMS"
)


def main() -> int:
    config = load_config("/data/lxy/agent_memory/gmem_research/configs/v3/h_exploratory.yaml")
    run_dir = Path(config["paths"]["package_root"]) / "runs" / "v3_h_exploratory_01"
    private = require_private_root(config, run_dir.name, create=True)
    priv_eval = private / "evaluation"
    out_dir = priv_eval / "side_s128_ad_v3"
    out_dir.mkdir(parents=True, exist_ok=True)
    pred_path = out_dir / "predictions.jsonl"
    log_path = run_dir / "evaluation" / "logs" / "s128_ad_diag.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)

    sources, _gold = load_inner_dev_t2(config)
    manifest = json.loads((priv_eval / "evaluation_manifest_private.json").read_text(encoding="utf-8"))["rows"]
    man_by_uid = {row["uid"]: row for row in manifest}
    plans = {
        row["uid"]: row
        for row in _read_jsonl(priv_eval / "predictions_ar.jsonl")
        if row.get("arm") == "ar_v3" and row.get("method") == "P-A"
    }
    tokenizers = load_tokenizers(config)
    done = {row["uid"] for row in _read_jsonl(pred_path)}

    def log(msg: str) -> None:
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(msg + "\n")

    log(f"START s128_ad_diag device={DEVICE} remaining={69 - len(done)}")
    backend = _load_peft(config, ARM, DEVICE)
    log(f"loaded {ARM} on {DEVICE}")

    with pred_path.open("a", encoding="utf-8") as handle:
        for source in sources:
            uid = source["uid"]
            if uid in done:
                continue
            meta = man_by_uid[uid]
            plan_row = plans.get(uid)
            row = {
                "uid": uid,
                "group_key": source["group_key"],
                "arm": ARM,
                "schema": SCHEMA,
                "method": "AD_S128",
                "mode": "FILL",
                "banner": BANNER,
                "eval_banner": EVAL_BANNER,
                "decode_steps": STEPS,
                "side_diagnostic": True,
                "not_in_exp2_lock": True,
            }
            if meta["I_common"] != 1:
                row.update({"skip": True, "error_code": "I_ZERO", "valid": False})
            elif not plan_row or not plan_row.get("valid"):
                row.update({"skip": False, "error_code": "plan_invalid", "valid": False})
            elif not _plan_ok_both(plan_row["parsed"], tokenizers):
                row.update({"skip": False, "error_code": "shared_plan_length", "valid": False})
            else:
                plan = plan_row["parsed"]
                gen = generate_dlm_fill(backend, source, plan, STEPS, "joint")
                items, err = _parse_fill_slots(gen, SCHEMA)
                row.update({
                    "text": gen.get("text"),
                    "parsed": items if not err else None,
                    "valid": err is None,
                    "error_code": err,
                    "forwards": gen.get("forwards"),
                    "seconds": gen.get("seconds"),
                    "skip": False,
                    "plan": plan,
                    "plan_source_method": "P-A",
                    "plan_source_arm": "ar_v3",
                })
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            handle.flush()
            log(
                f"{ARM} AD_S128 valid={row.get('valid')} skip={row.get('skip')} "
                f"err={row.get('error_code')} sec={row.get('seconds')}"
            )

    rows = _read_jsonl(pred_path)
    intact = [row for row in rows if not row.get("skip")]
    summary = {
        "banner": BANNER,
        "status": "COMPLETE" if len(rows) == 69 else "PARTIAL",
        "n": len(rows),
        "n_skip": sum(1 for row in rows if row.get("skip")),
        "n_intact": len(intact),
        "n_valid_intact": sum(1 for row in intact if row.get("valid")),
        "device": DEVICE,
        "decode_steps": STEPS,
        "predictions_sha256": sha_bytes(pred_path),
        "formal": False,
        "changes_exp2_lock": False,
    }
    write_json(out_dir / "summary_private.json", summary)
    public = {
        "banner": BANNER,
        "status": summary["status"],
        "n": summary["n"],
        "n_skip": summary["n_skip"],
        "n_intact": summary["n_intact"],
        "n_valid_intact": summary["n_valid_intact"],
        "intact_valid_rate": (
            summary["n_valid_intact"] / summary["n_intact"] if summary["n_intact"] else None
        ),
        "device": DEVICE,
        "decode_steps": STEPS,
        "predictions_sha256": summary["predictions_sha256"],
        "formal": False,
        "changes_exp2_lock": False,
        "note": "Side diagnostic only. Does not change locked EXP2 S=64.",
    }
    write_json(
        run_dir / "audit" / "s128_ad_fill_side_diagnostic_20261224" / "summary.json",
        public,
    )
    log(f"DONE n={summary['n']} valid_intact={summary['n_valid_intact']}/{summary['n_intact']}")
    backend.model = None
    return 0 if summary["status"] == "COMPLETE" else 1


if __name__ == "__main__":
    sys.exit(main())
