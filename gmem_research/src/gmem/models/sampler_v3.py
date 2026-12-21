"""Joint and serial MASK schedules. Reference CPU implementation."""

from __future__ import annotations


def schedule(n, width, steps, mode):
    if n < 0 or width < 1 or steps < max(1, n):
        raise ValueError("invalid schedule arguments")
    if not n:
        return []
    if mode == "joint":
        return [(tuple(range(n)), min(steps, n * width))]
    if mode == "serial":
        return [((j,), min(width, steps // n + int(j < steps % n))) for j in range(n)]
    if mode == "serial_natural":
        return [((j,), min(width, steps)) for j in range(n)]
    raise ValueError(mode)


def run_infill(ids, slots, mask_id, steps, mode, aligned_logits, choose):
    if not slots:
        return ids[:], []
    if len({i for slot in slots for i in slot}) != sum(map(len, slots)):
        raise ValueError("slot positions overlap")
    if any(len(slot) != len(slots[0]) for slot in slots):
        raise ValueError("slot widths differ")
    if any(ids[i] != mask_id for slot in slots for i in slot):
        raise ValueError("slot is not fully masked")
    x, trace = ids[:], []
    for active, rounds in schedule(len(slots), len(slots[0]), steps, mode):
        for left in range(rounds, 0, -1):
            free = [i for j in active for i in slots[j] if x[i] == mask_id]
            if not free:
                break
            logits = aligned_logits(x)
            ranked = [(*choose(logits[i]), i) for i in free]
            ranked.sort(key=lambda a: (a[0], a[2]))
            k = (len(free) + left - 1) // left
            changed = []
            for entropy, token, i in ranked[:k]:
                if x[i] != mask_id or token == mask_id:
                    raise ValueError("illegal commit")
                x[i] = token
                changed.append(i)
            trace.append((active, changed))
    if any(x[i] == mask_id for slot in slots for i in slot):
        raise ValueError("mask remains after schedule")
    return x, trace
