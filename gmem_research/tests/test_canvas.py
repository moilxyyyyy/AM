import torch

from gmem.models.canvas import (
    build_slot,
    denoise,
    methods_agree_on_one_slot,
    prepare_logits,
    serial_commit,
    split_first_eos,
)

MASK = 9
EOS = 2


def test_fixed_tokens_and_all_masks():
    canvas = [5, MASK, 6, MASK, 7]
    out = denoise(canvas, mask_id=MASK, fill=4, eligible=[1, 3])
    assert out == [5, 4, 6, 4, 7]
    filled = denoise([MASK, MASK, MASK], mask_id=MASK, fill=1, eligible=[0, 1, 2])
    assert MASK not in filled


def test_first_eos_and_tail():
    slot = build_slot([10, 11], width=6, eos_id=EOS)
    content, first, tail = split_first_eos(slot, EOS)
    assert content == [10, 11]
    assert first == EOS
    assert tail == [EOS, EOS, EOS]
    assert len(slot) == 6


def test_logits_shift_once():
    raw = torch.arange(12, dtype=torch.float32).reshape(1, 4, 3)
    once = prepare_logits(raw)
    twice = prepare_logits(once)
    assert torch.equal(once[:, 0], raw[:, 0])
    assert torch.equal(once[:, 1], raw[:, 0])
    assert torch.equal(once[:, 2], raw[:, 1])
    assert torch.equal(once[:, 3], raw[:, 2])
    assert not torch.equal(once, twice)


def test_future_slot_stays_hidden_and_one_slot_methods_agree():
    slots = [[1, MASK, EOS], [MASK, MASK, EOS]]
    out = serial_commit(slots, {0: {1: 8}}, mask_id=MASK, active=0)
    assert out[0] == [1, 8, EOS]
    assert out[1] == [MASK, MASK, EOS]
    one = [1, MASK, EOS]
    assert methods_agree_on_one_slot(one, {0: {1: 4}}, MASK)
