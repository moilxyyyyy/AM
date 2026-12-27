"""Fresh exec worker. Reads the blind ticket, position table, inputs and endpoint only."""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
import traceback
from pathlib import Path

RESOURCE_EXIT = 75


def is_resource_error(exc) -> bool:
    text = f"{type(exc).__name__}: {exc}".lower()
    return any(s in text for s in ("out of memory", "cuda error", "device-side assert", "device lost", "cublas"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticket", required=True)
    args = ap.parse_args(argv)
    ticket = json.loads(Path(args.ticket).read_text(encoding="utf-8"))
    if set(ticket) != {"run_id", "freeze_sha256", "attempt", "uuid", "out_dir", "schedule_sha256", "pairs"}:
        return 20
    root = Path(os.environ["FIXED19_ROOT"])
    sys.path.insert(0, str(root / "gmem_research/src"))
    from gmem.fixv3_fixed19 import guard
    from gmem.fixv3_fixed19.engine import decode_arm
    from gmem.fixv3_fixed19.util import Hold, load_config, publish_new, read_json, require, sha_file

    cfg = load_config(root / "gmem_research/configs/ab/fixv3_fixed19.yaml")
    out_dir = Path(ticket["out_dir"])
    attempt_dir = out_dir.parent
    schedule = root / "experiment_artifacts/fixv3_fixed_pos19_01/schedule/positions.jsonl"
    result = {"status": "STARTED", "attempt": ticket["attempt"]}
    code = 1
    try:
        require(os.environ.get("CUDA_VISIBLE_DEVICES") == ticket["uuid"], "HOLD_ENV", "device set")
        require((root / "gmem_research/runs/fixv3_fixed_pos19_01/freeze_sha256.txt").read_text().strip() == ticket["freeze_sha256"], "HOLD_DRIFT", "freeze")
        guard.install(
            read=[Path(args.ticket), schedule, root / "gmem_research/configs/ab/fixv3_fixed19.yaml",
                  root / "experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl",
                  root / "experiment_artifacts/ab_maskfix_b13/train/FIX/adapter",
                  root / "gmem_research/runs/ab_maskfix_b13/locks/endpoints.json",
                  root / "gmem_research/runs/fixv3_fixed_pos19_01/locks",
                  root / "gmem_research/runs/fixv3_fixed_pos19_01/freeze_sha256.txt",
                  root / "models/iLLaDA-8B-Instruct",
                  root / "gmem_research/src/gmem/fixv3_fixed19",
                  root / "gmem_research/src/gmem/ab_b13",
                  root / "gmem_research/src/gmem/ab",
                  root / "gmem_research/src/gmem/experiment",
                  root / "gmem_research/src/gmem/models",
                  root / "gmem_research/src/gmem/state",
                  root / "gmem_research/src/gmem/datasets",
                  root / "gmem_research/prompts",
                  root / "gmem_research/runs/v3_h_exploratory_01/dingo_hfill_v1/.venv",
                  attempt_dir, root / ".local_runs/fixv3_fixed_pos19_01/triton",
                  root / ".local_runs/fixv3_fixed_pos19_01/hf_modules", root / ".local_runs/fixv3_fixed_pos19_01/tmp"],
            write=[attempt_dir, root / ".local_runs/fixv3_fixed_pos19_01/triton",
                   root / ".local_runs/fixv3_fixed_pos19_01/hf_modules", root / ".local_runs/fixv3_fixed_pos19_01/tmp"],
            guarded=[root / "experiment_artifacts", root / "gmem_research/runs", root / "gmem_research/audits",
                     root / "gmem_research/configs", root / ".local_runs", root / "models"],
        )
        require(sha_file(schedule) == ticket["schedule_sha256"], "HOLD_SCHEDULE", "schedule digest")
        positions = {}
        for line in schedule.read_text(encoding="utf-8").splitlines():
            obj = json.loads(line)
            require(set(obj) == {"seq", "positions"}, "HOLD_SCHEDULE", "schedule keys")
            positions[obj["seq"]] = obj["positions"]
        import torch
        from peft import PeftModel
        from peft.utils import get_peft_model_state_dict
        from gmem.ab.panel import digest
        from gmem.ab_b13.freeze import pseudo_source, request_digest
        from gmem.ab_b13.infer import decode_slot
        from gmem.ab_b13.train import state_digest
        from gmem.experiment.h_explore_eval_generate import _choose, _dlm_fill_ids
        from gmem.models.adapters import Backend

        require(torch.cuda.device_count() == 1 and "GPU-" + str(torch.cuda.get_device_properties(0).uuid) == ticket["uuid"], "HOLD_ENV", "uuid")
        endpoint = read_json(root / "gmem_research/runs/ab_maskfix_b13/locks/endpoints.json")["endpoints"]["FIX"]
        adapter = root / endpoint["adapter_dir"]
        require(sha_file(adapter / "adapter_model.safetensors") == endpoint["adapter_model_sha256"], "HOLD_IMPL", "adapter file")
        inputs = {}
        for line in (root / "experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl").read_text(encoding="utf-8").splitlines():
            if line:
                rec = json.loads(line)
                inputs[rec["request_id"]] = rec
        backend = Backend("illada", cfg["model"], "cuda:0").load()
        backend.model.config.use_cache = False
        model = PeftModel.from_pretrained(backend.model, str(adapter), is_trainable=False)
        model.eval()
        backend.model = model
        mounted = state_digest(get_peft_model_state_dict(model).items())
        require(mounted == endpoint["tensors_digest"] and len(get_peft_model_state_dict(model)) == 448 and model.active_adapter == "default", "HOLD_IMPL", "mount")
        require(backend.mask_id == 5 and backend.eos_id == 2, "HOLD_IMPL", "token ids")
        banned = set(backend.tokenizer.all_special_ids or []) | {5}
        done = []
        for seq, request_id, p, t_star in ticket["pairs"]:
            rec = inputs[request_id]
            ids, slots = _dlm_fill_ids(backend, pseudo_source(rec), rec["plan"], 2)
            require(len(ids) <= 8192 and p == slots[0][95], "HOLD_INPUT", f"canvas {seq}")
            arms = {}
            for arm in ("Fixed-J0", "Fixed-T1"):
                random.seed(42)
                import numpy as np
                np.random.seed(42)
                torch.manual_seed(42)
                torch.cuda.manual_seed_all(42)
                torch.cuda.synchronize()
                torch.cuda.reset_peak_memory_stats()
                started = time.perf_counter()
                with torch.inference_mode():
                    got = decode_arm(list(ids), slots, arm, p, t_star, positions[seq],
                                     lambda cur: backend.aligned_logits(torch.tensor(cur, dtype=torch.long, device=backend.device)),
                                     lambda row: _choose(row, banned, 2), banned, digest)
                torch.cuda.synchronize()
                slots_out = []
                for k, s in enumerate(slots):
                    token_ids = [got["final"][q] for q in s]
                    text, _eos, cut = decode_slot(backend.tokenizer, token_ids, 2)
                    slots_out.append({"index": k, "token_ids": token_ids, "eos_index": cut, "text": text})
                arms[arm] = {"forwards": got["forwards"], "input_positions": got["input_positions"], "seconds": time.perf_counter() - started,
                             "peak_allocated_bytes": int(torch.cuda.max_memory_allocated()), "final_canvas_sha256": digest(got["final"]),
                             "slots": slots_out, "rounds": got["rounds"]}
            exit_digest = state_digest(get_peft_model_state_dict(model).items())
            require(exit_digest == mounted, "HOLD_IMPL", "adapter changed")
            payload = {
                "schema_version": 1, "run_id": ticket["run_id"], "freeze_sha256": ticket["freeze_sha256"], "schedule_sha256": ticket["schedule_sha256"],
                "seq": seq, "request_id": request_id, "request_input_digest": request_digest(rec), "attempt": ticket["attempt"], "worker_uuid": ticket["uuid"],
                "checkpoint_sha256": endpoint["adapter_model_sha256"], "adapter_tensors_digest": mounted, "exit_adapter_digest": exit_digest,
                "length": len(ids), "plan": rec["plan"], "input_sha256": digest(ids), "slot_positions": [[s[0], s[-1]] for s in slots],
                "p": p, "t_star": t_star, "arms": arms,
            }
            publish_new(out_dir / f"{seq:03d}.json", (json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode())
            done.append(seq)
            print(f"{ticket['attempt']} seq {seq}", flush=True)
        result.update(status="OK", generated=done, guard=guard.report(), mounted_digest=mounted)
        code = 0
    except Hold as exc:
        result.update(status=exc.code, reason=str(exc), guard=guard.report())
        code = 30 if exc.code == "HOLD_GUARD" else 20
    except Exception as exc:
        result.update(status="RESOURCE" if is_resource_error(exc) else "ERROR", reason=f"{type(exc).__name__}: {exc}", traceback=traceback.format_exc())
        code = RESOURCE_EXIT if is_resource_error(exc) else 1
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
