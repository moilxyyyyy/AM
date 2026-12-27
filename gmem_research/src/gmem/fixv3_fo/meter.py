"""Minimal meter helpers. Full ledger is appended by the controller."""

from __future__ import annotations

import time


def now_ns() -> int:
    return time.monotonic_ns()
