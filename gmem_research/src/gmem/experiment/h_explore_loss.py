"""AR and DLM training losses for the H exploratory track."""

from __future__ import annotations

import hashlib
import random

import torch
import torch.nn.functional as F

from gmem.experiment.train_load_v3 import forward_hidden, selected_logits_from_hidden


def row_rng(seed: int, epoch: int, uid: str, view_id: str, mode: str, exposure: int) -> random.Random:
    digest = hashlib.sha256(f"{seed}|{epoch}|{uid}|{view_id}|{mode}|{exposure}".encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def apply_dlm_noise(example: dict, mask_id: int, rng: random.Random, cfg: dict) -> dict:
    ids = list(example["ids"])
    truth = example["truth"]
    holes = example["holes"]
    writable = example["writable"]
    serial_p = float(cfg.get("serial_p", 0.25))
    full_mask_p = float(cfg.get("full_mask_p", 0.25))
    mask_floor = float(cfg.get("mask_floor", 0.05))
    active_holes = list(range(len(holes)))
    serial = False
    current = None
    if example["mode"] == "FILL" and len(holes) > 1 and rng.random() < serial_p:
        serial = True
        current = rng.randrange(len(holes))
        active_holes = [current]
        for index, hole in enumerate(holes):
            if index < current:
                for pos in hole:
                    ids[pos] = truth[pos]
            elif index > current:
                for pos in hole:
                    ids[pos] = mask_id
    participating = [pos for index in active_holes for pos in holes[index]]
    forced_full = False
    if rng.random() < full_mask_p:
        masked = set(participating)
    else:
        t = mask_floor + (1.0 - mask_floor) * rng.random()
        masked = {pos for pos in participating if rng.random() < t}
    content_positions = [pos for pos in participating if example["weights"][pos] >= 1.0]
    if content_positions and not any(pos in masked for pos in content_positions):
        masked = set(participating)
        forced_full = True
    active = [False] * len(ids)
    for pos in participating:
        if pos in masked:
            ids[pos] = mask_id
            active[pos] = True
        elif serial and current is not None and pos in holes[current]:
            ids[pos] = truth[pos]
    if not any(active):
        raise RuntimeError("DLM mask produced no active loss position")
    return {
        "ids": ids,
        "active": active,
        "serial": serial,
        "current_slot": current,
        "forced_full": forced_full,
        "n_active": sum(active),
    }


def example_loss(model, example: dict, role: str, noisy: dict | None = None):
    device = next(model.parameters()).device
    ids = noisy["ids"] if noisy is not None else example["ids"]
    truth = example["truth"]
    weights = example["weights"]
    if role == "ar":
        active = list(example["writable"])
    else:
        if noisy is None:
            raise RuntimeError("DLM loss requires a noise mask")
        active = list(noisy["active"])
    tensor = torch.tensor(ids, dtype=torch.long, device=device).unsqueeze(0)
    _output, hidden, logits = forward_hidden(model, tensor, role)
    if hidden is None:
        if logits is None:
            raise RuntimeError("model returned neither hidden states nor logits")
        raw = logits[0]
        positions = [i for i, flag in enumerate(active) if flag and weights[i] > 0]
        src = positions if role == "illada" else [pos - 1 for pos in positions]
        selected = raw[src]
    else:
        positions = [i for i, flag in enumerate(active) if flag and weights[i] > 0]
        selected = selected_logits_from_hidden(model, hidden, positions, role)[0]
    if not positions or min(positions) < (0 if role == "illada" else 1):
        raise RuntimeError("loss positions are not aligned")
    target = torch.tensor([truth[pos] for pos in positions], dtype=torch.long, device=device)
    weight = torch.tensor([weights[pos] for pos in positions], dtype=torch.float32, device=device)
    ce = F.cross_entropy(selected.float(), target, reduction="none")
    loss = (ce * weight).sum() / weight.sum().clamp_min(1e-8)
    finite = bool(torch.isfinite(loss).item()) and bool(torch.isfinite(selected.float()).all().item())
    del selected, hidden, _output, logits
    return loss, {
        "finite": finite,
        "n_loss_positions": len(positions),
        "target_positions_in_loss": True,
        "loss_impl": "selected_lm_head",
    }
