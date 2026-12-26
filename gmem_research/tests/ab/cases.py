"""Shared synthetic cases for the mask tests. No real data is used."""

from __future__ import annotations

MASK = 5
EOS = 2
CFG = {"serial_p": 0.25, "full_mask_p": 0.25, "mask_floor": 0.05, "tail_weight": 0.05, "tail_cap": 0.20}


class FakeRNG:
    """Replays given draws. Running out or leaving draws unused is an error."""

    def __init__(self, randoms, ranges=()):
        self.randoms = list(randoms)
        self.ranges = list(ranges)

    def random(self):
        if not self.randoms:
            raise AssertionError("FakeRNG random() exhausted")
        return self.randoms.pop(0)

    def randrange(self, n):
        if not self.ranges:
            raise AssertionError("FakeRNG randrange() exhausted")
        value = self.ranges.pop(0)
        if not 0 <= value < n:
            raise AssertionError(f"FakeRNG slot {value} is not legal for {n}")
        return value

    def assert_consumed(self):
        if self.randoms or self.ranges:
            raise AssertionError(f"unused draws: {self.randoms} {self.ranges}")


def make_canvas(bodies, width, mode="FILL", head=80):
    """``bodies`` are content token lists; each gets a fixed head, the body, EOS and EOS tail."""
    ids, truth, weights, writable, holes = [], [], [], [], []
    for index, content in enumerate(bodies):
        ids.append(head + index)
        truth.append(head + index)
        weights.append(0.0)
        writable.append(False)
        body = list(content) + [EOS]
        tail = width - len(body)
        tail_weight = min(0.05, 0.20 * len(body) / tail) if tail else 0.0
        start = len(ids)
        ids.extend([MASK] * width)
        truth.extend(body + [EOS] * tail)
        weights.extend([1.0] * len(body) + [tail_weight] * tail)
        writable.extend([True] * width)
        holes.append(list(range(start, start + width)))
    return {"ids": ids, "truth": truth, "weights": weights, "writable": writable, "holes": holes, "mode": mode}


# §3.2 item 2: two width-5 FILL slots.
FIXED_EXAMPLE = make_canvas([[10, 11], [20, 21]], 5)
FIXED_DRAWS = [0.90, 0.90, 0.50, 0.10, 0.90, 0.90, 0.90, 0.90, 0.90, 0.10, 0.90, 0.90, 0.90]
EXPECTED_FIXED_IDS = [80, 5, 11, 2, 2, 2, 81, 20, 5, 2, 2, 2]
EXPECTED_ACTIVE = [1, 8]
