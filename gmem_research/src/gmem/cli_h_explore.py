"""CLI handlers for the isolated H exploratory track."""

from __future__ import annotations

import json
from pathlib import Path

from gmem.experiment.h_explore import (
    BANNER,
    PROTOCOL,
    ExploreError,
    assert_exploratory_config,
    assert_run_isolated,
    freeze_h_common,
    run_exp0,
)
from gmem.manifests import write_json
from gmem.types import ExitCode


def dispatch(args, config: dict, run_dir: Path) -> int:
    try:
        assert_exploratory_config(config)
        assert_run_isolated(run_dir.name, run_dir)
    except ExploreError as exc:
        write_json(run_dir / "explore" / "stage.json", {"status": "BLOCKED", "reason": str(exc), "banner": BANNER})
        print(json.dumps({"status": "BLOCKED", "reason": str(exc), "banner": BANNER}, indent=2))
        return ExitCode.PROTOCOL

    if args.cmd == "doctor":
        payload = {
            "protocol": PROTOCOL,
            "banner": BANNER,
            "status": "PASS",
            "formal_g0_untouched": True,
            "formal_g1_untouched": True,
            "run": run_dir.name,
        }
        write_json(run_dir / "env" / "doctor.json", payload)
        print(json.dumps(payload, indent=2))
        return ExitCode.OK

    if args.cmd == "audit" and getattr(args, "stage", None) == "EXP0":
        try:
            summary = run_exp0(config, run_dir)
        except Exception as exc:
            write_json(run_dir / "EXP0" / "summary.json", {"status": "BLOCKED", "reason": str(exc), "banner": BANNER})
            print(json.dumps({"status": "BLOCKED", "reason": str(exc), "banner": BANNER}, indent=2))
            return ExitCode.FAULT
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return ExitCode.OK if summary.get("status") == "PASS" else ExitCode.MISSING

    if args.cmd == "probe" and getattr(args, "stage", None) == "EXP1":
        from gmem.experiment.h_explore_exp1 import run_exp1

        models = getattr(args, "models", None) or "ar,illada"
        summary = run_exp1(config, run_dir, models=models)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return ExitCode.OK if summary.get("status") == "PASS" else ExitCode.MISSING

    if args.cmd == "freeze":
        try:
            payload = freeze_h_common(config, run_dir)
        except ExploreError as exc:
            write_json(run_dir / "locks" / "H_common.json", {"status": "BLOCKED", "reason": str(exc), "banner": BANNER})
            print(json.dumps({"status": "BLOCKED", "reason": str(exc), "banner": BANNER}, indent=2))
            return ExitCode.MISSING
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return ExitCode.OK

    if args.cmd == "train":
        from gmem.experiment.h_explore_train import run_train

        schema = args.schema or "value_label_time_scope"
        result = run_train(config, run_dir, model=args.model, schema=schema, seed=int(args.seed), resume=bool(args.resume))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if result.get("status") == "PASS":
            return ExitCode.OK
        if result.get("status") == "BLOCKED":
            return ExitCode.MISSING
        return ExitCode.FAULT

    if args.cmd == "evaluate" and getattr(args, "stage", None) == "EXP2":
        from gmem.experiment.h_explore_eval_run import run_exp2

        try:
            payload = run_exp2(config, run_dir)
        except Exception as exc:
            write_json(run_dir / "evaluation" / "summary.json", {"status": "BLOCKED", "reason": str(exc), "banner": "EXPLORATORY_ONLY — H_ONLY — S_ASSUMED — INNER_DEV_H — TRAINING_DISJOINT — DEVELOPMENT_SET_NOT_FINAL_TEST — SINGLE_SEED — NOT_FOR_FORMAL_CLAIMS"})
            print(json.dumps({"status": "BLOCKED", "reason": str(exc)}, indent=2))
            return ExitCode.FAULT
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return ExitCode.OK if payload.get("status") == "COMPLETE" else ExitCode.MISSING

    if args.cmd == "report":
        from gmem.report.h_explore import write_report

        payload = write_report(config, run_dir)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return ExitCode.OK if payload.get("status") in {"PASS", "PARTIAL"} else ExitCode.MISSING

    write_json(
        run_dir / str(args.cmd) / "stage.json",
        {"status": "BLOCKED", "reason": "command is not part of the exploratory track", "banner": BANNER, "protocol": PROTOCOL},
    )
    return ExitCode.PROTOCOL
