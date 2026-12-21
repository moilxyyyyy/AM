"""DLM and AR supervision masks. Fixed prompt positions stay at weight 0."""

from __future__ import annotations


def tail_weight(content_len: int, tail_len: int, floor: float = 0.05, cap: float = 0.20) -> float:
    if tail_len <= 0:
        return 0.0
    return min(floor, cap * content_len / tail_len)


def fill_targets(content_ids: list[int], eos_id: int, width: int) -> tuple[list[int], list[float]]:
    if eos_id in content_ids:
        raise ValueError("content already contains eos")
    body = list(content_ids) + [eos_id]
    if len(body) > width:
        raise ValueError("content plus eos exceeds slot width")
    tail = width - len(body)
    ids = body + [eos_id] * tail
    weights = [1.0] * len(body) + [tail_weight(len(body), tail)] * tail
    return ids, weights
