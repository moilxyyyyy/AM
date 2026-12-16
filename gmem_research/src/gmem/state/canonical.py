"""Six-field canonical keys.

Matching order is the official order. The learning array uses a different order
and is converted back by field name.
"""

from __future__ import annotations

import json
import re

from gmem.types import CANON_FIELDS, LEARN_FIELDS

_SPACE = re.compile(r"\s+")


class CanonError(KeyError):
    pass


def _norm(value):
    """Match AlpsBench ``normalize_text`` once a field is present.

    A missing key is not the same as null. Callers fail before this function
    sees a missing field. Null becomes an empty string, as the official scorer does.
    """
    if value is None:
        return ""
    if isinstance(value, str):
        return _SPACE.sub(" ", value.strip().lower())
    if isinstance(value, bool) or isinstance(value, (int, float)):
        return json.dumps(value)
    raise CanonError(f"memory field is not scalar: {type(value).__name__}")


def canon(item: dict) -> tuple:
    """Return the official six-field key. Missing keys fail before scoring."""
    if not isinstance(item, dict):
        raise CanonError(f"memory item must be an object, got {type(item).__name__}")
    missing = [field for field in CANON_FIELDS if field not in item]
    if missing:
        raise CanonError(",".join(missing))
    return tuple(_norm(item[field]) for field in CANON_FIELDS)


def to_learn_array(item: dict) -> list:
    key = canon(item)
    by_name = dict(zip(CANON_FIELDS, key))
    return [by_name[field] for field in LEARN_FIELDS]


def from_learn_array(values: list) -> dict:
    if len(values) != len(LEARN_FIELDS):
        raise CanonError(f"learn array length {len(values)}")
    return {field: _norm(value) for field, value in zip(LEARN_FIELDS, values)}
