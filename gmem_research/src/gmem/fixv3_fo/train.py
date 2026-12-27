"""Matched MIX/FO training. FO executes only FILL rows and keeps the parent denominator."""

from __future__ import annotations

import json
import math
import random
from pathlib import Path

from gmem.fixv3_fo.io_safe import require, sha_file, write_json, write_jsonl


def seed_exposure(seed: int):
    import numpy as np
    import torch
    random.seed(seed)
    np.random.seed(seed % (2**32))
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def rng_bytes_digest():
    import hashlib
    import numpy as np
    import torch
    h = hashlib.sha256()
    h.update(repr(random.getstate()).encode())
    st = np.random.get_state()
    h.update(st[1].tobytes())
    h.update(torch.get_rng_state().numpy().tobytes())
    h.update(torch.cuda.get_rng_state().cpu().numpy().tobytes())
    return h.hexdigest()


def load_projection(path):
    rows = {}
    sources = {}
    for line in Path(path).read_text().splitlines():
        obj = json.loads(line)
        rows[obj["i"]] = obj["row"]
        sources[obj["row"]["uid"]] = obj["source"]
    return rows, sources


def train_arm(root: Path, arm: str, plan, start_step: int, end_step: int, out_dir: Path, ckpt_dir: Path):
    import torch
    from transformers import AutoTokenizer
    from gmem.ab.noise import apply_dlm_noise_fixed, validate_canvas
    from gmem.ab.panel import digest
    from gmem.ab_b13.canvases import example_for
    from gmem.ab_b13.train import build_model, capture_hook, frozen_digest, lr_at, optimizer_for, seed_all, state_digest, trainable
    from gmem.experiment.h_explore_loss import example_loss, row_rng
    from gmem.models.adapters import Backend

    rows, sources = load_projection(root / f".local_runs/fixv3_fo_matched_01/proj/{arm}_rows.jsonl")
    masks = {}
    for line in (root / "experiment_artifacts/ab_maskfix_12/audit/masks.jsonl").read_text().splitlines():
        rec = json.loads(line)
        masks[(rec["epoch"], rec["order_in_epoch"])] = rec
    tok = AutoTokenizer.from_pretrained(str(root / "models/iLLaDA-8B-Instruct"), trust_remote_code=True, local_files_only=True)
    noise_cfg = {"serial_p": 0.25, "full_mask_p": 0.25, "mask_floor": 0.05, "tail_weight": 0.05, "tail_cap": 0.20}
    seed_all(42)
    backend, model, info = build_model(Backend, "illada", str(root / "models/iLLaDA-8B-Instruct"), "cuda:0")
    params = trainable(model)
    require(len(params) == 448 and sum(p.numel() for _, p in params) == 41943040, "HOLD_ENV", "lora size")
    init_sha = state_digest((n, p.data) for n, p in params)
    frozen = frozen_digest(model)
    require(init_sha == "90472fd29fee8fc7cb888a2eae58518392ab93f7758373330c2876116b3a5148", "HOLD_PARITY", "init")
    require(frozen == "33e7280578502c68a15486ccb6eb54ad1ba3aa5c4fa852f4816d7f5b3dbd6f58", "HOLD_PARITY", "frozen")
    opt = optimizer_for(model, {"lr": 5e-5, "betas": [0.9, 0.999], "eps": 1e-8, "weight_decay": 0.01})
    holder = {}
    model.register_forward_pre_hook(capture_hook(holder), with_kwargs=True)
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    if start_step > 1:
        payload = torch.load(ckpt_dir / f"step{start_step - 1}.pt", map_location="cuda:0", weights_only=False)
        model.load_state_dict(payload["lora"], strict=False)
        opt.load_state_dict(payload["optim"])
    cache = {}
    exposures = []
    steps = []
    grouped = {}
    for entry in plan:
        grouped.setdefault(entry[0], []).append(entry)
    for step in range(start_step, end_step + 1):
        opt.zero_grad(set_to_none=True)
        batch = grouped[step]
        n_fill = sum(1 for e in batch if e[5] == "FILL")
        losses = []
        scaled = 0.0
        active_sum = 0
        for step_i, e, o, i, denom, mode, uid, drop_seed in batch:
            row = rows[i]
            if i not in cache:
                source = dict(sources[uid])
                source.setdefault("split", "dev")
                example = example_for(tok, source, row, "illada")
                validate_canvas(example, 5, 2, noise_cfg)
                cache[i] = example
            example = cache[i]
            noisy = apply_dlm_noise_fixed(example, 5, row_rng(42, e, uid, "H", mode, 0), noise_cfg)
            audit = masks[(e, o)]
            require(audit["row_index"] == i and audit["uid"] == uid and audit["mode"] == mode, "HOLD_DATA", "mask join")
            require(noisy["n_active"] == audit["n_active"] and digest(example["truth"]) == audit["truth_sha256"], "HOLD_DATA", "mask")
            require(digest([int(x) for x in noisy["active"]]) == audit["active_sha256"], "HOLD_DATA", "active")
            before = None
            seed_exposure(drop_seed)
            before = rng_bytes_digest()
            holder["armed"], holder["input_ids"] = True, None
            loss, info = example_loss(model, example, "illada", noisy)
            require(holder["input_ids"] is not None and digest(holder["input_ids"]) == audit["fixed_ids_sha256"], "HOLD_PARITY", "input")
            require(info["finite"], "HOLD_TRAIN", "loss")
            weight = float(row["weight"])
            (loss * weight / denom).backward()
            value = float(loss.detach().float().item())
            after = rng_bytes_digest()
            losses.append(value)
            scaled += value * weight / denom
            active_sum += info["n_loss_positions"]
            exposures.append({
                "step": step, "e": e, "o": o, "i": i, "uid": uid, "mode": mode, "weight": weight, "denom": denom,
                "n_exec": len(batch), "n_fill": n_fill, "drop_seed": drop_seed, "rng_before": before, "rng_after": after,
                "serial": noisy["serial"], "current_slot": noisy["current_slot"], "forced_full": noisy["forced_full"],
                "n_active": noisy["n_active"], "truth_sha256": audit["truth_sha256"], "active_sha256": audit["active_sha256"],
                "input_sha256": digest(holder["input_ids"]), "expected_input_sha256": audit["expected_ids_sha256"],
                "loss": value, "scaled_loss": value * weight / denom, "finite": True, "arm": arm,
            })
            del loss
        grad = float(torch.nn.utils.clip_grad_norm_([p for _, p in params], 1.0).item())
        require(math.isfinite(grad) and grad > 0, "HOLD_TRAIN", "grad")
        lr = lr_at(step)
        for group in opt.param_groups:
            group["lr"] = lr
        before_sha = state_digest((n, p.data) for n, p in trainable(model))
        opt.step()
        opt.zero_grad(set_to_none=True)
        after_sha = state_digest((n, p.data) for n, p in trainable(model))
        if step == 174:
            require(before_sha == after_sha, "HOLD_TRAIN", "zero lr step changed weights")
        steps.append({"step": step, "n_exec": len(batch), "n_fill": n_fill, "denom": batch[0][4], "active": active_sum,
                      "loss_mean": sum(losses) / len(losses), "scaled_sum": scaled, "lr": lr, "grad_norm": grad,
                      "before": before_sha, "after": after_sha, "arm": arm})
        torch.save({"lora": {k: v.detach().cpu() for k, v in model.state_dict().items() if "lora_" in k},
                    "optim": opt.state_dict(), "step": step}, ckpt_dir / f"step{step}.pt")
    out_dir.mkdir(parents=True, exist_ok=True)
    write_json(out_dir / "init.json", {"arm": arm, "init_trainable_sha256": init_sha, "frozen_sha256": frozen, "model": info})
    write_jsonl(out_dir / "exposures.jsonl", exposures)
    write_jsonl(out_dir / "steps.jsonl", steps)
    adapter = ckpt_dir / "adapter"
    model.save_pretrained(adapter)
    from peft.utils import get_peft_model_state_dict
    peft_digest = state_digest(get_peft_model_state_dict(model).items())
    write_json(out_dir / "endpoint.json", {"arm": arm, "steps": end_step, "adapter": str(adapter),
                                           "trainable_sha256": state_digest((n, p.data) for n, p in trainable(model)),
                                           "peft_digest": peft_digest,
                                           "frozen_sha256": frozen_digest(model),
                                           "adapter_sha256": sha_file(adapter / "adapter_model.safetensors")})
    return {"arm": arm, "exposures": len(exposures), "steps": end_step - start_step + 1}
