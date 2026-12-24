"""Exploratory LoRA training. Checkpoints stay isolated from the formal track."""

from __future__ import annotations

import json
import math
import os
import random
import time
from pathlib import Path

import torch

from gmem.experiment.h_explore import (
    ARMS,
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
from gmem.experiment.train_load_v3 import disable_cache, enable_checkpointing, enable_sdpa, wrap_lora
from gmem.manifests import write_json
from gmem.models.adapters import Backend

ARM_BY_PAIR = {
    ("ar", "value_only"): "ar_v1",
    ("illada", "value_only"): "illada_v1",
    ("ar", "value_label_time_scope"): "ar_v3",
    ("illada", "value_label_time_scope"): "illada_v3",
}


def _read_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def _lr(step: int, total: int, base: float, warmup: int) -> float:
    if step <= warmup:
        return base * step / max(1, warmup)
    progress = (step - warmup) / max(1, total - warmup)
    return base * 0.5 * (1.0 + math.cos(math.pi * progress))


def _require_tmux(config: dict) -> None:
    if config.get("runtime", {}).get("tmux_required_for_train") and not os.environ.get("TMUX"):
        raise ExploreError("exploratory training must run inside tmux")


def _swanlab_start(config: dict, run_dir: Path, arm: str, n_rows: int, updates: int, resume: bool):
    """Online SwanLab logging. Only desensitized scalars leave the machine."""
    import swanlab

    log_dir = run_dir / "swanlab"
    log_dir.mkdir(parents=True, exist_ok=True)
    run = swanlab.init(
        project="AM",
        name=f"h-explore-{arm}-seed42",
        group="h-explore-s-assumed-v1",
        tags=["EXPLORATORY_ONLY", "H_ONLY", "S_ASSUMED", arm],
        description=BANNER,
        public=True,
        mode="online",
        log_dir=str(log_dir),
        config={
            "banner": BANNER,
            "protocol": PROTOCOL,
            "track_status": "EXPLORATORY_ONLY",
            "arm": arm,
            "seed": 42,
            "epochs": int(config["training"]["epochs"]),
            "lr": float(config["training"]["lr"]),
            "micro_batch_size": int(config["training"]["micro_batch_size"]),
            "grad_accum": int(config["training"]["grad_accum_single"]),
            "n_rows": n_rows,
            "updates": updates,
            "context_cap": int(config["context_cap"]),
            "lora_r": int(config["training"]["lora_r"]),
            "resume": bool(resume),
            "S_cert": "NOT_REVIEWED",
            "S_assumed": "YES_EXPLORATORY_ONLY",
            "formal": False,
        },
    )
    url = f"https://swanlab.cn/@moilxyyyyy/AM/runs/{getattr(run, 'id', '')}"
    write_json(run_dir / "train" / arm / "swanlab.json", {"project": "AM", "arm": arm, "url": url, "banner": BANNER})
    print(json.dumps({"swanlab_url": url, "arm": arm, "banner": BANNER}), flush=True)
    return swanlab


def _swanlab_log(swanlab, payload: dict, step: int) -> None:
    if swanlab is None:
        return
    swanlab.log(payload, step=step)


def run_train(config: dict, run_dir: Path, model: str, schema: str, seed: int, resume: bool) -> dict:
    assert_exploratory_config(config)
    assert_run_isolated(run_dir.name, run_dir)
    arm = ARM_BY_PAIR.get((model, schema))
    if arm is None:
        return {"status": "BLOCKED", "reason": "arm is not registered", "banner": BANNER}
    freeze_path = run_dir / "locks" / "H_common.json"
    if not freeze_path.is_file() or json.loads(freeze_path.read_text(encoding="utf-8")).get("status") != "FROZEN":
        return {"status": "BLOCKED", "reason": "H_common is not frozen", "banner": BANNER}
    try:
        _require_tmux(config)
    except ExploreError as exc:
        payload = {"status": "BLOCKED", "reason": str(exc), "banner": BANNER, "arm": arm}
        write_json(run_dir / "train" / arm / "status.json", payload)
        return payload
    if seed != 42:
        return {"status": "BLOCKED", "reason": "exploratory track locks seed=42", "banner": BANNER}

    private = require_private_root(config, run_dir.name, create=False)
    rows = _read_jsonl(private / "freeze" / f"rows_{schema}.jsonl")
    if not rows:
        return {"status": "BLOCKED", "reason": "frozen training rows are empty", "banner": BANNER}
    sources, _gold, _meta = load_fit_t2(config)
    by_uid = {row["uid"]: row for row in sources}

    train_cfg = config["training"]
    epochs = int(train_cfg["epochs"])
    accum = int(train_cfg["grad_accum_single"])
    base_lr = float(train_cfg["lr"])
    updates = epochs * math.ceil(len(rows) / accum)
    warmup = max(1, math.ceil(float(train_cfg["warmup_ratio"]) * updates))
    gpus = list(config.get("runtime", {}).get("gpus") or [0, 1])
    device = f"cuda:{gpus[0] if model == 'ar' else gpus[min(1, len(gpus) - 1)]}"
    out = run_dir / "train" / arm
    out.mkdir(parents=True, exist_ok=True)
    lock_path = out / "run.lock"
    if lock_path.is_file():
        try:
            held = int(lock_path.read_text(encoding="utf-8").strip() or "0")
        except ValueError:
            held = 0
        if held and Path(f"/proc/{held}").exists():
            return {"status": "BLOCKED", "reason": f"{arm} is already running as pid {held}", "banner": BANNER, "arm": arm}
    lock_path.write_text(str(os.getpid()), encoding="utf-8")
    adapter_dir = out / "adapter"
    log_path = out / "metrics.jsonl"
    status = {
        "banner": BANNER,
        "protocol": PROTOCOL,
        "arm": arm,
        "status": "RUNNING",
        "n_rows": len(rows),
        "epochs": epochs,
        "seed": seed,
        "formal": False,
    }
    write_json(out / "status.json", status)
    metrics_handle = None

    backend = Backend(model, config["paths"]["qwen" if model == "ar" else "illada"], device).load()
    disable_cache(backend.model)
    wrapped = wrap_lora(backend.model)
    disable_cache(wrapped)
    enable_checkpointing(wrapped)
    enable_sdpa(wrapped)
    wrapped.train()
    optimizer = torch.optim.AdamW(
        [param for param in wrapped.parameters() if param.requires_grad],
        lr=base_lr,
        betas=tuple(train_cfg["betas"]),
        eps=float(train_cfg["eps"]),
        weight_decay=float(train_cfg["weight_decay"]),
    )
    start_epoch = 0
    start_cursor = 0
    global_step = 0
    ckpt_path = out / "checkpoint.pt"
    if resume and ckpt_path.is_file():
        blob = torch.load(ckpt_path, map_location="cpu", weights_only=False)
        wrapped.load_state_dict(blob["adapter"], strict=False)
        optimizer.load_state_dict(blob["optimizer"])
        start_epoch = int(blob["epoch"])
        start_cursor = int(blob["cursor"])
        global_step = int(blob["global_step"])
        random.setstate(blob["py_rng"])
        torch.set_rng_state(blob["torch_rng"])
        if blob.get("cuda_rng") is not None and torch.cuda.is_available():
            torch.cuda.set_rng_state_all(blob["cuda_rng"])

    torch.cuda.reset_peak_memory_stats(device)
    started = time.perf_counter()
    gpu_seconds = 0.0
    failed = None
    metrics_handle = log_path.open("a", encoding="utf-8")
    swanlab = None
    try:
        swanlab = _swanlab_start(config, run_dir, arm, len(rows), updates, resume)
        for epoch in range(start_epoch, epochs):
            order = list(range(len(rows)))
            random.Random(seed + epoch).shuffle(order)
            cursor = start_cursor if epoch == start_epoch else 0
            optimizer.zero_grad(set_to_none=True)
            accum_loss = 0.0
            accum_count = 0
            epoch_loss = 0.0
            epoch_tokens = 0
            while cursor < len(order):
                batch_ids = order[cursor : cursor + accum]
                real_n = len(batch_ids)
                step_started = time.perf_counter()
                for index in batch_ids:
                    row = rows[index]
                    source = by_uid[row["uid"]]
                    example = build_example(
                        backend.tokenizer, source, row, model, backend.eos_id, backend.mask_id
                    )
                    if example["token_count"] > int(config["context_cap"]):
                        raise ExploreError("silent overflow during training")
                    noisy = None
                    if model != "ar":
                        rng = row_rng(seed, epoch, row["uid"], "H", row["mode"], 0)
                        noisy = apply_dlm_noise(example, backend.mask_id, rng, train_cfg)
                    loss, meta = example_loss(wrapped, example, model, noisy)
                    if not meta["finite"]:
                        raise ExploreError("non-finite training loss")
                    weight = float(row["weight"])
                    scaled = loss * weight / real_n
                    scaled.backward()
                    accum_loss += float(loss.detach().float().item())
                    accum_count += 1
                    epoch_loss += float(loss.detach().float().item())
                    epoch_tokens += meta["n_loss_positions"]
                    del loss, scaled
                grad_norm = float(
                    torch.nn.utils.clip_grad_norm_(
                        [param for param in wrapped.parameters() if param.requires_grad],
                        float(train_cfg["grad_clip"]),
                    ).item()
                )
                global_step += 1
                lr = _lr(global_step, updates, base_lr, warmup)
                for group in optimizer.param_groups:
                    group["lr"] = lr
                optimizer.step()
                optimizer.zero_grad(set_to_none=True)
                torch.cuda.synchronize(device)
                step_seconds = time.perf_counter() - step_started
                gpu_seconds += step_seconds
                mean_loss = accum_loss / max(1, accum_count)
                peak_allocated_mb = torch.cuda.max_memory_allocated(device) / 1024 / 1024
                peak_reserved_mb = torch.cuda.max_memory_reserved(device) / 1024 / 1024
                record = {
                    "banner": BANNER,
                    "arm": arm,
                    "epoch": epoch,
                    "cursor": cursor,
                    "global_step": global_step,
                    "lr": lr,
                    "loss": mean_loss,
                    "grad_norm": grad_norm,
                    "real_n": real_n,
                    "gpu_seconds": gpu_seconds,
                    "step_seconds": step_seconds,
                    "peak_allocated_mb": peak_allocated_mb,
                    "peak_reserved_mb": peak_reserved_mb,
                    "effective_tokens": epoch_tokens,
                }
                metrics_handle.write(json.dumps(record) + "\n")
                metrics_handle.flush()
                _swanlab_log(
                    swanlab,
                    {
                        "train/loss": mean_loss,
                        "train/lr": lr,
                        "train/grad_norm": grad_norm,
                        "train/epoch": epoch,
                        "train/progress": (cursor + real_n) / max(1, len(rows)),
                        "train/real_n": real_n,
                        "train/step_seconds": step_seconds,
                        "train/gpu_seconds": gpu_seconds,
                        "train/samples_per_sec": real_n / max(step_seconds, 1e-6),
                        "train/effective_tokens": epoch_tokens,
                        "gpu/peak_allocated_mb": peak_allocated_mb,
                        "gpu/peak_reserved_mb": peak_reserved_mb,
                    },
                    global_step,
                )
                cursor += real_n
                torch.save(
                    {
                        "adapter": {k: v.detach().cpu() for k, v in wrapped.state_dict().items() if "lora_" in k},
                        "optimizer": optimizer.state_dict(),
                        "epoch": epoch,
                        "cursor": cursor,
                        "global_step": global_step,
                        "py_rng": random.getstate(),
                        "torch_rng": torch.get_rng_state(),
                        "cuda_rng": torch.cuda.get_rng_state_all() if torch.cuda.is_available() else None,
                    },
                    ckpt_path,
                )
            start_cursor = 0
            epoch_mean = epoch_loss / max(1, len(rows))
            write_json(
                out / f"epoch_{epoch}.json",
                {
                    "banner": BANNER,
                    "arm": arm,
                    "epoch": epoch,
                    "mean_loss": epoch_mean,
                    "effective_tokens": epoch_tokens,
                    "gpu_seconds": gpu_seconds,
                },
            )
            _swanlab_log(
                swanlab,
                {
                    "epoch/mean_loss": epoch_mean,
                    "epoch/effective_tokens": epoch_tokens,
                    "epoch/gpu_seconds": gpu_seconds,
                },
                global_step,
            )
        wrapped.save_pretrained(adapter_dir)
        reload = _verify_reload(config, model, device, adapter_dir, backend, wrapped, sources, rows[0])
        result = {
            "banner": BANNER,
            "protocol": PROTOCOL,
            "arm": arm,
            "status": "PASS" if reload.get("reload_ok") else "BLOCKED",
            "n_rows": len(rows),
            "updates": global_step,
            "gpu_seconds": gpu_seconds,
            "wall_seconds": time.perf_counter() - started,
            "peak_allocated_mb": torch.cuda.max_memory_allocated(device) / 1024 / 1024,
            "reload": reload,
            "adapter_dir": str(adapter_dir),
            "formal": False,
            "S_assumed": "YES_EXPLORATORY_ONLY",
            "S_cert": "NOT_REVIEWED",
        }
        write_json(out / "status.json", result)
        _swanlab_log(
            swanlab,
            {
                "final/reload_ok": int(bool(reload.get("reload_ok"))),
                "final/reload_max_abs": float(reload.get("reload_max_abs") or 0.0),
                "final/gpu_seconds": gpu_seconds,
                "final/peak_allocated_mb": result["peak_allocated_mb"],
            },
            global_step,
        )
        if swanlab is not None:
            swanlab.finish(state="success" if result["status"] == "PASS" else "crashed")
        return result
    except Exception as exc:
        failed = repr(exc)
        payload = {
            "banner": BANNER,
            "protocol": PROTOCOL,
            "arm": arm,
            "status": "BLOCKED",
            "reason": failed,
            "formal": False,
        }
        write_json(out / "status.json", payload)
        if swanlab is not None:
            swanlab.finish(state="crashed", error=failed)
        return payload
    finally:
        if metrics_handle is not None:
            metrics_handle.close()
        if lock_path.is_file() and lock_path.read_text(encoding="utf-8").strip() == str(os.getpid()):
            lock_path.unlink()


def _verify_reload(config, model, device, adapter_dir, backend, wrapped, sources, row) -> dict:
    from peft import PeftModel

    source = next(item for item in sources if item["uid"] == row["uid"])
    example = build_example(backend.tokenizer, source, row, model, backend.eos_id, backend.mask_id)
    ids = example["ids"][: min(64, example["token_count"])]
    wrapped.eval()
    tensor = torch.tensor(ids, dtype=torch.long, device=device).unsqueeze(0)
    with torch.no_grad():
        output = wrapped(input_ids=tensor, use_cache=False)
        trained = (output.logits if hasattr(output, "logits") else output[0]).detach().float().cpu()
    del wrapped, output
    backend.model = None
    torch.cuda.empty_cache()
    fresh = Backend(model, config["paths"]["qwen" if model == "ar" else "illada"], device).load()
    peft_model = PeftModel.from_pretrained(fresh.model, adapter_dir)
    peft_model.eval()
    with torch.no_grad():
        again = peft_model(input_ids=tensor, use_cache=False)
        reloaded = (again.logits if hasattr(again, "logits") else again[0]).detach().float().cpu()
    max_abs = float((trained - reloaded).abs().max().item())
    mismatch = int(trained.argmax(-1).ne(reloaded.argmax(-1)).sum().item())
    return {"reload_max_abs": max_abs, "reload_token_mismatch": mismatch, "reload_ok": max_abs <= 1e-4 and mismatch == 0}
