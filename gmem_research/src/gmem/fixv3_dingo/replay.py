"""Independent CPU replay of the recorded rounds. It never calls the generation loop."""

from __future__ import annotations

import math

from gmem.fixv3_dingo.util import csha, require

MASK, EOS = 5, 2


def replay_request(ids, slots, raw: dict, rounds: list, store, banned: set, digest) -> dict:
    n = len(slots)
    pool = sorted(p for s in slots for p in s)
    require(len(rounds) == 64 and [r["t"] for r in rounds] == list(range(1, 65)), "HOLD_REPLAY", "round count")
    require(raw["trace_sha256"] == csha(rounds), "HOLD_REPLAY", "trace digest")
    x = list(ids)
    edits_total = 0
    for r in rounds:
        t = r["t"]
        free = [p for p in pool if x[p] == MASK]
        require(r["x_sha256"] == digest(x) and r["left"] == 65 - t and r["free_before"] == len(free) and r["active"] == list(range(n)), "HOLD_REPLAY", f"state before round {t}")
        require(r["forward_indices"] == [2 * t - 1, 2 * t] and r["finite_1"] is True and r["finite_2"] is True, "HOLD_REPLAY", f"forward indices {t}")
        rank = r["rank"]
        require(sorted(p for p, _tok, _h in rank) == sorted(free), "HOLD_REPLAY", f"rank coverage {t}")
        keyed = []
        for p, token, h in rank:
            e = float.fromhex(h)
            require(math.isfinite(e) and e >= 0, "HOLD_REPLAY", f"entropy {t}")
            require(token != MASK and (token == EOS or token not in banned) and 0 <= token, "HOLD_REPLAY", f"candidate {t}")
            keyed.append((e, p))
        require(keyed == sorted(keyed), "HOLD_REPLAY", f"rank order {t}")
        k = (len(free) + (65 - t) - 1) // (65 - t)
        require(r["k"] == k and r["commits"] == [[p, tok] for p, tok, _h in rank[:k]], "HOLD_REPLAY", f"commits {t}")
        y = list(x)
        for p, tok in r["commits"]:
            require(y[p] == MASK, "HOLD_REPLAY", f"commit on filled position {t}")
            y[p] = tok
        require(r["y_sha256"] == digest(y), "HOLD_REPLAY", f"y digest {t}")
        z = list(y)
        positions = [e[0] for e in r["edits"]]
        require(positions == sorted(set(positions)), "HOLD_REPLAY", f"edit order {t}")
        for p, old, new in r["edits"]:
            require(p in set(pool) and y[p] == old and old != new and new != MASK, "HOLD_REPLAY", f"edit {t}")
            z[p] = new
        require([p for p in pool if y[p] == MASK] == [p for p in pool if z[p] == MASK], "HOLD_REPLAY", f"mask set {t}")
        require(r["z_sha256"] == digest(z), "HOLD_REPLAY", f"z digest {t}")
        require(all(z[i] == ids[i] for i in range(len(ids)) if i not in set(pool)), "HOLD_REPLAY", f"fixed region {t}")
        for key, state in (("eos_x", x), ("eos_y", y), ("eos_z", z)):
            require(r[key] == [([state[p] for p in s].index(EOS) if EOS in [state[p] for p in s] else None) for s in slots], "HOLD_REPLAY", f"{key} {t}")
        require(len(r["end_states"]) == n, "HOLD_REPLAY", f"end states {t}")
        for s, end in zip(slots, r["end_states"]):
            path = [z[p] for p in s]
            reach = store.reachable_states(path, store.initial_state)
            require(end in reach and end in store.final_states, "HOLD_REPLAY", f"end state unreachable {t}")
        edits_total += len(r["edits"])
        x = z
    require(all(x[p] != MASK for p in pool), "HOLD_REPLAY", "residual MASK")
    require(raw["final_canvas_sha256"] == digest(x), "HOLD_REPLAY", "final canvas digest")
    require([s["token_ids"] for s in raw["slots"]] == [[x[p] for p in s] for s in slots], "HOLD_REPLAY", "final slot tokens")
    for s in slots:
        path = [x[p] for p in s]
        require(MASK not in path and not store.reachable_states(path, store.initial_state).isdisjoint(store.final_states), "HOLD_REPLAY", "final path not accepting")
    require(raw["forwards"] == 128 and raw["reveal_forwards"] == 64 and raw["project_forwards"] == 64 and raw["decode_calls"] == 64 * n, "HOLD_REPLAY", "forward counts")
    require(raw["input_positions"] == 128 * len(ids), "HOLD_REPLAY", "input positions")
    return {"rounds": 64, "edits": edits_total, "first_commits": rounds[0]["commits"]}


def first_round_parity(dgo_rounds_first: list, j_rows: list) -> dict:
    """DGO first-round commits (before projection) must equal J's first trace step."""
    diffs, total = [], 0
    for rounds, j in zip(dgo_rounds_first, j_rows):
        total += len(rounds)
        if rounds != j["trace"][0]["commits"]:
            diffs.append(j["request_id"])
    return {"groups": len(j_rows), "first_reveals": total, "mismatching_requests": diffs}
