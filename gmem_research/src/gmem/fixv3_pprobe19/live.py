"""Live twin prefixes stopped before the first slot-1 write difference."""

from __future__ import annotations

import struct

from gmem.fixv3_pprobe19.canonical import require

MASK, EOS = 5, 2
ORDER = ("J220", "T2", "J2", "T220")


def legal_row(row, banned):
    scores = row.detach().float().clone()
    for v in banned:
        if v != EOS and 0 <= v < scores.numel():
            scores[v] = float("-inf")
    return scores


def run_probe(ids, slots, p, t_star, stop_t, positions, aligned, choose, banned, digest):
    require(1 <= stop_t <= 64 and stop_t > t_star, "HOLD_PARITY", "stop round")
    x = {"J": list(ids), "T": list(ids)}
    pool = slots[0] + slots[1]
    slot1 = set(slots[1])
    trace = []
    forwards = 0
    edits = 0
    for t in range(1, stop_t + 1):
        picks = {}
        cached = {}
        pos = list(positions[t - 1])
        for arm in ("J", "T"):
            free = [q for q in pool if x[arm][q] == MASK]
            require(len(free) == 195 - 3 * t, "HOLD_PARITY", f"free t={t}")
            require(len(pos) == len(set(pos)) == 3 and set(pos) <= set(free), "HOLD_PARITY", f"positions t={t}")
            logits = aligned(list(x[arm]))
            forwards += 1
            require(logits.ndim == 2 and logits.shape[0] == len(x[arm]), "HOLD_PARITY", "logit shape")
            rank = []
            current = {}
            for q in free:
                ent, best = choose(logits[q], banned, EOS)
                rank.append([q, int(best), float(ent).hex()])
                current[q] = int(best)
            rank.sort(key=lambda a: (float.fromhex(a[2]), a[0]))
            proposed = [[q, current[q]] for q in pos]
            shadow = [[q, v] for q, v, _h in rank[:3]]
            ranks = [1 + sum(1 for item in rank if (float.fromhex(item[2]), item[0]) < (float.fromhex(next(h for qq, _v, h in rank if qq == q)), q)) for q in pos]
            row = {"branch_arm": arm, "t": t, "stage": "EVENT" if t == stop_t else "PREFIX", "forward_index": forwards,
                   "input_length": len(x[arm]), "x_sha256": digest(x[arm]), "free_before": len(free),
                   "fixed_positions": pos, "rank": rank, "chosen_ranks": ranks, "shadow_commits": shadow,
                   "check_ids": [current[q] for q in pos], "proposed_commits": proposed,
                   "applied_commits": [], "edits": [], "y_sha256": None, "z_sha256": None,
                   "eos_x": [next((i for i, q in enumerate(slots[k]) if x[arm][q] == EOS), None) for k in (0, 1)],
                   "eos_y": None, "eos_z": None, "finite": True}
            picks[arm] = proposed
            if t == stop_t:
                cached[arm] = {q: logits[q].detach().float().cpu().contiguous().clone() for q in pos if q in slot1}
            else:
                y = list(x[arm])
                for q, v in proposed:
                    y[q] = v
                z = list(y)
                if t == t_star:
                    require(x[arm][p] == MASK and [p, 220] in proposed, "HOLD_PARITY", f"natural 220 t={t}")
                    if arm == "T":
                        z[p] = 2
                        edits += 1
                        row["edits"] = [[p, 220, 2]]
                row["applied_commits"] = proposed
                row["y_sha256"] = digest(y)
                row["z_sha256"] = digest(z)
                row["eos_y"] = [next((i for i, q in enumerate(slots[k]) if y[q] == EOS), None) for k in (0, 1)]
                row["eos_z"] = [next((i for i, q in enumerate(slots[k]) if z[q] == EOS), None) for k in (0, 1)]
                x[arm] = z
            trace.append(row)
            del logits
        ids_j = {q: v for q, v in picks["J"]}
        ids_t = {q: v for q, v in picks["T"]}
        qset = [q for q in pos if q in slot1 and ids_j[q] != ids_t[q]]
        if t < stop_t:
            require(not qset, "HOLD_PARITY", f"early difference t={t}")
            continue
        require(qset and x["J"][p] == 220 and x["T"][p] == 2, "HOLD_PARITY", "event missing")
        require(all(x[h][q] == MASK for h in ("J", "T") for q in pos), "HOLD_PARITY", "event positions free")
        saved = {h: list(x[h]) for h in ("J", "T")}
        rows = {"J220": {q: cached["J"][q] for q in qset}, "T2": {q: cached["T"][q] for q in qset}}
        inputs = {"J220": list(saved["J"]), "T2": list(saved["T"])}
        for name, arm, new in (("J2", "J", 2), ("T220", "T", 220)):
            cf = list(saved[arm])
            require(cf[p] in (220, 2), "HOLD_PARITY", "p value")
            cf[p] = new
            require([i for i, (a, b) in enumerate(zip(saved[arm], cf)) if a != b] == [p], "HOLD_PARITY", "swap width")
            logits = aligned(cf)
            forwards += 1
            rows[name] = {q: logits[q].detach().float().cpu().contiguous().clone() for q in qset}
            inputs[name] = cf
            del logits
        require(x["J"] == saved["J"] and x["T"] == saved["T"], "HOLD_PARITY", "canvas mutated")
        vocab = int(rows["J220"][qset[0]].numel())
        blob = bytearray()
        for name in ORDER:
            for q in qset:
                vec = rows[name][q]
                require(int(vec.numel()) == vocab, "HOLD_PARITY", "vocab")
                blob.extend(struct.pack(f"<{vocab}f", *[float(v) for v in vec.tolist()]))
        targets = [[q, ids_j[q], ids_t[q]] for q in qset]
        return {"trace": trace, "targets": targets, "rows": bytes(blob), "vocab": vocab, "forwards": forwards,
                "edits": edits, "inputs": {k: digest(v) for k, v in inputs.items()},
                "x": {"J": digest(saved["J"]), "T": digest(saved["T"])}, "q": qset}
    raise RuntimeError("stop round not reached")
