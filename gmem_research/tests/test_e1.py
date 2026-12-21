"""CPU checks for the MultiWOZ probe. GPU decoding is not required here."""

from __future__ import annotations

import os
from types import SimpleNamespace

import torch

from gmem.experiment.e1 import (
    belief_map,
    build_messages,
    changed_values,
    fit_history,
    lock_slot_width,
    prompt_text,
    score_prediction,
    select_probe,
    split_steps,
    state_changes,
    visible_history,
)
from gmem.experiment.e1_generate import denoise_spans, load_vendor_kernels
from gmem.types import ExitCode


def _turn(user, belief, system="", label=None, acts=None):
    return {
        "system_transcript": system,
        "turn_idx": 0,
        "belief_state": [{"slots": [[key, value]], "act": "inform"} for key, value in belief.items()],
        "turn_label": label if label is not None else [],
        "transcript": user,
        "system_acts": acts if acts is not None else [{"act": "ACTSECRET"}],
        "domain": "hotel",
    }


def _dial(name, turns):
    return {"dialogue_idx": name, "domains": ["hotel"], "dialogue": turns}


def test_state_diff_sees_clear_and_value_changes_without_turn_label():
    previous = {"hotel-area": "east", "hotel-name": "lensfield"}
    current = belief_map(_turn("anywhere is fine", {"hotel-area": "dont care"}))
    keys, gold = state_changes(previous, current)
    assert keys == ["hotel-area", "hotel-name"]
    assert gold["hotel-name"] == "CLEAR"
    assert gold["hotel-area"] == "dont care"
    same, _gold = state_changes({"hotel-area": "dont care"}, {"hotel-area": "don't care"})
    assert same == []


def test_visible_history_stops_before_the_future_system_turn():
    dialogue = _dial(
        "D",
        [
            _turn("book the east", {"hotel-area": "east"}, system=""),
            _turn("the lensfield please", {"hotel-area": "east", "hotel-name": "secretvalue"}, system="earlier system"),
            _turn("thanks", {"hotel-area": "east"}, system="FUTURE_SECRET"),
        ],
    )
    history = visible_history(dialogue, 1)
    text = " ".join(part for _role, part in history)
    assert "earlier system" in text
    assert "the lensfield please" in text
    assert "FUTURE_SECRET" not in text
    assert "ACTSECRET" not in text
    public = {
        "prev_state": {"hotel-area": "east"},
        "history": [{"role": role, "text": value} for role, value in history],
        "keys": ["hotel-name"],
    }
    rendered = prompt_text(public)
    assert "secretvalue" not in rendered
    assert "FUTURE_SECRET" not in rendered
    assert "turn_label" not in rendered


def test_prompt_rejects_gold_and_fits_by_dropping_old_turns():
    example = {
        "prev_state": {},
        "history": [{"role": "user", "text": "old"}, {"role": "user", "text": "current"}],
        "keys": ["hotel-area"],
        "gold": {"hotel-area": "east"},
    }
    try:
        build_messages(example)
    except ValueError as exc:
        assert "gold" in str(exc)
    else:
        raise AssertionError("gold was accepted")
    public = {key: value for key, value in example.items() if key != "gold"}

    def length_fn(candidate):
        return sum(len(item["text"]) for item in candidate["history"])

    fitted, truncated = fit_history(public, length_fn, budget=7)
    assert truncated
    assert fitted["history"][-1]["text"] == "current"


def test_scarce_stratum_is_filled_before_a_dialogue_is_reused():
    only_one = [_dial(f"one-{index}", [_turn("u", {"hotel-area": "east"})]) for index in range(4)]
    only_three = _dial("only-three", [_turn("u", {"a": "1", "b": "2", "c": "3"})])
    both = _dial(
        "both",
        [
            _turn("u", {"a": "1", "b": "2", "c": "3"}),
            _turn("again", {"a": "1", "b": "2", "c": "3", "d": "4"}),
        ],
    )
    selected, meta = select_probe([*only_one, only_three, both], seed=20261216, per_stratum=2, noop_cap=0)
    ids = [item["dialogue_id"] for item in selected]
    assert len(ids) == len(set(ids))
    assert meta["fill_order"][0] == "2"
    chosen = {item["dialogue_id"]: item["stratum"] for item in selected}
    assert chosen["both"] == ">=3"
    assert "both" not in [item["dialogue_id"] for item in selected if item["stratum"] == "1"]
    assert meta["strata"][">=3"]["taken"] == 2


def test_width_lock_uses_a_strict_five_percent_cutoff():
    assert lock_slot_width([16] * 95 + [17] * 5)[0] == 16
    assert lock_slot_width([16] * 94 + [17] * 6)[0] == 32
    assert lock_slot_width([]) == (16, 0.0)


def test_step_split_and_scoring_ignore_case_without_fuzzy_repair():
    assert split_steps(32, 3) == [11, 11, 10]
    try:
        split_steps(2, 3)
    except ValueError:
        pass
    else:
        raise AssertionError("S < n was accepted")
    scored = score_prediction(
        ["hotel-area", "hotel-name"],
        {"hotel-area": "Don't Care", "hotel-name": "Lensfield"},
        [
            {"value": "dontcare", "has_eos": True, "invalid": False, "incomplete": False, "overflow": False},
            {"value": "lens field", "has_eos": True, "invalid": False, "incomplete": False, "overflow": False},
        ],
    )
    assert scored["slots"][0]["correct"]
    assert not scored["slots"][1]["correct"]
    assert scored["slots"][0]["kind"] == "dontcare"
    newline = score_prediction(
        ["hotel-area"],
        {"hotel-area": "east"},
        [{"value": "East\n", "has_eos": True, "invalid": True, "incomplete": False, "overflow": False}],
    )
    assert newline["slots"][0]["correct"]
    assert not newline["slots"][0]["invalid"]


def test_debug_values_include_clear_from_full_state_diff():
    dialogue = _dial(
        "train",
        [
            _turn("book east", {"hotel-area": "east"}),
            _turn("cancel the area", {}),
        ],
    )
    assert changed_values(dialogue) == ["east", "CLEAR"]


def test_serial_denoise_does_not_write_future_slots(tmp_path=None):
    vendor = "/data/lxy/agent_memory/gmem_research/vendor"
    scheduler_cls, transfer, sample = load_vendor_kernels(vendor)

    class Model:
        def __call__(self, input_ids, attention_mask, use_cache=False):
            logits = torch.zeros(input_ids.shape[0], input_ids.shape[1], 12)
            logits[..., 5] = 4
            return SimpleNamespace(logits=logits)

    mask = 1
    canvas = [9, 9, mask, mask, 8, 7, 7, mask, mask, 8]
    # Writable region is only the first slot. The second slot stays masked.
    filled, _commits, forwards = denoise_spans(
        Model(),
        canvas,
        writable=[2, 3],
        steps=4,
        mask_id=mask,
        banned=[],
        scheduler=scheduler_cls(),
        get_num_transfer_tokens=transfer,
        sample_tokens=sample,
        device=torch.device("cpu"),
    )
    assert forwards > 0
    assert filled[2:4] == [5, 5]
    assert filled[7:9] == [mask, mask]
    assert filled[:2] == [9, 9]
    assert filled[4] == 8 and filled[5:7] == [7, 7]
    assert len(filled) == len(canvas)


def test_probe_refuses_to_start_outside_tmux(monkeypatch, tmp_path):
    monkeypatch.delenv("TMUX", raising=False)
    from gmem.experiment.e1_run import execute_e1

    code = execute_e1({"paths": {}, "data_seed": 1}, tmp_path, resume=False)
    assert code == ExitCode.PROTOCOL
    assert os.environ.get("TMUX") is None
