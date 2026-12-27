"""Parent-side dispatch: device choice, worker processes, smoke barrier, metering and recovery."""

from __future__ import annotations

import json
from pathlib import Path
import os
import subprocess
import sys
import time
import uuid

from gmem.fixv3_dingo.util import EXIT_HOLD, EXIT_OK, EXIT_VIOLATION, EXIT_WAIT, Hold, Wait, append_jsonl, now, read_json, read_jsonl, require, write_json

RESOURCE_EXIT = 75


def smi() -> list[dict]:
    out = subprocess.check_output(["nvidia-smi", "--query-gpu=index,uuid,name,memory.total,memory.free,utilization.gpu", "--format=csv,noheader,nounits"], text=True)
    rows = []
    for line in out.strip().splitlines():
        index, uid, name, total, free, util = [x.strip() for x in line.split(",")]
        rows.append({"index": int(index), "uuid": uid, "name": name, "total_mib": int(total), "free_mib": int(free), "util": util})
    return rows


def external(uid: str) -> str:
    try:
        apps = subprocess.check_output(["nvidia-smi", "--query-compute-apps=gpu_uuid,pid", "--format=csv,noheader"], text=True)
    except Exception:
        return "UNKNOWN"
    return "OBSERVED" if any(line.startswith(uid) for line in apps.splitlines()) else "NOT_OBSERVED"


def allowed_devices(allowed_visible: str) -> list[dict]:
    devices = [d for d in smi() if d["name"] == "NVIDIA A100-SXM4-80GB"]
    if allowed_visible not in ("UNSET", ""):
        wanted = {x.strip() for x in allowed_visible.split(",")}
        devices = [d for d in devices if d["uuid"] in wanted or str(d["index"]) in wanted]
    return sorted(devices, key=lambda d: (-d["free_mib"], d["index"]))


def assign(seqs: list[int], devices: list[dict]) -> dict:
    if len(devices) >= 2:
        a, b = devices[0]["uuid"], devices[1]["uuid"]
        return {a: [s for s in seqs if s % 2 == 1], b: [s for s in seqs if s % 2 == 0]}
    return {devices[0]["uuid"]: list(seqs)}


class Meter:
    def __init__(self, ctx):
        self.ctx = ctx
        self.path = ctx.o1 / "meter" / "ledger.jsonl"
        self.seq = len(read_jsonl(self.path))

    def event(self, event, session, **extra) -> None:
        self.seq += 1
        append_jsonl(self.path, {"seq": self.seq, "event": event, "utc": now(), "monotonic_ns": time.monotonic_ns(), **session, **extra})


def meter_summary(events: list[dict]) -> dict:
    spans: dict = {}
    for e in events:
        s = spans.setdefault(e["session_id"], {"uuid": e["uuid"], "start": e["monotonic_ns"], "end": e["monotonic_ns"], "released": False})
        s["end"] = max(s["end"], e["monotonic_ns"])
        s["released"] = s["released"] or e["event"] == "RELEASE"

    def union(intervals):
        total, end = 0, None
        for a, b in sorted(intervals):
            if end is None or a > end:
                total += b - a
                end = b
            elif b > end:
                total += b - end
                end = b
        return total / 1e9

    per = {}
    for s in spans.values():
        per.setdefault(s["uuid"], []).append((s["start"], s["end"]))
    return {"gpu_wall_seconds": round(sum(union(v) for v in per.values()), 3), "gpu_elapsed_seconds": round(union([(s["start"], s["end"]) for s in spans.values()]), 3),
            "by_device": {k: round(union(v), 3) for k, v in per.items()}, "meter_incomplete": any(not s["released"] for s in spans.values()), "sessions": len(spans)}


def worker_env(ctx, uid: str) -> dict:
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "LC_ALL", "USER", "CUDA_DEVICE_ORDER", "LD_LIBRARY_PATH")}
    env.update({"CUDA_VISIBLE_DEVICES": uid, "PYTHONHASHSEED": "42", "PYTHONDONTWRITEBYTECODE": "1", "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
                "HF_HUB_DISABLE_TELEMETRY": "1", "PYTHONPATH": str(ctx.pkg / "src"), "TRITON_CACHE_DIR": str(ctx.w / "triton"), "HF_MODULES_CACHE": str(ctx.w / "hf_modules"),
                "TMPDIR": str(ctx.w / "tmp"), "DGO_ROOT": str(ctx.root)})
    return env


def pending(ctx) -> list[int]:
    return [s for s in range(1, 58) if not ctx.request_file(s).is_file()]


def dispatch(ctx, python: str, resume: bool, devices_fn=allowed_devices, popen=None, sleep=time.sleep, poll=1.0) -> dict:
    """Run workers until every request has a terminal file or a HOLD stops dispatch."""
    todo = pending(ctx)
    if not todo:
        return {"status": "ALREADY_COMPLETE", "generated": 0, "gpu_requested": False}
    meter = Meter(ctx)
    attempts = ctx.o1 / "runtime" / "attempts.jsonl"
    failures: dict = {}
    generated = 0
    waited = 0.0
    while True:
        todo = pending(ctx)
        if not todo:
            break
        devices = devices_fn(os.environ.get("DGO_ALLOWED_VISIBLE", "UNSET"))
        usable = [d for d in devices if d["uuid"] not in failures.get("dead", set())][: ctx.cfg["scheduler"]["max_workers"]]
        if not usable:
            waited += ctx.cfg["scheduler"]["resource_poll_seconds"]
            append_jsonl(ctx.o1 / "events.jsonl", {"at": now(), "event": "WAIT_RESOURCE", "reason": "no allowed device"})
            sleep(ctx.cfg["scheduler"]["resource_poll_seconds"])
            continue
        plan = assign(todo, usable)
        run_tag = uuid.uuid4().hex[:8]
        workers = []
        for d in usable:
            seqs = plan[d["uuid"]]
            if not seqs:
                continue
            attempt = f"w-{run_tag}-{d['index']}"
            run_dir = ctx.o1 / "runtime" / attempt
            run_dir.mkdir(parents=True)
            ticket = {"attempt": attempt, "uuid": d["uuid"], "index": d["index"], "seqs": seqs, "run_dir": str(run_dir), "session_id": uuid.uuid4().hex,
                      "freeze_sha256": (ctx.o1 / "freeze_sha256.txt").read_text().strip(), "resume": resume}
            write_json(run_dir / "ticket.json", ticket)
            session = {"session_id": ticket["session_id"], "uuid": d["uuid"], "attempt": attempt}
            meter.event("REQUEST", session, external_load=external(d["uuid"]), free_mib=d["free_mib"])
            out, err = open(run_dir / "stdout.log", "wb"), open(run_dir / "stderr.log", "wb")
            proc = (popen or _popen)(ctx, python, run_dir / "ticket.json", worker_env(ctx, d["uuid"]), out, err)
            workers.append({"ticket": ticket, "proc": proc, "files": (out, err), "session": session, "device": d, "last_beat": time.monotonic()})
            append_jsonl(attempts, {"at": now(), "event": "LAUNCH", "attempt": attempt, "uuid": d["uuid"], "seqs": seqs, "pid": getattr(proc, "pid", None), "free_mib": d["free_mib"]})
        # Smoke barrier: every launched worker must pass before any formal request.
        while any(not (Path(w["ticket"]["run_dir"]) / "smoke.json").is_file() and w["proc"].poll() is None for w in workers):
            _beat(meter, workers)
            sleep(poll)
        failed_smoke = [w for w in workers if w["proc"].poll() not in (None, 0) and not (Path(w["ticket"]["run_dir"]) / "smoke.json").is_file()]
        if failed_smoke:
            for w in workers:
                _finish(ctx, meter, attempts, w)
            codes = [w["proc"].returncode for w in failed_smoke]
            if any(c == RESOURCE_EXIT for c in codes):
                _record_resource_failure(ctx, failures, failed_smoke, sleep)
                continue
            raise Hold("HOLD_IMPL" if all(c == EXIT_HOLD for c in codes) else "HOLD_ENV", f"smoke failed with exit codes {codes}", [w["ticket"]["attempt"] for w in failed_smoke])
        write_json(ctx.o1 / "runtime" / f"go_{run_tag}.json", {"at": now(), "attempts": [w["ticket"]["attempt"] for w in workers]})
        while any(w["proc"].poll() is None for w in workers):
            _beat(meter, workers)
            sleep(poll)
        results = [_finish(ctx, meter, attempts, w) for w in workers]
        generated += sum(r.get("generated", 0) for r in results if r)
        bad = [(w, r) for w, r in zip(workers, results) if w["proc"].returncode != 0]
        if bad:
            codes = [w["proc"].returncode for w, _ in bad]
            append_jsonl(ctx.o1 / "events.jsonl", {"at": now(), "event": "WORKER_EXIT", "codes": codes, "results": [r for _, r in bad]})
            if EXIT_VIOLATION in codes:
                raise Hold("HOLD_GUARD", "worker reported a guard violation", codes)
            if all(c == RESOURCE_EXIT for c in codes):
                _record_resource_failure(ctx, failures, [w for w, _ in bad], sleep)
                continue
            raise Hold("HOLD_IMPL", f"worker exit codes {codes}", [r for _, r in bad])
    return {"status": "COMPLETE", "generated": generated, "waited_seconds": waited}


def _popen(ctx, python, ticket, env, out, err):
    return subprocess.Popen([python, "-m", "gmem.fixv3_dingo.worker", "--ticket", str(ticket)], env=env, stdout=out, stderr=err, cwd=str(ctx.pkg), close_fds=True)


def _beat(meter, workers) -> None:
    for w in workers:
        if w["proc"].poll() is None and time.monotonic() - w["last_beat"] >= 10:
            meter.event("HEARTBEAT", w["session"])
            w["last_beat"] = time.monotonic()


def _finish(ctx, meter, attempts, w) -> dict:
    code = w["proc"].poll()
    if code is None:
        w["proc"].wait()
        code = w["proc"].returncode
    for f in w["files"]:
        f.close()
    meter.event("RELEASE", w["session"], free_mib=next((d["free_mib"] for d in smi() if d["uuid"] == w["ticket"]["uuid"]), None))
    path = Path(w["ticket"]["run_dir"]) / "result.json"
    result = read_json(path) if path.is_file() else {"status": "NO_RESULT"}
    append_jsonl(attempts, {"at": now(), "event": "EXIT", "attempt": w["ticket"]["attempt"], "uuid": w["ticket"]["uuid"], "exit_code": code, "status": result.get("status"), "reason": result.get("reason"), "generated": result.get("generated")})
    return result


def _record_resource_failure(ctx, failures, workers, sleep) -> None:
    """Both cards short: wait until free memory on a failed card grows past the failure observation."""
    observed = {w["ticket"]["uuid"]: next((d["free_mib"] for d in smi() if d["uuid"] == w["ticket"]["uuid"]), 0) for w in workers}
    append_jsonl(ctx.o1 / "events.jsonl", {"at": now(), "event": "RESOURCE_FAILURE", "free_mib": observed})
    while True:
        sleep(ctx.cfg["scheduler"]["resource_poll_seconds"])
        current = {d["uuid"]: d["free_mib"] for d in smi()}
        if any(current.get(u, 0) > f for u, f in observed.items()):
            return
