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


def truncate_head_tail(text: str, budget: int) -> tuple[str, dict]:
    if budget < 8:
        raise ValueError("budget too small to mark an omission")
    if len(text) <= budget:
        return text, {}
    for keep in range(budget, 1, -1):
        head = max(1, keep // 2)
        tail = keep - head
        if tail < 1 or head + tail >= len(text):
            continue
        end = len(text) - tail
        marker = f"...[omitted {head}:{end}]..."
        packed = text[:head] + marker + text[-tail:]
        if len(packed) <= budget:
            return packed, {"start": head, "end": end, "omitted": end - head}
    raise ValueError("could not keep both a head and a tail")


def pack_turns(turns: list[dict], budget: int, length_fn=len) -> dict:
    """Keep complete latest turns, then opening turns, then fill backwards."""
    chosen: list[int] = []
    used = 0
    omitted = []

    def try_whole(index: int) -> bool:
        nonlocal used
        if index in chosen:
            return True
        length = length_fn(turns[index]["text"])
        if used + length <= budget:
            chosen.append(index)
            used += length
            return True
        return False

    for index in range(len(turns) - 1, -1, -1):
        if not try_whole(index):
            break
    for index in range(len(turns)):
        try_whole(index)
    for index in range(len(turns) - 1, -1, -1):
        try_whole(index)

    if len(chosen) != len(turns):
        missing = [index for index in range(len(turns)) if index not in chosen]
        if missing:
            target = missing[0]
            remaining = max(budget - used, 8)
            packed, info = truncate_head_tail(turns[target]["text"], remaining)
            if info:
                info = {**info, "turn_id": turns[target].get("turn_id", str(target))}
                omitted.append(info)
                turns = [dict(turn) for turn in turns]
                turns[target] = {**turns[target], "text": packed}
                chosen.append(target)

    ordered = [turns[index] for index in sorted(set(chosen))]
    text = "\n".join(turn["text"] for turn in ordered)
    return {
        "turns": ordered,
        "text": text,
        "omissions": omitted,
        "turn_ids": [turn.get("turn_id", str(i)) for i, turn in enumerate(ordered)],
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
