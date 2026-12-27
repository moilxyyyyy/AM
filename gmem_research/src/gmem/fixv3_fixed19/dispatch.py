"""CPU parent dispatcher. Does not read historical predictions."""

from __future__ import annotations

import os
import subprocess
import time
import uuid

from gmem.fixv3_fixed19.extract import SCHEDULE_SHA
from gmem.fixv3_fixed19.util import Hold, Wait, append_jsonl, now, publish_new, read_json, read_jsonl, require, sha_file, write_json

PILOT = [2, 3]


def devices(visible: str):
    out = subprocess.run(["nvidia-smi", "--query-gpu=index,uuid,memory.free,name", "--format=csv,noheader,nounits"], check=True, capture_output=True, text=True).stdout
    rows = []
    for line in out.splitlines():
        idx, uid, free, name = [x.strip() for x in line.split(",", 3)]
        rows.append({"index": int(idx), "uuid": uid, "free_mib": int(float(free)), "name": name})
    rows = [r for r in rows if "A100" in r["name"]]
    if visible == "__UNSET__":
        chosen = rows
    elif visible.strip() == "":
        chosen = []
    else:
        want = {x.strip() for x in visible.split(",") if x.strip()}
        chosen = [r for r in rows if r["uuid"] in want or str(r["index"]) in want]
    chosen.sort(key=lambda r: (-r["free_mib"], r["uuid"]))
    return chosen[:2]


def meter(ctx, session, event, uid, attempt):
    append_jsonl(ctx.o / "meter/ledger.jsonl", {"session_id": session, "event": event, "uuid": uid, "attempt": attempt, "monotonic_ns": time.monotonic_ns(), "utc": now()})


def dispatch(ctx, python: str, phase: str, visible: str) -> dict:
    panel = read_jsonl(ctx.d / "schedule/panel.jsonl")
    by = {r["seq"]: r for r in panel}
    require(sha_file(ctx.d / "schedule/positions.jsonl") == SCHEDULE_SHA, "HOLD_SCHEDULE", "schedule")
    cards = devices(visible)
    if not cards:
        raise Wait("no allowed GPU")
    if phase == "pilot":
        want = PILOT if len(cards) > 1 else [2, 3]
    else:
        want = [r["seq"] for r in panel if r["seq"] not in PILOT]
    todo = [s for s in want if not ctx.request_file(s).is_file()]
    if not todo:
        return {"status": "ALREADY_COMPLETE", "generated": 0}
    buckets = {c["uuid"]: [] for c in cards}
    for i, seq in enumerate(todo):
        buckets[cards[i % len(cards)]["uuid"]].append(by[seq])
    jobs = []
    generated = 0
    retries = {}
    try:
        for card in cards:
            if buckets[card["uuid"]]:
                jobs.append(launch(ctx, python, card["uuid"], buckets[card["uuid"]]))
        while jobs:
            time.sleep(1)
            for job in list(jobs):
                meter(ctx, job["session"], "HEARTBEAT", job["uuid"], job["attempt"])
                if job["proc"].poll() is None:
                    continue
                jobs.remove(job)
                meter(ctx, job["session"], "RELEASE", job["uuid"], job["attempt"])
                outcome = collect(ctx, job)
                if outcome == "resource":
                    for seq in job["seqs"]:
                        if ctx.request_file(seq).is_file():
                            continue
                        retries[seq] = retries.get(seq, 0) + 1
                        if retries[seq] > 1:
                            raise Wait(f"retry exhausted seq {seq}")
                        time.sleep(30)
                        jobs.append(launch(ctx, python, job["uuid"], [by[seq]]))
                else:
                    generated += len(job["seqs"])
        missing = [s for s in want if not ctx.request_file(s).is_file()]
        require(not missing, "HOLD_IMPL", f"unfinished {missing}")
    finally:
        for job in jobs:
            if job["proc"].poll() is None:
                job["proc"].terminate()
            meter(ctx, job["session"], "RELEASE", job["uuid"], job["attempt"])
    return {"status": "COMPLETE", "generated": generated, "devices": [c["uuid"] for c in cards]}


def launch(ctx, python, uid, pairs):
    attempt = "w-" + uuid.uuid4().hex[:8]
    run_dir = ctx.w / "attempts" / attempt
    out_dir = run_dir / "out"
    out_dir.mkdir(parents=True)
    ticket = {"run_id": ctx.cfg["run_id"], "freeze_sha256": ctx.freeze_sha(), "attempt": attempt, "uuid": uid, "out_dir": str(out_dir),
              "schedule_sha256": SCHEDULE_SHA, "pairs": [[r["seq"], r["request_id"], r["p"], r["t_star"]] for r in pairs]}
    write_json(run_dir / "ticket.json", ticket)
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "LC_ALL", "USER")}
    env.update({"CUDA_VISIBLE_DEVICES": uid, "PYTHONHASHSEED": "42", "PYTHONDONTWRITEBYTECODE": "1", "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
                "PYTHONPATH": str(ctx.pkg / "src"), "FIXED19_ROOT": str(ctx.root), "TRITON_CACHE_DIR": str(ctx.w / "triton"),
                "HF_MODULES_CACHE": str(ctx.w / "hf_modules"), "TMPDIR": str(ctx.w / "tmp")})
    stdout = open(run_dir / "stdout.log", "wb")
    stderr = open(run_dir / "stderr.log", "wb")
    proc = subprocess.Popen([python, "-m", "gmem.fixv3_fixed19.worker", "--ticket", str(run_dir / "ticket.json")], cwd=str(ctx.pkg), env=env, stdout=stdout, stderr=stderr)
    session = uuid.uuid4().hex
    meter(ctx, session, "REQUEST", uid, attempt)
    return {"attempt": attempt, "proc": proc, "run_dir": run_dir, "out_dir": out_dir, "stdout": stdout, "stderr": stderr, "uuid": uid, "session": session,
            "seqs": [r["seq"] for r in pairs]}


def collect(ctx, job):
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
    append_jsonl(ctx.o / "runtime/attempts.jsonl", {"at": now(), "attempt": job["attempt"], "exit_code": code, "status": result.get("status"), "reason": result.get("reason"), "seqs": job["seqs"]})
    if code == 30 or (result.get("guard") or {}).get("denied"):
        raise Hold("HOLD_GUARD", result.get("reason") or "guard", result)
    if code == 75 or result.get("status") == "RESOURCE":
        return "resource"
    if code != 0 or result.get("status") != "OK":
        raise Hold(result.get("status") if str(result.get("status", "")).startswith("HOLD_") else "HOLD_IMPL", result.get("reason") or f"exit {code}", result)
    endpoint = read_json(ctx.l / "locks/endpoints.json")["endpoints"]["FIX"]
    for seq in job["seqs"]:
        src = job["out_dir"] / f"{seq:03d}.json"
        rec = read_json(src)
        require(rec["exit_adapter_digest"] == endpoint["tensors_digest"] and rec["freeze_sha256"] == ctx.freeze_sha(), "HOLD_IMPL", "exit digest")
        publish_new(ctx.request_file(seq), src.read_bytes())
    return "ok"
