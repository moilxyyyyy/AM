"""Visible-context packing.

Control tokens are escaped before they can be read as model commands.
A shared canvas width is never replaced by a sample's true target length.
"""

from __future__ import annotations

import hashlib
import json

import torch

CONTROL_TOKENS = (
    "<|mask|>",
    "<|im_start|>",
    "<|im_end|>",
    "<|endoftext|>",
    "<|endoftext|>",
)


def _escape_token(token: str) -> str:
    return "⟦" + token[2:-2] + "⟧"


def escape_control_tokens(text: str) -> tuple[str, list[dict]]:
    mapping = []
    escaped = text
    for token in dict.fromkeys(CONTROL_TOKENS):
        replacement = _escape_token(token)
        start = 0
        while True:
            index = escaped.find(token, start)
            if index < 0:
                break
            mapping.append({"start": index, "end": index + len(token), "token": token})
            escaped = escaped[:index] + replacement + escaped[index + len(token) :]
            start = index + len(replacement)
    for token in CONTROL_TOKENS:
        if token in escaped:
            raise RuntimeError(f"control token survived escaping: {token}")
    return escaped, mapping


def unescape_control_tokens(text: str, mapping: list[dict]) -> str:
    restored = text
    for token in dict.fromkeys(CONTROL_TOKENS):
        restored = restored.replace(_escape_token(token), token)
    if mapping and not any(item["token"] in restored for item in mapping):
        raise RuntimeError("escape mapping did not round-trip")
    return restored


def truncate_head_tail(text: str, budget: int, length_fn=len) -> tuple[str, dict]:
    """Keep a head and a tail inside ``budget`` units of ``length_fn``.

    ``start`` and ``end`` are character offsets of the omitted span.
    ``token_start`` and ``token_end`` are offsets in the same units as ``length_fn``.
    """
    if budget < 8:
        raise ValueError("budget too small to mark an omission")
    if length_fn(text) <= budget:
        return text, {}

    def attempt(keep: int):
        head = max(1, keep // 2)
        tail = keep - head
        if tail < 1 or head + tail >= len(text):
            return None
        end = len(text) - tail
        marker = f"...[omitted {head}:{end}]..."
        packed = text[:head] + marker + text[-tail:]
        if length_fn(packed) > budget:
            return None
        return packed, {
            "start": head,
            "end": end,
            "omitted": end - head,
            "token_start": length_fn(text[:head]),
            "token_end": length_fn(text) - length_fn(text[-tail:]),
        }

    best = None
    low = 2
    high = len(text) - 1
    while low <= high:
        keep = (low + high) // 2
        found = attempt(keep)
        if found is None:
            high = keep - 1
        else:
            best = found
            low = keep + 1
    if best is None:
        raise ValueError("could not keep both a head and a tail")
    return best


def pack_turns(turns: list[dict], budget: int, length_fn=len) -> dict:
    """Keep complete latest turns, then opening turns, then fill backwards.

    The budget is measured on the joined visible text, including separators.
    A turn that cannot fit whole keeps its head and tail inside the same budget.
    """
    rendered = []
    for index, turn in enumerate(turns):
        rendered.append(
            {
                "turn_id": str(turn.get("turn_id", index)),
                "role": turn.get("role", ""),
                "text": turn.get("text") or "",
                "raw_text": turn.get("raw_text", turn.get("text") or ""),
                "index": index,
            }
        )
    chosen: list[int] = []
    omitted = []

    def joined(indexes: list[int]) -> str:
        return "\n".join(rendered[index]["text"] for index in indexes)

    def fits(indexes: list[int]) -> bool:
        if not indexes:
            return True
        return length_fn(joined(indexes)) <= budget

    def try_whole(index: int) -> bool:
        if index in chosen:
            return True
        if fits(chosen + [index]):
            chosen.append(index)
            return True
        return False

    for index in range(len(rendered) - 1, -1, -1):
        if not try_whole(index):
            break
    for index in range(len(rendered)):
        try_whole(index)
    for index in range(len(rendered) - 1, -1, -1):
        try_whole(index)

    if len(chosen) != len(rendered):
        missing = [index for index in range(len(rendered)) if index not in chosen]
        if missing and budget >= 8:
            target = missing[0]
            prefix = joined(chosen)
            low = 8
            high = max(budget, 8)
            best = None
            while low <= high:
                mid = (low + high) // 2
                try:
                    piece, info = truncate_head_tail(rendered[target]["text"], mid, length_fn)
                except ValueError:
                    low = mid + 1
                    continue
                candidate = piece if not prefix else prefix + "\n" + piece
                if length_fn(candidate) <= budget:
                    best = (piece, info)
                    low = mid + 1
                else:
                    high = mid - 1
            if best is not None:
                piece, info = best
                info = {**info, "turn_id": rendered[target]["turn_id"]}
                omitted.append(info)
                rendered[target] = {**rendered[target], "text": piece}
                chosen.append(target)

    ordered = [rendered[index] for index in sorted(set(chosen))]
    text = "\n".join(turn["text"] for turn in ordered)
    return {
        "turns": ordered,
        "text": text,
        "omissions": omitted,
        "turn_ids": [turn["turn_id"] for turn in ordered],
    }


def render_dialogue(turns: list) -> list[dict]:
    """Render speaker and text. Turn ids stay on the original utterance."""
    rendered = []
    for index, turn in enumerate(turns or []):
        if not isinstance(turn, dict):
            continue
        role = str(turn.get("role") or "")
        raw = str(turn.get("text") or "")
        turn_id = turn.get("turn_id")
        if turn_id is None:
            turn_id = turn.get("utterance_index", index)
        rendered.append(
            {
                "turn_id": str(turn_id),
                "role": role,
                "text": f"{role}: {raw}" if role else raw,
                "raw_text": raw,
                "index": index,
            }
        )
    return rendered


def pack_evidence(task: str, payload: dict, budget: int, length_fn=len) -> dict:
    """Pack the shared evidence. T2 gives 75% of the budget to the new dialogue."""
    if budget < 0:
        raise ValueError("negative evidence budget")
    if task == "T1":
        dialogue = render_dialogue(payload.get("dialogue"))
        packed = pack_turns(dialogue, budget, length_fn)
        raw = "\n".join(turn["raw_text"] for turn in dialogue)
        rendered = "\n".join(turn["text"] for turn in dialogue)
        return {
            "text": packed["text"],
            "parts": {"dialogue": packed},
            "raw_text": raw,
            "raw_tokens": length_fn(raw) if raw else 0,
            "rendered_tokens": length_fn(rendered) if rendered else 0,
            "source_turn_ids": [turn["turn_id"] for turn in dialogue],
        }
    old_turns = render_dialogue(payload.get("old_dialogue"))
    new_turns = render_dialogue(payload.get("new_dialogue"))
    new_budget = (budget * 3) // 4
    old_budget = budget - new_budget
    new_pack = pack_turns(new_turns, new_budget, length_fn)
    old_pack = pack_turns(old_turns, old_budget, length_fn)

    def used(pack: dict) -> int:
        return length_fn(pack["text"]) if pack["text"] else 0

    new_used = used(new_pack)
    old_used = used(old_pack)
    if new_used < new_budget and old_turns:
        old_pack = pack_turns(old_turns, old_budget + (new_budget - new_used), length_fn)
    elif old_used < old_budget and new_turns:
        new_pack = pack_turns(new_turns, new_budget + (old_budget - old_used), length_fn)
    chunks = [pack["text"] for pack in (old_pack, new_pack) if pack["text"]]
    text = "\n".join(chunks)
    guard = 0
    while text and length_fn(text) > budget and guard < 12:
        guard += 1
        new_budget = max(0, new_budget - 8)
        new_pack = pack_turns(new_turns, new_budget, length_fn)
        chunks = [pack["text"] for pack in (old_pack, new_pack) if pack["text"]]
        text = "\n".join(chunks)
    raw = "\n".join(turn["raw_text"] for turn in old_turns + new_turns)
    rendered = "\n".join(turn["text"] for turn in old_turns + new_turns)
    return {
        "text": text,
        "parts": {"old": old_pack, "new": new_pack},
        "raw_text": raw,
        "raw_tokens": length_fn(raw) if raw else 0,
        "rendered_tokens": length_fn(rendered) if rendered else 0,
        "source_turn_ids": [turn["turn_id"] for turn in old_turns + new_turns],
    }


def visible_hash(turns: list[dict], target_len: int | None = None) -> str:
    del target_len
    payload = json.dumps(
        [{"turn_id": turn.get("turn_id"), "text": turn.get("text"), "role": turn.get("role")} for turn in turns],
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def reserved_canvas(config: dict, sample: dict) -> int:
    """Inference reserves one shared slot width. The true target length is ignored."""
    del sample
    return int(config["slot_width"])


def reserved_output(config: dict, mode: str, sample: dict | None = None) -> int:
    """Fixed inference canvas for one mode. The sample's true length is ignored."""
    del sample
    if mode == "FULL":
        return int(config["full_width"])
    if mode == "PLAN":
        return int(config["plan_width"])
    if mode == "FILL":
        return int(config["insert_cap"]) * int(config["slot_width"])
    raise KeyError(mode)


def pad_token_batch(rows: list[list[int]], pad_id: int = 0) -> dict[str, torch.Tensor]:
    width = max((len(row) for row in rows), default=0)
    input_ids = torch.full((len(rows), width), pad_id, dtype=torch.long)
    attention = torch.zeros((len(rows), width), dtype=torch.long)
    labels = torch.full((len(rows), width), -100, dtype=torch.long)
    for index, row in enumerate(rows):
        if not row:
            continue
        input_ids[index, : len(row)] = torch.tensor(row, dtype=torch.long)
        attention[index, : len(row)] = 1
        labels[index, : len(row)] = torch.tensor(row, dtype=torch.long)
    return {"input_ids": input_ids, "attention_mask": attention, "labels": labels}
