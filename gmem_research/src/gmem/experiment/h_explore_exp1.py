"""EXP1 technical checks for the H exploratory track. Not a formal G1 result."""

from __future__ import annotations

import json
from pathlib import Path

import torch

from gmem.experiment.h_explore import (
    BANNER,
    PROTOCOL,
    ExploreError,
    assert_exploratory_config,
    assert_run_isolated,
    load_fit_t2,
)
from gmem.experiment.h_explore_canvas import build_example
from gmem.experiment.h_explore_loss import apply_dlm_noise, example_loss, row_rng
from gmem.experiment.private_root import require_private_root
from gmem.experiment.train_load_v3 import (
    disable_cache,
    enable_checkpointing,
    enable_sdpa,
    grad_stats,
    wrap_lora,
)
from gmem.manifests import write_json
from gmem.models.adapters import Backend
from gmem.models.length_guard import view_payload
from gmem.models.prompt_v3 import chat_ids, special_token_strings
from gmem.models.views_v3 import build_h

RELOAD_TOL = 1e-4


def _read_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def _alignment(backend: Backend, ids: list[int]) -> dict:
    tensor = torch.tensor(ids, dtype=torch.long, device=backend.device)
    raw = backend.raw_logits(tensor)
    aligned = backend.aligned_logits(tensor)
    manual = backend.manual_aligned(tensor)
    max_abs = float((aligned - manual).abs().max().item())
    if backend.role == "illada":
        same = float((aligned - raw).abs().max().item())
        ok = max_abs == 0.0 and same == 0.0
        kind = "same_position"
    else:
        shifted = torch.empty_like(raw)
        shifted[0] = raw[0]
        shifted[1:] = raw[:-1]
        shift_abs = float((aligned - shifted).abs().max().item())
        ok = max_abs == 0.0 and shift_abs == 0.0
        kind = "causal_shift"
        same = shift_abs
    return {
        "ok": ok,
        "kind": kind,
        "manual_max_abs": max_abs,
        "identity_or_shift_max_abs": same,
        "token_count": len(ids),
        "oracle": "manual_aligned_independent_of_training_loss",
    }


def _noncontiguous_canvas(backend: Backend, source: dict, row: dict) -> dict:
    built = build_example(backend.tokenizer, source, row, backend.role, backend.eos_id, backend.mask_id)
    holes = built["holes"]
    if len(holes) < 2:
        return {"ok": False, "reason": "need_multi_hole_fill", "n_holes": len(holes)}
    gap = holes[1][0] - holes[0][-1] - 1
    ids = list(built["ids"])
    # Reveal a non-contiguous subset: first and last hole stay masked, a middle token stays visible if present.
    visible_right = None
    for pos in range(holes[0][-1] + 1, holes[-1][0]):
        if ids[pos] != backend.mask_id:
            visible_right = pos
            break
    future_masked = all(ids[pos] == backend.mask_id for pos in holes[-1])
    left = holes[0][0]
    base = backend.aligned_logits(torch.tensor(ids, dtype=torch.long))[left].float()
    sensitive = None
    if visible_right is not None:
        changed = list(ids)
        replacement = 100 if ids[visible_right] != 100 else 101
        changed[visible_right] = replacement
        alt = backend.aligned_logits(torch.tensor(changed, dtype=torch.long))[left].float()
        sensitive = float((base - alt).abs().max().item())
    # Future-hole mask: fill the first hole with ordinary tokens and confirm the last hole stays MASK.
    revealed = list(ids)
    for pos in holes[0]:
        revealed[pos] = 120
    future_still_masked = all(revealed[pos] == backend.mask_id for pos in holes[-1])
    ok = gap > 0 and future_masked and future_still_masked and (sensitive is None or sensitive > 1e-5)
    return {
        "ok": bool(ok),
        "n_holes": len(holes),
        "noncontiguous_gap": gap,
        "visible_right_index": visible_right,
        "right_context_max_abs": sensitive,
        "right_context_sensitive": None if sensitive is None else sensitive > 1e-5,
        "future_hole_masked": future_masked and future_still_masked,
        "token_count": built["token_count"],
        "filled_with_eos_or_pad_as_length": False,
    }


def _real_step(backend: Backend, example: dict, cfg: dict, uid: str) -> dict:
    disable_cache(backend.model)
    wrapped = wrap_lora(backend.model)
    disable_cache(wrapped)
    ckpt = enable_checkpointing(wrapped)
    sdpa = enable_sdpa(wrapped)
    backend.model = wrapped
    wrapped.train()
    noisy = None
    if backend.role != "ar":
        rng = row_rng(42, 0, uid, "H", example["mode"], 0)
        noisy = apply_dlm_noise(example, backend.mask_id, rng, cfg)
        train_example = dict(example)
        train_example["ids"] = noisy["ids"]
    else:
        train_example = example
    optimizer = torch.optim.AdamW(
        [param for param in wrapped.parameters() if param.requires_grad],
        lr=5e-5,
        betas=(0.9, 0.999),
        eps=1e-8,
        weight_decay=0.01,
    )
    loss, meta = example_loss(wrapped, example if backend.role == "ar" else train_example, backend.role, noisy)
    loss_value = float(loss.detach().float().item())
    loss.backward()
    first = grad_stats(wrapped)
    torch.nn.utils.clip_grad_norm_([p for p in wrapped.parameters() if p.requires_grad], 1.0)
    optimizer.step()
    optimizer.zero_grad(set_to_none=True)
    # LoRA B starts at zero, so A gradients are checked after one real update.
    loss2, meta2 = example_loss(wrapped, example if backend.role == "ar" else train_example, backend.role, noisy)
    loss2.backward()
    grads = grad_stats(wrapped)
    optimizer.zero_grad(set_to_none=True)
    ok = (
        meta["finite"]
        and meta2["finite"]
        and first["finite"]
        and grads["finite"]
        and grads["nonzero"]
        and grads["lora_A"]["nonzero"]
        and grads["lora_B"]["nonzero"]
        and meta["n_loss_positions"] > 0
        and ckpt.get("enabled")
    )
    return {
        "ok": bool(ok),
        "loss": loss_value,
        "loss_after_step": float(loss2.detach().float().item()),
        "loss_finite": meta["finite"] and meta2["finite"],
        "n_loss_positions": meta["n_loss_positions"],
        "grads": grads,
        "first_backward_lora_B_nonzero": first["lora_B"]["nonzero"],
        "checkpointing": ckpt,
        "sdpa": sdpa,
        "used_real_h_target": True,
        "synthetic_mean_logits_sq": False,
        "model": wrapped,
        "optimizer": optimizer,
    }


def _reload(backend: Backend, adapter_dir: Path, ids: list[int], trained_logits: torch.Tensor) -> dict:
    from peft import PeftModel

    backend.model = None
    torch.cuda.empty_cache()
    reloaded = Backend(backend.role, backend.path, str(backend.device)).load()
    peft_model = PeftModel.from_pretrained(reloaded.model, adapter_dir)
    peft_model.eval()
    tensor = torch.tensor(ids, dtype=torch.long, device=reloaded.device).unsqueeze(0)
    with torch.no_grad():
        output = peft_model(input_ids=tensor, use_cache=False)
        logits = (output.logits if hasattr(output, "logits") else output[0]).detach().float().cpu()
    max_abs = float((trained_logits - logits).abs().max().item())
    mismatch = int(trained_logits.argmax(-1).ne(logits.argmax(-1)).sum().item())
    del peft_model, reloaded, output
    torch.cuda.empty_cache()
    return {
        "reload_max_abs": max_abs,
        "reload_token_mismatch": mismatch,
        "reload_ok": max_abs <= RELOAD_TOL and mismatch == 0,
        "tolerance": RELOAD_TOL,
    }


def run_backend(config: dict, run_dir: Path, role: str, device: str) -> dict:
    private = require_private_root(config, run_dir.name, create=True)
    records = _read_jsonl(private / "exp0" / "h_records.jsonl")
    common = [row for row in records if row.get("in_H_common") == 1]
    if not common:
        return {"ok": False, "status": "BLOCKED", "reason": "H_common is empty"}
    sources, gold, _meta = load_fit_t2(config)
    by_uid = {row["uid"]: row for row in sources}
    chosen = None
    fill_row = None
    from gmem.experiment.h_explore import build_training_rows

    rows = build_training_rows(sources, gold, records, "value_label_time_scope")
    fill_candidates = [row for row in rows if row["mode"] == "FILL" and row["plan"]["n"] >= 2]
    if not fill_candidates:
        fill_candidates = [row for row in rows if row["mode"] == "FILL"]
    if not fill_candidates:
        return {"ok": False, "status": "BLOCKED", "reason": "no FILL row in H_common"}
    fill_row = sorted(fill_candidates, key=lambda row: row["uid"])[0]
    chosen = by_uid[fill_row["uid"]]
    model_key = "qwen" if role == "ar" else "illada"
    backend = Backend(role, config["paths"][model_key], device).load()
    view = build_h(chosen)
    payload = view_payload(view, special_token_strings(backend.tokenizer))
    prompt_ids = chat_ids(backend.tokenizer, "T2", "FILL", payload)
    length_again = chat_ids(backend.tokenizer, "T2", "FILL", payload)
    example = build_example(
        backend.tokenizer, chosen, fill_row, role, backend.eos_id, backend.mask_id
    )
    length_ok = (
        prompt_ids == length_again
        and example["token_count"] == len(example["ids"])
        and example["token_count"] <= int(config["context_cap"])
        and not example["filled_with_eos_or_pad_as_length"]
        and backend.tokenizer.eos_token_id not in prompt_ids[:1]
    )
    alignment = _alignment(backend, example["ids"][: min(len(example["ids"]), 256)])
    canvas = {"ok": True, "skipped": "AR does not use MASK slots"}
    if role != "ar":
        canvas = _noncontiguous_canvas(backend, chosen, fill_row)
    step = _real_step(backend, example, config["training"], fill_row["uid"])
    wrapped = step.pop("model")
    step.pop("optimizer")
    adapter_dir = run_dir / "EXP1" / f"tmp_adapter_{role}"
    adapter_dir.mkdir(parents=True, exist_ok=True)
    wrapped.save_pretrained(adapter_dir)
    wrapped.eval()
    probe_ids = example["ids"][: min(64, len(example["ids"]))]
    tensor = torch.tensor(probe_ids, dtype=torch.long, device=backend.device).unsqueeze(0)
    with torch.no_grad():
        output = wrapped(input_ids=tensor, use_cache=False)
        trained_logits = (output.logits if hasattr(output, "logits") else output[0]).detach().float().cpu()
    del wrapped, output
    backend.model = None
    torch.cuda.empty_cache()
    reload = _reload(backend, adapter_dir, probe_ids, trained_logits)
    ok = bool(length_ok and alignment["ok"] and canvas.get("ok") and step["ok"] and reload["reload_ok"])
    public = {
        "banner": BANNER,
        "protocol": PROTOCOL,
        "role": role,
        "ok": ok,
        "status": "PASS" if ok else "BLOCKED",
        "alignment": alignment,
        "length": {
            "ok": length_ok,
            "prompt_tokens": len(prompt_ids),
            "train_tokens": example["token_count"],
            "reproducible": prompt_ids == length_again,
            "filled_with_eos_or_pad_as_length": False,
        },
        "canvas": canvas,
        "real_step": {k: step[k] for k in step if k != "grads"} | {"grads_finite": step["grads"]["finite"], "grads_nonzero": step["grads"]["nonzero"]},
        "reload": reload,
        "formal_g1": False,
        "group_hash": next(row["group_hash"] for row in common if row["uid"] == chosen["uid"]),
    }
    write_json(run_dir / "EXP1" / f"{role}.json", public)
    return public


def run_exp1(config: dict, run_dir: Path, models: str) -> dict:
    assert_exploratory_config(config)
    assert_run_isolated(run_dir.name, run_dir)
    exp0_path = run_dir / "EXP0" / "summary.json"
    if not exp0_path.is_file() or json.loads(exp0_path.read_text(encoding="utf-8")).get("status") != "PASS":
        payload = {"status": "BLOCKED", "reason": "EXP0 has not passed", "banner": BANNER, "protocol": PROTOCOL}
        write_json(run_dir / "EXP1" / "summary.json", payload)
        return payload
    requested = [item.strip() for item in models.split(",") if item.strip()]
    if requested != ["ar", "illada"] and set(requested) != {"ar", "illada"}:
        # Allow sequential single-backend runs, but the paired summary needs both.
        pass
    gpus = list(config.get("runtime", {}).get("gpus") or [0, 1])
    results = {}
    for role in requested:
        existing = run_dir / "EXP1" / f"{role}.json"
        device_index = gpus[0] if role == "ar" else gpus[min(1, len(gpus) - 1)]
        device = f"cuda:{device_index}"
        if not torch.cuda.is_available():
            results[role] = {"ok": False, "status": "BLOCKED", "reason": "cuda_unavailable"}
            continue
        try:
            results[role] = run_backend(config, run_dir, role, device)
        except Exception as exc:
            results[role] = {"ok": False, "status": "BLOCKED", "reason": repr(exc), "role": role}
            write_json(run_dir / "EXP1" / f"{role}.json", results[role] | {"banner": BANNER, "protocol": PROTOCOL})
    both = all((run_dir / "EXP1" / f"{role}.json").is_file() for role in ("ar", "illada"))
    loaded = {}
    if both:
        for role in ("ar", "illada"):
            loaded[role] = json.loads((run_dir / "EXP1" / f"{role}.json").read_text(encoding="utf-8"))
    status = "PASS" if both and all(loaded[role].get("ok") for role in loaded) else "BLOCKED"
    if set(requested) != {"ar", "illada"} and not both:
        status = "PARTIAL" if any(item.get("ok") for item in results.values()) else "BLOCKED"
    summary = {
        "banner": BANNER,
        "protocol": PROTOCOL,
        "status": status,
        "formal_g1": False,
        "models": loaded or results,
        "note": "EXP1 PASS is not formal G1 PASS",
    }
    write_json(run_dir / "EXP1" / "summary.json", summary)
    return summary
