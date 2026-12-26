"""DLM training noise with the single-branch MASK fix (task §3.1).

``apply_dlm_noise_fixed`` differs from
``gmem.experiment.h_explore_loss.apply_dlm_noise`` only in the last branch of
the commit loop: every participating position that is not masked now shows its
truth token. RNG call count and order are unchanged.
"""

from __future__ import annotations

import random


class CanvasError(ValueError):
    pass


def apply_dlm_noise_fixed(example: dict, mask_id: int, rng: random.Random, cfg: dict) -> dict:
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
        else:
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


def validate_canvas(example: dict, mask_id: int, eos_id: int, cfg: dict) -> None:
    """Outer checks on a DLM training canvas. Raises instead of asserting."""

    def need(condition: bool, message: str) -> None:
        if not condition:
            raise CanvasError(message)

    ids, truth, weights, writable, holes = (example[k] for k in ("ids", "truth", "weights", "writable", "holes"))
    n = len(ids)
    need(len(truth) == n and len(weights) == n and len(writable) == n, "canvas arrays differ in length")
    need(mask_id != eos_id, "MASK and EOS ids coincide")
    flat = [pos for hole in holes for pos in hole]
    need(all(hole for hole in holes), "empty hole")
    need(len(flat) == len(set(flat)), "holes overlap or repeat")
    need(all(0 <= pos < n for pos in flat), "hole position out of range")
    need(set(flat) == {i for i, flag in enumerate(writable) if flag}, "holes do not cover exactly the writable positions")
    need(len({len(hole) for hole in holes}) <= 1, "hole widths differ")
    for pos in range(n):
        if not writable[pos]:
            need(truth[pos] == ids[pos], f"fixed region truth differs from ids at {pos}")
            need(weights[pos] == 0.0, f"fixed region has a loss weight at {pos}")
    for hole in holes:
        need(hole == list(range(hole[0], hole[0] + len(hole))), "hole is not contiguous")
        need(all(ids[pos] == mask_id for pos in hole), "hole is not fully masked")
        need(all(truth[pos] != mask_id for pos in hole), "MASK token inside target")
        span = [truth[pos] for pos in hole]
        need(eos_id in span, "slot has no EOS")
        first = span.index(eos_id)
        need(all(token == eos_id for token in span[first:]), "non-EOS token after the first EOS")
        body, tail = first + 1, len(span) - first - 1
        expected_tail = min(cfg["tail_weight"], cfg["tail_cap"] * body / tail) if tail else None
        need(all(weights[pos] == 1.0 for pos in hole[:body]), "body or first EOS weight is not 1")
        need(all(weights[pos] == expected_tail for pos in hole[body:]), "tail weight differs from the registered formula")
