"""Command line for protocol gmem-2.0.

Every subcommand accepts ``--config`` and ``--run``. Run commands also accept
``--dry-run`` and ``--resume``. A dry-run checks structure and does not write
official scores.
"""

from __future__ import annotations

import argparse
import os
import platform
import sys
import traceback
from pathlib import Path

from gmem.config import ConfigError, load_config, package_root, safe_run_name
from gmem.manifests import atomic_write, code_hash, write_json
from gmem.models.common import ModelPathError, cuda_available, resolve_local_model
from gmem.report.decision import evaluate_gate
from gmem.types import ExitCode, Status

RUN_COMMANDS = {
    "fetch",
    "audit",
    "decide",
    "probe",
    "build",
    "smoke",
    "train",
    "evaluate",
    "freeze",
    "report",
    "estimate",
    "extend",
    "pipeline",
    "review",
}


def _parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", required=True)
    common.add_argument("--run", required=True)
    running = argparse.ArgumentParser(add_help=False)
    running.add_argument("--dry-run", action="store_true")
    running.add_argument("--resume", action="store_true")

    parser = argparse.ArgumentParser(prog="gmem")
    commands = parser.add_subparsers(dest="cmd", required=True)
    commands.add_parser("doctor", parents=[common])

    fetch = commands.add_parser("fetch", parents=[common, running])
    fetch.add_argument("--datasets", default="alps,multiwoz")

    audit = commands.add_parser("audit", parents=[common, running])
    audit.add_argument("--stage", required=True)
    audit.add_argument("--split", default=None)

    decide = commands.add_parser("decide", parents=[common, running])
    decide.add_argument("--gate", required=True)

    probe = commands.add_parser("probe", parents=[common, running])
    probe.add_argument("--stage", required=True)
    probe.add_argument("--models", default=None)

    review = commands.add_parser("review", parents=[common, running])
    review.add_argument("--kind", required=True)
    review.add_argument("--split", required=True)
    review.add_argument("--action", required=True, choices=["export", "import", "preflight"])

    build = commands.add_parser("build", parents=[common, running])
    build.add_argument("--stage", required=True)

    smoke = commands.add_parser("smoke", parents=[common, running])
    smoke.add_argument("--models", default="ar,dream")

    train = commands.add_parser("train", parents=[common, running])
    train.add_argument("--model", required=True, choices=["ar", "dream", "illada"])
    train.add_argument("--schema", default=None)
    train.add_argument("--seed", type=int, required=True)

    evaluate = commands.add_parser("evaluate", parents=[common, running])
    evaluate.add_argument("--stage", required=True)
    evaluate.add_argument("--split", default=None)
    evaluate.add_argument("--dataset", default=None)
    evaluate.add_argument("--tier", default=None)

    freeze = commands.add_parser("freeze", parents=[common, running])
    freeze.add_argument("--stage", required=True)
    freeze.add_argument("--tier", default=None)

    report = commands.add_parser("report", parents=[common, running])
    report.add_argument("--through", required=True)

    estimate = commands.add_parser("estimate", parents=[common, running])
    estimate.add_argument("--stage", required=True)

    extend = commands.add_parser("extend", parents=[common, running])
    extend.add_argument("--stage", required=True)
    extend.add_argument("--tier", default="full")

    pipeline = commands.add_parser("pipeline", parents=[common, running])
    pipeline.add_argument("--through", required=True)
    return parser


def _run_dir(config: dict, name: str) -> Path:
    root = Path(config.get("paths", {}).get("runs", package_root() / "runs"))
    return root / safe_run_name(name)


def _stage_path(run_dir: Path, stage: str) -> Path:
    return run_dir / stage / "stage.json"


def _write_stage(run_dir: Path, stage: str, status: Status, reason: str, dry_run: bool, extra: dict | None = None) -> None:
    payload = {
        "stage": stage,
        "status": status.value,
        "reason": reason,
        "dry_run": dry_run,
        "protocol": "gmem-2.0",
    }
    if extra:
        payload.update(extra)
    write_json(_stage_path(run_dir, stage), payload)


def _decision(run_dir: Path, gate: str) -> dict | None:
    path = run_dir / "locks" / f"{gate}.json"
    if not path.is_file():
        return None
    import json

    return json.loads(path.read_text(encoding="utf-8"))


def _gate_passed(run_dir: Path, gate: str) -> bool:
    decision = _decision(run_dir, gate)
    return bool(decision and decision.get("status") == Status.PASS.value and not decision.get("dry_run"))


def _public_alps_ready(config: dict) -> bool:
    vendor = Path(config.get("paths", {}).get("vendor", package_root() / "vendor"))
    sample = vendor / "alps-v4" / "benchmark_data" / "dev" / "task1" / "model_input.jsonl"
    if not sample.is_file():
        return False
    head = sample.read_text(encoding="utf-8", errors="ignore")[:80]
    return not head.startswith("version https://git-lfs.github.com/spec/v1")


def _resume_script(run_dir: Path) -> None:
    text = """#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
python -m gmem pipeline --through E0 --config configs/base.yaml --run pilot42_e0fix --resume
"""
    path = run_dir / "resume.sh"
    atomic_write(path, text)
    path.chmod(0o755)


def _doctor(config: dict, run_dir: Path) -> int:
    models = {}
    missing = []
    optional_missing = []
    for name in ("dream", "qwen", "embedder"):
        raw = config.get("paths", {}).get(name)
        try:
            models[name] = str(resolve_local_model(raw))
        except ModelPathError as exc:
            if name == "embedder":
                optional_missing.append(str(exc))
            else:
                missing.append(str(exc))
    payload = {
        "status": Status.BLOCKED.value if missing else Status.PASS.value,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "cuda": cuda_available(),
        "models": models,
        "missing": missing,
        "optional_missing": optional_missing,
        "code_hash": code_hash(package_root()),
        "in_tmux": bool(os.environ.get("TMUX")),
        "dry_run": False,
    }
    try:
        import torch

        payload["torch"] = torch.__version__
        if torch.cuda.is_available():
            payload["gpus"] = [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())]
    except Exception as exc:  # pragma: no cover - environment dependent
        payload["torch_error"] = str(exc)
    write_json(run_dir / "env" / "doctor.json", payload)
    return ExitCode.MISSING if missing else ExitCode.OK


def _decide(config: dict, run_dir: Path, gate: str, dry_run: bool) -> int:
    del config
    if dry_run:
        write_json(
            run_dir / "locks" / f"{gate}.json",
            {"gate": gate, "status": Status.PENDING.value, "dry_run": True, "reason": "dry-run"},
        )
        return ExitCode.OK
    evidence_path = run_dir / "locks" / f"{gate}.evidence.json"
    if not evidence_path.is_file():
        write_json(
            run_dir / "locks" / f"{gate}.json",
            {
                "gate": gate,
                "status": Status.BLOCKED.value,
                "dry_run": False,
                "reason": f"missing {evidence_path.name}",
            },
        )
        return ExitCode.MISSING
    import json

    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    decision = evaluate_gate(gate, evidence)
    decision["dry_run"] = False
    write_json(run_dir / "locks" / f"{gate}.json", decision)
    if decision["status"] in {Status.PASS.value, Status.HOLD.value}:
        return ExitCode.OK
    if decision["status"] == Status.STOP.value:
        return ExitCode.STOP
    return ExitCode.MISSING


def _blocked(run_dir: Path, stage: str, reason: str) -> int:
    _write_stage(run_dir, stage, Status.BLOCKED, reason, dry_run=False)
    _resume_script(run_dir)
    return ExitCode.MISSING


def _audit_e0(config: dict, run_dir: Path, resume: bool) -> int:
    if not _public_alps_ready(config):
        return _blocked(run_dir, "E0", "public AlpsBench rows are not materialized")
    missing = []
    for name in ("dream", "qwen"):
        try:
            resolve_local_model(config.get("paths", {}).get(name))
        except ModelPathError as exc:
            missing.append(str(exc))
    if missing:
        return _blocked(run_dir, "E0", "local Dream or Qwen snapshot is missing")
    from gmem.experiment.artifacts import execute_e0

    result = execute_e0(config, run_dir, resume=resume)
    if result["status"] == Status.BLOCKED.value:
        return ExitCode.MISSING
    return ExitCode.OK


def _probe_e1(config: dict, run_dir: Path, resume: bool) -> int:
    missing = []
    for name in ("dream", "qwen"):
        try:
            resolve_local_model(config.get("paths", {}).get(name))
        except ModelPathError as exc:
            missing.append(str(exc))
    if missing:
        return _blocked(run_dir, "E1", "local Dream or Qwen snapshot is missing")
    from gmem.experiment.e1_run import execute_e1

    return execute_e1(config, run_dir, resume=resume)


def _pipeline_e0(config: dict, run_dir: Path, resume: bool) -> int:
    doctor_code = _doctor(config, run_dir)
    if doctor_code != ExitCode.OK:
        return doctor_code
    audit_code = _audit_e0(config, run_dir, resume=resume)
    if audit_code != ExitCode.OK:
        return audit_code
    return _decide(config, run_dir, "G0", dry_run=False)


def main(argv: list[str] | None = None) -> int:
    try:
        args = _parser().parse_args(argv)
        config = load_config(args.config)
        run_dir = _run_dir(config, args.run)
        run_dir.mkdir(parents=True, exist_ok=True)
        if config.get("protocol") == "gmem-3.0":
            from gmem.cli_v3 import dispatch

            if args.cmd in RUN_COMMANDS and bool(getattr(args, "dry_run", False)):
                _write_stage(run_dir, args.cmd, Status.PENDING, "dry-run structure check", dry_run=True)
                return ExitCode.OK
            return dispatch(args, config, run_dir)
        if config.get("protocol") == "gmem-3.0-h-explore-s-assumed-v1":
            from gmem.cli_h_explore import dispatch as dispatch_explore

            return dispatch_explore(args, config, run_dir)
        dry_run = bool(getattr(args, "dry_run", False))
        command = args.cmd
        if command in RUN_COMMANDS and dry_run:
            _write_stage(run_dir, command, Status.PENDING, "dry-run structure check", dry_run=True)
            if command == "decide":
                return _decide(config, run_dir, args.gate, dry_run=True)
            if command == "pipeline":
                for stage in ("E0", "E1", "E2F", "E2V", "E3", "E4"):
                    _write_stage(run_dir, stage, Status.PENDING, "dry-run; not a result", dry_run=True)
                write_json(
                    run_dir / "manifest.json",
                    {
                        "protocol": "gmem-2.0",
                        "run": args.run,
                        "dry_run": True,
                        "through": args.through,
                        "code_hash": code_hash(package_root()),
                        "note": "dry-run output is not an official result",
                    },
                )
            return ExitCode.OK

        if command == "doctor":
            return _doctor(config, run_dir)
        if command == "decide":
            return _decide(config, run_dir, args.gate, dry_run=False)
        if command == "audit" and args.stage == "E0":
            return _audit_e0(config, run_dir, resume=bool(args.resume))
        if command == "pipeline":
            if args.through != "E0":
                _write_stage(run_dir, "pipeline", Status.BLOCKED, "this entry only executes through E0", False)
                return ExitCode.PROTOCOL
            return _pipeline_e0(config, run_dir, resume=bool(args.resume))
        if command == "train":
            if not _gate_passed(run_dir, "G0") or not _gate_passed(run_dir, "G1"):
                _write_stage(run_dir, "E2F", Status.BLOCKED, "G0 or G1 has not passed; training refused", False)
                return ExitCode.PROTOCOL
        if command == "evaluate" and args.stage == "E2V":
            if not _gate_passed(run_dir, "G2"):
                _write_stage(run_dir, "E2V", Status.BLOCKED, "G2 has not passed; validation stays sealed", False)
                return ExitCode.PROTOCOL
        if command == "probe" and args.stage == "E1":
            return _probe_e1(config, run_dir, resume=bool(args.resume))
        if command in {"probe", "build", "smoke", "train", "evaluate", "audit", "fetch", "pipeline"}:
            if command != "fetch" and not _public_alps_ready(config) and command != "estimate":
                if command == "pipeline" or args.stage if hasattr(args, "stage") else True:
                    stage = getattr(args, "stage", None) or ("E0" if command == "pipeline" else command)
                    return _blocked(run_dir, stage, "public AlpsBench rows are not materialized")
        if command == "fetch":
            return _blocked(run_dir, "fetch", "use scripts/fetch_sources.sh inside tmux; CLI fetch does not download models")
        if command in {"extend", "estimate", "freeze", "report", "probe", "build", "smoke", "audit"}:
            stage = getattr(args, "stage", None) or getattr(args, "through", command)
            return _blocked(run_dir, str(stage), "stage inputs are not ready")
        _write_stage(run_dir, command, Status.PENDING, "not implemented for this invocation", False)
        return ExitCode.PROTOCOL
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return ExitCode.PROTOCOL
    except Exception:
        traceback.print_exc()
        return ExitCode.FAULT


if __name__ == "__main__":
    raise SystemExit(main())
