"""Original-value serialization for V3 and V1 items.

This encoder does not casefold, strip, or replace null. Scoring keys live in
``schema_v3``.
"""

from __future__ import annotations

import json
from typing import Any, Iterable


class WireError(ValueError):
    pass


def dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def dumps_sorted(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"), sort_keys=True)


def escape_model_json(text: str, special_tokens: Iterable[str] | None = None) -> str:
    """Escape literals that can become special tokens. Input must already be JSON."""
    escaped = text.replace("<", "\\u003c").replace(">", "\\u003e")
    tokens = [token for token in (special_tokens or []) if token]
    for token in tokens:
        if token in escaped:
            escaped = escaped.replace(token, "\\u%04x" % ord(token[0]) + token[1:])
    for token in tokens:
        if token in escaped:
            raise WireError(f"special token remains after escape: {token!r}")
    json.loads(escaped)
    return escaped


def item_v3(value: str, label: str, time_scope: str | None) -> list:
    return [value, label, time_scope]


def item_v1(value: str) -> list:
    return [value]


def project_arm(item: list, arm: str) -> list:
    if arm == "value_label_time_scope":
        if not isinstance(item, list) or len(item) != 3:
            raise WireError("V3 item must be [value, label, time_scope]")
        return [item[0], item[1], item[2]]
    if arm == "value_only":
        if not isinstance(item, list) or len(item) not in (1, 3):
            raise WireError("V1 item must be [value] or a V3 triple to project")
        return [item[0]]
    raise WireError(f"unknown schema arm: {arm}")
