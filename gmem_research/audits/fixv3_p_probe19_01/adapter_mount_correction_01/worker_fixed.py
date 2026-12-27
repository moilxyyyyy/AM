"""Corrected worker. Resolves the locked FIX adapter from the repository root."""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
import traceback
from pathlib import Path
from types import SimpleNamespace


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticket", required=True)
    args = ap.parse_args(argv)
    ticket = json.loads(Path(args.ticket).read_text(encoding="utf-8"))
    if set(ticket) != {"run_id", "freeze_sha256", "attempt", "uuid", "out_dir", "schedule_sha256", "pairs"}:
        return 20
    root = Path(os.environ["PPROBE19_ROOT"])
    sys.path.insert(0, str(root / "gmem_research/src"))
    from gmem.fixv3_pprobe19 import guard
    from gmem.fixv3_pprobe19.canonical import require, sha_file, write_json, write_jsonl
    from gmem.fixv3_pprobe19.live import run_probe

    out_dir = Path(ticket["out_dir"])
    attempt = out_dir.parent
    schedule = root / "experiment_artifacts/fixv3_fixed_pos19_01/schedule/positions.jsonl"
    here = Path(__file__).resolve().parent
    code = 1
    try:
        require(os.environ.get("CUDA_VISIBLE_DEVICES") == ticket["uuid"], "HOLD_ENV", "device")
        require((root / "gmem_research/runs/fixv3_p_probe19_01/freeze_sha256.txt").read_text().strip() == ticket["freeze_sha256"], "HOLD_DRIFT", "freeze")
        guard.install(
            read=[Path(args.ticket), schedule, root / "gmem_research/configs/ab/fixv3_pprobe19.yaml",
                  root / "experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl",
                  root / "experiment_artifacts/ab_maskfix_b13/train/FIX/adapter",
                  root / "gmem_research/runs/ab_maskfix_b13/locks/endpoints.json",
                  root / "gmem_research/runs/fixv3_p_probe19_01/freeze_sha256.txt",
                  root / "models/iLLaDA-8B-Instruct",
                  root / "gmem_research/src/gmem/fixv3_pprobe19",
                  root / "gmem_research/src/gmem/ab_b13", root / "gmem_research/src/gmem/ab",
                  root / "gmem_research/src/gmem/experiment", root / "gmem_research/src/gmem/models",
                  root / "gmem_research/src/gmem/state",                   root / "gmem_research/src/gmem/datasets",
                  root / "gmem_research/src/gmem.egg-info",
                  root / "gmem_research/prompts",
                  root / "gmem_research/runs/v3_h_exploratory_01/dingo_hfill_v1/.venv",
                  here, attempt],
            write=[attempt],
            guarded=[root / "experiment_artifacts", root / "gmem_research/runs", root / "gmem_research/audits",
                     root / "gmem_research/configs", root / ".local_runs", root / "models",
                     root / "gmem_research/src"],
        )
        require(sha_file(schedule) == ticket["schedule_sha256"], "HOLD_DATA", "schedule")
        positions = {}
        for line in schedule.read_text(encoding="utf-8").splitlines():
            obj = json.loads(line)
            require(set(obj) == {"seq", "positions"}, "HOLD_DATA", "schedule keys")
            positions[obj["seq"]] = obj["positions"]
        import numpy as np
        import torch
        from peft import PeftModel
        from peft.utils import get_peft_model_state_dict
        from transformers import AutoTokenizer
        from gmem.ab.panel import digest
        from gmem.ab_b13.freeze import pseudo_source, request_digest
        from gmem.ab_b13.train import state_digest
        from gmem.experiment.h_explore_eval_generate import _choose, _dlm_fill_ids
        from gmem.models.adapters import Backend

        wanted = {pair[1] for pair in ticket["pairs"]}
        inputs = {}
        with open(root / "experiment_artifacts/ab_maskfix_b13/infer/inputs.jsonl", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    if rec["request_id"] in wanted:
                        inputs[rec["request_id"]] = rec
        require(set(inputs) == wanted, "HOLD_DATA", "inputs")
        tok = AutoTokenizer.from_pretrained(str(root / "models/iLLaDA-8B-Instruct"), trust_remote_code=True, local_files_only=True)
        banned = (set(tok.all_special_ids) | {5}) - {2}
        endpoint = json.loads((root / "gmem_research/runs/ab_maskfix_b13/locks/endpoints.json").read_text())["endpoints"]["FIX"]
        adapter = root / endpoint["adapter_dir"]
        require(sha_file(adapter / "adapter_model.safetensors") == endpoint["adapter_model_sha256"], "HOLD_ENV", "adapter file")
        backend = Backend("illada", str(root / "models/iLLaDA-8B-Instruct"), "cuda:0")
        backend.load()
        model = PeftModel.from_pretrained(backend.model, str(adapter), is_trainable=False)
        model.eval()
        backend.model = model
        state = get_peft_model_state_dict(model)
        mounted = state_digest(state.items())
        require(mounted == endpoint["tensors_digest"] and len(state) == 448 and model.active_adapter == "default", "HOLD_ENV", "mount")
        done = []
        for seq, request_id, p, t_star, stop_t in ticket["pairs"]:
            random.seed(42)
            np.random.seed(42)
            torch.manual_seed(42)
            torch.cuda.manual_seed_all(42)
            torch.cuda.synchronize()
            torch.cuda.reset_peak_memory_stats()
            t0 = time.perf_counter()
            rec = inputs[request_id]
            ids, slots = _dlm_fill_ids(SimpleNamespace(tokenizer=tok, mask_id=5), pseudo_source(rec), rec["plan"], 2)
            require(p == slots[0][95], "HOLD_DATA", "p")

            def aligned(canvas):
                x = torch.tensor(canvas, dtype=torch.long, device="cuda:0")
                with torch.inference_mode():
                    return backend.aligned_logits(x)

            got = run_probe(ids, slots, p, t_star, stop_t, positions[seq], aligned, _choose, banned, digest)
            dest = out_dir / f"{seq:03d}"
            dest.mkdir(parents=True, exist_ok=False)
            for row in got["trace"]:
                row.update({"run_id": ticket["run_id"], "base": "d14d3fdfa0d505917a0ac535e8cc175c24f7d7f4",
                            "seq": seq, "request_id": request_id, "freeze_sha256": ticket["freeze_sha256"],
                            "attempt": ticket["attempt"], "uuid": ticket["uuid"]})
            write_jsonl(dest / "trace.jsonl", got["trace"])
            (dest / "rows.f32le").write_bytes(got["rows"])
            torch.cuda.synchronize()
            event = {"run_id": ticket["run_id"], "base": "d14d3fdfa0d505917a0ac535e8cc175c24f7d7f4", "seq": seq,
                     "request_id": request_id, "freeze_sha256": ticket["freeze_sha256"], "attempt": ticket["attempt"],
                     "uuid": ticket["uuid"], "request_input_digest": request_digest(rec), "input_sha256": digest(ids),
                     "slot_positions": [[s[0], s[-1]] for s in slots], "length": len(ids), "p": p, "t_star": t_star,
                     "tau": stop_t, "targets": got["targets"], "vocab": got["vocab"], "forwards": got["forwards"],
                     "edits": got["edits"], "input_digests": got["inputs"], "canvas": got["x"],
                     "trace_sha256": sha_file(dest / "trace.jsonl"), "rows_sha256": sha_file(dest / "rows.f32le"),
                     "seconds": time.perf_counter() - t0, "peak_allocated_bytes": int(torch.cuda.max_memory_allocated()),
                     "adapter_tensors_digest": mounted, "banned": sorted(v for v in banned if v < got["vocab"])}
            write_json(dest / "event.json", event)
            done.append(seq)
        require(state_digest(get_peft_model_state_dict(model).items()) == mounted, "HOLD_ENV", "exit mount")
        write_json(attempt / "result.json", {"status": "OK", "attempt": ticket["attempt"], "seqs": done, "guard": guard.snapshot(), "mount": mounted})
        code = 0
    except Exception:
        (attempt / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        code = 20
    return code


if __name__ == "__main__":
    sys.exit(main())
