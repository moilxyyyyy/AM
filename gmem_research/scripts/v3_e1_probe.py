"""Batch B technical probe. Does not sign G1 and does not start formal training."""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import torch

from gmem.models.adapters import Backend
from gmem.models.prompt_v3 import chat_ids, encode_text, render_payload
from gmem.models.sampler_v3 import run_infill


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
    # argmax ties: smaller token id. torch.argmax already returns the first max.
    return entropy, best


def alignment_check(backend: Backend) -> dict:
    text = "Probe alignment sentence with several content tokens."
    ids = backend.tokenizer.encode(text, add_special_tokens=True)
    if len(ids) < 10:
        ids = ids + backend.tokenizer.encode(" extra tokens for the alignment probe", add_special_tokens=False)
    tensor = torch.tensor(ids, dtype=torch.long)
    custom = backend.aligned_logits(tensor).float().cpu()
    manual = backend.manual_aligned(tensor).float().cpu()
    positions = list(range(1, min(len(ids), 9)))
    max_abs = 0.0
    for pos in positions:
        delta = (custom[pos] - manual[pos]).abs().max().item()
        max_abs = max(max_abs, delta)
        if not torch.allclose(custom[pos], manual[pos], atol=1e-5, rtol=1e-5):
            return {"ok": False, "max_abs": max_abs, "pos": pos, "n_ids": len(ids)}
    return {"ok": True, "max_abs": max_abs, "positions": positions, "n_ids": len(ids), "shift": backend.shift}


def canvas_check(backend: Backend, steps: int = 8) -> dict:
    if backend.mask_id is None:
        return {"ok": True, "skipped": "AR does not use MASK slots"}
    prompt = backend.tokenizer.encode("Fill the slots.", add_special_tokens=True)
    width = 4
    header = backend.tokenizer.encode("\nSLOT 0\n", add_special_tokens=False)
    header1 = backend.tokenizer.encode("\nSLOT 1\n", add_special_tokens=False)
    header2 = backend.tokenizer.encode("\nSLOT 2\n", add_special_tokens=False)
    ids = prompt + header + [backend.mask_id] * width + header1 + [backend.mask_id] * width + header2 + [backend.mask_id] * width
    slots = []
    cursor = len(prompt) + len(header)
    for head in (header, header1, header2):
        if head is not header:
            cursor += len(head)
        slots.append(list(range(cursor, cursor + width)))
        cursor += width
    banned = set(backend.tokenizer.all_special_ids or [])
    banned.add(backend.mask_id)

    def aligned(current):
        tensor = torch.tensor(current, dtype=torch.long)
        return backend.aligned_logits(tensor).float().cpu()

    def choose(row):
        return choose_row(row, banned, backend.eos_id)

    out, trace = run_infill(ids, slots, backend.mask_id, steps, "joint", aligned, choose)
    fixed_ok = all(out[i] == ids[i] for i in range(len(ids)) if ids[i] != backend.mask_id)
    filled = all(out[i] != backend.mask_id for slot in slots for i in slot)
    # right-context sensitivity: change a visible token to the right of slot 0 before any commit
    left = slots[0][0]
    base = backend.aligned_logits(torch.tensor(ids, dtype=torch.long))[left].float().cpu()
    changed_ids = list(ids)
    changed_ids[-1] = backend.eos_id if ids[-1] != backend.eos_id else ids[0]
    alt = backend.aligned_logits(torch.tensor(changed_ids, dtype=torch.long))[left].float().cpu()
    right_delta = float((base - alt).abs().max().item())
    serial_ids, serial_trace = run_infill(ids, slots[:1], backend.mask_id, steps, "serial", aligned, choose)
    joint_one, _ = run_infill(ids, slots[:1], backend.mask_id, steps, "joint", aligned, choose)
    return {
        "ok": bool(fixed_ok and filled and joint_one == serial_ids),
        "fixed_ok": fixed_ok,
        "filled": filled,
        "forwards": len(trace),
        "right_context_max_abs": right_delta,
        "right_context_sensitive": right_delta > 1e-5,
        "n1_joint_equals_serial": joint_one == serial_ids,
        "serial_forwards": len(serial_trace),
    }


def length_check(backend: Backend, lengths: list[int]) -> list[dict]:
    rows = []
    vocab = int(backend.model.config.vocab_size)
    filler = backend.eos_id
    for length in lengths:
        ids = torch.full((length,), filler, dtype=torch.long)
        ids[0] = backend.tokenizer.bos_token_id or filler
        torch.cuda.reset_peak_memory_stats(backend.device)
        torch.cuda.synchronize(backend.device)
        start = time.perf_counter()
        logits = backend.raw_logits(ids)
        torch.cuda.synchronize(backend.device)
        elapsed = time.perf_counter() - start
        rows.append(
            {
                "length": length,
                "logits_shape": list(logits.shape),
                "seconds": elapsed,
                "peak_allocated_mb": torch.cuda.max_memory_allocated(backend.device) / 1024 / 1024,
                "peak_reserved_mb": torch.cuda.max_memory_reserved(backend.device) / 1024 / 1024,
                "finite": bool(torch.isfinite(logits.float()).all().item()),
                "vocab": vocab,
            }
        )
        del logits
    return rows


def lora_check(backend: Backend, run_dir: Path) -> dict:
    from peft import LoraConfig, get_peft_model

    targets = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]
    model = backend.model
    for parameter in model.parameters():
        parameter.requires_grad = False
    config = LoraConfig(
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        target_modules=targets,
        bias="none",
        use_rslora=False,
    )
    wrapped = get_peft_model(model, config)
    wrapped.train()
    hit = sorted({name.split(".")[-3] if name.endswith("lora_A.weight") or "lora_" in name else name for name, _ in wrapped.named_parameters() if "lora_" in name})
    modules = sorted({module for module in targets if any(module in name for name, param in wrapped.named_parameters() if param.requires_grad)})
    ids = torch.tensor(backend.tokenizer.encode("LoRA gradient probe.", add_special_tokens=True), device=backend.device).unsqueeze(0)
    output = wrapped(input_ids=ids, use_cache=False)
    logits = output.logits if hasattr(output, "logits") else output[0]
    loss = logits.float().pow(2).mean()
    loss.backward()
    nonzero = []
    zero = []
    for name, param in wrapped.named_parameters():
        if not param.requires_grad:
            continue
        if param.grad is None:
            zero.append(name)
            continue
        if torch.isfinite(param.grad).all() and float(param.grad.abs().sum()) > 0:
            nonzero.append(name)
        else:
            zero.append(name)
    # one optimizer step, then discard
    opt = torch.optim.AdamW([param for param in wrapped.parameters() if param.requires_grad], lr=5e-5)
    opt.step()
    adapter_dir = run_dir / "E1" / f"tmp_lora_{backend.role}"
    adapter_dir.mkdir(parents=True, exist_ok=True)
    wrapped.save_pretrained(adapter_dir)
    result = {
        "target_modules_hit": modules,
        "missing_targets": [module for module in targets if module not in modules],
        "trainable_with_nonzero_grad": len(nonzero),
        "trainable_without_nonzero_grad": len(zero),
        "loss": float(loss.detach().cpu()),
        "saved": str(adapter_dir),
        "note": "technical gradient self-test only; adapter is not a formal G1 smoke",
    }
    # discard
    del wrapped, opt, output, logits, loss
    torch.cuda.empty_cache()
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--role", required=True, choices=["ar", "illada", "dream"])
    parser.add_argument("--device", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--run", required=True)
    parser.add_argument("--lengths", default="1024,2048")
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
        "lengths": length_check(backend, [int(item) for item in args.lengths.split(",") if item]),
    }
    try:
        report["lora"] = lora_check(backend, run_dir)
    except Exception as exc:
        report["lora"] = {"ok": False, "error": repr(exc)}
    path = out_dir / f"probe_{args.role}.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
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
                "lora_nonzero": (report.get("lora") or {}).get("trainable_with_nonzero_grad"),
            }
        )
        wandb.finish()
    except Exception as exc:
        report["wandb_error"] = repr(exc)
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
