"""V3 three-field schema and V1 value-only ablation.

Raw AlpsBench fields other than value, label, and time_scope never enter an
internal item. Matching uses a folded key; display keeps the original strings.
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from gmem.state.multiset import make_delta
from gmem.state.wire import dumps

_SPACE = re.compile(r"\s+")
FORBIDDEN_ITEM_FIELDS = frozenset(
    {
        "type",
        "preference_attitude",
        "emotion",
        "reasoning",
        "evidence",
        "confidence",
        "label_suggestion",
        "memory_id",
        "updated_at",
        "evidence_text",
    }
)


class SchemaDrift(ValueError):
    def __init__(self, message: str, detail: dict | None = None):
        super().__init__(message)
        self.detail = detail or {}


class ItemV3(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    value: str
    label: str
    time_scope: str | None

    @field_validator("value", "label")
    @classmethod
    def _nonempty(cls, value: str) -> str:
        if not isinstance(value, str) or value == "":
            raise ValueError("value and label must be nonempty strings")
        return value


class ItemV1(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    value: str

    @field_validator("value")
    @classmethod
    def _nonempty(cls, value: str) -> str:
        if not isinstance(value, str) or value == "":
            raise ValueError("value must be a nonempty string")
        return value


def uid_for(split: str, task: str, benchmark_id: str) -> str:
    raw = f"{split}|{task}|{benchmark_id}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def fold_text(value: str) -> str:
    return _SPACE.sub(" ", value.strip().casefold())


def project_raw_item(raw: Any) -> tuple[list, dict]:
    """Read only value, label, and time_scope from a raw Alps object."""
    flags: dict[str, Any] = {"label_null_review": False}
    if not isinstance(raw, dict):
        raise SchemaDrift("memory item is not an object", {"type": type(raw).__name__})
    if "value" not in raw or "label" not in raw:
        raise SchemaDrift("value or label is missing")
    value, label = raw["value"], raw["label"]
    if not isinstance(value, str) or not isinstance(label, str) or value == "" or label == "":
        raise SchemaDrift("value or label is not a nonempty string")
    if "time_scope" not in raw or raw["time_scope"] is None:
        time_scope = None
    elif isinstance(raw["time_scope"], str):
        time_scope = None if raw["time_scope"].strip() == "" else raw["time_scope"]
    else:
        raise SchemaDrift("time_scope is not a string or null")
    if label == "null":
        flags["label_null_review"] = True
    item = ItemV3(value=value, label=label, time_scope=time_scope)
    return [item.value, item.label, item.time_scope], flags


def as_v1(item: list) -> list:
    if not isinstance(item, list) or len(item) != 3:
        raise SchemaDrift("V1 projection requires a V3 triple")
    return [item[0]]


def canon_v3(item: list) -> tuple:
    if not isinstance(item, list) or len(item) != 3:
        raise SchemaDrift("canon_v3 expects [value, label, time_scope]")
    value, label, time_scope = item
    scope = None if time_scope is None else fold_text(time_scope)
    return (fold_text(label), fold_text(value), scope)


def canon_v1(item: list) -> tuple:
    if not isinstance(item, list) or not item:
        raise SchemaDrift("canon_v1 expects [value]")
    return (fold_text(item[0]),)


def canon_for(arm: str):
    if arm == "value_label_time_scope":
        return canon_v3
    if arm == "value_only":
        return canon_v1
    raise SchemaDrift(f"unknown arm {arm}")


def sort_new(items: list, canon) -> list:
    indexed = list(enumerate(items))
    indexed.sort(key=lambda pair: (canon(pair[1]), pair[0]))
    return [item for _, item in indexed]


def plan_and_new(old: list, gold: list, arm: str) -> tuple[dict, list]:
    canon = canon_for(arm)
    plan, new = make_delta(old, gold, canon)
    ordered = sort_new(new, canon)
    plan = {"drop": list(plan["drop"]), "n": len(ordered)}
    return plan, ordered


def full_target(old: list, plan: dict, new: list) -> list:
    drop = set(plan["drop"])
    kept = [item for index, item in enumerate(old) if index not in drop]
    return kept + list(new)


def replay_ok(old: list, gold: list, arm: str) -> bool:
    plan, new = plan_and_new(old, gold, arm)
    rebuilt = full_target(old, plan, new)
    canon = canon_for(arm)
    return Counter(map(canon, rebuilt)) == Counter(map(canon, gold))


def assert_no_forbidden(obj: Any, where: str) -> None:
    if isinstance(obj, dict):
        bad = FORBIDDEN_ITEM_FIELDS.intersection(obj)
        if bad:
            raise SchemaDrift(f"{where} contains forbidden fields: {sorted(bad)}")
        for value in obj.values():
            assert_no_forbidden(value, where)
    elif isinstance(obj, list):
        for value in obj:
            assert_no_forbidden(value, where)


def wire_item(item: list, arm: str) -> str:
    if arm == "value_only":
        return dumps(as_v1(item) if len(item) == 3 else item)
    return dumps(item)
