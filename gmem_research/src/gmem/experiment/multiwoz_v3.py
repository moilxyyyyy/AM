"""MultiWOZ 2.4 v3 probe selection. Not an official JGA score."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

_SPACE = re.compile(r"\s+")


class SchemaDrift(ValueError):
    pass


def fold(text: str) -> str:
    return _SPACE.sub(" ", text.strip().casefold())


def belief_map(turn: dict) -> dict[str, str]:
    state = {}
    frames = turn.get("belief_state")
    if not isinstance(frames, list):
        raise SchemaDrift("belief_state is missing")
    for frame in frames:
        if not isinstance(frame, dict) or frame.get("act") != "inform":
            continue
        slots = frame.get("slots")
        if not isinstance(slots, list):
            raise SchemaDrift("inform slots are missing")
        for pair in slots:
            if not isinstance(pair, list) or len(pair) != 2:
                raise SchemaDrift("slot pair is malformed")
            key, value = pair
            if not isinstance(key, str) or not isinstance(value, str):
                raise SchemaDrift("slot key or value is not text")
            if key in state and state[key] != value:
                raise SchemaDrift(f"same turn key has different values: {key}")
            state[key] = value
    return state


def changed_keys(previous: dict[str, str], current: dict[str, str]) -> dict[str, str]:
    keys = set(previous) | set(current)
    changed = {}
    for key in keys:
        before = previous.get(key, "")
        after = current.get(key, "")
        if fold(before) != fold(after):
            changed[key] = "CLEAR" if key not in current else current[key]
    return changed


def dialogue_order(dialogue_id: str) -> str:
    return hashlib.sha256(("probe|" + dialogue_id).encode("utf-8")).hexdigest()


def select_valid(dialogues: list[dict], per_stratum: int = 64) -> dict:
    chosen = {"ge3": [], "eq2": [], "eq1": []}
    used = set()
    capacity = []
    ordered = sorted(dialogues, key=lambda row: dialogue_order(str(row["dialogue_idx"])))
    buckets = (("ge3", 3), ("eq2", 2), ("eq1", 1))
    for name, minimum in buckets:
        for row in ordered:
            dialogue_id = str(row["dialogue_idx"])
            if dialogue_id in used:
                continue
            previous = {}
            picked = None
            for turn in row["dialogue"]:
                current = belief_map(turn)
                delta = changed_keys(previous, current)
                if len(delta) > 32:
                    capacity.append({"dialogue_id": dialogue_id, "turn_idx": turn.get("turn_idx"), "n": len(delta)})
                if picked is None and len(delta) >= minimum and (minimum > 1 or len(delta) == 1):
                    if minimum == 3 and len(delta) < 3:
                        previous = current
                        continue
                    if minimum == 2 and len(delta) != 2:
                        previous = current
                        continue
                    picked = {
                        "dialogue_id": dialogue_id,
                        "turn_idx": turn.get("turn_idx"),
                        "previous": previous,
                        "keys": sorted(delta),
                        "gold": {key: delta[key] for key in sorted(delta)},
                        "n": len(delta),
                    }
                previous = current
            if picked is not None and len(chosen[name]) < per_stratum:
                chosen[name].append(picked)
                used.add(dialogue_id)
    return {"strata": chosen, "capacity_failures": capacity, "n_dialogues": len(dialogues)}


def load_dialogues(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise SchemaDrift("processed dialogues must be a list")
    return data
