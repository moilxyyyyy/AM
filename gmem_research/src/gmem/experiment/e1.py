"""MultiWOZ state-change probe selection, prompts, and scoring.

E1 is a zero-shot interface probe. It is not a MultiWOZ leaderboard result
and it is not formal SFT. Valid labels are never used to choose the slot
width, the step budget, or the prompt.
"""

from __future__ import annotations

import hashlib
import re
from typing import Callable

from gmem.models.packing import escape_control_tokens, truncate_head_tail

STRATA = ("1", "2", ">=3")
DONTCARE_FORMS = {"dont care", "don't care", "do not care", "dontcare"}

INSTRUCTION = (
    "Fill each listed slot with exactly one value for this dialogue state update.\n"
    "Write only the value. Use CLEAR when a previously present key is gone.\n"
    "Use dontcare when the speaker does not care.\n"
    "No commentary."
)


class ProbeError(ValueError):
    pass


class IntegrityError(RuntimeError):
    """A position, mask, or future-context failure. The GPU run must stop."""


def normalize_value(text: object) -> str:
    collapsed = re.sub(r"\s+", " ", "" if text is None else str(text).strip().lower())
    if collapsed in DONTCARE_FORMS:
        return "dontcare"
    return collapsed


def belief_map(turn: dict) -> dict[str, str]:
    """Canonical inform slots. ``turn_label`` is intentionally ignored."""
    state: dict[str, str] = {}
    for item in turn.get("belief_state") or []:
        if not isinstance(item, dict) or item.get("act") != "inform":
            continue
        for slot in item.get("slots") or []:
            if (
                isinstance(slot, (list, tuple))
                and len(slot) == 2
                and not isinstance(slot[0], (list, tuple))
            ):
                state[str(slot[0]).strip().lower()] = "" if slot[1] is None else str(slot[1])
    return state


def state_changes(previous: dict[str, str], current: dict[str, str]) -> tuple[list[str], dict[str, str]]:
    """Diff adjacent full states. Missing keys become CLEAR. Keys are sorted."""
    gold: dict[str, str] = {}
    keys: list[str] = []
    for key in sorted(set(previous) | set(current)):
        if key not in current:
            gold[key] = "CLEAR"
            keys.append(key)
        elif key not in previous or normalize_value(previous[key]) != normalize_value(current[key]):
            gold[key] = current[key]
            keys.append(key)
    return keys, gold


def stratum_name(n_changes: int) -> str:
    if n_changes <= 0:
        return "noop"
    if n_changes == 1:
        return "1"
    if n_changes == 2:
        return "2"
    return ">=3"


def source_hash(seed: int, dialogue_id: str) -> str:
    return hashlib.sha256(f"{seed}|{dialogue_id}".encode()).hexdigest()


def visible_history(dialogue: dict, turn_index: int) -> list[tuple[str, str]]:
    """History through the current user turn, including the previous system turn.

    The system utterance that follows the current user turn is not included.
    Dialogue acts, the current belief, and ``turn_label`` are not read.
    """
    turns = dialogue["dialogue"]
    if turn_index < 0 or turn_index >= len(turns):
        raise ProbeError(f"turn index out of range: {turn_index}")
    parts: list[tuple[str, str]] = []
    for earlier in range(turn_index):
        parts.append(("user", str(turns[earlier].get("transcript") or "")))
        if earlier + 1 < len(turns):
            parts.append(("system", str(turns[earlier + 1].get("system_transcript") or "")))
    parts.append(("user", str(turns[turn_index].get("transcript") or "")))
    return parts


def iter_turn_records(dialogue: dict) -> list[dict]:
    turns = dialogue.get("dialogue") or []
    dialogue_id = str(dialogue.get("dialogue_idx") or "")
    previous: dict[str, str] = {}
    records = []
    for index, turn in enumerate(turns):
        current = belief_map(turn)
        keys, gold = state_changes(previous, current)
        records.append(
            {
                "dialogue_id": dialogue_id,
                "turn_idx": index,
                "stratum": stratum_name(len(keys)),
                "prev_state": dict(previous),
                "history": [
                    {"role": role, "text": text} for role, text in visible_history(dialogue, index)
                ],
                "keys": keys,
                "gold": gold,
            }
        )
        previous = current
    return records


def _earliest(records: list[dict], stratum: str) -> dict:
    for record in records:
        if record["stratum"] == stratum:
            return record
    raise ProbeError(f"missing stratum {stratum}")


def select_probe(
    dialogues: list[dict],
    seed: int,
    per_stratum: int = 64,
    noop_cap: int = 32,
) -> tuple[list[dict], dict]:
    """Fill the scarcest change stratum first. A dialogue is used only once."""
    if per_stratum < 1 or noop_cap < 0:
        raise ProbeError("invalid probe caps")
    grouped: dict[str, list[dict]] = {}
    for dialogue in dialogues:
        dialogue_id = str(dialogue.get("dialogue_idx") or "")
        if not dialogue_id or dialogue_id in grouped:
            raise ProbeError(f"duplicate or empty dialogue id: {dialogue_id!r}")
        grouped[dialogue_id] = iter_turn_records(dialogue)

    available = {
        stratum: [dialogue_id for dialogue_id, records in grouped.items() if any(item["stratum"] == stratum for item in records)]
        for stratum in STRATA
    }
    order = sorted(STRATA, key=lambda stratum: (len(available[stratum]), stratum))
    assigned: set[str] = set()
    selected: list[dict] = []
    report = {}
    for stratum in order:
        candidates = [dialogue_id for dialogue_id in available[stratum] if dialogue_id not in assigned]
        candidates.sort(key=lambda dialogue_id: source_hash(seed, dialogue_id))
        chosen = candidates[:per_stratum]
        report[stratum] = {
            "dialogues_with_stratum": len(available[stratum]),
            "eligible_when_filled": len(candidates),
            "taken": len(chosen),
        }
        for dialogue_id in chosen:
            assigned.add(dialogue_id)
            selected.append(_earliest(grouped[dialogue_id], stratum))
    noop_candidates = [
        dialogue_id
        for dialogue_id, records in grouped.items()
        if dialogue_id not in assigned and any(item["stratum"] == "noop" for item in records)
    ]
    noop_candidates.sort(key=lambda dialogue_id: source_hash(seed, dialogue_id))
    noop_chosen = noop_candidates[:noop_cap]
    for dialogue_id in noop_chosen:
        selected.append(_earliest(grouped[dialogue_id], "noop"))
    meta = {
        "fill_order": list(order),
        "strata": report,
        "noop_available": len(noop_candidates),
        "noop_taken": len(noop_chosen),
        "reused_dialogues": 0,
    }
    seen = [item["dialogue_id"] for item in selected]
    if len(seen) != len(set(seen)):
        raise ProbeError("a dialogue was reused across strata")
    return selected, meta


def select_debug_ids(dialogues: list[dict], seed: int, limit: int = 32) -> list[str]:
    ids = sorted({str(item["dialogue_idx"]) for item in dialogues}, key=lambda dialogue_id: source_hash(seed, dialogue_id))
    return ids[:limit]


def changed_values(dialogue: dict) -> list[str]:
    values = []
    for record in iter_turn_records(dialogue):
        for key in record["keys"]:
            values.append(record["gold"][key])
    return values


def lock_slot_width(lengths: list[int], short: int = 16, long: int = 32, threshold: float = 0.05) -> tuple[int, float]:
    """Lock 32 only when the debug-train overflow rate is strictly above 5%."""
    if short < 1 or long < short:
        raise ProbeError("invalid slot widths")
    if not lengths:
        return short, 0.0
    overflows = sum(1 for length in lengths if length > short)
    rate = overflows / len(lengths)
    return (long if rate > threshold else short), rate


def split_steps(total: int, n_slots: int) -> list[int]:
    """Share ``total`` forwards. Remainder starts at the first slot."""
    if n_slots < 1:
        return []
    if total < n_slots:
        raise ProbeError(f"step budget {total} is smaller than slot count {n_slots}")
    base, remainder = divmod(total, n_slots)
    return [base + (1 if index < remainder else 0) for index in range(n_slots)]


def render_user(prev_state: dict[str, str], history: list[dict], keys: list[str]) -> str:
    state = "\n".join(f"{key}: {escape_control_tokens(str(prev_state[key]))[0]}" for key in sorted(prev_state))
    if not state:
        state = "(empty)"
    lines = []
    for item in history:
        text, _mapping = escape_control_tokens(str(item.get("text") or ""))
        lines.append(f"{item.get('role')}: {text}")
    dialogue = "\n".join(lines)
    slots = "\n".join(f"[{index}] {key}" for index, key in enumerate(keys)) or "(none)"
    return f"Previous state:\n{state}\n\nDialogue:\n{dialogue}\n\nSlots:\n{slots}"


def build_messages(example: dict) -> list[dict]:
    hidden = {"gold", "belief_state", "turn_label", "system_acts", "target"}
    present = hidden.intersection(example)
    if present:
        raise ProbeError(f"prompt input contains hidden fields: {sorted(present)}")
    user = render_user(example.get("prev_state") or {}, example.get("history") or [], example.get("keys") or [])
    return [
        {"role": "system", "content": INSTRUCTION},
        {"role": "user", "content": user},
    ]


def prompt_text(example: dict) -> str:
    messages = build_messages(example)
    return messages[0]["content"] + "\n\n" + messages[1]["content"]


def fit_history(
    example: dict,
    length_fn: Callable[[dict], int],
    budget: int,
) -> tuple[dict, bool]:
    """Drop oldest turns until the prompt fits. The current user turn stays."""
    history = list(example.get("history") or [])
    if not history:
        raise ProbeError("missing history")
    fitted = dict(example)
    truncated = False
    while len(history) > 1 and length_fn({**fitted, "history": history}) > budget:
        history = history[1:]
        truncated = True
    fitted["history"] = history
    if length_fn(fitted) > budget:
        current = dict(history[-1])
        def _user_length(text: str) -> int:
            trial = list(history[:-1]) + [{**current, "text": text}]
            return length_fn({**fitted, "history": trial})

        packed, _meta = truncate_head_tail(str(current.get("text") or ""), budget, length_fn=_user_length)
        history = list(history[:-1]) + [{**current, "text": packed}]
        fitted["history"] = history
        truncated = True
    fitted["truncated"] = truncated
    return fitted, truncated


def canvas_spans(keys: list[str], width: int, encode: Callable[[str], list[int]], mask_id: int) -> tuple[list[int], list[dict]]:
    """Build slot token ids. Only the value span is mask; headers and the right edge stay fixed."""
    if width < 1:
        raise ProbeError("slot width must be positive")
    ids: list[int] = []
    spans = []
    delimiter = encode("\n")
    if not delimiter:
        raise ProbeError("newline did not encode")
    for index, key in enumerate(keys):
        header = encode(f"[{index}] {key}: ")
        if not header:
            raise ProbeError(f"empty header for {key}")
        header_start = len(ids)
        ids.extend(header)
        value_start = len(ids)
        ids.extend([mask_id] * width)
        value_end = len(ids)
        ids.extend(delimiter)
        spans.append(
            {
                "key": key,
                "header": [header_start, value_start],
                "value": [value_start, value_end],
                "delimiter": [value_end, len(ids)],
            }
        )
    return ids, spans


def value_is_invalid(text: object) -> bool:
    """Control characters fail. Newlines and tabs are extra whitespace, not control failures."""
    raw = "" if text is None else str(text)
    if any(ord(char) < 32 and char not in "\n\r\t" for char in raw):
        return True
    return normalize_value(raw) in {"nan", "infinity"}


def decode_slot(token_ids: list[int], eos_id: int, decode: Callable[[list[int]], str]) -> dict:
    """Read one slot only up to its first EOS. Later slots are not visible here."""
    if eos_id in token_ids:
        cut = token_ids.index(eos_id)
        content = token_ids[:cut]
        has_eos = True
    else:
        content = list(token_ids)
        has_eos = False
    text = decode(content).strip()
    invalid = value_is_invalid(text)
    empty = text == ""
    return {
        "value": text,
        "has_eos": has_eos,
        "overflow": not has_eos,
        "incomplete": (not has_eos) or empty,
        "invalid": invalid,
        "n_tokens": len(content),
    }


def score_prediction(keys: list[str], gold: dict[str, str], slots: list[dict]) -> dict:
    if len(slots) != len(keys):
        raise ProbeError("prediction slot count does not match the known keys")
    per_slot = []
    correct = 0
    for key, slot in zip(keys, slots):
        expected = normalize_value(gold[key])
        predicted = normalize_value(slot.get("value"))
        invalid = value_is_invalid(slot.get("value"))
        matched = predicted == expected and bool(slot.get("has_eos")) and not invalid
        correct += int(matched)
        kind = "clear" if expected == "clear" else "dontcare" if expected == "dontcare" else "other"
        per_slot.append({"key": key, "correct": matched, "kind": kind, "invalid": invalid, **{k: v for k, v in slot.items() if k != "invalid"}})
    values = [normalize_value(slot.get("value")) for slot in slots]
    nonempty = [value for value in values if value]
    duplicate = len(nonempty) != len(set(nonempty))
    return {
        "all_correct": bool(keys) and correct == len(keys),
        "correct_slots": correct,
        "n_slots": len(keys),
        "duplicate": duplicate,
        "slots": per_slot,
    }


def aggregate(rows: list[dict]) -> dict:
    """rows are scored changed-slot examples for one method."""
    if not rows:
        return {
            "n_examples": 0,
            "n_slots": 0,
            "all_slot_accuracy": None,
            "per_slot_accuracy": None,
            "incomplete_rate": None,
            "duplicate_rate": None,
            "overflow_rate": None,
            "invalid_rate": None,
            "clear_slot_accuracy": None,
            "dontcare_slot_accuracy": None,
            "other_slot_accuracy": None,
            "mean_gpu_seconds": None,
        }
    slots = [slot for row in rows for slot in row["slots"]]
    def _rate(items: list[dict], pred) -> float | None:
        chosen = [item for item in items if pred(item)]
        if not chosen:
            return None
        return sum(1 for item in chosen if item["correct"]) / len(chosen)

    timed = [row["gpu_seconds"] for row in rows if row.get("gpu_seconds") is not None]
    return {
        "n_examples": len(rows),
        "n_slots": len(slots),
        "all_slot_accuracy": sum(1 for row in rows if row["all_correct"]) / len(rows),
        "per_slot_accuracy": sum(1 for slot in slots if slot["correct"]) / len(slots) if slots else None,
        "incomplete_rate": sum(1 for slot in slots if slot.get("incomplete")) / len(slots) if slots else None,
        "duplicate_rate": sum(1 for row in rows if row.get("duplicate")) / len(rows),
        "overflow_rate": sum(1 for slot in slots if slot.get("overflow")) / len(slots) if slots else None,
        "invalid_rate": sum(1 for slot in slots if slot.get("invalid")) / len(slots) if slots else None,
        "clear_slot_accuracy": _rate(slots, lambda slot: slot["kind"] == "clear"),
        "dontcare_slot_accuracy": _rate(slots, lambda slot: slot["kind"] == "dontcare"),
        "other_slot_accuracy": _rate(slots, lambda slot: slot["kind"] == "other"),
        "mean_gpu_seconds": (sum(timed) / len(timed)) if timed else None,
    }
