"""§3.2 and §3.4: old defect, fixed behaviour, independent judge, counterfactuals. CPU only."""

from __future__ import annotations

import copy
import json
import os
import random

import pytest

from cases import CFG, EOS, EXPECTED_ACTIVE, EXPECTED_FIXED_IDS, FIXED_DRAWS, FIXED_EXAMPLE, MASK, FakeRNG, make_canvas
from gmem.ab.noise import CanvasError, apply_dlm_noise_fixed, validate_canvas
from gmem.ab.oracle import judge
from gmem.experiment.h_explore_loss import apply_dlm_noise


def active_positions(out):
    return [i for i, flag in enumerate(out["active"]) if flag]


def run_both(example, draws, ranges=()):
    rngs = [FakeRNG(draws, ranges) for _ in range(3)]
    old = apply_dlm_noise(example, MASK, rngs[0], CFG)
    new = apply_dlm_noise_fixed(example, MASK, rngs[1], CFG)
    want = judge(example, rngs[2], MASK, CFG)
    for rng in rngs:
        rng.assert_consumed()
    assert new["ids"] == want["ids"] and new["active"] == want["active"]
    assert new["current_slot"] == want["current"] and new["forced_full"] == want["forced_full"]
    assert old["active"] == new["active"]
    assert (old["serial"], old["current_slot"], old["forced_full"], old["n_active"]) == (new["serial"], new["current_slot"], new["forced_full"], new["n_active"])
    return old, new


def test_old_function_keeps_unmasked_positions_masked():
    """Positive assertion of the historical wrong signature, so it cannot silently change."""
    old = apply_dlm_noise(FIXED_EXAMPLE, MASK, FakeRNG(FIXED_DRAWS), CFG)
    assert old["ids"] == [80, 5, 5, 5, 5, 5, 81, 5, 5, 5, 5, 5]
    assert active_positions(old) == EXPECTED_ACTIVE


def test_fixed_function_shows_truth_at_unmasked_positions():
    example = copy.deepcopy(FIXED_EXAMPLE)
    old, new = run_both(example, FIXED_DRAWS)
    assert new["ids"] == EXPECTED_FIXED_IDS
    assert active_positions(new) == EXPECTED_ACTIVE and new["serial"] is False
    assert example == FIXED_EXAMPLE


THREE = make_canvas([[10, 11], [20, 21], [30]], 5)
HALF = [0.9, 0.5]  # not explicit full, t = 0.525


def draws_for(width_positions, low):
    return [0.1 if p in low else 0.9 for p in width_positions]


@pytest.mark.parametrize("current", [0, 1, 2])
def test_serial_slot_first_middle_last(current):
    pool = THREE["holes"][current]
    old, new = run_both(THREE, [0.1, *HALF, *draws_for(pool, {pool[0]})], [current])
    for index, hole in enumerate(THREE["holes"]):
        visible = [new["ids"][p] for p in hole]
        if index < current:
            assert visible == [THREE["truth"][p] for p in hole]
        elif index > current:
            assert visible == [MASK] * len(hole)
    assert active_positions(new) == [pool[0]]
    assert old["ids"] == new["ids"]  # the serial branch was already correct


@pytest.mark.parametrize("mode", ["FULL", "PLAN", "FILL"])
def test_single_hole_modes_have_no_serial_draw(mode):
    example = make_canvas([[10, 11, 12]], 8, mode=mode)
    hole = example["holes"][0]
    old, new = run_both(example, [*HALF, *draws_for(hole, {hole[1]})])
    assert not new["serial"] and active_positions(new) == [hole[1]]
    assert [new["ids"][p] for p in hole if p != hole[1]] == [example["truth"][p] for p in hole if p != hole[1]]
    assert all(old["ids"][p] == MASK for p in hole)


def test_explicit_full_and_natural_full_are_identical_before_and_after():
    hole_positions = [p for hole in FIXED_EXAMPLE["holes"] for p in hole]
    old, new = run_both(FIXED_EXAMPLE, [0.9, 0.1])
    assert old["ids"] == new["ids"] and not new["forced_full"] and new["n_active"] == len(hole_positions)
    old, new = run_both(FIXED_EXAMPLE, [0.9, 0.9, 0.99, *[0.0] * len(hole_positions)])
    assert old["ids"] == new["ids"] and not new["forced_full"] and new["n_active"] == len(hole_positions)


@pytest.mark.parametrize("low", [set(), {4, 5}])
def test_nothing_or_only_tail_selected_falls_back_to_full(low):
    pool = [p for hole in FIXED_EXAMPLE["holes"] for p in hole]
    old, new = run_both(FIXED_EXAMPLE, [0.9, *HALF, *draws_for(pool, low)])
    assert new["forced_full"] and new["n_active"] == len(pool) and old["ids"] == new["ids"]


def test_only_first_eos_selected_is_not_a_fallback():
    pool = [p for hole in FIXED_EXAMPLE["holes"] for p in hole]
    _old, new = run_both(FIXED_EXAMPLE, [0.9, *HALF, *draws_for(pool, {3})])
    assert not new["forced_full"] and active_positions(new) == [3]
    assert new["ids"][1:3] == [10, 11]


def test_zero_length_tail():
    example = make_canvas([[10, 11]], 3)
    validate_canvas(example, MASK, EOS, CFG)
    hole = example["holes"][0]
    _old, new = run_both(example, [*HALF, *draws_for(hole, {hole[0]})])
    assert new["ids"][hole[1]] == 11 and new["ids"][hole[2]] == EOS


@pytest.mark.parametrize(
    "mutate",
    [
        lambda e: e["holes"][0].pop(),
        lambda e: e["holes"][1].append(e["holes"][0][0]),
        lambda e: e["ids"].__setitem__(1, 7),
        lambda e: e["truth"].__setitem__(1, MASK),
        lambda e: e["truth"].__setitem__(4, 33),
        lambda e: e["weights"].__setitem__(4, 0.5),
        lambda e: e["truth"].__setitem__(0, 99),
        lambda e: e["holes"][0].extend([99]),
    ],
)
def test_outer_validator_rejects_bad_canvases(mutate):
    example = copy.deepcopy(FIXED_EXAMPLE)
    validate_canvas(example, MASK, EOS, CFG)
    mutate(example)
    with pytest.raises(CanvasError):
        validate_canvas(example, MASK, EOS, CFG)


def test_mask_equal_to_eos_is_rejected():
    with pytest.raises(CanvasError):
        validate_canvas(copy.deepcopy(FIXED_EXAMPLE), EOS, EOS, CFG)


def random_canvases(count=1000, seed=42):
    rng = random.Random(seed)
    for case in range(count):
        n_slots = case % 6 + 1
        width = rng.randint(2, 32)
        bodies = [[rng.randint(10, 79) for _ in range(rng.randint(1, width - 1))] for _ in range(n_slots)]
        mode = "FILL" if n_slots > 1 else ("FULL", "PLAN", "FILL")[case // 6 % 3]
        yield case, make_canvas(bodies, width, mode=mode)


def test_thousand_random_canvases_match_the_independent_judge():
    stats = {"cases": 0, "serial": 0, "partial": 0, "partial_only_eos_or_tail_visible": 0, "partial_content_visible": 0, "partial_two_or_more_slots_content_visible": 0, "differs_from_old": 0}
    for case, example in random_canvases():
        validate_canvas(example, MASK, EOS, CFG)
        frozen = copy.deepcopy(example)
        a, b, c = random.Random(case), random.Random(case), random.Random(case)
        old = apply_dlm_noise(example, MASK, a, CFG)
        new = apply_dlm_noise_fixed(example, MASK, b, CFG)
        want = judge(example, c, MASK, CFG)
        assert new["ids"] == want["ids"] and new["active"] == want["active"] == old["active"]
        assert a.getstate() == b.getstate() == c.getstate() and example == frozen
        visible = want["pool"] - want["masked"]
        expected_diff = set() if new["serial"] else set(visible)
        assert {p for p, (x, y) in enumerate(zip(old["ids"], new["ids"])) if x != y} == expected_diff
        stats["cases"] += 1
        stats["serial"] += new["serial"]
        stats["differs_from_old"] += bool(expected_diff)
        if visible:
            stats["partial"] += 1
            content = [{p for p in hole[: [example["truth"][q] for q in hole].index(EOS)]} for hole in example["holes"]]
            shown = sum(bool(visible & c_) for c_ in content)
            stats["partial_only_eos_or_tail_visible"] += shown == 0
            stats["partial_content_visible"] += shown >= 1
            stats["partial_two_or_more_slots_content_visible"] += shown >= 2
    assert stats["cases"] == 1000 and all(stats.values())
    target = os.environ.get("AB_TEST_OUT")
    if target:
        with open(os.path.join(target, "random_canvas_summary.json"), "w", encoding="utf-8") as handle:
            json.dump({"seed": 42, **stats}, handle, indent=1, sort_keys=True)


def paired(example, mutated, seed):
    a = apply_dlm_noise_fixed(example, MASK, random.Random(seed), CFG)
    b = apply_dlm_noise_fixed(mutated, MASK, random.Random(seed), CFG)
    return a, b


def content_positions(example):
    return [p for hole in example["holes"] for p in hole if 10 <= example["truth"][p] <= 79]


def with_truth(example, positions, value=42):
    mutated = copy.deepcopy(example)
    for p in positions:
        mutated["truth"][p] = value if example["truth"][p] != value else value + 1
    return mutated


def test_counterfactuals_on_model_visible_input():
    example = make_canvas([[10, 11, 12], [20, 21, 22], [30, 31, 32]], 6)
    seen = {"active": 0, "visible": 0, "future": 0, "past": 0}
    for seed in range(400):
        base = apply_dlm_noise_fixed(example, MASK, random.Random(seed), CFG)
        want = judge(example, random.Random(seed), MASK, CFG)
        content = content_positions(example)
        hidden = [p for p in content if want["roles"][p] == "participating_masked"]
        shown = [p for p in content if want["roles"][p] == "participating_visible"]
        if hidden:
            _, other = paired(example, with_truth(example, hidden), seed)
            assert other["ids"] == base["ids"] and other["active"] == base["active"]
            seen["active"] += 1
        if shown:
            _, other = paired(example, with_truth(example, shown), seed)
            assert [p for p, (x, y) in enumerate(zip(base["ids"], other["ids"])) if x != y] == shown
            assert other["active"] == base["active"]
            seen["visible"] += 1
        future = [p for p in content if want["roles"][p] == "serial_future"]
        if future:
            mutated = with_truth(example, future)
            _, other = paired(example, mutated, seed)
            assert other["ids"] == base["ids"] and other["active"] == base["active"]
            assert all(mutated["truth"][p] == example["truth"][p] for p, flag in enumerate(base["active"]) if flag)
            seen["future"] += 1
        past = [p for p in content if want["roles"][p] == "serial_done"]
        if past:
            _, other = paired(example, with_truth(example, past), seed)
            assert [p for p, (x, y) in enumerate(zip(base["ids"], other["ids"])) if x != y] == past
            seen["past"] += 1
    assert all(seen.values()), seen
