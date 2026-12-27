"""GPU worker: load the FIX endpoint once, then run J0 followed by T1 for each assigned source."""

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


def seed_all() -> None:
    import numpy as np
    import torch

    random.seed(42)
    np.random.seed(42)
    torch.manual_seed(42)
    torch.cuda.manual_seed_all(42)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticket", required=True)
    args = ap.parse_args(argv)
    ticket = json.loads(Path(args.ticket).read_text(encoding="utf-8"))
    require_keys = {"run_id", "freeze_sha256", "attempt", "uuid", "out_dir", "pairs"}
    if set(ticket) != require_keys:
        print("ticket keys", sorted(ticket), file=sys.stderr)
        return 20
    root = Path(os.environ["TAIL19_ROOT"])
    sys.path.insert(0, str(root / "gmem_research" / "src"))
    from gmem.fixv3_tail19 import guard
    from gmem.fixv3_tail19.engine import decode_arm
    from gmem.fixv3_tail19.util import Ctx, Hold, load_config, publish_new, read_json, read_jsonl, require, sha_file

    cfg = load_config(root / "gmem_research/configs/ab/fixv3_tail19.yaml")
    ctx = Ctx(root, cfg)
    out_dir = Path(ticket["out_dir"])
    result = {"status": "STARTED", "attempt": ticket["attempt"], "pid": os.getpid()}
    code = 1
    try:
        require(os.environ.get("CUDA_VISIBLE_DEVICES") == ticket["uuid"], "HOLD_ENV", "worker sees a different device set")
        require(ctx.freeze_sha() == ticket["freeze_sha256"], "HOLD_DRIFT", "freeze digest")
        cache = ctx.w / "attempts" / ticket["attempt"]
        guard.install(
            read=[Path(args.ticket), ctx.b / "infer/inputs.jsonl", ctx.b / "train/FIX/adapter", ctx.l / "locks/endpoints.json",
                  ctx.o / "locks", out_dir, cache, ctx.model, ctx.pkg / "src", ctx.v / ".venv", ctx.pkg / ".venv",
                  ctx.w / "triton", ctx.w / "hf_modules", ctx.w / "tmp", Path(sys.prefix), Path(sys.base_prefix)],
            write=[out_dir, cache, ctx.w / "triton", ctx.w / "hf_modules", ctx.w / "tmp"],
            guarded=[ctx.root / "experiment_artifacts", ctx.pkg / "runs", ctx.pkg / "audits", ctx.pkg / "configs", ctx.pkg / "vendor", ctx.w, ctx.root / "models"],
        )
        import torch
        from peft import PeftModel
        from peft.utils import get_peft_model_state_dict

        from gmem.ab.panel import digest
        from gmem.ab_b13.freeze import pseudo_source, request_digest
        from gmem.ab_b13.infer import decode_slot
        from gmem.ab_b13.train import state_digest
        from gmem.experiment.h_explore_eval_generate import _choose, _dlm_fill_ids
        from gmem.models.adapters import Backend

        require(torch.cuda.device_count() == 1 and "GPU-" + str(torch.cuda.get_device_properties(0).uuid) == ticket["uuid"], "HOLD_ENV", "device binding")
        endpoint = read_json(ctx.l / "locks/endpoints.json")["endpoints"]["FIX"]
        adapter = ctx.root / endpoint["adapter_dir"]
        require(sha_file(adapter / "adapter_model.safetensors") == endpoint["adapter_model_sha256"], "HOLD_IMPL", "adapter file")
        inputs = {r["request_id"]: r for r in read_jsonl(ctx.b / "infer/inputs.jsonl")}
        torch.cuda.reset_peak_memory_stats()
        backend = Backend("illada", str(ctx.model), "cuda:0").load()
        backend.model.config.use_cache = False
        model = PeftModel.from_pretrained(backend.model, str(adapter), is_trainable=False)
        model.eval()
        backend.model = model
        mounted = state_digest(get_peft_model_state_dict(model).items())
        n_tensors = len(get_peft_model_state_dict(model))
        require(mounted == endpoint["tensors_digest"] and model.active_adapter == "default" and n_tensors == 448, "HOLD_IMPL", "mounted adapter differs")
        require(not any(getattr(mod, "disable_adapters", False) is True for mod in model.modules()), "HOLD_IMPL", "adapter disabled")
        require(backend.mask_id == 5 and backend.eos_id == 2, "HOLD_IMPL", "token ids")
        banned = set(backend.tokenizer.all_special_ids or []) | {5}
        published = []
        for seq, request_id, p, t_star in ticket["pairs"]:
            rec = inputs[request_id]
            ids, slots = _dlm_fill_ids(backend, pseudo_source(rec), rec["plan"], rec["plan"]["n"])
            require(len(ids) <= 8192 and p == slots[0][95], "HOLD_IMPL", f"canvas seq {seq}")
            arms = {}
            for arm in ("J0", "T1"):
                seed_all()
                torch.cuda.synchronize()
                torch.cuda.reset_peak_memory_stats()
                started = time.perf_counter()

                def aligned(current, _backend=backend):
                    return _backend.aligned_logits(torch.tensor(current, dtype=torch.long, device=_backend.device))

                with torch.inference_mode():
                    got = decode_arm(ids, slots, arm, p, t_star, aligned, lambda row: _choose(row, banned, 2), banned, digest)
                torch.cuda.synchronize()
                final = got["final"]
                slot_out = []
                for k, s in enumerate(slots):
                    token_ids = [final[q] for q in s]
                    text, eos, cut = decode_slot(backend.tokenizer, token_ids, 2)
                    slot_out.append({"index": k, "token_ids": token_ids, "eos_index": cut, "text": text})
                arms[arm] = {"forwards": got["forwards"], "input_positions": got["input_positions"], "seconds": time.perf_counter() - started,
                             "peak_allocated_bytes": int(torch.cuda.max_memory_allocated()), "final_canvas_sha256": digest(final),
                             "slots": slot_out, "rounds": got["rounds"]}
                require(got["forwards"] == 64 and sum(len(r["rank"]) for r in got["rounds"]) == 6240, "HOLD_IMPL", "rank count")
            exit_digest = state_digest(get_peft_model_state_dict(model).items())
            require(exit_digest == mounted, "HOLD_IMPL", "adapter changed during generation")
            payload = {
                "schema_version": 1, "run_id": ticket["run_id"], "freeze_sha256": ticket["freeze_sha256"], "seq": seq, "request_id": request_id,
                "attempt": ticket["attempt"], "worker_uuid": ticket["uuid"], "checkpoint_sha256": endpoint["adapter_model_sha256"],
                "adapter_tensors_digest": mounted, "input_sha256": digest(ids), "request_input_digest": request_digest(rec), "plan": rec["plan"],
                "length": len(ids), "slot_positions": [[s[0], s[-1]] for s in slots], "p": p, "t_star": t_star, "arms": arms,
                "exit_adapter_digest": exit_digest,
            }
            publish_new(out_dir / f"{seq:03d}.json", (json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8"))
            published.append(seq)
            print(f"{ticket['attempt']} seq {seq} done", flush=True)
        result.update({"status": "OK", "generated": published, "mounted_digest": mounted, "guard": guard.report()})
        code = 0
    except Hold as exc:
        result.update({"status": exc.code, "reason": str(exc), "guard": guard.report()})
        code = 30 if exc.code == "HOLD_GUARD" else 20
    except Exception as exc:
        result.update({"status": "RESOURCE" if is_resource_error(exc) else "ERROR", "reason": f"{type(exc).__name__}: {exc}", "traceback": traceback.format_exc(),
                       "guard": guard.report() if "guard" in sys.modules else None})
        code = RESOURCE_EXIT if is_resource_error(exc) else 1
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=1) + "\n", encoding="utf-8")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
