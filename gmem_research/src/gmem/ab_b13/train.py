"""B0 short control and B1 training. One process trains one trajectory on one GPU."""

from __future__ import annotations

import gc
import hashlib
import math
import os
import random
import time
from pathlib import Path

import numpy as np
import torch

from gmem.ab.noise import apply_dlm_noise_fixed, validate_canvas
from gmem.ab.panel import digest, epoch_orders
from gmem.ab_b13 import canvases
from gmem.ab_b13.util import Hold, append_jsonl, now, read_json, read_jsonl, require, sha_file, write_json, write_jsonl
from gmem.experiment.h_explore_loss import apply_dlm_noise, example_loss, row_rng
from gmem.experiment.train_load_v3 import disable_cache, enable_checkpointing, enable_sdpa, forward_hidden, selected_logits_from_hidden, wrap_lora

ROLE_OF = {"BUG4": "illada", "FIX4": "illada", "FIX": "illada", "AR": "ar"}
NOISE_FN = {"BUG4": apply_dlm_noise, "FIX4": apply_dlm_noise_fixed, "FIX": apply_dlm_noise_fixed, "AR": None}
TOTAL_STEPS = 174
ACCUM = 16


def lr_at(step: int, base: float = 5e-5, total: int = TOTAL_STEPS, warmup: int = 9) -> float:
    if step <= warmup:
        return base * step / warmup
    return base * (1.0 + math.cos(math.pi * (step - warmup) / (total - warmup))) / 2.0


def step_schedule(n_rows: int) -> list[dict]:
    out = []
    step = 0
    for epoch, order in enumerate(epoch_orders(n_rows)):
        for cursor in range(0, len(order), ACCUM):
            step += 1
            out.append({"step": step, "epoch": epoch, "cursor": cursor, "rows": order[cursor : cursor + ACCUM]})
    return out


def seed_all(seed: int = 42) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def rng_state() -> dict:
    return {
        "py": random.getstate(), "np": np.random.get_state(), "torch": torch.get_rng_state(),
        "cuda": torch.cuda.get_rng_state() if torch.cuda.is_available() else None,
    }


def set_rng_state(state: dict) -> None:
    random.setstate(state["py"])
    np.random.set_state(state["np"])
    torch.set_rng_state(state["torch"])
    if state["cuda"] is not None:
        torch.cuda.set_rng_state(state["cuda"])


def rng_digest() -> str:
    h = hashlib.sha256()
    state = rng_state()
    h.update(repr(state["py"]).encode())
    h.update(state["np"][1].tobytes() + repr((state["np"][0], state["np"][2], state["np"][3])).encode())
    h.update(state["torch"].numpy().tobytes())
    if state["cuda"] is not None:
        h.update(state["cuda"].cpu().numpy().tobytes())
    return h.hexdigest()


def tensor_bytes(t: torch.Tensor) -> bytes:
    return t.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes() if t.dim() else t.detach().cpu().reshape(1).view(torch.uint8).numpy().tobytes()


def state_digest(named) -> str:
    h = hashlib.sha256()
    for name, tensor in sorted(named, key=lambda kv: kv[0]):
        h.update(name.encode())
        h.update(tensor_bytes(tensor))
    return h.hexdigest()


def trainable(model):
    return [(n, p) for n, p in model.named_parameters() if p.requires_grad]


def frozen_digest(model) -> str:
    return state_digest((n, p.data) for n, p in model.named_parameters() if not p.requires_grad)


def lora_state(model) -> dict:
    return {k: v.detach().cpu().clone() for k, v in model.state_dict().items() if "lora_" in k}


def load_lora_state(model, state: dict) -> None:
    own = {k for k in model.state_dict() if "lora_" in k}
    require(own == set(state), "HOLD_RESUME", "LoRA tensor names differ")
    model.load_state_dict(state, strict=False)


def capture_hook(holder: dict):
    def hook(module, args, kwargs):
        if holder.get("armed"):
            ids = kwargs.get("input_ids", args[0] if args else None)
            holder["input_ids"] = ids[0].detach().cpu().tolist()
            holder["armed"] = False

    return hook


class Exposures:
    """Builds canvases, applies the registered noise and checks every expectation."""

    def __init__(self, arm: str, rows, sources, tokenizer, mask_id, noise_cfg, expected):
        self.arm = arm
        self.role = ROLE_OF[arm]
        self.rows, self.sources, self.tok = rows, sources, tokenizer
        self.mask_id, self.noise_cfg, self.expected = mask_id, noise_cfg, expected
        self.eos = tokenizer.eos_token_id
        self.cache: dict = {}
        self.noise_calls = 0

    def example(self, index: int) -> dict:
        if index not in self.cache:
            row = self.rows[index]
            example = canvases.example_for(self.tok, self.sources[row["uid"]], row, self.role)
            if self.role == "illada":
                validate_canvas(example, self.mask_id, self.eos, self.noise_cfg)
            else:
                rebuilt = canvases.teacher_forced_ar(self.tok, self.sources[row["uid"]], row, self.eos)
                require(rebuilt == example["ids"], "HOLD_IMPL", "AR teacher forcing differs")
            self.cache[index] = example
        return self.cache[index]

    def prepare(self, epoch: int, order_in_epoch: int, index: int):
        row = self.rows[index]
        example = self.example(index)
        meta = {"expected_input_sha256": digest(example["ids"]), "noise_fn": None}
        noisy = None
        if self.role == "illada":
            fn = NOISE_FN[self.arm]
            noisy = fn(example, self.mask_id, row_rng(42, epoch, row["uid"], "H", row["mode"], 0), self.noise_cfg)
            self.noise_calls += 1
            expected = self.expected[(epoch, order_in_epoch)]
            require(expected["row_index"] == index and expected["uid"] == row["uid"] and expected["mode"] == row["mode"], "HOLD_IMPL", "mask audit join")
            for key in ("serial", "current_slot", "forced_full", "n_active"):
                require(noisy[key] == expected[key], "HOLD_IMPL", f"noise {key} differs from audit")
            require(digest(example["truth"]) == expected["truth_sha256"], "HOLD_IMPL", "truth differs")
            require(digest([int(x) for x in noisy["active"]]) == expected["active_sha256"], "HOLD_IMPL", "active differs")
            wanted = expected["old_ids_sha256"] if self.arm == "BUG4" else expected["fixed_ids_sha256"]
            if self.arm != "BUG4":
                require(expected["fixed_ids_sha256"] == expected["expected_ids_sha256"], "HOLD_IMPL", "audit record inconsistent")
            meta = {"expected_input_sha256": wanted, "noise_fn": f"{fn.__module__}.{fn.__qualname__}", "n_diff_from_old": expected["n_diff"]}
        return row, example, noisy, meta


def run_steps(model, optimizer, exposures: Exposures, plan: list[dict], holder: dict, train_cfg: dict, on_exposure, on_step, device_sync=None, epoch_tokens: dict | None = None) -> None:
    """The registered update loop: per-row backward of a_i*L_i/real_n, clip, lr, step."""
    params = [p for _n, p in trainable(model)]
    epoch_tokens = dict(epoch_tokens or {})
    for item in plan:
        step, epoch, cursor, batch = item["step"], item["epoch"], item["cursor"], item["rows"]
        started = time.perf_counter()
        optimizer.zero_grad(set_to_none=True)
        real_n = len(batch)
        step_rng = rng_digest()
        losses, weighted, by_mode = [], 0.0, {}
        input_digests, supervision = [], []
        for offset, index in enumerate(batch):
            row, example, noisy, meta = exposures.prepare(epoch, cursor + offset, index)
            holder["armed"], holder["input_ids"] = True, None
            loss, info = example_loss(model, example, exposures.role, noisy)
            require(holder["input_ids"] is not None, "HOLD_IMPL", "no forward captured")
            captured = digest(holder["input_ids"])
            match = captured == meta["expected_input_sha256"]
            require(match, "HOLD_IMPL", f"forward input differs from audit at epoch {epoch} row {index}")
            require(info["finite"], "HOLD_TRAIN", "non-finite loss")
            weight = float(row["weight"])
            (loss * weight / real_n).backward()
            value = float(loss.detach().float().item())
            losses.append(value)
            weighted += value * weight / real_n
            bucket = by_mode.setdefault(row["mode"], {"ce_sum": 0.0, "rows": 0, "tokens": 0})
            bucket["ce_sum"] += value
            bucket["rows"] += 1
            bucket["tokens"] += info["n_loss_positions"]
            epoch_tokens[epoch] = epoch_tokens.get(epoch, 0) + info["n_loss_positions"]
            active = [int(x) for x in (noisy["active"] if noisy else example["writable"])]
            record = {
                "epoch": epoch, "order_in_epoch": cursor + offset, "row_index": index, "uid": row["uid"], "mode": row["mode"],
                "step": step, "weight": weight, "real_n": real_n, "input_sha256": captured, "truth_sha256": digest(example["truth"]),
                "active_sha256": digest(active), "n_active": info["n_loss_positions"], "noise_fn": meta["noise_fn"], "finite": True,
                "loss": value, "expected_match": match, "n_diff_from_old": meta.get("n_diff_from_old"),
            }
            input_digests.append(captured)
            supervision.append([record["truth_sha256"], record["active_sha256"]])
            on_exposure(record)
            del loss
        grad_norm = float(torch.nn.utils.clip_grad_norm_(params, float(train_cfg["grad_clip"])).item())
        nonzero_grad = any(p.grad is not None and bool(p.grad.abs().sum().item() > 0) for p in params)
        require(math.isfinite(grad_norm), "HOLD_TRAIN", "non-finite gradient norm")
        lr = lr_at(step, float(train_cfg["lr"]))
        for group in optimizer.param_groups:
            group["lr"] = lr
        optimizer.step()
        optimizer.zero_grad(set_to_none=True)
        if device_sync:
            device_sync()
        on_step({
            "step": step, "epoch": epoch, "cursor": cursor, "next_cursor": cursor + real_n, "real_n": real_n, "lr": lr,
            "loss": sum(losses) / len(losses), "weighted_loss": weighted, "by_mode": by_mode, "grad_norm": grad_norm,
            "nonzero_grad": nonzero_grad, "finite": True, "epoch_tokens": epoch_tokens[epoch], "step_seconds": time.perf_counter() - started,
            "step_rng_sha256": step_rng, "inputs_sha256": digest(input_digests), "supervision_sha256": digest(supervision),
        })


def build_model(backend_cls, role: str, path: str, device: str, expect_dtypes: bool = True):
    """Load the base snapshot and attach a LoRA with the registered settings (historical order)."""
    backend = backend_cls(role, path, device).load()
    if role == "illada":
        head = backend.model.get_output_embeddings() if hasattr(backend.model, "get_output_embeddings") else None
        vocab = head.weight.shape[0] if head is not None else len(backend.tokenizer)
        require(backend.mask_id == 5 and backend.eos_id == 2 and vocab >= len(backend.tokenizer), "HOLD_ENV", "iLLaDA ids or vocabulary")
    disable_cache(backend.model)
    wrapped = wrap_lora(backend.model)
    disable_cache(wrapped)
    checkpointing = enable_checkpointing(wrapped)
    sdpa = enable_sdpa(wrapped)
    wrapped.train()
    params = trainable(wrapped)
    require(all("lora_" in n for n, _ in params), "HOLD_ENV", "non-LoRA parameter trainable")
    info = {
        "role": role, "lora_tensors": len(params), "trainable_parameters": sum(p.numel() for _, p in params),
        "lora_dtypes": sorted({str(p.dtype) for _, p in params}), "base_dtypes": sorted({str(p.dtype) for n, p in wrapped.named_parameters() if not p.requires_grad}),
        "checkpointing": checkpointing, "sdpa": sdpa,
    }
    if expect_dtypes:
        require(info["lora_dtypes"] == ["torch.float32"] and info["base_dtypes"] == ["torch.bfloat16"], "HOLD_ENV", f"dtypes {info['lora_dtypes']} {info['base_dtypes']}")
    require(checkpointing["enabled"], "HOLD_ENV", "gradient checkpointing not enabled")
    return backend, wrapped, info


def optimizer_for(model, train_cfg):
    return torch.optim.AdamW([p for _n, p in trainable(model)], lr=float(train_cfg["lr"]), betas=tuple(train_cfg["betas"]), eps=float(train_cfg["eps"]), weight_decay=float(train_cfg["weight_decay"]))


def release(*objects) -> None:
    del objects
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def atomic_torch_save(payload, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    torch.save(payload, tmp)
    with tmp.open("rb") as handle:
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def save_checkpoint(folder: Path, payload: dict, epoch_end: bool) -> str:
    latest, previous = folder / "latest.pt", folder / "previous.pt"
    if latest.is_file():
        os.replace(latest, previous)
    atomic_torch_save(payload, latest)
    if epoch_end:
        atomic_torch_save(payload, folder / f"epoch_{payload['epoch']}_step{payload['global_step']}.pt")
    record = {"file": latest.name, "sha256": sha_file(latest), "global_step": payload["global_step"]}
    write_json(folder / "latest.json", record)
    return record["sha256"]


def load_checkpoint(folder: Path, name: str = "latest") -> dict | None:
    """Only self-written checkpoints whose digest matches are loaded."""
    meta_path = folder / f"{name}.json"
    if not meta_path.is_file():
        return None
    meta = read_json(meta_path)
    path = folder / meta["file"]
    if not path.is_file() or sha_file(path) != meta["sha256"]:
        previous = folder / "previous.pt"
        raise Hold("HOLD_RESUME", f"checkpoint digest mismatch ({path.name}); previous copy exists={previous.is_file()}")
    return torch.load(path, map_location="cpu", weights_only=False)


def truncate_logs(folder: Path, completed_step: int, orphan_dir: Path) -> None:
    """Move records newer than the restored checkpoint aside; they are not effective."""
    for name in ("metrics.jsonl", "exposures.jsonl"):
        path = folder / name
        records = read_jsonl(path)
        keep = [r for r in records if r["step"] <= completed_step]
        extra = [r for r in records if r["step"] > completed_step]
        if extra:
            write_jsonl(orphan_dir / name, extra)
        if records:
            write_jsonl(path, keep)


def positions_per_slot(example: dict, masked: set | None = None) -> list[int]:
    out = []
    for hole in example["holes"]:
        values = [p for p in hole if masked is None or p in masked]
        out += canvases.pick_three(values)
    return out


def logits_at(model, ids: list[int], positions: list[int], role: str):
    """Full-forward logits and hidden-projected logits for the predicting positions."""
    device = next(model.parameters()).device
    tensor = torch.tensor(ids, dtype=torch.long, device=device).unsqueeze(0)
    output, hidden, logits = forward_hidden(model, tensor, role)
    src = positions if role == "illada" else [p - 1 for p in positions]
    full = logits[0, src].float().cpu()
    selected = selected_logits_from_hidden(model, hidden, positions, role)[0].float().cpu()
    return full, selected


def compare_logits(a, b, truth: list[int]) -> dict:
    target = torch.tensor(truth)
    ce_a = torch.nn.functional.cross_entropy(a, target, reduction="none").mean().item()
    ce_b = torch.nn.functional.cross_entropy(b, target, reduction="none").mean().item()
    return {
        "allclose": bool(torch.allclose(a, b, rtol=0.01, atol=0.05)), "max_abs": float((a - b).abs().max().item()),
        "argmax_equal": bool(torch.equal(a.argmax(-1), b.argmax(-1))), "ce_abs_diff": abs(ce_a - ce_b), "ce": ce_a,
    }


@torch.no_grad()
def probe_metrics(model, probes: list[dict], role: str = "illada") -> list[dict]:
    """CE/top1 on masked content+first EOS, tail reported separately. RNG and mode restored."""
    state, training = rng_state(), model.training
    model.eval()
    out = []
    for probe in probes:
        example = probe["example"]
        for name, item in probe["inputs"].items():
            positions = item["masked"]
            device = next(model.parameters()).device
            _o, hidden, _l = forward_hidden(model, torch.tensor(item["ids"], device=device).unsqueeze(0), role)
            logits = selected_logits_from_hidden(model, hidden, positions, role)[0].float()
            truth = torch.tensor([example["truth"][p] for p in positions], device=device)
            ce = torch.nn.functional.cross_entropy(logits, truth, reduction="none")
            hit = logits.argmax(-1) == truth
            row = {"uid": probe["uid"], "input": name, "input_sha256": item["input_sha256"], "labels_sha256": item["labels_sha256"]}
            for part, select in (("body", [i for i, p in enumerate(positions) if example["weights"][p] >= 1.0]), ("tail", [i for i, p in enumerate(positions) if example["weights"][p] < 1.0])):
                row[f"{part}_n"] = len(select)
                row[f"{part}_ce"] = float(ce[select].mean().item()) if select else None
                row[f"{part}_top1"] = float(hit[select].float().mean().item()) if select else None
            out.append(row)
    model.train(training)
    set_rng_state(state)
    return out


def load_train_inputs(ctx) -> tuple[list, dict]:
    rows = read_jsonl(ctx.data / "freeze" / "train.jsonl")
    sources = {s["uid"]: {**s, "split": "dev"} for s in read_jsonl(ctx.data / "freeze" / "fit_inputs.jsonl")}
    return rows, sources


def expected_masks(ctx) -> dict:
    return {(m["epoch"], m["order_in_epoch"]): m for m in read_jsonl(ctx.adata / "audit" / "masks.jsonl")}


def build_probes(ctx, tokenizer, rows, sources) -> list[dict]:
    uids = read_json(ctx.data / "probe" / "probes.json")["uids"]
    _eos, mask = canvases.special_ids(tokenizer, "illada")
    out = []
    for uid in uids:
        row = next(r for r in rows if r["uid"] == uid and r["mode"] == "FILL")
        example = canvases.example_for(tokenizer, sources[uid], row, "illada")
        out.append({"uid": uid, "example": example, "inputs": canvases.probe_inputs(example, mask)})
    return out


class ArmRun:
    """Logging, checkpointing and finalisation around run_steps for one arm directory."""

    def __init__(self, ctx, arm: str, folder: Path, meta: dict):
        self.ctx, self.arm, self.folder, self.meta = ctx, arm, folder, meta
        self.started = time.monotonic()
        folder.mkdir(parents=True, exist_ok=True)

    def wall(self) -> float:
        return self.meta.get("wall_before", 0.0) + time.monotonic() - self.started

    def on_exposure(self, record: dict) -> None:
        append_jsonl(self.folder / "exposures.jsonl", {"train_arm": self.arm, "attempt": self.meta["attempt_id"], **record})

    def step_writer(self, model, optimizer, checkpoint_steps):
        frozen_info = {}

        def on_step(record: dict) -> None:
            device = next(model.parameters()).device
            extra = {"train_arm": self.arm, "attempt": self.meta["attempt_id"], "session_id": self.meta.get("session_id"),
                     "device_uuid": self.meta.get("device_uuid"), "gpu_wall_seconds": round(self.wall(), 3), "at": now()}
            if device.type == "cuda":
                free, _total = torch.cuda.mem_get_info(device)
                extra.update({"peak_allocated_mb": torch.cuda.max_memory_allocated(device) / 2**20, "peak_reserved_mb": torch.cuda.max_memory_reserved(device) / 2**20, "free_mib": free / 2**20})
            extra["trainable_sha256"] = state_digest((n, p.data) for n, p in trainable(model))
            append_jsonl(self.folder / "metrics.jsonl", {**record, **extra})
            frozen_info["last"] = record
            step = record["step"]
            epoch_end = record["next_cursor"] >= self.meta["n_rows"]
            if step in checkpoint_steps or step % 10 == 0 or epoch_end:
                epoch = record["epoch"] + 1 if epoch_end else record["epoch"]
                save_checkpoint(self.folder / "ckpt", {
                    "arm": self.arm, "epoch": epoch, "next_cursor": 0 if epoch_end else record["next_cursor"], "global_step": step,
                    "epoch_tokens": record["epoch_tokens"], "adapter": lora_state(model), "optimizer": optimizer.state_dict(),
                    "rng": rng_state(), "code_lock_sha256": self.meta["code_lock_sha256"], "config_sha256": self.meta["config_sha256"],
                    "gpu_wall_seconds": extra["gpu_wall_seconds"], "device_uuid": self.meta.get("device_uuid"),
                }, epoch_end)
            print(f"{self.arm} step {step}/{TOTAL_STEPS} loss={record['loss']:.4f} lr={record['lr']:.3e} sec={record['step_seconds']:.1f}", flush=True)

        return on_step


def restore(model, optimizer, blob: dict, meta: dict) -> None:
    require(blob["code_lock_sha256"] == meta["code_lock_sha256"] and blob["config_sha256"] == meta["config_sha256"], "HOLD_RESUME", "checkpoint from different code or config")
    load_lora_state(model, blob["adapter"])
    optimizer.load_state_dict(blob["optimizer"])
    # RNG is restored last, after model and optimizer are rebuilt.
    state = blob["rng"]
    if state["cuda"] is not None and torch.cuda.is_available():
        state = {**state, "cuda": state["cuda"].cpu()}
    set_rng_state(state)


def run_b0(ctx, meta: dict, backend_cls) -> dict:
    """§8.2: BUG4 then FIX4 from one initialisation, on one physical GPU."""
    cfg, train_cfg = ctx.cfg, ctx.cfg["training"]
    rows, sources = load_train_inputs(ctx)
    plan = step_schedule(len(rows))[:4]
    expected = expected_masks(ctx)
    init_dir = ctx.data / "train" / "FIX4" / "init"
    path = str(ctx.model_dir("illada"))
    results = {}
    init = None
    for arm in ("BUG4", "FIX4"):
        folder = ctx.data / "train" / arm
        if (folder / "summary.json").is_file():
            results[arm] = read_json(folder / "summary.json")
            continue
        if arm == "FIX4" and init is None:
            init = load_checkpoint(init_dir, "init")
        if (folder / "metrics.jsonl").is_file() or (folder / "exposures.jsonl").is_file():
            # Interrupted short arm: discard uncommitted progress and restart from the saved initialisation.
            truncate_logs(folder, 0, ctx.data / "orphans" / "b0" / arm / meta["attempt_id"])
        seed_all(42)
        backend, model, info = build_model(backend_cls, "illada", path, cfg["device"])
        eos, mask = canvases.special_ids(backend.tokenizer, "illada")
        require(backend.eos_id == eos and backend.mask_id == mask, "HOLD_ENV", "special ids")
        optimizer = optimizer_for(model, train_cfg)
        probes = build_probes(ctx, backend.tokenizer, rows, sources)
        if init is None:
            init = {"adapter": lora_state(model), "optimizer": optimizer.state_dict(), "rng": rng_state()}
            atomic_torch_save(init, init_dir / "init.pt")
            write_json(init_dir / "init.json", {"file": "init.pt", "sha256": sha_file(init_dir / "init.pt")})
            results["probe_init"] = probe_metrics(model, probes)
            write_json(ctx.data / "train" / "FIX4" / "probe_init.json", results["probe_init"])
        load_lora_state(model, init["adapter"])
        optimizer.load_state_dict(init["optimizer"])
        set_rng_state(init["rng"])
        init_sha = state_digest((n, p.data) for n, p in trainable(model))
        frozen_before = frozen_digest(model)
        holder: dict = {}
        handle = model.register_forward_pre_hook(capture_hook(holder), with_kwargs=True)
        exposures = Exposures(arm, rows, sources, backend.tokenizer, mask, cfg["noise"], expected)
        run = ArmRun(ctx, arm, folder, {**meta, "n_rows": len(rows)})
        lora_before = lora_state(model)
        run_steps(model, optimizer, exposures, plan, holder, train_cfg, run.on_exposure, run.step_writer(model, optimizer, {4}), device_sync=_sync(cfg["device"]))
        handle.remove()
        frozen_after = frozen_digest(model)
        changed = sum(int(not torch.equal(lora_before[k], v)) for k, v in lora_state(model).items())
        metrics = read_jsonl(folder / "metrics.jsonl")
        summary = {
            "arm": arm, "init_trainable_sha256": init_sha, "steps": len(metrics), "exposures": len(read_jsonl(folder / "exposures.jsonl")),
            "noise_calls": exposures.noise_calls, "noise_fn": f"{NOISE_FN[arm].__module__}.{NOISE_FN[arm].__qualname__}",
            "noise_source_sha256": sha_file(NOISE_FN[arm].__code__.co_filename),
            "nonzero_grad_steps": sum(m["nonzero_grad"] for m in metrics), "lora_tensors_changed": changed,
            "frozen_sha256_before": frozen_before, "frozen_sha256_after": frozen_after, "model": info,
            "peak_allocated_mb": max(m.get("peak_allocated_mb", 0) for m in metrics),
            "device_uuid": meta.get("device_uuid"),
        }
        summary["probe"] = probe_metrics(model, probes)
        if arm == "FIX4":
            first = probes[0]
            item = first["inputs"]["partial"]
            positions = positions_per_slot(first["example"], set(item["masked"]))
            state = rng_state()
            model.eval()
            with torch.no_grad():
                full, selected = logits_at(model, item["ids"], positions, "illada")
            model.train()
            set_rng_state(state)
            summary["logit_check"] = {"uid": first["uid"], "positions": positions, **compare_logits(full, selected, [first["example"]["truth"][p] for p in positions])}
        write_json(folder / "summary.json", summary)
        results[arm] = summary
        del model, optimizer, backend
        release()
    return results


def _sync(device: str):
    def sync():
        if torch.cuda.is_available() and device.startswith("cuda"):
            torch.cuda.synchronize(device)

    return sync


def final_probe_canvas(ctx, role: str, tokenizer, rows, sources):
    """First fit probe: DLM full-mask canvas or AR teacher-forced canvas, three positions per slot."""
    uid = read_json(ctx.data / "probe" / "probes.json")["uids"][0]
    row = next(r for r in rows if r["uid"] == uid and r["mode"] == "FILL")
    example = canvases.example_for(tokenizer, sources[uid], row, role)
    if role == "illada":
        _eos, mask = canvases.special_ids(tokenizer, role)
        ids = canvases.probe_inputs(example, mask)["full"]["ids"]
    else:
        ids = example["ids"]
    positions = positions_per_slot(example)
    return uid, ids, positions, [example["truth"][p] for p in positions]


def ar_alignment_check(model, ids, positions, truth) -> dict:
    state, training = rng_state(), model.training
    model.eval()
    with torch.no_grad():
        full, selected = logits_at(model, ids, positions, "ar")
        shifted = logits_at(model, ids, [p + 1 for p in positions], "ar")[0]
    model.train(training)
    set_rng_state(state)
    result = compare_logits(full, selected, truth)
    result["ce_at_pos_minus_1"] = result["ce"]
    result["ce_at_pos_negative_control"] = float(torch.nn.functional.cross_entropy(shifted, torch.tensor(truth), reduction="none").mean().item())
    result["positions"] = positions
    return result


def run_arm(ctx, arm: str, meta: dict, backend_cls) -> dict:
    """§8.3: FIX continues FIX4 to step 174; AR starts fresh. Then save and reload-verify."""
    require(arm in ("FIX", "AR"), "HOLD_IMPL", arm)
    cfg, train_cfg = ctx.cfg, ctx.cfg["training"]
    role = ROLE_OF[arm]
    folder = ctx.data / "train" / arm
    rows, sources = load_train_inputs(ctx)
    plan = step_schedule(len(rows))
    expected = expected_masks(ctx) if role == "illada" else {}
    path = str(ctx.model_dir(role))

    seed_all(42)
    backend, model, info = build_model(backend_cls, role, path, cfg["device"])
    eos, mask = canvases.special_ids(backend.tokenizer, role)
    require(backend.eos_id == eos and backend.mask_id == mask, "HOLD_ENV", "special ids")
    optimizer = optimizer_for(model, train_cfg)
    frozen_before = frozen_digest(model)
    exposures = Exposures(arm, rows, sources, backend.tokenizer, mask, cfg["noise"], expected)

    blob = load_checkpoint(folder / "ckpt")
    resumed_from = None
    carried: dict = {}
    attempt_dir = ctx.data / "orphans" / "train" / arm / meta["attempt_id"]
    if blob is not None:
        truncate_logs(folder, blob["global_step"], attempt_dir)
        restore(model, optimizer, blob, meta)
        start_step = blob["global_step"]
        carried = {blob["epoch"]: blob["epoch_tokens"]} if blob["next_cursor"] else {}
        resumed_from = "own_checkpoint"
    elif arm == "FIX":
        truncate_logs(folder, 4, attempt_dir)
        fix4 = load_checkpoint(ctx.data / "train" / "FIX4" / "ckpt")
        require(fix4 is not None and fix4["global_step"] == 4 and fix4["next_cursor"] == 64 and fix4["epoch"] == 0, "HOLD_RESUME", "FIX4 checkpoint")
        restore(model, optimizer, fix4, meta)
        last = read_jsonl(ctx.data / "train" / "FIX4" / "metrics.jsonl")[-1]
        require(state_digest((n, p.data) for n, p in trainable(model)) == last["trainable_sha256"], "HOLD_RESUME", "restored LoRA differs from FIX4 step 4")
        start_step = 4
        resumed_from = "FIX4"
        carried = {0: fix4["epoch_tokens"]}
        prefix = ctx.data / "train" / "FIX4"
        if not (folder / "metrics.jsonl").is_file():
            write_jsonl(folder / "metrics.jsonl", read_jsonl(prefix / "metrics.jsonl"))
            write_jsonl(folder / "exposures.jsonl", read_jsonl(prefix / "exposures.jsonl"))
        write_json(folder / "fix4_prefix.json", {"metrics_sha256": sha_file(prefix / "metrics.jsonl"), "exposures_sha256": sha_file(prefix / "exposures.jsonl"), "steps": 4})
    else:
        truncate_logs(folder, 0, attempt_dir)
        start_step = 0

    holder: dict = {}
    handle = model.register_forward_pre_hook(capture_hook(holder), with_kwargs=True)
    if arm == "AR" and not (folder / "ar_alignment.json").is_file():
        uid, ids, positions, truth = final_probe_canvas(ctx, "ar", backend.tokenizer, rows, sources)
        check = ar_alignment_check(model, ids, positions, truth)
        require(check["allclose"] and check["ce_abs_diff"] <= 0.05 and check["ce_at_pos_minus_1"] < check["ce_at_pos_negative_control"], "HOLD_IMPL", f"AR alignment {check}")
        write_json(folder / "ar_alignment.json", {"uid": uid, **check})
    if start_step == 0:
        init = {"adapter": lora_state(model), "rng": rng_state()}
        atomic_torch_save(init, folder / "init" / "init.pt")
        write_json(folder / "init" / "init.json", {"file": "init.pt", "sha256": sha_file(folder / "init" / "init.pt"), "trainable_sha256": state_digest((n, p.data) for n, p in trainable(model))})

    run = ArmRun(ctx, arm, folder, {**meta, "n_rows": len(rows)})
    if start_step < TOTAL_STEPS:
        run_steps(model, optimizer, exposures, plan[start_step:], holder, train_cfg, run.on_exposure, run.step_writer(model, optimizer, {4, TOTAL_STEPS}), device_sync=_sync(cfg["device"]), epoch_tokens=carried)
    handle.remove()
    require(frozen_digest(model) == frozen_before, "HOLD_TRAIN", "base parameters changed")
    return finalize_arm(ctx, arm, folder, backend, model, rows, sources, info, meta, resumed_from, frozen_before, exposures, backend_cls, run)


def finalize_arm(ctx, arm, folder, backend, model, rows, sources, info, meta, resumed_from, frozen_sha, exposures, backend_cls, run) -> dict:
    from peft import PeftModel
    from peft.utils import get_peft_model_state_dict

    role = ROLE_OF[arm]
    tokenizer = backend.tokenizer
    adapter_dir = folder / "adapter"
    model.save_pretrained(adapter_dir)
    saved = {k: v.detach().cpu().clone() for k, v in get_peft_model_state_dict(model).items()}
    probes = build_probes(ctx, tokenizer, rows, sources) if role == "illada" else []
    uid, ids, positions, truth = final_probe_canvas(ctx, role, tokenizer, rows, sources)
    model.eval()
    endpoint_probe = probe_metrics(model, probes) if probes else []
    with torch.no_grad():
        trained_full, _ = logits_at(model, ids, positions, role)
    del model
    backend.model = None
    release()
    fresh = backend_cls(role, str(ctx.model_dir(role)), ctx.cfg["device"]).load()
    reloaded = PeftModel.from_pretrained(fresh.model, adapter_dir)
    reloaded.eval()
    loaded = get_peft_model_state_dict(reloaded)
    tensors_equal = set(loaded) == set(saved) and all(torch.equal(loaded[k].cpu(), saved[k]) for k in saved)
    with torch.no_grad():
        again_full, _ = logits_at(reloaded, ids, positions, role)
    reload_check = {"probe_uid": uid, "positions": positions, "lora_tensors_equal": tensors_equal, **compare_logits(trained_full, again_full, truth)}
    reload_ok = tensors_equal and reload_check["argmax_equal"] and reload_check["allclose"]

    metrics = read_jsonl(folder / "metrics.jsonl")
    logged = read_jsonl(folder / "exposures.jsonl")
    per_epoch = [sum(r["n_active"] for r in logged if r["epoch"] == e) for e in range(3)]
    expected_active = read_json(ctx.lock("methods"))["expected"]["active_per_epoch"][role]
    keys = {(r["epoch"], r["order_in_epoch"]) for r in logged}
    checks = {
        "steps_174": [m["step"] for m in metrics] == list(range(1, TOTAL_STEPS + 1)),
        "exposures_2778": len(logged) == 2778 == len(keys),
        "active_per_epoch": per_epoch == expected_active,
        "all_finite": all(m["finite"] for m in metrics) and all(r["finite"] for r in logged),
        "all_inputs_matched": all(r["expected_match"] for r in logged),
        "fixed_noise_calls_2778": (sum(r["noise_fn"] == "gmem.ab.noise.apply_dlm_noise_fixed" for r in logged) == (2778 if role == "illada" else 0)),
        "final_lr_zero": metrics[-1]["lr"] == 0.0,
        "reload": reload_ok,
    }
    files = {p.name: sha_file(p) for p in sorted(adapter_dir.iterdir()) if p.is_file()}
    tensors = {k: hashlib.sha256(tensor_bytes(v)).hexdigest() for k, v in sorted(saved.items())}
    provenance = {
        "run_id": meta["run_id"], "train_arm": arm, "role": role, "global_step": TOTAL_STEPS,
        "base_fingerprint_sha256": read_json(ctx.lock("parent"))["checks"][(ctx.aout / "env" / "model_fingerprints.json").relative_to(ctx.root).as_posix()]["observed_sha256"] if ctx.lock("parent").is_file() else None,
        "train_sha256": sha_file(ctx.data / "freeze" / "train.jsonl"), "order": "random.Random(42+epoch).shuffle",
        "source_lock_sha256": sha_file(ctx.lock("source")), "code_lock_sha256": meta["code_lock_sha256"], "config_sha256": meta["config_sha256"],
        "resumed_from": resumed_from, "init": read_json(folder / "init" / "init.json") if (folder / "init" / "init.json").is_file() else {"from": "FIX4 step 4 of B0"},
        "endpoint_tensor_sha256": tensors, "endpoint_tensors_digest": state_digest(saved.items()), "adapter_files": files,
    }
    write_json(folder / "provenance.json", provenance)
    summary = {
        "train_arm": arm, "status": "ADAPTER_OK" if all(checks.values()) else "HOLD_RELOAD" if not reload_ok else "HOLD_TRAIN",
        "checks": checks, "reload": reload_check, "model": info, "frozen_sha256": frozen_sha,
        "active_per_epoch": per_epoch, "epoch_mean_loss": [float(np.mean([r["loss"] for r in logged if r["epoch"] == e])) for e in range(3)],
        "endpoint_probe": endpoint_probe, "adapter_model_sha256": files.get("adapter_model.safetensors"),
        "peak_allocated_mb": max(m.get("peak_allocated_mb", 0) for m in metrics), "peak_reserved_mb": max(m.get("peak_reserved_mb", 0) for m in metrics),
        "train_gpu_wall_seconds": round(run.wall(), 3), "completed_at": now(),
    }
    write_json(folder / "summary.json", summary)
    require(summary["status"] == "ADAPTER_OK", summary["status"], f"{arm} endpoint checks {checks}")
    write_json(folder / "ADAPTER_OK.json", {"train_arm": arm, "run_id": meta["run_id"], "adapter_model_sha256": summary["adapter_model_sha256"], "summary_sha256": sha_file(folder / "summary.json"), "provenance_sha256": sha_file(folder / "provenance.json")})
    return summary


def verify_b0(ctx) -> dict:
    """CPU check of the B0 artifacts; writes TRAINABLE."""
    bug = read_json(ctx.data / "train" / "BUG4" / "summary.json")
    fix = read_json(ctx.data / "train" / "FIX4" / "summary.json")
    rows_bug, rows_fix = read_jsonl(ctx.data / "train" / "BUG4" / "exposures.jsonl"), read_jsonl(ctx.data / "train" / "FIX4" / "exposures.jsonl")
    m_bug, m_fix = read_jsonl(ctx.data / "train" / "BUG4" / "metrics.jsonl"), read_jsonl(ctx.data / "train" / "FIX4" / "metrics.jsonl")
    pairs = list(zip(rows_bug, rows_fix))
    same = ("epoch", "order_in_epoch", "row_index", "uid", "mode", "weight", "real_n", "truth_sha256", "active_sha256", "n_active")
    changed = sum(a["input_sha256"] != b["input_sha256"] for a, b in pairs)
    wanted_changed = read_json(ctx.lock("methods"))["expected"]["first64_changed"]
    ckpt = read_json(ctx.data / "train" / "FIX4" / "ckpt" / "latest.json")
    checks = {
        "eight_steps_finite": len(m_bug) == len(m_fix) == 4 and all(m["finite"] for m in m_bug + m_fix),
        "exposures_64_each": len(rows_bug) == len(rows_fix) == 64,
        "same_rows_targets_weights_active": all(all(a[k] == b[k] for k in same) for a, b in pairs),
        "same_lr_and_step_rng": [(m["lr"], m["step_rng_sha256"]) for m in m_bug] == [(m["lr"], m["step_rng_sha256"]) for m in m_fix],
        "same_initialisation": bug["init_trainable_sha256"] == fix["init_trainable_sha256"],
        "changed_inputs_42": changed == wanted_changed == sum(r["n_diff_from_old"] > 0 for r in rows_fix),
        "inputs_matched_audit": all(r["expected_match"] for r in rows_bug + rows_fix),
        "nonzero_grad_each_arm": bug["nonzero_grad_steps"] > 0 and fix["nonzero_grad_steps"] > 0,
        "parameters_updated_each_arm": bug["lora_tensors_changed"] > 0 and fix["lora_tensors_changed"] > 0,
        "base_frozen": bug["frozen_sha256_before"] == bug["frozen_sha256_after"] == fix["frozen_sha256_before"] == fix["frozen_sha256_after"],
        "noise_functions": bug["noise_fn"].endswith("h_explore_loss.apply_dlm_noise") and fix["noise_fn"].endswith("ab.noise.apply_dlm_noise_fixed"),
        "same_device": bug["device_uuid"] == fix["device_uuid"],
        "logit_check": fix["logit_check"]["allclose"] and fix["logit_check"]["ce_abs_diff"] <= 0.05,
        "fix4_checkpoint_restorable": sha_file(ctx.data / "train" / "FIX4" / "ckpt" / ckpt["file"]) == ckpt["sha256"] and ckpt["global_step"] == 4,
    }
    per_exposure = [
        {"epoch": a["epoch"], "order_in_epoch": a["order_in_epoch"], "row_index": a["row_index"], "mode": a["mode"], "bug_input_sha256": a["input_sha256"],
         "fix_input_sha256": b["input_sha256"], "changed": a["input_sha256"] != b["input_sha256"], "bug_matches_audit_old": a["expected_match"], "fix_matches_audit_fixed": b["expected_match"]}
        for a, b in pairs
    ]
    write_jsonl(ctx.out / "b0_forward_check.jsonl", per_exposure)
    result = {"status": "TRAINABLE" if all(checks.values()) else "HOLD_TRAIN", "checks": checks, "changed_exposures": changed, "at": now()}
    write_json(ctx.out / "b0.json", result)
    require(result["status"] == "TRAINABLE", "HOLD_TRAIN", f"B0 checks {checks}")
    return result


def verify_b1(ctx) -> dict:
    """Pair the two endpoints row by row and write the only endpoints lock."""
    require(read_json(ctx.out / "b0.json")["status"] == "TRAINABLE", "HOLD_TRAIN", "B0 not passed")
    logs, ok = {}, {}
    for arm in ("FIX", "AR"):
        folder = ctx.data / "train" / arm
        require((folder / "ADAPTER_OK.json").is_file(), "HOLD_RELOAD", f"{arm} endpoint missing")
        marker = read_json(folder / "ADAPTER_OK.json")
        require(sha_file(folder / "summary.json") == marker["summary_sha256"] and sha_file(folder / "provenance.json") == marker["provenance_sha256"], "HOLD_DRIFT", arm)
        require(sha_file(folder / "adapter" / "adapter_model.safetensors") == marker["adapter_model_sha256"], "HOLD_DRIFT", f"{arm} adapter")
        logs[arm] = sorted(read_jsonl(folder / "exposures.jsonl"), key=lambda r: (r["epoch"], r["order_in_epoch"], r["row_index"]))
        ok[arm] = marker
    a, b = logs["FIX"], logs["AR"]
    rows = read_jsonl(ctx.data / "freeze" / "train.jsonl")
    fields = ("epoch", "order_in_epoch", "row_index", "uid", "mode", "weight", "step", "real_n")
    expected = read_json(ctx.lock("methods"))["expected"]["active_per_epoch"]
    checks = {
        "same_length_2778": len(a) == len(b) == 2778,
        "row_by_row_identical_schedule": all(all(x[k] == y[k] for k in fields) for x, y in zip(a, b)),
        "weights_from_table": all(x["weight"] == rows[x["row_index"]]["weight"] and x["uid"] == rows[x["row_index"]]["uid"] for x in a + b),
        "fix_supervision_counts": [sum(x["n_active"] for x in a if x["epoch"] == e) for e in range(3)] == expected["illada"],
        "ar_supervision_counts": [sum(x["n_active"] for x in b if x["epoch"] == e) for e in range(3)] == expected["ar"],
        "ar_no_noise_fn": all(x["noise_fn"] is None for x in b),
        "fix_prefix_unchanged": read_jsonl(ctx.data / "train" / "FIX" / "exposures.jsonl")[:64] == read_jsonl(ctx.data / "train" / "FIX4" / "exposures.jsonl"),
    }
    require(all(checks.values()), "HOLD_PARITY", f"B1 pairing {checks}")
    lock = {
        "run_id": read_json(ctx.out / "run.json")["run_id"], "checks": checks,
        "endpoints": {
            "FIX": {"role": "illada", "adapter_dir": (ctx.data / "train" / "FIX" / "adapter").relative_to(ctx.root).as_posix(), "adapter_model_sha256": ok["FIX"]["adapter_model_sha256"], "tensors_digest": read_json(ctx.data / "train" / "FIX" / "provenance.json")["endpoint_tensors_digest"]},
            "AR": {"role": "ar", "adapter_dir": (ctx.data / "train" / "AR" / "adapter").relative_to(ctx.root).as_posix(), "adapter_model_sha256": ok["AR"]["adapter_model_sha256"], "tensors_digest": read_json(ctx.data / "train" / "AR" / "provenance.json")["endpoint_tensors_digest"]},
        },
    }
    path = ctx.lock("endpoints")
    if path.is_file():
        require(read_json(path) == lock, "HOLD_DRIFT", "endpoints lock already exists with different content")
    else:
        write_json(path, lock)
    return lock
