"""Joint decode loop shared by J0 and T1. T1 edits one committed token after the natural commit."""

from __future__ import annotations

from gmem.fixv3_tail19.util import require

MASK, EOS, STEPS, WIDTH = 5, 2, 64, 96


def first_eos(ids, positions):
    for i, p in enumerate(positions):
        if ids[p] == EOS:
            return i
    return None


def decode_arm(ids, slots, arm, p, t_star, aligned, choose, banned, digest, record=None):
    """Return the arm record. ``aligned(x)`` returns logits; ``choose(row)`` returns (entropy, token)."""
    require(arm in ("J0", "T1"), "HOLD_IMPL", "arm")
    require(p == slots[0][95], "HOLD_IMPL", "edit position is not slot 0 offset 95")
    x = list(ids)
    rounds = []
    forwards = 0
    positions_in = 0
    edits_total = 0
    for t in range(1, STEPS + 1):
        free = [q for s in slots for q in s if x[q] == MASK]
        require(len(free) == 192 - 3 * (t - 1), "HOLD_IMPL", f"free count at t={t}")
        logits = aligned(list(x))
        forwards += 1
        positions_in += len(x)
        require(getattr(logits, "ndim", 2) == 2 and logits.shape[0] == len(x), "HOLD_IMPL", "logit shape")
        slot_index = slots[0] + slots[1]
        finite = bool(logits[slot_index].float().isfinite().all().item()) if hasattr(logits[slot_index], "float") else True
        require(finite, "HOLD_IMPL", "non-finite logits")
        ranked_raw = [(*choose(logits[q]), q) for q in free]
        ranked_raw.sort(key=lambda a: (a[0], a[2]))
        del logits
        left = 65 - t
        k = (len(free) + left - 1) // left
        require(k == 3, "HOLD_IMPL", f"k={k} at t={t}")
        commits = [[q, v] for _h, v, q in ranked_raw[:k]]
        y = list(x)
        for q, v in commits:
            require(y[q] == MASK and (v == EOS or v not in banned), "HOLD_IMPL", "illegal commit")
            y[q] = v
        z, edits = list(y), []
        if t == t_star:
            require(x[p] == MASK and [p, 220] in commits, "HOLD_IMPL", "edit precondition")
            if arm == "T1":
                z[p] = EOS
                edits = [[p, 220, 2]]
                edits_total += 1
        row = {
            "t": t, "active": [0, 1], "left": left, "free_before": len(free), "k": k, "forward_index": t, "finite": finite,
            "x_sha256": digest(x), "y_sha256": digest(y), "z_sha256": digest(z),
            "eos_x": [first_eos(x, slots[0]), first_eos(x, slots[1])],
            "eos_y": [first_eos(y, slots[0]), first_eos(y, slots[1])],
            "eos_z": [first_eos(z, slots[0]), first_eos(z, slots[1])],
            "rank": [[q, v, float(h).hex()] for h, v, q in ranked_raw],
            "commits": commits, "edits": edits,
        }
        rounds.append(row)
        if record is not None:
            record(row, x, y, z)
        x = z
    pool = [q for s in slots for q in s]
    require(all(x[q] != MASK for q in pool), "HOLD_IMPL", "residual MASK")
    require(all(x[i] == ids[i] for i in range(len(ids)) if i not in set(pool)), "HOLD_IMPL", "fixed region changed")
    require(edits_total == (1 if arm == "T1" else 0), "HOLD_IMPL", "edit count")
    return {"forwards": forwards, "input_positions": positions_in, "rounds": rounds, "final": x, "edits": edits_total}
