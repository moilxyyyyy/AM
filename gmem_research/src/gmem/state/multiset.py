"""Delta construction and row metrics from the task contract.

``make_delta`` and ``write_scores`` follow the reference implementations.
They are not a second, looser scorer.
"""

from __future__ import annotations

from collections import Counter, defaultdict, deque
from typing import Callable


def make_delta(old, gold, canon: Callable):
    free = defaultdict(deque)
    for index, item in enumerate(old):
        free[canon(item)].append(index)
    new = []
    for item in gold:
        queue = free[canon(item)]
        if queue:
            queue.popleft()
        else:
            new.append(item)
    drop = sorted(index for queue in free.values() for index in queue)
    removed = set(drop)
    kept = [item for index, item in enumerate(old) if index not in removed]
    assert Counter(map(canon, kept + new)) == Counter(map(canon, gold))
    return {"drop": drop, "n": len(new)}, new


def f1(left: Counter, right: Counter):
    total = sum(left.values()) + sum(right.values())
    if not total:
        return None
    return 2 * sum((left & right).values()) / total


def write_scores(old, gold, pred, valid: bool, canon: Callable) -> dict:
    old_counts, gold_counts = (Counter(map(canon, items)) for items in (old, gold))
    added, removed = gold_counts - old_counts, old_counts - gold_counts
    changed, n_add = old_counts != gold_counts, sum(added.values())
    pred_counts = Counter(map(canon, pred)) if valid else old_counts
    pred_added, pred_removed = pred_counts - old_counts, old_counts - pred_counts

    def delta(add_bag, rem_bag):
        return Counter(
            {
                (sign, value): count
                for sign, bag in [("+", add_bag), ("-", rem_bag)]
                for value, count in bag.items()
            }
        )

    return {
        "changed": changed,
        "n_add": n_add,
        "delta_f1": (f1(delta(added, removed), delta(pred_added, pred_removed)) if valid else 0.0)
        if changed
        else None,
        "new_f1": (f1(added, pred_added) if valid else 0.0) if n_add else None,
        "changed_em": int(valid and pred_counts == gold_counts) if changed else None,
        "noop_ok": int(valid and pred_counts == old_counts) if not changed else None,
        "system_em": int(pred_counts == gold_counts),
        "stale_num": sum((removed & (pred_counts - gold_counts)).values()),
        "stale_den": sum(removed.values()),
        "retained_num": sum((old_counts & gold_counts & pred_counts).values()),
        "retained_den": sum((old_counts & gold_counts).values()),
    }


def official_state_f1(pred, gold, canon: Callable):
    """Official multiset F1 on complete final states.

    Two empty states are an exact match. The reference ``f1`` instead returns
    None when the denominator is empty; call sites that average deltas keep
    that null. This function is only the final-state official score.
    """
    score = f1(Counter(map(canon, pred)), Counter(map(canon, gold)))
    if score is None:
        return 1.0
    return score
