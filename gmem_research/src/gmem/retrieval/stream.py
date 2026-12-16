"""Append-only memory with a seal, a time archive, and isolated namespaces."""

from __future__ import annotations

from copy import deepcopy

from gmem.retrieval.pack import pack_reader
from gmem.state.provenance import writer_view


class StoreError(RuntimeError):
    pass


_FORBIDDEN = {"gold", "question", "has_answer", "answer"}


class MemoryStore:
    def __init__(self):
        self._ns: dict[str, dict] = {}

    def _bucket(self, namespace: str) -> dict:
        if namespace not in self._ns:
            self._ns[namespace] = {"items": [], "sealed": False, "writes_after_seal": 0}
        return self._ns[namespace]

    def reset(self, namespace: str) -> None:
        self._ns[namespace] = {"items": [], "sealed": False, "writes_after_seal": 0}

    def insert(self, namespace: str, block: dict) -> dict:
        bucket = self._bucket(namespace)
        if bucket["sealed"]:
            bucket["writes_after_seal"] += 1
            raise StoreError("namespace is sealed")
        if _FORBIDDEN & set(block):
            raise StoreError("insert received a question or gold field")
        stored = deepcopy(block)
        bucket["items"].append(stored)
        return stored

    def seal(self, namespace: str) -> str:
        bucket = self._bucket(namespace)
        bucket["sealed"] = True
        return namespace

    def retrieve(self, namespace: str, query: str, date: str | None, budget: int) -> list[dict]:
        del query
        bucket = self._bucket(namespace)
        rows = []
        for item in bucket["items"]:
            when = item.get("time")
            if date is not None and when is not None and when > date:
                continue
            rows.append(item)
        packed = pack_reader(rows, budget_tokens=budget, count_citations=True)
        return packed["items"]

    def export_audit(self) -> dict:
        return {
            namespace: {
                "n": len(bucket["items"]),
                "sealed": bucket["sealed"],
                "writes_after_seal": bucket["writes_after_seal"],
            }
            for namespace, bucket in self._ns.items()
        }


def load_old_state(example: dict) -> list:
    """The old page comes from the input. Gold never replaces it."""
    payload = example.get("input", example)
    memory = payload.get("memory", payload.get("old", []))
    return deepcopy(list(memory))


def visible_writer_fields(example: dict) -> dict:
    return writer_view(example)
