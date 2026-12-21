"""Weighted masked cross-entropy for the Dream research recipe.

Tail positions inside a slot use weight 0.05, and their total weight is capped
at 20% of the content plus the first EOS. Prompt tokens and batch padding are
never in the loss mask. Weights are normalized per sample.
"""

from __future__ import annotations

import torch
import torch.nn.functional as F


def slot_loss_weights(
    content_len: int,
    width: int,
    tail_weight: float = 0.05,
    tail_cap: float = 0.2,
) -> torch.Tensor:
    if content_len < 1 or content_len > width:
        raise ValueError("content length must sit inside the slot")
    content = torch.ones(content_len)
    tail_len = width - content_len
    tail = torch.full((tail_len,), tail_weight)
    cap = tail_cap * float(content.sum())
    total = float(tail.sum()) if tail_len else 0.0
    if tail_len and total > cap:
        tail = tail * (cap / total)
    return torch.cat([content, tail])


def normalize_weights(weights: torch.Tensor, loss_mask: torch.Tensor) -> torch.Tensor:
    active = weights * loss_mask.to(dtype=weights.dtype)
    denom = active.sum(dim=-1, keepdim=True).clamp_min(1e-8)
    return active / denom


def masked_ce(
    logits: torch.Tensor,
    targets: torch.Tensor,
    loss_mask: torch.Tensor,
    weights: torch.Tensor,
) -> tuple[torch.Tensor, torch.Tensor]:
    """Return the sample-averaged loss and the per-position contribution.

    ``loss_mask`` must already be false on prompt tokens and batch padding.
    """
    log_probs = F.log_softmax(logits, dim=-1)
    gathered = log_probs.gather(-1, targets.unsqueeze(-1)).squeeze(-1)
    per_position = -gathered * normalize_weights(weights, loss_mask)
    return per_position.sum(dim=-1).mean(), per_position


def masked_ce_chunked(
    logits: torch.Tensor,
    targets: torch.Tensor,
    loss_mask: torch.Tensor,
    weights: torch.Tensor,
    chunk_size: int = 32,
) -> tuple[torch.Tensor, torch.Tensor]:
    """Same objective as ``masked_ce``, computed on valid positions in chunks."""
    if chunk_size < 1:
        raise ValueError("chunk_size must be positive")
    norm = normalize_weights(weights, loss_mask)
    per_position = torch.zeros(targets.shape, dtype=logits.dtype, device=logits.device)
    batch, length = targets.shape
    for start in range(0, length, chunk_size):
        end = min(length, start + chunk_size)
        chunk_mask = loss_mask[:, start:end]
        if not bool(chunk_mask.any()):
            continue
        chunk_logits = logits[:, start:end, :]
        chunk_targets = targets[:, start:end]
        log_probs = F.log_softmax(chunk_logits, dim=-1)
        gathered = log_probs.gather(-1, chunk_targets.unsqueeze(-1)).squeeze(-1)
        contrib = -gathered * norm[:, start:end]
        per_position[:, start:end] = torch.where(chunk_mask, contrib, per_position[:, start:end])
    return per_position.sum(dim=-1).mean(), per_position


def selected_position_ce(
    selected_logits: torch.Tensor,
    selected_targets: torch.Tensor,
    selected_weights: torch.Tensor,
) -> torch.Tensor:
    """Cross-entropy on already selected loss positions. Weights must be normalized."""
    log_probs = F.log_softmax(selected_logits, dim=-1)
    gathered = log_probs.gather(-1, selected_targets.unsqueeze(-1)).squeeze(-1)
    return (-gathered * selected_weights).sum(dim=-1).mean()
