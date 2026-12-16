import torch

from gmem.models.packing import (
    escape_control_tokens,
    pack_turns,
    pad_token_batch,
    reserved_canvas,
    truncate_head_tail,
    unescape_control_tokens,
    visible_hash,
)


def test_control_tokens_round_trip():
    raw = "see <|mask|> and <|im_start|> now"
    escaped, mapping = escape_control_tokens(raw)
    assert "<|mask|>" not in escaped
    assert "<|im_start|>" not in escaped
    assert unescape_control_tokens(escaped, mapping) == raw


def test_long_message_keeps_head_and_tail():
    text = ("H" * 50) + ("M" * 100) + ("T" * 50)
    packed, info = truncate_head_tail(text, 40)
    assert packed.startswith("H") and packed.endswith("T")
    assert "omitted" in packed
    assert info["start"] < info["end"]
    result = pack_turns([{"turn_id": "t0", "text": text}], budget=40)
    assert result["text"].startswith("H") and result["text"].endswith("T")
    assert result["omissions"]


def test_mixed_lengths_pad_without_changing_visible_hash():
    batch = pad_token_batch([[1, 2, 3], [4]], pad_id=0)
    assert batch["input_ids"].shape == (2, 3)
    assert batch["attention_mask"][1].tolist() == [1, 0, 0]
    assert batch["labels"][1, 1:].tolist() == [-100, -100]
    turns = [{"turn_id": "a", "role": "user", "text": "hello"}]
    assert visible_hash(turns, target_len=3) == visible_hash(turns, target_len=999)
    assert torch.equal(batch["input_ids"][0], torch.tensor([1, 2, 3]))


def test_reserved_canvas_ignores_true_target_length():
    config = {"slot_width": 96, "full_width": 512, "plan_width": 48}
    short = {"n": 1, "target_tokens": 4}
    long = {"n": 20, "target_tokens": 4000}
    assert reserved_canvas(config, short) == reserved_canvas(config, long) == 96
