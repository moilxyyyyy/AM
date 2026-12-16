"""Fixed canvases and one right shift of Dream logits.

Position i uses the original logits at i-1. Position 0 keeps the original
first vector, matching ``torch.cat([logits[:, :1], logits[:, :-1]], dim=1)``.
The shift is applied exactly once.
"""

from __future__ import annotations

import torch

MASK_ID = 151666
EOS_ID = 151645


def build_slot(content_ids: list[int], width: int, eos_id: int = EOS_ID) -> list[int]:
    body = list(content_ids) + [eos_id]
    if len(body) > width:
        raise ValueError("content plus the first EOS exceeds the slot width")
    return body + [eos_id] * (width - len(body))


def split_first_eos(slot: list[int], eos_id: int = EOS_ID):
    first = slot.index(eos_id)
    return slot[:first], slot[first], slot[first + 1 :]


def prepare_logits(logits: torch.Tensor, shift: bool = True) -> torch.Tensor:
    if logits.ndim != 3:
        raise ValueError("logits must be [batch, time, vocab]")
    if not shift:
        return logits
    return torch.cat([logits[:, :1], logits[:, :-1]], dim=1)


def denoise(canvas: list[int], mask_id: int, fill: int, eligible: list[int]) -> list[int]:
    out = list(canvas)
    allowed = set(eligible)
    for index in range(len(out)):
        if index in allowed and out[index] == mask_id:
            out[index] = fill
        elif index not in allowed and out[index] != canvas[index]:
            raise RuntimeError("ineligible position changed")
    return out


def joint_commit(slots: list[list[int]], proposals: dict[int, dict[int, int]], mask_id: int):
    """Commit every eligible mask in one pass. Proposals are token ids by slot and index."""
    outputs = []
    for slot_index, slot in enumerate(slots):
        filled = list(slot)
        for index, token in proposals.get(slot_index, {}).items():
            if filled[index] != mask_id:
                raise RuntimeError("refusing to overwrite a fixed token")
            filled[index] = token
        outputs.append(filled)
    return outputs


def serial_commit(slots: list[list[int]], proposals: dict[int, dict[int, int]], mask_id: int, active: int):
    """Commit only the active slot. Later slots stay masked and are not writable."""
    outputs = [list(slot) for slot in slots]
    for index, token in proposals.get(active, {}).items():
        if outputs[active][index] != mask_id:
            raise RuntimeError("refusing to overwrite a fixed token")
        outputs[active][index] = token
    for later in range(active + 1, len(outputs)):
        if outputs[later] != list(slots[later]):
            raise RuntimeError("future slot changed")
    return outputs


def methods_agree_on_one_slot(slot: list[int], proposals: dict[int, dict[int, int]], mask_id: int) -> bool:
    joint = joint_commit([slot], proposals, mask_id)
    serial = serial_commit([slot], proposals, mask_id, active=0)
    return joint == serial
