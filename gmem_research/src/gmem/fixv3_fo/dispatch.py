"""Dispatch MIX and FO to two A100 workers."""

from __future__ import annotations

import json
import os
import subprocess
import uuid

from gmem.fixv3_fo.io_safe import require, write_json


def gpus():
    raw = subprocess.run(["nvidia-smi", "--query-gpu=index,uuid,name", "--format=csv,noheader"], check=True, capture_output=True, text=True).stdout
    found = []
    for line in raw.splitlines():
        idx, uid, name = [x.strip() for x in line.split(",", 2)]
        if "A100" in name:
            found.append((int(idx), uid))
    found.sort()
    require(len(found) >= 1, "WAIT_RESOURCE", "no A100")
    return found


def dispatch(paths, phase: str):
    devices = gpus()
    arms = ["MIX", "FO"]
    py = str(paths.v / ".venv/bin/python")
    procs = []
    for n, arm in enumerate(arms):
        uid = devices[n % len(devices)][1]
        attempt = f"{arm}-{phase}-{uuid.uuid4().hex[:6]}"
        adir = paths.o / "runtime" / attempt
        adir.mkdir(parents=True)
        out = adir / "out"
        out.mkdir()
        ticket = {"run_id": "fixv3_fo_matched_01", "arm": arm, "phase": phase, "uuid": uid,
                  "attempt": attempt, "out_dir": str(out)}
        if phase == "train-pilot":
            ticket.update({"plan": str(paths.d / "panel" / f"{arm}.jsonl"), "start_step": 1, "end_step": 4})
        elif phase == "train-rest":
            ticket.update({"plan": str(paths.d / "panel" / f"{arm}.jsonl"), "start_step": 5, "end_step": 174})
        elif phase == "infer-pilot":
            endpoint = json.loads((paths.d / "train" / arm / "endpoint.json").read_text())
            ticket.update({"adapter": str(paths.w / "train" / arm / "adapter"), "seqs": [1, 8, 38, 49],
                           "endpoint_digest": endpoint.get("peft_digest", endpoint["trainable_sha256"])})
        elif phase == "infer-rest":
            endpoint = json.loads((paths.d / "train" / arm / "endpoint.json").read_text())
            seqs = [s for s in range(1, 58) if s not in (1, 8, 38, 49)]
            ticket.update({"adapter": str(paths.w / "train" / arm / "adapter"), "seqs": seqs,
                           "endpoint_digest": endpoint.get("peft_digest", endpoint["trainable_sha256"])})
        else:
            require(False, "HOLD_IMPL", "phase")
        write_json(adir / "ticket.json", ticket)
        env = os.environ.copy()
        env.update({"CUDA_VISIBLE_DEVICES": uid, "FO_ROOT": str(paths.root), "PYTHONPATH": str(paths.pkg / "src"),
                    "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "PYTHONDONTWRITEBYTECODE": "1",
                    "HF_MODULES_CACHE": str(adir / "hf"), "TMPDIR": str(adir / "tmp"), "TRITON_CACHE_DIR": str(adir / "triton")})
        for name in ("hf", "tmp", "triton"):
            (adir / name).mkdir()
        log = open(adir / "stderr.log", "wb")
        proc = subprocess.Popen([py, "-m", "gmem.fixv3_fo.worker", "--ticket", str(adir / "ticket.json")],
                                cwd=str(paths.pkg), env=env, stdout=log, stderr=subprocess.STDOUT)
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
        require(result["status"] == "OK" and result["guard"]["denied"] == [], "HOLD_GUARD", arm)
        if phase.startswith("train"):
            dest = paths.d / "train" / arm
            dest.mkdir(parents=True, exist_ok=True)
            for name in ("init.json", "exposures.jsonl", "steps.jsonl", "endpoint.json"):
                src = adir / "out" / name
                if src.is_file():
                    if phase == "train-rest" and name in ("exposures.jsonl", "steps.jsonl") and (dest / name).is_file():
                        (dest / name).write_bytes((dest / name).read_bytes() + src.read_bytes())
                    else:
                        (dest / name).write_bytes(src.read_bytes())
            cfg = paths.w / "train" / arm / "adapter" / "adapter_config.json"
            if cfg.is_file():
                (dest / "adapter_config.json").write_bytes(cfg.read_bytes())
        else:
            for child in (adir / "out").iterdir():
                dest = paths.d / "pred" / arm / child.name
                dest.parent.mkdir(parents=True, exist_ok=True)
                require(not dest.exists(), "HOLD_DRIFT", str(dest))
                os.rename(child, dest)
    require(not failed, "HOLD_TRAIN" if phase.startswith("train") else "HOLD_IMPL", str(failed))
    return {"phase": phase, "failed": failed}
