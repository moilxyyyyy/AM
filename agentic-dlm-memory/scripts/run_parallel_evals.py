#!/usr/bin/env python
"""Run generative eval jobs on two GPUs at once.

Each job is one model on one GPU. A CUDA OOM retries that job at half the batch.
Batch size is not part of the scientific config, so a retry still resumes the same predictions.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path


MIN_BATCH = 4


def command(job: dict, repo: Path) -> list[str]:
    cmd = [
        sys.executable,
        str(repo / "scripts" / "run_generative_eval.py"),
        "--writer",
        job["writer"],
        "--model-path",
        job["model"],
        "--samples",
        job["samples"],
        "--split",
        job["split"],
        "--tasks",
        "CONSOLIDATE,EDIT",
        "--out",
        job["out"],
        "--batch-size",
        str(job["batch"]),
        "--max-new-tokens",
        str(job["max_new_tokens"]),
        "--steps",
        str(job["steps"]),
        "--temperature",
        "0",
        "--alg",
        "entropy",
    ]
    if job.get("seed") not in (None, ""):
        cmd.extend(["--seed", str(job["seed"])])
    if job.get("adapter"):
        cmd.extend(["--adapter", job["adapter"]])
    return cmd


def oom(log_path: Path) -> bool:
    if not log_path.exists():
        return False
    text = log_path.read_text(encoding="utf-8", errors="replace")[-20000:]
    return "out of memory" in text.lower() or "OutOfMemoryError" in text


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--jobs", type=Path, required=True)
    parser.add_argument("--gpus", default="0,1")
    args = parser.parse_args()
    jobs = json.loads(args.jobs.read_text(encoding="utf-8"))
    gpus = [item.strip() for item in args.gpus.split(",") if item.strip()]
    if not jobs:
        print("no eval jobs", flush=True)
        return
    repo = Path(__file__).resolve().parents[1]
    pending = list(jobs)
    free = list(gpus)
    running: dict[str, tuple] = {}
    failures: list[str] = []

    while pending or running:
        while pending and free:
            gpu = free.pop(0)
            job = pending.pop(0)
            out = Path(job["out"])
            out.mkdir(parents=True, exist_ok=True)
            log_path = out / "eval.log"
            env = os.environ.copy()
            env["CUDA_VISIBLE_DEVICES"] = gpu
            env["MASTER_ADDR"] = "127.0.0.1"
            env["MASTER_PORT"] = str(29600 + int(gpu))
            env["WORLD_SIZE"] = "1"
            env["RANK"] = "0"
            env["LOCAL_RANK"] = "0"
            env.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
            print(
                f"start gpu={gpu} batch={job['batch']} {job['writer']} {out}",
                flush=True,
            )
            log = log_path.open("a", encoding="utf-8")
            log.write(
                f"\n===== gpu={gpu} batch={job['batch']} {time.strftime('%Y-%m-%dT%H:%M:%S')} =====\n"
            )
            log.flush()
            proc = subprocess.Popen(
                command(job, repo),
                cwd=repo,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            prefix = f"[gpu {gpu}] "

            def pump(proc=proc, log=log, prefix=prefix) -> None:
                assert proc.stdout is not None
                for line in proc.stdout:
                    log.write(line)
                    log.flush()
                    print(prefix + line, end="", flush=True)
                log.close()

            thread = threading.Thread(target=pump, daemon=True)
            thread.start()
            running[gpu] = (proc, job, log_path, thread)
        finished = []
        for gpu, (proc, job, log_path, thread) in running.items():
            code = proc.poll()
            if code is None:
                continue
            thread.join(timeout=30)
            finished.append(gpu)
            out = job["out"]
            if code == 0:
                print(f"done gpu={gpu} {job['writer']} {out}", flush=True)
                continue
            batch = int(job["batch"])
            if oom(log_path) and batch > MIN_BATCH:
                job = dict(job)
                job["batch"] = max(MIN_BATCH, batch // 2)
                print(
                    f"oom gpu={gpu} {out}; retry batch={job['batch']}",
                    flush=True,
                )
                pending.append(job)
                continue
            print(f"failed gpu={gpu} exit={code} {out}", flush=True)
            failures.append(out)
        for gpu in finished:
            running.pop(gpu)
            free.append(gpu)
        if running:
            time.sleep(5)
    if failures:
        raise SystemExit("eval jobs failed: " + ", ".join(failures))


if __name__ == "__main__":
    main()
