"""Independent table judge for the §3.1 input/active/loss table.

Deliberately shares no code with ``gmem.ab.noise`` or the historical noise
function. It redraws the same decisions from a fresh RNG, assigns every
position one of the table's roles and derives the expected input from the role.
"""

from __future__ import annotations

FIXED = "fixed"
MASKED = "participating_masked"
VISIBLE = "participating_visible"
DONE = "serial_done"
FUTURE = "serial_future"


def draw_decisions(example: dict, rng, cfg: dict) -> dict:
    slots = example["holes"]
    current = None
    if example["mode"] == "FILL" and len(slots) >= 2:
        if rng.random() < cfg["serial_p"]:
            current = rng.randrange(len(slots))
    chosen = range(len(slots)) if current is None else (current,)
    pool = [p for k in chosen for p in slots[k]]
    if rng.random() < cfg["full_mask_p"]:
        picked, how = frozenset(pool), "explicit_full"
    else:
        threshold = cfg["mask_floor"] + (1.0 - cfg["mask_floor"]) * rng.random()
        draws = [(p, rng.random()) for p in pool]
        picked, how = frozenset(p for p, u in draws if u < threshold), "bernoulli"
    fallback = False
    heavy = [p for p in pool if example["weights"][p] >= 1.0]
    if heavy and picked.isdisjoint(heavy):
        picked, fallback = frozenset(pool), True
    return {"current": current, "pool": frozenset(pool), "masked": picked, "forced_full": fallback, "how": how}


def position_roles(example: dict, decisions: dict) -> list[str]:
    roles = [FIXED] * len(example["ids"])
    for k, slot in enumerate(example["holes"]):
        for p in slot:
            if p in decisions["pool"]:
                roles[p] = MASKED if p in decisions["masked"] else VISIBLE
            elif k < decisions["current"]:
                roles[p] = DONE
            else:
                roles[p] = FUTURE
    return roles


def expected_input(example: dict, roles: list[str], mask_id: int) -> list[int]:
    table = {FIXED: "ids", MASKED: "mask", VISIBLE: "truth", DONE: "truth", FUTURE: "mask"}
    out = []
    for p, role in enumerate(roles):
        source = table[role]
        out.append(mask_id if source == "mask" else example[source][p])
    return out


def judge(example: dict, rng, mask_id: int, cfg: dict) -> dict:
    decisions = draw_decisions(example, rng, cfg)
    roles = position_roles(example, decisions)
    return {
        **decisions,
        "roles": roles,
        "ids": expected_input(example, roles, mask_id),
        "active": [role == MASKED for role in roles],
    }
