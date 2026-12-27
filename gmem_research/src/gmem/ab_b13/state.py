"""OUT/status.json, written only by CPU commands and the scheduler."""

from __future__ import annotations

from gmem.ab_b13 import BANNER, REVISION, meter
from gmem.ab_b13.util import now, read_json, read_jsonl, sha_file, write_json

STAGES = ("preflight", "freeze", "ready", "b0", "train", "b1", "infer_pair", "structural", "infer_serial", "seal", "pred", "review", "score", "decide", "report", "final", "deliver")


def load(ctx) -> dict:
    path = ctx.out / "status.json"
    if path.is_file():
        return read_json(path)
    return {"stage": "preflight", "execution": "RUNNING", "reason_codes": [], "completed": [], "worker_status": {}, "review_transfers": {"CAL": 0, "B": 0}, "next_command": None}


def pending(completed: list[str]) -> list[str]:
    return [s for s in STAGES if s not in completed]


def update(ctx, *, done: str | None = None, stage: str | None = None, execution: str | None = None, reasons: list | None = None, **extra) -> dict:
    status = load(ctx)
    if done and done not in status["completed"]:
        status["completed"].append(done)
    if stage:
        status["stage"] = stage
    if execution:
        status["execution"] = execution
    if reasons is not None:
        status["reason_codes"] = reasons
    status.update(extra)
    events = read_jsonl(ctx.out / "meter" / "ledger.jsonl")
    summary = meter.summarize(events)
    status.update({
        "revision": REVISION, "banner": BANNER,
        "run_id": read_json(ctx.out / "run.json")["run_id"] if (ctx.out / "run.json").is_file() else None,
        "pending": pending(status["completed"]),
        "parent_lock_sha256": sha_file(ctx.lock("parent")) if ctx.lock("parent").is_file() else None,
        "source_lock_sha256": sha_file(ctx.lock("source")) if ctx.lock("source").is_file() else None,
        "gpu_wall_seconds": summary["gpu_wall_seconds"], "gpu_elapsed_seconds": summary["gpu_elapsed_seconds"],
        "by_stage": summary["by_stage"], "by_arm": summary["by_arm"], "by_device": summary["by_device"],
        "meter_incomplete": summary["meter_incomplete"], "formal": False, "e2v_allowed": False,
        "next_allowed": status.get("next_allowed", "REPORT_ONLY"), "updated_at": now(),
    })
    write_json(ctx.out / "status.json", status)
    return status
