"""Dispatch the frozen tickets through the plan-guard correction worker."""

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
O = PKG / "runs/fixv3_fo_matched_01"
D = ROOT / "experiment_artifacts/fixv3_fo_matched_01"
W = ROOT / ".local_runs/fixv3_fo_matched_01"
FROZEN_WORKER = "f431baace8d9c341f7ee022034a9912b93afaf25ffa7ede093a0e168d5f81e64"


def sha_file(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def gpus():
    raw = subprocess.run(["nvidia-smi", "--query-gpu=index,uuid,name", "--format=csv,noheader"], check=True, capture_output=True, text=True).stdout
    found = []
    for line in raw.splitlines():
        idx, uid, name = [x.strip() for x in line.split(",", 2)]
        if "A100" in name:
            found.append((int(idx), uid))
    found.sort()
    if not found:
        raise SystemExit("WAIT_RESOURCE: no A100")
    return found


def main(phase: str) -> int:
    if sha_file(PKG / "src/gmem/fixv3_fo/worker.py") != FROZEN_WORKER:
        raise SystemExit("HOLD_DRIFT: frozen worker changed")
    status = json.loads((O / "status.json").read_text())
    if "HOLD_TRAIN" not in str(status.get("last_error")):
        raise SystemExit("HOLD_TRAIN: original failure missing")
    devices = gpus()
    py = str(PKG / "runs/v3_h_exploratory_01/dingo_hfill_v1/.venv/bin/python")
    runtime = HERE / "runtime"
    runtime.mkdir(exist_ok=True)
    procs = []
    for n, arm in enumerate(("MIX", "FO")):
        uid = devices[n % len(devices)][1]
        attempt = f"{arm}-{phase}-{uuid.uuid4().hex[:6]}"
        adir = runtime / attempt
        adir.mkdir(parents=True)
        out = adir / "out"
        out.mkdir()
        for name in ("hf", "tmp", "triton"):
            (adir / name).mkdir()
        ticket = {"run_id": "fixv3_fo_matched_01", "arm": arm, "phase": phase, "uuid": uid, "attempt": attempt, "out_dir": str(out)}
        if phase == "train-pilot":
            ticket.update({"plan": str(D / "panel" / f"{arm}.jsonl"), "start_step": 1, "end_step": 4})
        elif phase == "train-rest":
            ticket.update({"plan": str(D / "panel" / f"{arm}.jsonl"), "start_step": 5, "end_step": 174})
        elif phase == "infer-pilot":
            endpoint = json.loads((D / "train" / arm / "endpoint.json").read_text())
            ticket.update({"adapter": str(W / "train" / arm / "adapter"), "seqs": [1, 8, 38, 49], "endpoint_digest": endpoint["peft_digest"]})
        elif phase == "infer-rest":
            endpoint = json.loads((D / "train" / arm / "endpoint.json").read_text())
            ticket.update({"adapter": str(W / "train" / arm / "adapter"), "seqs": [s for s in range(1, 58) if s not in (1, 8, 38, 49)], "endpoint_digest": endpoint["peft_digest"]})
        else:
            raise SystemExit("HOLD_IMPL: phase")
        (adir / "ticket.json").write_text(json.dumps(ticket, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")
        env = os.environ.copy()
        env.update({"CUDA_VISIBLE_DEVICES": uid, "FO_ROOT": str(ROOT), "PYTHONPATH": str(PKG / "src"),
                    "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "PYTHONDONTWRITEBYTECODE": "1",
                    "HF_MODULES_CACHE": str(adir / "hf"), "TMPDIR": str(adir / "tmp"), "TRITON_CACHE_DIR": str(adir / "triton")})
        log = open(adir / "stderr.log", "wb")
        proc = subprocess.Popen([py, str(HERE / "worker_fixed.py"), "--ticket", str(adir / "ticket.json")],
                                cwd=str(PKG), env=env, stdout=log, stderr=subprocess.STDOUT)
        procs.append((proc, adir, log, arm))
    failed = []
    for proc, adir, log, arm in procs:
        code = proc.wait()
        log.close()
        (adir / "exit.json").write_text(json.dumps({"code": code}) + "\n")
        if code != 0:
            failed.append((arm, code, adir.name))
            continue
        result = json.loads((adir / "result.json").read_text())
        if result.get("status") != "OK" or result.get("guard", {}).get("denied"):
            failed.append((arm, "guard", adir.name))
            continue
        if phase.startswith("train"):
            dest = D / "train" / arm
            dest.mkdir(parents=True, exist_ok=True)
            for name in ("init.json", "exposures.jsonl", "steps.jsonl", "endpoint.json"):
                src = adir / "out" / name
                if src.is_file():
                    if phase == "train-rest" and name in ("exposures.jsonl", "steps.jsonl") and (dest / name).is_file():
                        (dest / name).write_bytes((dest / name).read_bytes() + src.read_bytes())
                    else:
                        (dest / name).write_bytes(src.read_bytes())
            cfg = W / "train" / arm / "adapter" / "adapter_config.json"
            if cfg.is_file():
                (dest / "adapter_config.json").write_bytes(cfg.read_bytes())
        else:
            for child in (adir / "out").iterdir():
                dest = D / "pred" / arm / child.name
                dest.parent.mkdir(parents=True, exist_ok=True)
                if dest.exists():
                    raise SystemExit(f"HOLD_DRIFT: {dest}")
                os.rename(child, dest)
    if failed:
        print("HOLD_TRAIN:", failed, file=sys.stderr)
        for arm, code, name in failed:
            err = runtime / name / "error.txt"
            if err.is_file():
                print(err.read_text()[-2000:], file=sys.stderr)
        return 20
    print(json.dumps({"phase": phase, "status": "OK"}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
