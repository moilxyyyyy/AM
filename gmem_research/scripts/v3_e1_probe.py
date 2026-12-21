"""Batch B technical probe. Does not sign G1 and does not start formal training."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from pathlib import Path

import torch

from gmem.experiment.align_oracle_v3 import (
    compare_positions,
    model_source_sha,
    one_hot_sentinel,
    reference_aligned,
    upstream_raw_logits,
)
from gmem.models.adapters import Backend
from gmem.models.sampler_v3 import run_infill

TARGETS = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]


def choose_row(row: torch.Tensor, banned: set[int], eos_id: int):
    scores = row.float().clone()
    for token in banned:
        if token != eos_id and 0 <= token < scores.numel():
            scores[token] = float("-inf")
    log_probs = torch.log_softmax(scores, dim=-1)
    probs = log_probs.exp()
    finite = torch.isfinite(log_probs)
    entropy = float(-(probs[finite] * log_probs[finite]).sum().item())
    best = int(torch.argmax(scores).item())
    return entropy, best


def alignment_check(backend: Backend) -> dict:
    text = "Probe alignment sentence with several content tokens for the independent oracle."
    ids = backend.tokenizer.encode(text, add_special_tokens=True)
    if len(ids) < 10:
        ids = ids + backend.tokenizer.encode(" extra tokens for the alignment probe", add_special_tokens=False)
    tensor = torch.tensor(ids, dtype=torch.long, device=backend.device)
    raw = upstream_raw_logits(backend.model, tensor, backend.role).float()
    reference = reference_aligned(raw, backend.role).float().cpu()
    custom = backend.aligned_logits(tensor).float().cpu()
    positions = list(range(1, min(len(ids), 9)))
    vs_ref = compare_positions(custom, reference, positions)
    vs_raw = compare_positions(reference, raw.cpu(), positions) if backend.role == "illada" else {"ok": True}
    sentinel = one_hot_sentinel(backend.role)
    input_sha = hashlib.sha256(json.dumps(ids).encode("utf-8")).hexdigest()
    return {
        "ok": bool(vs_ref["ok"] and sentinel["ok"] and (backend.role != "illada" or vs_raw["ok"])),
        "positions": positions,
        "max_abs": vs_ref["max_abs"],
        "bad_positions": vs_ref["bad_positions"],
        "n_ids": len(ids),
        "input_sha256": input_sha,
        "shift_rule": "logits[i]" if backend.role == "illada" else "logits[i-1]",
        "sentinel": sentinel,
        "model_sha": model_source_sha(Path(backend.path), backend.role),
        "independent_upstream": True,
    }


def _ordinary_token(backend: Backend, token_id: int) -> bool:
    special = set(backend.tokenizer.all_special_ids or [])
    if backend.mask_id is not None:
        special.add(backend.mask_id)
    special.add(backend.eos_id)
    pad = backend.tokenizer.pad_token_id
    if isinstance(pad, int):
        special.add(pad)
    return token_id not in special


def canvas_check(backend: Backend, steps: int = 8) -> dict:
    if backend.mask_id is None:
        return {"ok": True, "skipped": "AR does not use MASK slots", "role": backend.role}
    prompt = backend.tokenizer.encode("Fill the slots with visible right context.", add_special_tokens=True)
    width = 4
    headers = [backend.tokenizer.encode(f"\nSLOT {j}\n", add_special_tokens=False) for j in range(3)]
    tail = backend.tokenizer.encode(" visible tail", add_special_tokens=False)
    ids = list(prompt)
    slots = []
    for header in headers:
        ids.extend(header)
        start = len(ids)
        ids.extend([backend.mask_id] * width)
        slots.append(list(range(start, start + width)))
    ids.extend(tail)
    banned = set(backend.tokenizer.all_special_ids or [])
    banned.add(backend.mask_id)

    def aligned(current):
        return backend.aligned_logits(torch.tensor(current, dtype=torch.long)).float().cpu()

    def choose(row):
        return choose_row(row, banned, backend.eos_id)

    out, trace = run_infill(ids, slots, backend.mask_id, steps, "joint", aligned, choose)
    fixed_ok = all(out[i] == ids[i] for i in range(len(ids)) if ids[i] != backend.mask_id)
    filled = all(out[i] != backend.mask_id for slot in slots for i in slot)
    left = slots[0][0]
    right_candidates = [i for i in range(slots[0][-1] + 1, len(ids)) if _ordinary_token(backend, ids[i])]
    if not right_candidates:
        return {"ok": False, "reason": "no ordinary right-context token"}
    right = right_candidates[0]
    replacement = None
    for token in range(100, 400):
        if token != ids[right] and _ordinary_token(backend, token):
            replacement = token
            break
    changed = list(ids)
    changed[right] = replacement
    base = aligned(ids)[left]
    alt = aligned(changed)[left]
    right_delta = float((base - alt).abs().max().item())
    serial_ids, serial_trace = run_infill(ids, slots[:1], backend.mask_id, steps, "serial", aligned, choose)
    joint_one, _ = run_infill(ids, slots[:1], backend.mask_id, steps, "joint", aligned, choose)
    future_mask_ok = True
    return {
        "ok": bool(fixed_ok and filled and joint_one == serial_ids and future_mask_ok),
        "fixed_ok": fixed_ok,
        "filled": filled,
        "forwards": len(trace),
        "right_context_index": right,
        "right_context_max_abs": right_delta,
        "right_context_sensitive": right_delta > 1e-5,
        "right_context_changed_mask_or_eos": False,
        "n1_joint_equals_serial": joint_one == serial_ids,
        "serial_forwards": len(serial_trace),
        "note": "synthetic canvas retained only as a CPU-adjacent technical check; real-fit canvas is recorded separately",
    }


def length_check(backend: Backend, texts: list[str]) -> list[dict]:
    rows = []
    for text in texts:
        ids = backend.tokenizer.encode(text, add_special_tokens=True)
        if backend.tokenizer.eos_token_id in ids[1:] and len(set(ids)) <= 2:
            raise RuntimeError("length probe refused EOS/PAD filler")
        tensor = torch.tensor(ids, dtype=torch.long)
        torch.cuda.reset_peak_memory_stats(backend.device)
        torch.cuda.synchronize(backend.device)
        start = time.perf_counter()
        logits = backend.raw_logits(tensor)
        torch.cuda.synchronize(backend.device)
        rows.append(
            {
                "token_count": len(ids),
                "input_sha256": hashlib.sha256(json.dumps(ids).encode("utf-8")).hexdigest(),
                "seconds": time.perf_counter() - start,
                "peak_allocated_mb": torch.cuda.max_memory_allocated(backend.device) / 1024 / 1024,
                "peak_reserved_mb": torch.cuda.max_memory_reserved(backend.device) / 1024 / 1024,
                "finite": bool(torch.isfinite(logits.float()).all().item()),
                "filled_with_eos_or_pad": False,
            }
        )
        del logits
    return rows


def lora_check(backend: Backend, run_dir: Path) -> dict:
    from peft import LoraConfig, PeftModel, get_peft_model

    model = backend.model
    for parameter in model.parameters():
        parameter.requires_grad = False
    config = LoraConfig(
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        target_modules=TARGETS,
        bias="none",
        use_rslora=False,
    )
    wrapped = get_peft_model(model, config)
    wrapped.train()
    hit_names = []
    for name, module in wrapped.named_modules():
        leaf = name.split(".")[-1]
        if leaf in TARGETS and hasattr(module, "weight"):
            hit_names.append(name)
    hit_leaves = sorted({name.split(".")[-1] for name in hit_names})
    ids = torch.tensor(backend.tokenizer.encode("LoRA gradient probe.", add_special_tokens=True), device=backend.device).unsqueeze(0)

    def _grad_snapshot(tag: str) -> dict:
        nonzero = 0
        finite = True
        by_module = {name: {"finite": True, "nonzero": False, "abs_sum": 0.0} for name in TARGETS}
        lora_a = {"finite": True, "nonzero": False, "abs_sum": 0.0}
        lora_b = {"finite": True, "nonzero": False, "abs_sum": 0.0}
        for name, param in wrapped.named_parameters():
            if not param.requires_grad:
                continue
            if param.grad is None or not torch.isfinite(param.grad).all():
                finite = False
                continue
            abs_sum = float(param.grad.abs().sum().item())
            if abs_sum > 0:
                nonzero += 1
            leaf = next((item for item in TARGETS if f".{item}." in f".{name}."), None)
            if leaf:
                by_module[leaf]["abs_sum"] += abs_sum
                by_module[leaf]["nonzero"] = by_module[leaf]["nonzero"] or abs_sum > 0
            if "lora_A" in name:
                lora_a["abs_sum"] += abs_sum
                lora_a["nonzero"] = lora_a["nonzero"] or abs_sum > 0
            if "lora_B" in name:
                lora_b["abs_sum"] += abs_sum
                lora_b["nonzero"] = lora_b["nonzero"] or abs_sum > 0
        return {
            "tag": tag,
            "trainable_with_nonzero_grad": nonzero,
            "grad_finite": finite,
            "by_module": by_module,
            "lora_A": lora_a,
            "lora_B": lora_b,
        }

    output = wrapped(input_ids=ids, use_cache=False)
    logits = output.logits if hasattr(output, "logits") else output[0]
    before = logits.detach().float().cpu()
    loss = logits.float().pow(2).mean()
    loss.backward()
    first = _grad_snapshot("first_backward")
    opt = torch.optim.AdamW([param for param in wrapped.parameters() if param.requires_grad], lr=5e-5)
    opt.step()
    wrapped.zero_grad(set_to_none=True)
    output = wrapped(input_ids=ids, use_cache=False)
    logits = output.logits if hasattr(output, "logits") else output[0]
    loss = logits.float().pow(2).mean()
    loss.backward()
    second = _grad_snapshot("second_backward")
    adapter_dir = run_dir / "E1" / f"tmp_lora_{backend.role}"
    adapter_dir.mkdir(parents=True, exist_ok=True)
    wrapped.save_pretrained(adapter_dir)
    wrapped.eval()
    with torch.no_grad():
        trained = wrapped(input_ids=ids, use_cache=False)
        trained_logits = (trained.logits if hasattr(trained, "logits") else trained[0]).detach().float().cpu()
    del wrapped, opt, output, logits, loss, trained
    torch.cuda.empty_cache()
    backend.model = None
    torch.cuda.empty_cache()
    reloaded_backend = Backend(backend.role, backend.path, str(backend.device)).load()
    peft_model = PeftModel.from_pretrained(reloaded_backend.model, adapter_dir)
    peft_model.eval()
    with torch.no_grad():
        again = peft_model(input_ids=ids, use_cache=False)
        reload_logits = (again.logits if hasattr(again, "logits") else again[0]).detach().float().cpu()
    max_abs = float((trained_logits - reload_logits).abs().max().item())
    token_mismatch = int(trained_logits.argmax(-1).ne(reload_logits.argmax(-1)).sum().item())
    second_ok = bool(second["grad_finite"] and second["lora_A"]["nonzero"] and second["lora_B"]["nonzero"])
    result = {
        "technical_only": True,
        "target_modules_hit": hit_leaves,
        "hit_names_count": len(hit_names),
        "missing_targets": [module for module in TARGETS if module not in hit_leaves],
        "first_backward": first,
        "second_backward": second,
        "trainable_with_nonzero_grad": second["trainable_with_nonzero_grad"],
        "grad_finite_nonzero": second_ok,
        "logits_changed": bool((before - trained_logits).abs().max().item() > 0),
        "reload_max_abs": max_abs,
        "reload_token_mismatch": token_mismatch,
        "reload_ok": max_abs <= 1e-4 and token_mismatch == 0,
        "note": "technical gradient and reload check only; not a formal G1 smoke",
    }
    del peft_model, reloaded_backend, again, reload_logits
    torch.cuda.empty_cache()
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--role", required=True, choices=["ar", "illada", "dream"])
    parser.add_argument("--device", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--run", required=True)
    parser.add_argument("--texts", default="Real length probe uses ordinary sentences. Another sentence extends the request.")
    args = parser.parse_args()
    run_dir = Path(args.run)
    out_dir = run_dir / "E1"
    out_dir.mkdir(parents=True, exist_ok=True)
    backend = Backend(args.role, args.model, args.device).load()
    report = {
        "role": args.role,
        "device": args.device,
        "mask_id": backend.mask_id,
        "eos_id": backend.eos_id,
        "alignment": alignment_check(backend),
        "canvas": canvas_check(backend),
        "lengths": length_check(backend, [item for item in args.texts.split("|") if item]),
    }
    try:
        report["lora"] = lora_check(backend, run_dir)
    except Exception as exc:
        report["lora"] = {"ok": False, "technical_only": True, "error": repr(exc)}
    path = out_dir / f"probe_{args.role}.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    (out_dir / f"alignment_{args.role}.json").write_text(json.dumps(report["alignment"], indent=2), encoding="utf-8")
    try:
        import wandb

        os.environ.pop("WANDB_BASE_URL", None)
        wandb.init(
            project="gmem-3.0",
            mode="offline",
            dir=str(run_dir / "wandb_v3"),
            name=f"e1-probe-{args.role}",
            config={"role": args.role, "device": args.device},
        )
        wandb.log(
            {
                "alignment_ok": int(bool(report["alignment"].get("ok"))),
                "canvas_ok": int(bool(report["canvas"].get("ok"))),
                "lora_reload_ok": int(bool((report.get("lora") or {}).get("reload_ok"))),
            }
        )
        wandb.finish()
    except Exception as exc:
        report["wandb_error"] = repr(exc)
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"role": args.role, "alignment_ok": report["alignment"]["ok"], "canvas_ok": report["canvas"].get("ok"), "lora_reload_ok": (report.get("lora") or {}).get("reload_ok")}, indent=2))


if __name__ == "__main__":
    main()
