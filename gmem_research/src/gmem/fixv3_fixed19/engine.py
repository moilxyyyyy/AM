"""Fixed-position decode. Each round forwards on the current canvas and writes the current legal argmax."""

from __future__ import annotations

from gmem.fixv3_fixed19.util import require

MASK, EOS = 5, 2


def first_eos(ids, positions):
    for i, q in enumerate(positions):
        if ids[q] == EOS:
            return i
    return None


def legal_argmax(row, banned):
    scores = row.detach().float().clone()
    for v in banned:
        if v != EOS and 0 <= v < scores.numel():
            scores[v] = float("-inf")
    return int(scores.argmax().item())


def decode_arm(ids, slots, arm, p, t_star, positions, aligned, choose, banned, digest):
    require(arm in ("Fixed-J0", "Fixed-T1"), "HOLD_IMPL", "arm")
    require(len(positions) == 64 and p == slots[0][95], "HOLD_IMPL", "schedule shape")
    x = list(ids)
    pool = slots[0] + slots[1]
    rounds = []
    forwards = 0
    edits_n = 0
    for t in range(1, 65):
        free = [q for q in pool if x[q] == MASK]
        chosen = list(positions[t - 1])
        require(len(free) == 195 - 3 * t, "HOLD_IMPL", f"free count t={t}")
        require(len(chosen) == len(set(chosen)) == 3 and set(chosen) <= set(free), "HOLD_IMPL", f"chosen not free t={t}")
        logits = aligned(list(x))
        forwards += 1
        require(logits.ndim == 2 and logits.shape[0] == len(x), "HOLD_IMPL", "logit shape")
        require(bool(logits[pool].float().isfinite().all().item()), "HOLD_IMPL", "non-finite logits")
        rank = [(*choose(logits[q]), q) for q in free]
        rank.sort(key=lambda a: (a[0], a[2]))
        check_ids = [legal_argmax(logits[q], banned) for q in chosen]
        current = {q: (v, i) for i, (_h, v, q) in enumerate(rank, 1)}
        shadow = [[q, v] for _h, v, q in rank[:3]]
        commits = [[q, current[q][0]] for q in chosen]
        require(check_ids == [v for _q, v in commits], "HOLD_IMPL", f"argmax mismatch t={t}")
        chosen_ranks = [current[q][1] for q in chosen]
        y = list(x)
        for q, v in commits:
            require(y[q] == MASK and (v == EOS or v not in banned), "HOLD_IMPL", "illegal commit")
            y[q] = v
        z, edits = list(y), []
        if t == t_star:
            require(x[p] == MASK and [p, 220] in commits, "HOLD_PARITY", "natural 220 missing")
            if arm == "Fixed-T1":
                z[p] = EOS
                edits = [[p, 220, 2]]
                edits_n += 1
        rounds.append({
            "t": t, "active": [0, 1], "left": 65 - t, "free_before": len(free), "k": 3, "forward_index": t, "finite": True,
            "x_sha256": digest(x), "y_sha256": digest(y), "z_sha256": digest(z),
            "eos_x": [first_eos(x, slots[0]), first_eos(x, slots[1])],
            "eos_y": [first_eos(y, slots[0]), first_eos(y, slots[1])],
            "eos_z": [first_eos(z, slots[0]), first_eos(z, slots[1])],
            "rank": [[q, v, float(h).hex()] for h, v, q in rank],
            "fixed_positions": chosen, "chosen_ranks": chosen_ranks, "shadow_commits": shadow,
            "commits": commits, "edits": edits, "check_ids": check_ids,
        })
        x = z
    require(all(x[q] != MASK for q in pool), "HOLD_IMPL", "residual MASK")
    require(all(x[i] == ids[i] for i in range(len(ids)) if i not in set(pool)), "HOLD_IMPL", "fixed region changed")
    require(edits_n == (1 if arm == "Fixed-T1" else 0) and forwards == 64, "HOLD_IMPL", "edit or forward count")
    require(sum(len(r["rank"]) for r in rounds) == 6240, "HOLD_IMPL", "rank count")
    return {"forwards": forwards, "input_positions": forwards * len(ids), "rounds": rounds, "final": x}
