"""GPU worker: smoke on its own card, wait for the barrier, then decode its requests."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback
from pathlib import Path

RESOURCE_EXIT = 75


def is_resource_error(exc) -> bool:
    text = f"{type(exc).__name__}: {exc}".lower()
    return any(s in text for s in ("out of memory", "cuda error", "device-side assert", "device lost", "cublas"))


def smoke(ctx, backend, store, ops, tok) -> dict:
    """§9.4 on the real graph with synthetic logits; no model forward."""
    import torch

    from models.constrained_decode import decode_block, reset_decode_validation, validate_decode_block

    device = backend.device
    vocab = int(backend.model.get_output_embeddings().weight.shape[0])
    targets = ['["Coffee","drink",null]', '["Walk daily","habit","long_term"]']
    out = {"vocab": vocab, "paths": []}
    kept = {}
    for text in targets:
        ids = tok.encode(text, add_special_tokens=False) + [2] * (96 - len(tok.encode(text, add_special_tokens=False)))
        for partial in (False, True):
            masked = torch.tensor([partial and i % 2 == 0 for i in range(96)], device=device)
            logits = torch.zeros(96, vocab, device=device)
            for i, t in enumerate(ids):
                logits[i, t] = 10.0
            reset_decode_validation(store)
            path, end = decode_block(store, logits, masked, store.initial_state, remaining_tokens=0, require_complete=True, greedy=False, defer_validation=True)
            saved = path.detach().cpu().tolist()
            validate_decode_block(store, device)
            reset_decode_validation(store)
            want = [5 if (partial and i % 2 == 0) else t for i, t in enumerate(ids)]
            reach = store.reachable_states(saved, store.initial_state)
            ok = saved == want and int(end) in store.final_states and int(end) in reach
            out["paths"].append({"target": text, "partial": partial, "ok": ok, "end_state": int(end)})
            kept[(text, partial)] = saved
    # Second slot call must not overwrite the first saved path (CUDA graph buffers are reused).
    out["first_path_intact"] = kept[(targets[0], False)] == tok.encode(targets[0], add_special_tokens=False) + [2] * (96 - len(tok.encode(targets[0], add_special_tokens=False)))
    from models.viterbi import ViterbiGraph  # noqa: F401

    cache = getattr(store, "_runtime_decoders", {})
    out["cuda_backend"] = sorted({g.backend for g in cache.values()})
    out["ok"] = all(p["ok"] for p in out["paths"]) and out["first_path_intact"]
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticket", required=True)
    args = ap.parse_args(argv)
    ticket = json.loads(Path(args.ticket).read_text())
    root = Path(os.environ["DGO_ROOT"])
    sys.path.insert(0, str(root / "gmem_research" / "src"))
    from gmem.fixv3_dingo import dfa, guard
    from gmem.fixv3_dingo.config import load
    from gmem.fixv3_dingo.decode import RealOps, decode_request
    from gmem.fixv3_dingo.util import Ctx, Hold, csha, publish_new, read_json, require, sha_file, write_json

    cfg = load(root / "gmem_research/configs/ab/fixv3_dingo.yaml")
    ctx = Ctx(root, cfg)
    run_dir = Path(ticket["run_dir"])
    result = {"status": "STARTED", "attempt": ticket["attempt"], "pid": os.getpid()}
    code = 1
    try:
        require(os.environ.get("CUDA_VISIBLE_DEVICES") == ticket["uuid"], "HOLD_ENV", "worker sees a different device set")
        freeze_sha = (ctx.o1 / "freeze_sha256.txt").read_text().strip()
        require(freeze_sha == ticket["freeze_sha256"], "HOLD_DRIFT", "freeze digest")
        guard.install(
            read=[ctx.t / "infer/inputs.jsonl", ctx.t / "train/FIX/adapter", ctx.b / "locks/endpoints.json", ctx.o1 / "locks", run_dir, ctx.w / "vendor_copy", ctx.w / "dfa_cache_ok",
                  ctx.v / ".venv",  # interpreter runtime libraries only; V's historical artifacts stay guarded
                  ctx.w / "triton", ctx.w / "hf_modules", ctx.w / "tmp"],
            write=[run_dir, ctx.d1 / "requests", ctx.d1 / "claims", ctx.w / "triton", ctx.w / "hf_modules", ctx.w / "tmp"],
            guarded=[ctx.root / "experiment_artifacts", ctx.pkg / "runs", ctx.pkg / "audits", ctx.pkg / "vendor", ctx.w],
        )
        import torch
        from peft import PeftModel
        from peft.utils import get_peft_model_state_dict

        from gmem.ab.panel import digest
        from gmem.ab_b13.train import state_digest
        from gmem.models.adapters import Backend

        require(torch.cuda.device_count() == 1 and "GPU-" + str(torch.cuda.get_device_properties(0).uuid) == ticket["uuid"], "HOLD_ENV", "device binding")
        dfa.check_copy(ctx, read_json(ctx.lock("code.json"))["vendor_copy"])
        dfa.activate(ctx)
        lock_dfa = read_json(ctx.lock("dfa.json"))
        tok = dfa.tokenizer(ctx)
        store = dfa.build_store(ctx, tok, allow_build=False)
        dfa.check_locked(store, lock_dfa)
        endpoint = read_json(ctx.b / "locks/endpoints.json")["endpoints"]["FIX"]
        adapter = ctx.root / endpoint["adapter_dir"]
        require(sha_file(adapter / "adapter_model.safetensors") == endpoint["adapter_model_sha256"], "HOLD_IMPL", "adapter file")
        torch.cuda.reset_peak_memory_stats()
        backend = Backend("illada", str(ctx.model), "cuda:0").load()
        backend.model.config.use_cache = False
        model = PeftModel.from_pretrained(backend.model, adapter)
        model.eval()
        backend.model = model
        mounted = state_digest(get_peft_model_state_dict(model).items())
        n_tensors = len(get_peft_model_state_dict(model))
        require(mounted == endpoint["tensors_digest"] and model.active_adapter == "default" and n_tensors == 448 and not any(getattr(mod, "disable_adapters", False) is True for mod in model.modules()), "HOLD_IMPL", "mounted adapter differs")
        load_peak = torch.cuda.max_memory_allocated() / 2**20
        ops = RealOps()
        forwards = {"n": 0}
        handle = model.register_forward_hook(lambda *_a: forwards.__setitem__("n", forwards["n"] + 1))
        sm = smoke(ctx, backend, store, ops, tok)
        sm.update({"mounted_digest": mounted, "adapter_tensors": n_tensors, "load_peak_allocated_mib": load_peak, "uuid": ticket["uuid"]})
        write_json(run_dir / "smoke.json", sm)
        require(sm["ok"], "HOLD_IMPL", "CUDA smoke failed")
        go = ctx.o1 / "runtime" / f"go_{ticket['attempt'].split('-')[1]}.json"
        while not go.is_file():
            if (run_dir / "abort").is_file():
                raise Hold("HOLD_IMPL", "aborted before the barrier")
            time.sleep(0.5)
        forwards["n"] = 0
        rows = [json.loads(x) for x in (ctx.t / "infer/inputs.jsonl").read_bytes().decode().split("\n") if x]
        canv = {c["seq"]: c for c in [json.loads(x) for x in ctx.lock("canvases.jsonl").read_bytes().decode().split("\n") if x]}
        generated = 0
        peaks = {"allocated": load_peak, "reserved": torch.cuda.max_memory_reserved() / 2**20}
        for seq in ticket["seqs"]:
            final = ctx.request_file(seq)
            if final.is_file():
                continue
            claim = ctx.d1 / "claims" / f"{seq:03d}.claim"
            claim.parent.mkdir(parents=True, exist_ok=True)
            try:
                fd = os.open(str(claim), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                raise Hold("HOLD_IMPL", f"request {seq} already claimed")
            os.write(fd, ticket["attempt"].encode())
            os.close(fd)
            rec = rows[seq - 1]
            torch.cuda.synchronize()
            torch.cuda.reset_peak_memory_stats()
            before = forwards["n"]
            started = time.perf_counter()
            out = decode_request(backend, rec, store, ops)
            torch.cuda.synchronize()
            seconds = time.perf_counter() - started
            require(forwards["n"] - before == out["forwards"] == 128, "HOLD_IMPL", f"forward hook count {forwards['n'] - before}")
            c = canv[seq]
            require(digest(out["ids"]) == c["input_sha256"] and c["request_id"] == rec["request_id"], "HOLD_IMPL", "canvas differs from the frozen lock")
            rounds = [{"seq": seq, "request_id": rec["request_id"], **r} for r in out["rounds"]]
            raw = {
                "seq": seq, "request_id": rec["request_id"], "arm": cfg["arm"], "run_id": cfg["run_id"], "parent_run_id": cfg["parent_run_id"], "freeze_sha256": freeze_sha,
                "endpoints_lock_sha256": sha_file(ctx.b / "locks/endpoints.json"), "checkpoint_sha256": endpoint["adapter_model_sha256"], "adapter_tensors_digest": mounted,
                "attempt": ticket["attempt"], "worker_uuid": ticket["uuid"], "request_input_digest": c["request_input_digest"], "plan": rec["plan"],
                "input_sha256": c["input_sha256"], "length": len(out["ids"]), "slot_positions": c["slot_positions"], "mode": "joint", "steps": 64,
                "forwards": out["forwards"], "reveal_forwards": 64, "project_forwards": 64, "decode_calls": 64 * rec["plan"]["n"], "input_positions": out["input_positions"],
                "slots": out["slot_rows"], "final_canvas_sha256": digest(out["final"]), "trace_sha256": csha(rounds),
                "seconds": seconds, "peak_allocated_mib": torch.cuda.max_memory_allocated() / 2**20, "peak_reserved_mib": torch.cuda.max_memory_reserved() / 2**20,
            }
            peaks["allocated"] = max(peaks["allocated"], raw["peak_allocated_mib"])
            peaks["reserved"] = max(peaks["reserved"], raw["peak_reserved_mib"])
            publish_new(final, (json.dumps({"raw": raw, "rounds": rounds}, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii"))
            generated += 1
            print(f"{ticket['attempt']} seq {seq} seconds={seconds:.1f} forwards={out['forwards']}", flush=True)
        handle.remove()
        require(state_digest(get_peft_model_state_dict(model).items()) == mounted, "HOLD_IMPL", "adapter changed during generation")
        result.update({"status": "OK", "generated": generated, "process_peak_allocated_mib": peaks["allocated"], "process_peak_reserved_mib": peaks["reserved"], "mounted_digest_at_exit": mounted})
        code = 0
    except Hold as exc:
        result.update({"status": exc.code, "reason": str(exc)})
        code = 20
    except PermissionError as exc:
        result.update({"status": "VIOLATION", "reason": str(exc)})
        code = 40
    except BaseException as exc:
        traceback.print_exc()
        result.update({"status": "RESOURCE_ERROR" if is_resource_error(exc) else "TECHNICAL_ERROR", "reason": f"{type(exc).__name__}: {str(exc)[:400]}"})
        code = RESOURCE_EXIT if is_resource_error(exc) else 20
    result.update({"guard": guard.report(), "exit_code": code})
    if result["guard"]["denied"]:
        result["status"], result["exit_code"], code = "VIOLATION", 40, 40
    guard.disable()
    write_json(run_dir / "result.json", result)
    return code


if __name__ == "__main__":
    sys.exit(main())
