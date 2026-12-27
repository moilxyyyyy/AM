"""Dispatch blind probe tickets to at most two A100 workers."""

from __future__ import annotations

import os
import subprocess
import time
import uuid
from pathlib import Path

from gmem.fixv3_pprobe19.canonical import read_json, read_jsonl, require, sha_file, write_json
from gmem.fixv3_pprobe19.paths import PILOT, REST


def gpus():
    raw = subprocess.run(["nvidia-smi", "--query-gpu=uuid,name,memory.free", "--format=csv,noheader,nounits"], check=True, capture_output=True, text=True).stdout
    found = []
    for line in raw.splitlines():
        uid, name, free = [x.strip() for x in line.split(",")]
        if "A100" in name:
            found.append((int(free), uid))
    found.sort(key=lambda x: (-x[0], x[1]))
    require(found, "WAIT_RESOURCE", "no A100")
    return [uid for _free, uid in found[:2]]


def dispatch(paths, phase: str):
    require((paths.u / "verify/ready.json").is_file(), "HOLD_IMPL", "ready missing")
    seqs = PILOT if phase == "pilot" else REST
    require(phase in ("pilot", "rest"), "HOLD_IMPL", "phase")
    if phase == "rest":
        require(read_json(paths.u / "verify/pilot.json")["status"] == "PASS", "HOLD_IMPL", "pilot")
    panel = {r["seq"]: r for r in read_jsonl(paths.d / "dispatch/panel.jsonl")}
    require(set(seqs) <= set(panel), "HOLD_DATA", "panel")
    for seq in seqs:
        require(not paths.request_dir(seq).exists(), "HOLD_IMPL", f"already published {seq}")
    devices = gpus()
    buckets = {uid: [] for uid in devices}
    for i, seq in enumerate(seqs):
        buckets[devices[i % len(devices)]].append(seq)
    freeze = (paths.u / "freeze_sha256.txt").read_text().strip()
    schedule_sha = sha_file(paths.f / "schedule/positions.jsonl")
    py = str(paths.v / ".venv/bin/python")
    procs = []
    for uid, group in buckets.items():
        if not group:
            continue
        attempt = "w-" + uuid.uuid4().hex[:8]
        adir = paths.u / "runtime" / attempt
        adir.mkdir(parents=True)
        out = adir / "out"
        out.mkdir()
        pairs = [[seq, panel[seq]["request_id"], panel[seq]["p"], panel[seq]["t_star"], panel[seq]["stop_t"]] for seq in group]
        ticket = {"run_id": "fixv3_p_probe19_01", "freeze_sha256": freeze, "attempt": attempt, "uuid": uid,
                  "out_dir": str(out), "schedule_sha256": schedule_sha, "pairs": pairs}
        write_json(adir / "ticket.json", ticket)
        env = os.environ.copy()
        env.update({"CUDA_VISIBLE_DEVICES": uid, "PPROBE19_ROOT": str(paths.root), "HF_HUB_OFFLINE": "1",
                    "TRANSFORMERS_OFFLINE": "1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(paths.pkg / "src"),
                    "HF_MODULES_CACHE": str(adir / "hf"), "TMPDIR": str(adir / "tmp"), "TRITON_CACHE_DIR": str(adir / "triton")})
        for name in ("hf", "tmp", "triton"):
            (adir / name).mkdir()
        log = open(adir / "stderr.log", "wb")
        proc = subprocess.Popen([py, "-m", "gmem.fixv3_pprobe19.worker", "--ticket", str(adir / "ticket.json")],
                                cwd=str(paths.pkg), env=env, stdout=log, stderr=subprocess.STDOUT)
        procs.append((proc, adir, log, group))
    failed = []
    for proc, adir, log, group in procs:
        code = proc.wait()
        log.close()
        (adir / "exit.json").write_text(f'{{"code":{code}}}\n', encoding="utf-8")
        if code != 0:
            failed.append((adir.name, code, group))
            continue
        result = read_json(adir / "result.json")
        require(result["status"] == "OK" and result["guard"]["denied"] == [], "HOLD_GUARD", adir.name)
        for seq in group:
            src = adir / "out" / f"{seq:03d}"
            dest = paths.request_dir(seq)
            dest.parent.mkdir(parents=True, exist_ok=True)
            require(not dest.exists(), "HOLD_IMPL", "publish race")
            os.rename(src, dest)
    require(not failed, "HOLD_IMPL", f"workers {failed}")
    return {"phase": phase, "seqs": seqs, "devices": devices}
