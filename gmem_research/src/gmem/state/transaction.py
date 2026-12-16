"""Atomic memory transactions.

A drop that names a frozen page, a stale index, or an item whose canonical
value is no longer the planned one rolls the whole transaction back.
Replaying a transaction id is a no-op.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Callable, Iterable

from gmem.state.canonical import canon as default_canon


class TransactionError(RuntimeError):
    pass


class MemoryState:
    def __init__(self, items, frozen: Iterable[int] | None = None, canon: Callable | None = None):
        self.items = deepcopy(list(items))
        self.frozen = set(frozen or [])
        self.canon = canon or default_canon
        self.log: list[dict] = []
        self._seen: set[str] = set()

    def apply(self, drop, new_items, expected: dict | None = None, txn_id: str | None = None):
        if txn_id is not None and txn_id in self._seen:
            return self.items
        snapshot = deepcopy(self.items)
        try:
            self._apply_open(drop, new_items, expected or {})
        except TransactionError:
            self.items = snapshot
            raise
        if txn_id is not None:
            self._seen.add(txn_id)
            self.log.append(
                {
                    "txn_id": txn_id,
                    "drop": list(drop),
                    "new_items": deepcopy(list(new_items)),
                    "expected": {str(k): v for k, v in (expected or {}).items()},
                }
            )
        return self.items

    def commit(self, txn_id: str, drop, new_items, expected: dict | None = None):
        return self.apply(drop, new_items, expected=expected, txn_id=txn_id)

    def replay(self, events: list[dict]):
        for event in events:
            expected = {int(k): v for k, v in event.get("expected", {}).items()}
            self.apply(
                event["drop"],
                event["new_items"],
                expected=expected,
                txn_id=event["txn_id"],
            )
        return self.items

    def _apply_open(self, drop, new_items, expected: dict):
        if len(set(drop)) != len(list(drop)):
            raise TransactionError("duplicate drop")
        for index in drop:
            if not isinstance(index, int) or isinstance(index, bool):
                raise TransactionError("drop index is not an integer")
            if index < 0 or index >= len(self.items):
                raise TransactionError(f"stale drop {index}")
            if index in self.frozen:
                raise TransactionError(f"frozen page index {index}")
            if index in expected and self.canon(self.items[index]) != expected[index]:
                raise TransactionError(f"stale replace at {index}")
        removed = set(drop)
        kept = [item for index, item in enumerate(self.items) if index not in removed]
        self.items = kept + deepcopy(list(new_items))
        self.frozen = {index for index in self.frozen if index not in removed}
