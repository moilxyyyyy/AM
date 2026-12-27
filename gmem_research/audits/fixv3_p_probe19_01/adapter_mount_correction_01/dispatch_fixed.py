"""Dispatch the same blind tickets through the corrected mount worker."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path("/data/lxy/agent_memory")
PKG = ROOT / "gmem_research"
HERE = Path(__file__).resolve().parent
U = PKG / "runs/fixv3_p_probe19_01"
D = ROOT / "experiment_artifacts/fixv3_p_probe19_01"
PILOT = [42, 19]
REST = [2, 12, 13, 16, 20, 21, 28, 41, 43, 45, 46, 50]
FROZEN_WORKER = "1ca0d3ed6fbcbfee4849a271a7114183f5e46b7c47d5733e2badccc8a9f443a6"


def sha_file(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def gpus():
    raw = subprocess.run(["nvidia-smi", "--query-gpu=uuid,name,memory.free", "--format=csv,noheader,nounits"], check=True, capture_output=True, text=True).stdout
    found = []
    for line in raw.splitlines():
        uid, name, free = [x.strip() for x in line.split(",")]
        if "A100" in name:
            found.append((int(free), uid))
    found.sort(key=lambda x: (-x[0], x[1]))
    if not found:
        raise SystemExit("WAIT_RESOURCE: no A100")
    return [uid for _free, uid in found[:2]]


def main(phase: str) -> int:
    if sha_file(PKG / "src/gmem/fixv3_pprobe19/worker.py") != FROZEN_WORKER:
        raise SystemExit("HOLD_DRIFT: frozen worker changed")
    status = json.loads((U / "status.json").read_text())
    if status.get("first_error") != "HOLD_IMPL: workers [('w-5c10200c', 20, [42]), ('w-e20e93de', 20, [19])]":
        raise SystemExit("HOLD_IMPL: original first_error missing")
    seqs = PILOT if phase == "pilot" else REST
    if phase == "rest":
        pilot = json.loads((HERE / "supplemental_verify_pilot.json").read_text())
        if pilot.get("status") != "PASS":
            raise SystemExit("HOLD_IMPL: supplemental pilot")
    elif phase != "pilot":
        raise SystemExit("HOLD_IMPL: phase")
    panel = {}
    for line in (D / "dispatch/panel.jsonl").read_text().splitlines():
        row = json.loads(line)
        panel[row["seq"]] = row
    for seq in seqs:
        if (D / "requests" / f"{seq:03d}").exists():
            raise SystemExit(f"HOLD_IMPL: already published {seq}")
    devices = gpus()
    buckets = {uid: [] for uid in devices}
    for i, seq in enumerate(seqs):
        buckets[devices[i % len(devices)]].append(seq)
    freeze = (U / "freeze_sha256.txt").read_text().strip()
    schedule = ROOT / "experiment_artifacts/fixv3_fixed_pos19_01/schedule/positions.jsonl"
    schedule_sha = sha_file(schedule)
    py = str(PKG / "runs/v3_h_exploratory_01/dingo_hfill_v1/.venv/bin/python")
    runtime = HERE / "runtime"
    runtime.mkdir(exist_ok=True)
    procs = []
    for uid, group in buckets.items():
        if not group:
            continue
        attempt = "c-" + uuid.uuid4().hex[:8]
        adir = runtime / attempt
        adir.mkdir(parents=True)
        out = adir / "out"
        out.mkdir()
        for name in ("hf", "tmp", "triton"):
            (adir / name).mkdir()
        pairs = [[seq, panel[seq]["request_id"], panel[seq]["p"], panel[seq]["t_star"], panel[seq]["stop_t"]] for seq in group]
        ticket = {"run_id": "fixv3_p_probe19_01", "freeze_sha256": freeze, "attempt": attempt, "uuid": uid,
                  "out_dir": str(out), "schedule_sha256": schedule_sha, "pairs": pairs}
        (adir / "ticket.json").write_text(json.dumps(ticket, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")
        env = os.environ.copy()
        env.update({"CUDA_VISIBLE_DEVICES": uid, "PPROBE19_ROOT": str(ROOT), "HF_HUB_OFFLINE": "1",
                    "TRANSFORMERS_OFFLINE": "1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(PKG / "src"),
                    "HF_MODULES_CACHE": str(adir / "hf"), "TMPDIR": str(adir / "tmp"), "TRITON_CACHE_DIR": str(adir / "triton")})
        log = open(adir / "stderr.log", "wb")
        proc = subprocess.Popen([py, str(HERE / "worker_fixed.py"), "--ticket", str(adir / "ticket.json")],
                                cwd=str(PKG), env=env, stdout=log, stderr=subprocess.STDOUT)
        procs.append((proc, adir, log, group))
    failed = []
    for proc, adir, log, group in procs:
        code = proc.wait()
        log.close()
        (adir / "exit.json").write_text(json.dumps({"code": code}) + "\n")
        if code != 0:
            failed.append((adir.name, code, group))
            continue
        result = json.loads((adir / "result.json").read_text())
        if result.get("status") != "OK" or result.get("guard", {}).get("denied"):
            failed.append((adir.name, "guard", group))
            continue
        for seq in group:
            src = adir / "out" / f"{seq:03d}"
            dest = D / "requests" / f"{seq:03d}"
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.rename(src, dest)
    if failed:
        print("HOLD_IMPL: workers", failed, file=sys.stderr)
        return 20
    print(json.dumps({"phase": phase, "seqs": seqs, "devices": devices}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
