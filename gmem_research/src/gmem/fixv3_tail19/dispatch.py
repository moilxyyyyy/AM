"""Parent-side dispatch. The parent process does not use CUDA."""

from __future__ import annotations

import json
import os
import subprocess
import time
import uuid
from pathlib import Path

from gmem.fixv3_tail19.util import Hold, Wait, append_jsonl, now, publish_new, read_json, require, sha_file, write_json

SELECTED = [2, 3, 4, 12, 13, 16, 17, 19, 20, 21, 25, 28, 41, 42, 43, 45, 46, 50, 53]
PILOT = [2, 3]


def smi():
    out = subprocess.run(["nvidia-smi", "--query-gpu=index,uuid,memory.free,name", "--format=csv,noheader,nounits"], check=True, capture_output=True, text=True).stdout
    rows = []
    for line in out.splitlines():
        idx, uid, free, name = [x.strip() for x in line.split(",", 3)]
        rows.append({"index": int(idx), "uuid": uid, "free_mib": int(float(free)), "name": name})
    return rows


def allowed_devices(visible: str):
    rows = [r for r in smi() if "A100" in r["name"] and r["free_mib"] >= 0]
    if visible == "__UNSET__":
        chosen = rows
    elif visible.strip() == "":
        chosen = []
    else:
        want = {x.strip() for x in visible.split(",") if x.strip()}
        chosen = [r for r in rows if r["uuid"] in want or str(r["index"]) in want]
    chosen.sort(key=lambda r: (-r["free_mib"], r["uuid"]))
    return chosen[:2]


def panel_rows(ctx):
    import csv

    rows = list(csv.DictReader((ctx.d / "panel" / "selected.csv").open(encoding="utf-8")))
    require([int(r["seq"]) for r in rows] == SELECTED, "HOLD_PANEL", "selected order")
    return rows


def pending(ctx, seqs):
    return [s for s in seqs if not ctx.request_file(s).is_file()]


def meter(ctx, session, event, uid, attempt, seq=None):
    append_jsonl(ctx.o / "meter" / "ledger.jsonl", {"session_id": session, "event": event, "uuid": uid, "attempt": attempt, "seq": seq,
                                                    "monotonic_ns": time.monotonic_ns(), "utc": now()})


def launch(ctx, python, uid, pairs, freeze):
    attempt = f"w-{uuid.uuid4().hex[:8]}"
    run_dir = ctx.w / "attempts" / attempt
    out_dir = run_dir / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    ticket = {"run_id": ctx.cfg["run_id"], "freeze_sha256": freeze, "attempt": attempt, "uuid": uid, "out_dir": str(out_dir),
              "pairs": [[int(p["seq"]), p["request_id"], int(p["p"]), int(p["t_star"])] for p in pairs]}
    ticket_path = run_dir / "ticket.json"
    write_json(ticket_path, ticket)
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "LC_ALL", "USER")}
    env.update({"CUDA_VISIBLE_DEVICES": uid, "PYTHONHASHSEED": "42", "PYTHONDONTWRITEBYTECODE": "1", "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
                "HF_HUB_DISABLE_TELEMETRY": "1", "TOKENIZERS_PARALLELISM": "false", "PYTHONPATH": str(ctx.pkg / "src"),
                "TRITON_CACHE_DIR": str(ctx.w / "triton"), "HF_MODULES_CACHE": str(ctx.w / "hf_modules"), "TMPDIR": str(ctx.w / "tmp"),
                "TAIL19_ROOT": str(ctx.root)})
    stdout = open(run_dir / "stdout.log", "wb")
    stderr = open(run_dir / "stderr.log", "wb")
    proc = subprocess.Popen([python, "-m", "gmem.fixv3_tail19.worker", "--ticket", str(ticket_path)], cwd=str(ctx.pkg), env=env, stdout=stdout, stderr=stderr)
    return {"attempt": attempt, "proc": proc, "run_dir": run_dir, "out_dir": out_dir, "ticket": ticket, "stdout": stdout, "stderr": stderr, "uuid": uid,
            "session": uuid.uuid4().hex, "seqs": [int(p["seq"]) for p in pairs]}


def collect(ctx, job) -> dict:
    job["stdout"].close()
    job["stderr"].close()
    code = job["proc"].returncode
    result_path = job["out_dir"] / "result.json"
    result = read_json(result_path) if result_path.is_file() else {"status": "NO_RESULT"}
    dest = ctx.o / "runtime" / job["attempt"]
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("ticket.json", "stdout.log", "stderr.log"):
        src = job["run_dir"] / name
        if src.is_file():
            (dest / name).write_bytes(src.read_bytes())
    if result_path.is_file():
        (dest / "result.json").write_bytes(result_path.read_bytes())
    append_jsonl(ctx.o / "runtime" / "attempts.jsonl", {"at": now(), "attempt": job["attempt"], "uuid": job["uuid"], "seqs": job["seqs"], "exit_code": code,
                                                        "status": result.get("status"), "reason": result.get("reason")})
    if code == 30 or result.get("status") == "HOLD_GUARD" or (result.get("guard") or {}).get("denied"):
        raise Hold("HOLD_GUARD", result.get("reason") or "guard", result)
    if code == 75 or result.get("status") == "RESOURCE":
        return {"resource": True, "result": result}
    if code != 0 or result.get("status") != "OK":
        raise Hold("HOLD_IMPL", result.get("reason") or f"worker exit {code}", result)
    endpoint = read_json(ctx.l / "locks/endpoints.json")["endpoints"]["FIX"]
    for seq in job["seqs"]:
        src = job["out_dir"] / f"{seq:03d}.json"
        require(src.is_file(), "HOLD_IMPL", f"missing output seq {seq}")
        rec = read_json(src)
        require(rec["exit_adapter_digest"] == endpoint["tensors_digest"] and rec["adapter_tensors_digest"] == endpoint["tensors_digest"], "HOLD_IMPL", "exit mount digest")
        require(rec["freeze_sha256"] == ctx.freeze_sha() and rec["attempt"] == job["attempt"], "HOLD_IMPL", "output provenance")
        publish_new(ctx.request_file(seq), src.read_bytes())
    return {"resource": False, "result": result}


def dispatch(ctx, python: str, phase: str, visible: str) -> dict:
    require(phase in ("pilot", "rest"), "HOLD_GATE", "phase")
    rows = {int(r["seq"]): r for r in panel_rows(ctx)}
    want = PILOT if phase == "pilot" else [s for s in SELECTED if s not in PILOT]
    if phase == "pilot":
        devices = allowed_devices(visible)
        if not devices:
            raise Wait("no allowed GPU")
        if len(devices) == 1:
            want = [2]
    todo = pending(ctx, want if phase == "rest" or len(allowed_devices(visible)) >= 1 else want)
    if phase == "pilot" and len(allowed_devices(visible)) == 1:
        todo = pending(ctx, [2])
    elif phase == "pilot":
        todo = pending(ctx, PILOT)
    if not todo:
        return {"status": "ALREADY_COMPLETE", "generated": 0, "phase": phase}
    devices = allowed_devices(visible)
    if not devices:
        raise Wait("no allowed GPU")
    freeze = ctx.freeze_sha()
    # Assign pending sources round-robin after sorting, one resident worker per card.
    buckets = {d["uuid"]: [] for d in devices}
    for i, seq in enumerate(sorted(todo)):
        buckets[devices[i % len(devices)]["uuid"]].append(rows[seq])
    jobs = []
    retries = {}
    generated = 0
    try:
        for d in devices:
            if not buckets[d["uuid"]]:
                continue
            job = launch(ctx, python, d["uuid"], buckets[d["uuid"]], freeze)
            meter(ctx, job["session"], "REQUEST", d["uuid"], job["attempt"], job["seqs"][0])
            jobs.append(job)
        while jobs:
            time.sleep(1)
            for job in list(jobs):
                meter(ctx, job["session"], "HEARTBEAT", job["uuid"], job["attempt"])
                code = job["proc"].poll()
                if code is None:
                    continue
                jobs.remove(job)
                meter(ctx, job["session"], "RELEASE", job["uuid"], job["attempt"])
                outcome = collect(ctx, job)
                if outcome["resource"]:
                    for seq in job["seqs"]:
                        if ctx.request_file(seq).is_file():
                            continue
                        retries[seq] = retries.get(seq, 0) + 1
                        if retries[seq] > 1:
                            raise Wait(f"resource retry exhausted for seq {seq}")
                        time.sleep(30)
                        again = launch(ctx, python, job["uuid"], [rows[seq]], freeze)
                        meter(ctx, again["session"], "REQUEST", job["uuid"], again["attempt"], seq)
                        jobs.append(again)
                else:
                    generated += len(job["seqs"])
        missing = pending(ctx, PILOT if phase == "pilot" and len(devices) > 1 else ([2] if phase == "pilot" else want))
        if phase == "pilot" and len(allowed_devices(visible)) == 1:
            missing = pending(ctx, [2])
        require(not missing, "HOLD_IMPL", f"unfinished {missing}")
    finally:
        for job in jobs:
            if job["proc"].poll() is None:
                job["proc"].terminate()
            meter(ctx, job["session"], "RELEASE", job["uuid"], job["attempt"])
    return {"status": "COMPLETE", "generated": generated, "phase": phase, "devices": [d["uuid"] for d in devices]}
