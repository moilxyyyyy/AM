"""Paired bootstrap. Both arms always use the same source indexes."""

from __future__ import annotations

import numpy as np


def paired_indices(n_groups: int, n_boot: int, seed: int) -> np.ndarray:
    if n_groups < 1:
        raise ValueError("paired bootstrap needs at least one group")
    rng = np.random.default_rng(seed)
    return rng.integers(0, n_groups, size=(n_boot, n_groups))


def paired_mean_difference(left: np.ndarray, right: np.ndarray, seed: int, n_boot: int = 5000) -> dict:
    if len(left) != len(right) or len(left) == 0:
        raise ValueError("paired samples must share a non-empty denominator")
    indexes = paired_indices(len(left), n_boot, seed)
    diffs = left[indexes].mean(axis=1) - right[indexes].mean(axis=1)
    point = float(left.mean() - right.mean())
    low, high = np.quantile(diffs, [0.025, 0.975])
    return {
        "estimate": point,
        "low": float(low),
        "high": float(high),
        "n": int(len(left)),
        "n_boot": int(n_boot),
    }
