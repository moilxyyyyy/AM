"""Internal single-GPU worker. Only the scheduler may start it (it needs a ticket)."""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from pathlib import Path

from gmem.ab_b13.config import load_context
from gmem.ab_b13.util import FileLock, Hold, Violation, now, read_json, require, sha_file, write_json

RESOURCE_EXIT = 75


def is_resource_error(exc: BaseException) -> bool:
    text = f"{type(exc).__name__}: {exc}".lower()
    return any(s in text for s in ("out of memory", "outofmemoryerror", "cuda error: unspecified", "device-side assert", "cuda-capable device(s) is/are busy", "device lost", "cublaslt"))


def validate_ticket(ctx, ticket: dict) -> None:
    from gmem.ab_b13 import freeze, scheduler

    require(Path(ticket["ticket_path"]).is_relative_to(ctx.out / "runtime"), "HOLD_GATE", "ticket outside runtime")
    require(ticket["run_id"] == read_json(ctx.out / "run.json")["run_id"], "HOLD_GATE", "run id")
    scheduler.check_gate(ctx, ticket["batch"])
    require({p.stem: sha_file(p) for p in sorted((ctx.out / "locks").glob("*.json"))} == ticket["lock_sha256"], "HOLD_DRIFT", "locks changed since dispatch")
    freeze.check_code_lock(ctx)
    require(any(t["arm"] == ticket["arm"] and t["model"] == ticket["model"] for t in scheduler.TASKS[ticket["batch"]]), "HOLD_GATE", "task not in batch")
    if ticket["arm"] == "FIX-S":
        require(read_json(ctx.out / "structural.json")["trigger_serial"], "HOLD_GATE", "FIX-S not triggered")


def run_task(ctx, ticket: dict) -> dict:
    import torch

    from gmem.ab_b13 import guard

    require(torch.cuda.device_count() == 1, "HOLD_ENV", f"worker sees {torch.cuda.device_count()} devices")
    observed = "GPU-" + str(torch.cuda.get_device_properties(0).uuid)
    require(observed == ticket["device_uuid"], "HOLD_ENV", f"device {observed} != assigned {ticket['device_uuid']}")
    meta = {
        "attempt_id": ticket["attempt_id"], "session_id": ticket["session_id"], "device_uuid": observed, "run_id": ticket["run_id"],
        "wall_before": ticket["wall_before"], "code_lock_sha256": ticket["lock_sha256"]["code"], "config_sha256": sha_file(ctx.cfg_path),
    }
    role = "infer" if ticket["batch"].startswith("infer") else "train"
    guard.install(ctx, role, ticket["arm"])
    from gmem.models.adapters import Backend

    if role == "train":
        from gmem.ab_b13 import train

        if ticket["arm"] == "B0":
            result = train.run_b0(ctx, meta, Backend)
            summary = {k: {x: result[k].get(x) for x in ("steps", "peak_allocated_mb")} for k in ("BUG4", "FIX4")}
        else:
            result = train.run_arm(ctx, ticket["arm"], meta, Backend)
            summary = {k: result[k] for k in ("status", "adapter_model_sha256", "peak_allocated_mb")}
    else:
        from gmem.ab_b13 import infer

        summary = infer.run_infer(ctx, ticket["arm"], meta, Backend)
    free, total = torch.cuda.mem_get_info(0)
    summary["device_free_mib_at_end"] = free // 2**20
    summary["peak_allocated_mb_process"] = torch.cuda.max_memory_allocated(0) / 2**20
    return summary


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="gmem.ab_b13.worker")
    parser.add_argument("--config", required=True)
    parser.add_argument("--data-root", required=True)
    parser.add_argument("--ticket", required=True)
    args = parser.parse_args(argv)
    ctx = load_context(args.config, args.data_root)
    ticket = read_json(args.ticket)
    run_dir = Path(ticket["run_dir"])
    result = {"status": "STARTED", "pid": os.getpid(), "started_at": now()}
    code = 1
    try:
        validate_ticket(ctx, ticket)
        with FileLock(ctx.out / "runtime" / "locks" / f"{ticket['stage']}_{ticket['arm']}.lock"):
            summary = run_task(ctx, ticket)
        result.update({"status": "OK", "summary": summary})
        code = 0
    except Violation as exc:
        result.update({"status": "VIOLATION", "reason": str(exc)})
        code = 40
    except Hold as exc:
        result.update({"status": exc.code, "reason": str(exc)})
        code = 20
    except BaseException as exc:  # resource errors must be classified
        traceback.print_exc()
        if is_resource_error(exc):
            result.update({"status": "RESOURCE_ERROR", "reason": f"{type(exc).__name__}: {str(exc)[:400]}"})
            code = RESOURCE_EXIT
        else:
            result.update({"status": "TECHNICAL_ERROR", "reason": f"{type(exc).__name__}: {str(exc)[:400]}"})
            code = 1
    from gmem.ab_b13 import guard

    result.update({"finished_at": now(), "exit_code": code, "read_audit": guard.report()})
    guard.disable()
    write_json(run_dir / "result.json", result)
    print(json.dumps({k: result[k] for k in ("status", "exit_code")} | {"reason": result.get("reason")}, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
