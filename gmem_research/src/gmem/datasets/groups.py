"""Source groups and the frozen dev split.

Validation stays intact. Dev groups that intersect validation are isolated.
Remaining groups are ordered by sha256("20261216|" + group_key).
"""

from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field

DATA_SEED = "20261216"
_SPACE = re.compile(r"\s+")


def normalize_text(text: str | None) -> str:
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text).strip()
    text = _SPACE.sub(" ", text)
    return text.casefold()


def token_count(text: str | None) -> int:
    text = normalize_text(text)
    return len(text.split()) if text else 0


def _row_id(row: dict) -> str:
    return f"{row['split']}|{row['task']}|{row['benchmark_id']}"


def _session(row: dict) -> str:
    return normalize_text(row.get("session_id") or row.get("canonical_id") or "")


def _as_text(value) -> str:
    if isinstance(value, str):
        return value
    if not isinstance(value, list):
        return ""
    lines = []
    for turn in value:
        if isinstance(turn, dict):
            lines.append(f"{turn.get('role', '')}: {turn.get('text', '')}")
        elif isinstance(turn, str) and turn:
            lines.append(turn)
    return "\n".join(lines)


def _dialogue(row: dict) -> str:
    payload = row.get("input", row)
    if not isinstance(payload, dict):
        return ""
    parts = [
        _as_text(payload.get("dialogue")),
        _as_text(payload.get("old_dialogue")),
        _as_text(payload.get("new_dialogue")),
    ]
    return normalize_text("\n".join(part for part in parts if part))


def build_groups(rows: list[dict]) -> dict[str, str]:
    """Union rows that share a non-empty session or the same non-empty dialogue.

    Empty strings do not form an edge, so blank session ids stay apart.
    The group key is the minimum stable row id in the component.
    """
    parent = list(range(len(rows)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        root_left, root_right = find(left), find(right)
        if root_left != root_right:
            parent[root_right] = root_left

    by_session: dict[str, list[int]] = defaultdict(list)
    by_dialogue: dict[str, list[int]] = defaultdict(list)
    for index, row in enumerate(rows):
        session = _session(row)
        dialogue = _dialogue(row)
        if session:
            by_session[session].append(index)
        if dialogue:
            by_dialogue[dialogue].append(index)
    for indexes in list(by_session.values()) + list(by_dialogue.values()):
        for other in indexes[1:]:
            union(indexes[0], other)

    members: dict[int, list[int]] = defaultdict(list)
    for index in range(len(rows)):
        members[find(index)].append(index)
    group_of: dict[str, str] = {}
    for indexes in members.values():
        group_key = min(_row_id(rows[index]) for index in indexes)
        for index in indexes:
            group_of[_row_id(rows[index])] = group_key
    return group_of


def mark_overlaps(rows: list[dict], min_tokens: int = 50, jaccard_min: float = 0.85):
    """Flag long near-duplicates. Short public sentences are never removed."""
    flagged = []
    grams = []
    for row in rows:
        text = normalize_text(row.get("text") or _dialogue(row))
        tokens = text.split()
        if len(tokens) < min_tokens:
            grams.append(None)
            continue
        window = {" ".join(tokens[i : i + 5]) for i in range(len(tokens) - 4)}
        grams.append(window)
    for left in range(len(rows)):
        if grams[left] is None:
            continue
        for right in range(left + 1, len(rows)):
            if grams[right] is None:
                continue
            union = grams[left] | grams[right]
            if not union:
                continue
            score = len(grams[left] & grams[right]) / len(union)
            if score >= jaccard_min:
                flagged.append((_row_id(rows[left]), _row_id(rows[right]), score))
    return list(rows), flagged


@dataclass
class SplitAssignment:
    group_of: dict[str, str]
    placement: dict[str, str]
    ordered_ids: list[str] = field(default_factory=list)


def assign_splits(
    rows: list[dict],
    data_seed: str = DATA_SEED,
    blocked_groups: set[str] | None = None,
) -> SplitAssignment:
    group_of = build_groups(rows)
    by_group: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_group[group_of[_row_id(row)]].append(row)

    validation_groups = set()
    dev_groups = set()
    for group_key, members in by_group.items():
        splits = {row["split"] for row in members}
        if "validation" in splits:
            validation_groups.add(group_key)
        if "dev" in splits:
            dev_groups.add(group_key)
    isolated = (dev_groups & validation_groups) | (set(blocked_groups or ()) & dev_groups)
    remaining = sorted(
        dev_groups - isolated,
        key=lambda group_key: (
            hashlib.sha256(f"{data_seed}|{group_key}".encode("utf-8")).hexdigest(),
            group_key,
        ),
    )
    n_inner = math.ceil(0.15 * len(remaining)) if remaining else 0
    inner = set(remaining[:n_inner])
    fit = set(remaining[n_inner:])

    placement: dict[str, str] = {}
    for row in rows:
        row_id = _row_id(row)
        group_key = group_of[row_id]
        if row["split"] == "validation":
            placement[row_id] = "validation"
        elif group_key in isolated:
            placement[row_id] = "isolated"
        elif group_key in inner:
            placement[row_id] = "inner_dev"
        elif group_key in fit:
            placement[row_id] = "fit"
        else:
            placement[row_id] = row["split"]
    ordered = sorted(placement, key=lambda row_id: (placement[row_id], row_id))
    return SplitAssignment(group_of=group_of, placement=placement, ordered_ids=ordered)
