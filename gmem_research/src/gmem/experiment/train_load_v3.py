"""Real LoRA training-load helpers for 8K technical probes. Not formal training."""

from __future__ import annotations

import hashlib
import time
from pathlib import Path

import torch

from gmem.models.collator_v3 import fill_targets
from gmem.models.objective import masked_ce, masked_ce_chunked, normalize_weights, selected_position_ce
from gmem.state.wire import dumps

TARGETS = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]
LORA_R = 16
LORA_ALPHA = 32
LORA_DROPOUT = 0.05
CHUNK_SIZE = 32


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def model_fingerprint(model_dir: Path, role: str) -> dict:
    root = Path(model_dir)
    names = ["config.json", "tokenizer_config.json"]
    if role == "illada":
        names.append("modeling_illada.py")
    files = {}
    for name in names:
        path = root / name
        if path.is_file():
            files[name] = file_sha256(path)
    weight_files = sorted(root.glob("*.safetensors")) + sorted(root.glob("pytorch_model*.bin"))
    files["weight_files"] = {path.name: file_sha256(path) for path in weight_files[:8]}
    return files


def tokenizer_sha(tokenizer) -> str:
    payload = {
        "name_or_path": getattr(tokenizer, "name_or_path", None),
        "vocab_size": getattr(tokenizer, "vocab_size", None),
        "eos_token_id": getattr(tokenizer, "eos_token_id", None),
        "pad_token_id": getattr(tokenizer, "pad_token_id", None),
        "mask_token_id": getattr(tokenizer, "mask_token_id", None),
    }
    return hashlib.sha256(dumps(payload).encode("utf-8")).hexdigest()


def freeze_base(model) -> None:
    for parameter in model.parameters():
        parameter.requires_grad = False


def wrap_lora(model):
    from peft import LoraConfig, get_peft_model

    freeze_base(model)
    config = LoraConfig(
        r=LORA_R,
        lora_alpha=LORA_ALPHA,
        lora_dropout=LORA_DROPOUT,
        target_modules=TARGETS,
        bias="none",
        use_rslora=False,
    )
    wrapped = get_peft_model(model, config)
    for name, parameter in wrapped.named_parameters():
        if "lora_" not in name and parameter.requires_grad:
            raise RuntimeError(f"base parameter unexpectedly trainable: {name}")
        leaf = name.split(".")[-1]
        if leaf in {"embed_tokens", "lm_head"} and parameter.requires_grad:
            raise RuntimeError(f"{leaf} must stay frozen")
    return wrapped


def enable_checkpointing(model) -> dict:
    enabled = False
    reason = None
    try:
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        enabled = True
    except TypeError:
        try:
            model.gradient_checkpointing_enable()
            enabled = True
            reason = "enabled_without_kwargs"
        except Exception as exc:
            reason = repr(exc)
    except Exception as exc:
        reason = repr(exc)
    if enabled and hasattr(model, "enable_input_require_grads"):
        model.enable_input_require_grads()
    actual = bool(getattr(model, "is_gradient_checkpointing", False) or getattr(model, "gradient_checkpointing", False))
    if enabled and not actual:
        # PEFT wraps the base model; inspect the inner module as well.
        inner = getattr(model, "get_base_model", lambda: None)()
        actual = bool(inner is not None and (getattr(inner, "is_gradient_checkpointing", False) or getattr(inner, "gradient_checkpointing", False)))
    return {"requested": True, "enabled": bool(enabled and actual), "reason": reason, "use_reentrant": False}


def disable_cache(model) -> bool:
    config = getattr(model, "config", None)
    if config is not None and hasattr(config, "use_cache"):
        config.use_cache = False
    inner = getattr(model, "get_base_model", lambda: None)()
    if inner is not None and getattr(inner, "config", None) is not None and hasattr(inner.config, "use_cache"):
        inner.config.use_cache = False
    return True


def enable_sdpa(model) -> dict:
    applied = False
    reason = None
    targets = [model]
    inner = getattr(model, "get_base_model", lambda: None)()
    if inner is not None:
        targets.append(inner)
    for item in targets:
        config = getattr(item, "config", None)
        if config is None:
            continue
        try:
            if hasattr(item, "set_attn_implementation"):
                item.set_attn_implementation("sdpa")
                applied = True
            elif hasattr(config, "_attn_implementation"):
                config._attn_implementation = "sdpa"
                applied = True
        except Exception as exc:
            reason = repr(exc)
    current = None
    config = getattr(inner or model, "config", None)
    if config is not None:
        current = getattr(config, "_attn_implementation", None)
    return {"requested": True, "applied": applied or current == "sdpa", "implementation": current, "reason": reason}


def dtype_report(model) -> dict:
    dtypes = {}
    for parameter in model.parameters():
        key = str(parameter.dtype)
        dtypes[key] = dtypes.get(key, 0) + 1
        if len(dtypes) > 6:
            break
    bf16 = any(parameter.dtype == torch.bfloat16 for parameter in model.parameters())
    fp32_base = any(parameter.dtype == torch.float32 and parameter.requires_grad is False for parameter in model.parameters())
    return {"bf16": bf16, "fp32_present": fp32_base, "counts": dtypes}


def prediction_index(position: int, role: str) -> int:
    if role == "illada":
        return position
    if position < 1:
        raise ValueError("AR/Dream position 0 has no p-1 predictor")
    return position - 1


def build_supervision(ids: list[int], slots: list[list[int]], eos_id: int, width: int = 96) -> dict:
    """Deterministic synthetic targets for technical gradient checks. Not gold."""
    targets = list(ids)
    weights = [0.0] * len(ids)
    loss_mask = [False] * len(ids)
    for slot in slots:
        content = [((index * 17) + 11) % 50 + 20 for index in range(min(4, width - 1))]
        filled, slot_weights = fill_targets(content, eos_id, width)
        if len(slot) != width:
            raise RuntimeError("slot width mismatch")
        for offset, position in enumerate(slot):
            targets[position] = filled[offset]
            weights[position] = slot_weights[offset]
            loss_mask[position] = True
    return {
        "targets": targets,
        "weights": weights,
        "loss_mask": loss_mask,
        "technical_only": True,
        "gold_used": False,
    }


def _lm_head(model):
    if hasattr(model, "get_output_embeddings"):
        head = model.get_output_embeddings()
        if head is not None:
            return head
    if hasattr(model, "lm_head"):
        return model.lm_head
    inner = getattr(model, "get_base_model", lambda: None)()
    if inner is not None:
        return _lm_head(inner)
    raise RuntimeError("lm_head is unavailable")


def forward_hidden(model, input_ids: torch.Tensor, role: str):
    kwargs = {"input_ids": input_ids, "output_hidden_states": True, "use_cache": False}
    if role == "dream":
        kwargs = {"input_ids": input_ids, "attention_mask": None, "output_hidden_states": True}
    output = model(**kwargs)
    hidden = None
    if getattr(output, "hidden_states", None):
        hidden = output.hidden_states[-1]
    elif hasattr(output, "last_hidden_state"):
        hidden = output.last_hidden_state
    logits = output.logits if hasattr(output, "logits") else None
    return output, hidden, logits


def aligned_logits_from_raw(raw: torch.Tensor, role: str) -> torch.Tensor:
    if role == "illada":
        return raw
    aligned = torch.empty_like(raw)
    aligned[:, 0] = raw[:, 0]
    aligned[:, 1:] = raw[:, :-1]
    return aligned


def selected_logits_from_hidden(model, hidden: torch.Tensor, positions: list[int], role: str) -> torch.Tensor:
    index = [prediction_index(pos, role) for pos in positions]
    chosen = hidden[:, index, :]
    return _lm_head(model)(chosen)


def training_loss(
    model,
    ids: list[int],
    supervision: dict,
    role: str,
    *,
    chunked: bool,
    selected_lm_head: bool,
    chunk_size: int = CHUNK_SIZE,
):
    device = next(model.parameters()).device
    tensor = torch.tensor(ids, dtype=torch.long, device=device).unsqueeze(0)
    targets = torch.tensor(supervision["targets"], dtype=torch.long, device=device).unsqueeze(0)
    weights = torch.tensor(supervision["weights"], dtype=torch.float32, device=device).unsqueeze(0)
    loss_mask = torch.tensor(supervision["loss_mask"], dtype=torch.bool, device=device).unsqueeze(0)
    output, hidden, logits = forward_hidden(model, tensor, role)
    if selected_lm_head:
        if hidden is None:
            raise RuntimeError("hidden states are required for selected lm_head")
        positions = [i for i, flag in enumerate(supervision["loss_mask"]) if flag]
        selected = selected_logits_from_hidden(model, hidden, positions, role)
        norm = normalize_weights(weights, loss_mask)
        selected_weights = torch.stack([norm[0, pos] for pos in positions]).unsqueeze(0)
        selected_targets = torch.stack([targets[0, pos] for pos in positions]).unsqueeze(0)
        loss = selected_position_ce(selected.float(), selected_targets, selected_weights)
        finite_logits = bool(torch.isfinite(selected.float()).all().item())
        del selected, hidden, output
        return loss, {"finite_logits": finite_logits, "loss_impl": "selected_lm_head", "chunk_size": None}
    if logits is None:
        raise RuntimeError("model did not return logits")
    aligned = aligned_logits_from_raw(logits, role)
    if chunked:
        loss, _ = masked_ce_chunked(aligned.float(), targets, loss_mask, weights, chunk_size=chunk_size)
        impl = "chunked_ce"
    else:
        loss, _ = masked_ce(aligned.float(), targets, loss_mask, weights)
        impl = "full_ce"
    finite_logits = bool(torch.isfinite(aligned.float()).all().item())
    del aligned, logits, hidden, output
    return loss, {"finite_logits": finite_logits, "loss_impl": impl, "chunk_size": chunk_size if chunked else None}


def grad_stats(model) -> dict:
    finite = True
    nonzero = False
    by_module = {name: {"finite": True, "nonzero": False, "abs_sum": 0.0, "count": 0} for name in TARGETS}
    lora_a = {"finite": True, "nonzero": False, "abs_sum": 0.0}
    lora_b = {"finite": True, "nonzero": False, "abs_sum": 0.0}
    for name, parameter in model.named_parameters():
        if not parameter.requires_grad:
            continue
        if parameter.grad is None:
            finite = False
            continue
        grad = parameter.grad.detach()
        ok = bool(torch.isfinite(grad).all().item())
        abs_sum = float(grad.abs().sum().item()) if ok else float("nan")
        finite = finite and ok
        nonzero = nonzero or (ok and abs_sum > 0)
        leaf = next((item for item in TARGETS if f".{item}." in f".{name}." or name.endswith(item)), None)
        if leaf:
            bucket = by_module[leaf]
            bucket["count"] += 1
            bucket["finite"] = bucket["finite"] and ok
            bucket["nonzero"] = bucket["nonzero"] or (ok and abs_sum > 0)
            bucket["abs_sum"] += 0.0 if not ok else abs_sum
        if "lora_A" in name:
            lora_a["finite"] = lora_a["finite"] and ok
            lora_a["nonzero"] = lora_a["nonzero"] or (ok and abs_sum > 0)
            lora_a["abs_sum"] += 0.0 if not ok else abs_sum
        if "lora_B" in name:
            lora_b["finite"] = lora_b["finite"] and ok
            lora_b["nonzero"] = lora_b["nonzero"] or (ok and abs_sum > 0)
            lora_b["abs_sum"] += 0.0 if not ok else abs_sum
    return {
        "finite": finite,
        "nonzero": nonzero,
        "by_module": by_module,
        "lora_A": lora_a,
        "lora_B": lora_b,
    }


def cuda_peaks(device) -> dict:
    return {
        "peak_allocated_mb": torch.cuda.max_memory_allocated(device) / 1024 / 1024,
        "peak_reserved_mb": torch.cuda.max_memory_reserved(device) / 1024 / 1024,
    }


def run_training_step(model, ids, supervision, role, *, chunked, selected_lm_head, backward: bool) -> dict:
    device = next(model.parameters()).device
    torch.cuda.reset_peak_memory_stats(device)
    torch.cuda.synchronize(device)
    started = time.perf_counter()
    oom = False
    loss_value = None
    finite_loss = False
    finite_logits = False
    grads = None
    forwards = 0
    backwards = 0
    meta = {}
    try:
        model.train()
        loss, meta = training_loss(
            model,
            ids,
            supervision,
            role,
            chunked=chunked,
            selected_lm_head=selected_lm_head,
        )
        forwards = 1
        finite_logits = bool(meta.get("finite_logits"))
        loss_value = float(loss.detach().float().item())
        finite_loss = bool(torch.isfinite(loss).item())
        if backward:
            loss.backward()
            backwards = 1
            grads = grad_stats(model)
            model.zero_grad(set_to_none=True)
        del loss
    except torch.cuda.OutOfMemoryError:
        oom = True
        torch.cuda.empty_cache()
        model.zero_grad(set_to_none=True)
    torch.cuda.synchronize(device)
    peaks = cuda_peaks(device)
    return {
        "seconds": time.perf_counter() - started,
        "forwards": forwards,
        "backwards": backwards,
        "oom": oom,
        "loss": loss_value,
        "loss_finite": finite_loss,
        "finite_logits": finite_logits,
        "grads": grads,
        **peaks,
        **meta,
    }
