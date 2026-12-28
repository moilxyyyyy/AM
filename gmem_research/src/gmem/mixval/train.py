"""Train one MIX arm from the base snapshot."""

from __future__ import annotations

import json
import math
import random
from pathlib import Path


def seed_exposure(seed: int):
    import numpy as np
    import torch
    random.seed(seed)
    np.random.seed(seed % (2**32))
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def rng_parts():
    import hashlib
    import numpy as np
    import torch
    cpu = hashlib.sha256(torch.get_rng_state().numpy().tobytes()).hexdigest()
    cuda = hashlib.sha256(torch.cuda.get_rng_state().cpu().numpy().tobytes()).hexdigest()
    py = hashlib.sha256(repr(random.getstate()).encode()).hexdigest()
    np_state = hashlib.sha256(np.random.get_state()[1].tobytes()).hexdigest()
    return {"python": py, "numpy": np_state, "cpu": cpu, "cuda": cuda}


def train_arm(root: Path, arm: str, plan, start: int, end: int, out_dir: Path, ckpt: Path):
    import torch
    from transformers import AutoTokenizer
    from gmem.ab.noise import apply_dlm_noise_fixed, validate_canvas
    from gmem.ab.panel import digest
    from gmem.ab_b13.canvases import example_for
    from gmem.ab_b13.train import build_model, capture_hook, frozen_digest, lr_at, optimizer_for, seed_all, state_digest, trainable
    from gmem.experiment.h_explore_loss import example_loss, row_rng
    from gmem.mixval.canvas import fill_example
    from gmem.models.adapters import Backend
    from peft.utils import get_peft_model_state_dict

    rows = {}
    sources = {}
    for line in (root / f".local_runs/fixv3_mix_value_only_01/proj/{arm}.jsonl").read_text().splitlines():
        obj = json.loads(line)
        rows[obj["i"]] = obj["row"]
        sources[obj["row"]["uid"]] = obj["source"]
    tok = AutoTokenizer.from_pretrained(str(root / "models/iLLaDA-8B-Instruct"), trust_remote_code=True, local_files_only=True)
    noise = {"serial_p": 0.25, "full_mask_p": 0.25, "mask_floor": 0.05, "tail_weight": 0.05, "tail_cap": 0.20}
    seed_all(42)
    backend, model, info = build_model(Backend, "illada", str(root / "models/iLLaDA-8B-Instruct"), "cuda:0")
    params = trainable(model)
    if len(params) != 448 or sum(p.numel() for _, p in params) != 41943040:
        raise RuntimeError("HOLD_ENV lora")
    init_sha = state_digest((n, p.data) for n, p in params)
    frozen = frozen_digest(model)
    if init_sha != "90472fd29fee8fc7cb888a2eae58518392ab93f7758373330c2876116b3a5148":
        raise RuntimeError("HOLD_PARITY init")
    if frozen != "33e7280578502c68a15486ccb6eb54ad1ba3aa5c4fa852f4816d7f5b3dbd6f58":
        raise RuntimeError("HOLD_PARITY frozen")
    opt = optimizer_for(model, {"lr": 5e-5, "betas": [0.9, 0.999], "eps": 1e-8, "weight_decay": 0.01})
    holder = {}
    model.register_forward_pre_hook(capture_hook(holder), with_kwargs=True)
    ckpt.mkdir(parents=True, exist_ok=True)
    if start > 1:
        payload = torch.load(ckpt / f"step{start-1}.pt", map_location="cuda:0", weights_only=False)
        model.load_state_dict(payload["lora"], strict=False)
        opt.load_state_dict(payload["optim"])
    cache = {}
    exposures, steps = [], []
    grouped = {}
    for entry in plan:
        grouped.setdefault(entry[0], []).append(entry)
    for step in range(start, end + 1):
        opt.zero_grad(set_to_none=True)
        batch = grouped[step]
        losses, scaled, active_sum = [], 0.0, 0
        for _s, e, o, i, denom, mode, uid, drop_seed in batch:
            row = rows[i]
            if i not in cache:
                source = dict(sources[uid])
                source.setdefault("split", "dev")
                if mode == "FILL":
                    example = fill_example(tok, source, row, arm)
                else:
                    example = example_for(tok, source, row, "illada")
                validate_canvas(example, 5, 2, noise)
                cache[i] = example
            example = cache[i]
            noisy = apply_dlm_noise_fixed(example, 5, row_rng(42, e, uid, "H", mode, 0), noise)
            seed_exposure(drop_seed)
            before = rng_parts()
            holder["armed"], holder["input_ids"] = True, None
            loss, info = example_loss(model, example, "illada", noisy)
            if holder["input_ids"] is None or digest(holder["input_ids"]) != digest(noisy["ids"]):
                raise RuntimeError("HOLD_PARITY input")
            if not info["finite"]:
                raise RuntimeError("HOLD_TRAIN loss")
            weight = float(row["weight"])
            (loss * weight / denom).backward()
            value = float(loss.detach().float().item())
            losses.append(value)
            scaled += value * weight / denom
            active_sum += int(info["n_loss_positions"])
            exposures.append({
                "arm": arm, "step": step, "e": e, "o": o, "i": i, "uid": uid, "mode": mode,
                "weight": weight, "denom": denom, "drop_seed": drop_seed, "rng_before": before,
                "rng_after": rng_parts(), "serial": noisy["serial"], "current_slot": noisy["current_slot"],
                "forced_full": noisy["forced_full"], "n_active": noisy["n_active"],
                "input_sha256": digest(holder["input_ids"]), "truth_sha256": digest(example["truth"]),
                "active_sha256": digest([int(x) for x in noisy["active"]]),
                "loss": value, "scaled_loss": value * weight / denom, "finite": True,
                "n_loss_positions": int(info["n_loss_positions"]),
            })
            del loss
        grad = float(torch.nn.utils.clip_grad_norm_([p for _, p in params], 1.0).item())
        if not math.isfinite(grad) or grad <= 0:
            raise RuntimeError("HOLD_TRAIN grad")
        lr = lr_at(step)
        for group in opt.param_groups:
            group["lr"] = lr
        before_sha = state_digest((n, p.data) for n, p in trainable(model))
        opt.step()
        opt.zero_grad(set_to_none=True)
        after_sha = state_digest((n, p.data) for n, p in trainable(model))
        if step < 174 and before_sha == after_sha:
            raise RuntimeError("HOLD_TRAIN unchanged")
        if step == 174 and before_sha != after_sha:
            raise RuntimeError("HOLD_TRAIN last step")
        steps.append({"arm": arm, "step": step, "n_exec": len(batch), "active": active_sum, "lr": lr,
                      "grad_norm": grad, "before": before_sha, "after": after_sha,
                      "loss_mean": sum(losses) / len(losses), "scaled_sum": scaled})
        torch.save({"lora": {k: v.detach().cpu() for k, v in model.state_dict().items() if "lora_" in k},
                    "optim": opt.state_dict(), "step": step}, ckpt / f"step{step}.pt")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "init.json").write_text(json.dumps({"arm": arm, "init_trainable_sha256": init_sha, "frozen_sha256": frozen, "model": info}, sort_keys=True) + "\n")
    (out_dir / "exposures.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in exposures))
    (out_dir / "steps.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in steps))
    adapter = ckpt / "adapter"
    model.save_pretrained(adapter)
    peft = state_digest(get_peft_model_state_dict(model).items())
    (out_dir / "endpoint.json").write_text(json.dumps({
        "arm": arm, "steps": end, "peft_digest": peft,
        "trainable_sha256": state_digest((n, p.data) for n, p in trainable(model)),
        "frozen_sha256": frozen_digest(model),
        "adapter_sha256": __import__("hashlib").sha256((adapter / "adapter_model.safetensors").read_bytes()).hexdigest(),
    }, sort_keys=True) + "\n")
    return {"arm": arm, "exposures": len(exposures), "end": end}
