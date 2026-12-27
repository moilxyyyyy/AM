"""Supplemental tests for the corrected edit-round boundary."""

from __future__ import annotations

import copy

import pytest
import torch

from replay_fixed import Reject, canvases_for_arm, check_prefix
from gmem.fixv3_fixed19 import engine


class Logits:
    def __init__(self, rows):
        self.rows = rows
        self.ndim = 2
        self.shape = (len(rows), len(rows[0]))

    def __getitem__(self, idx):
        return Logits([self.rows[i] for i in idx]) if isinstance(idx, list) else self.rows[idx]

    def float(self):
        return self

    def isfinite(self):
        return self

    def all(self):
        return self

    def item(self):
        return True


def digest(xs):
    return __import__("hashlib").sha256(",".join(map(str, xs)).encode()).hexdigest()


def setup(token_after=None):
    ids = [9] * 4 + [5] * 96 + [8] + [5] * 96
    slots = [list(range(4, 100)), list(range(101, 197))]
    p = slots[0][95]

    def aligned(x):
        rows = []
        for i, tok in enumerate(x):
            row = torch.full((256,), -8.0)
            if i == p and tok == 5:
                row[220] = 12.0
            elif token_after is not None and tok == 5:
                row[token_after] = 6.0
                row[7] = 4.0
            else:
                row[7 + (i % 3)] = 4.0
            rows.append(row)
        return Logits(rows)

    def choose(row):
        scores = row.detach().float().clone()
        logp = torch.log_softmax(scores, dim=-1)
        prob = logp.exp()
        finite = torch.isfinite(logp)
        ent = float(-(prob[finite] * logp[finite]).sum().item())
        return ent, int(torch.argmax(scores).item())

    x = list(ids)
    positions = []
    for _t in range(64):
        free = [q for s in slots for q in s if x[q] == 5]
        ranked = sorted([(*choose(aligned(x)[q]), q) for q in free], key=lambda a: (a[0], a[2]))
        commits = [[q, v] for _h, v, q in ranked[:3]]
        positions.append([q for q, _v in commits])
        for q, v in commits:
            x[q] = v
    t_star = next(t for t, trip in enumerate(positions, 1) if p in trip)
    arms = {}
    for arm in ("Fixed-J0", "Fixed-T1"):
        got = engine.decode_arm(ids, slots, arm, p, t_star, positions, aligned, choose, {5}, digest)
        arms[arm] = got
    return ids, slots, p, t_star, arms


def built(ids, slots, p, t_star, arms):
    return (
        canvases_for_arm(ids, slots, {"rounds": arms["Fixed-J0"]["rounds"]}, "Fixed-J0", p, t_star, digest),
        canvases_for_arm(ids, slots, {"rounds": arms["Fixed-T1"]["rounds"]}, "Fixed-T1", p, t_star, digest),
    )


def test_normal_prefix_and_single_edit():
    ids, slots, p, t_star, arms = setup()
    j0b, t1b = built(ids, slots, p, t_star, arms)
    assert check_prefix(arms["Fixed-J0"]["rounds"], arms["Fixed-T1"]["rounds"], j0b, t1b, p, t_star, digest)
    assert arms["Fixed-J0"]["rounds"][t_star - 1]["z_sha256"] != arms["Fixed-T1"]["rounds"][t_star - 1]["z_sha256"]


def test_missing_edit_rejected():
    ids, slots, p, t_star, arms = setup()
    arms["Fixed-T1"]["rounds"][t_star - 1]["edits"] = []
    with pytest.raises(Reject):
        canvases_for_arm(ids, slots, {"rounds": arms["Fixed-T1"]["rounds"]}, "Fixed-T1", p, t_star, digest)


def test_extra_edit_rejected():
    ids, slots, p, t_star, arms = setup()
    later = min(t_star, 63)
    arms["Fixed-T1"]["rounds"][later]["edits"] = [[p, 220, 2]]
    with pytest.raises(Reject):
        canvases_for_arm(ids, slots, {"rounds": arms["Fixed-T1"]["rounds"]}, "Fixed-T1", p, t_star, digest)


def test_wrong_edit_position_rejected():
    ids, slots, p, t_star, arms = setup()
    arms["Fixed-T1"]["rounds"][t_star - 1]["edits"] = [[p - 1, 220, 2]]
    with pytest.raises(Reject):
        canvases_for_arm(ids, slots, {"rounds": arms["Fixed-T1"]["rounds"]}, "Fixed-T1", p, t_star, digest)


def test_edit_log_mismatch_rejected():
    ids, slots, p, t_star, arms = setup()
    j0b, t1b = built(ids, slots, p, t_star, arms)
    t1b[t_star - 1]["z"] = list(t1b[t_star - 1]["y"])
    with pytest.raises(Reject):
        check_prefix(arms["Fixed-J0"]["rounds"], arms["Fixed-T1"]["rounds"], j0b, t1b, p, t_star, digest)


def live_argmax_ok(row):
    by = {q: v for q, v, _h in row["rank"]}
    if [v for _q, v in row["commits"]] != [by[q] for q, _v in row["commits"]]:
        raise Reject("commit is not live argmax")
    if row["check_ids"] != [v for _q, v in row["commits"]]:
        raise Reject("check_ids differ from commits")


def test_post_edit_historical_token_rejected():
    ids, slots, p, t_star, arms = setup()
    row = arms["Fixed-T1"]["rounds"][min(t_star, 63)]
    q, v = row["commits"][0]
    row["commits"][0] = [q, 99 if v != 99 else 98]
    with pytest.raises(Reject):
        live_argmax_ok(row)


def test_post_edit_natural_top3_positions_rejected():
    ids, slots, p, t_star, arms = setup()
    row = arms["Fixed-T1"]["rounds"][min(t_star, 63)]
    shadow_pos = [q for q, _v in row["shadow_commits"]]
    row["fixed_positions"] = shadow_pos if shadow_pos != row["fixed_positions"] else list(reversed(row["fixed_positions"]))
    arms["Fixed-J0"]["rounds"][min(t_star, 63)]["fixed_positions"] = list(arms["Fixed-J0"]["rounds"][min(t_star, 63)]["fixed_positions"])
    if row["fixed_positions"] == arms["Fixed-J0"]["rounds"][min(t_star, 63)]["fixed_positions"]:
        row["fixed_positions"] = list(reversed(row["fixed_positions"]))
    j0b, t1b = built(ids, slots, p, t_star, arms)
    with pytest.raises(Reject):
        check_prefix(arms["Fixed-J0"]["rounds"], arms["Fixed-T1"]["rounds"], j0b, t1b, p, t_star, digest)


def test_same_and_different_post_edit_tokens_allowed():
    ids, slots, p, t_star, arms = setup()
    j0b, t1b = built(ids, slots, p, t_star, arms)
    check_prefix(arms["Fixed-J0"]["rounds"], arms["Fixed-T1"]["rounds"], j0b, t1b, p, t_star, digest)
    # A later round may keep identical natural ids or diverge; neither case is rejected by the prefix rule.
    later = arms["Fixed-J0"]["rounds"][min(t_star, 63)]["commits"]
    other = copy.deepcopy(arms["Fixed-T1"]["rounds"])
    other[min(t_star, 63)]["commits"] = copy.deepcopy(later)
    check_prefix(arms["Fixed-J0"]["rounds"], other, j0b, t1b, p, t_star, digest)
    other[min(t_star, 63)]["commits"] = [[q, v + 1] for q, v in later]
    check_prefix(arms["Fixed-J0"]["rounds"], other, j0b, t1b, p, t_star, digest)


def test_mask_mismatch_rejected():
    ids, slots, p, t_star, arms = setup()
    j0b, t1b = built(ids, slots, p, t_star, arms)
    t1b[0]["x"][slots[0][0]] = 7
    with pytest.raises(Reject):
        check_prefix(arms["Fixed-J0"]["rounds"], arms["Fixed-T1"]["rounds"], j0b, t1b, p, t_star, digest)


def test_end_to_end_sixty_four_rounds():
    ids, slots, p, t_star, arms = setup()
    assert arms["Fixed-J0"]["forwards"] == arms["Fixed-T1"]["forwards"] == 64
    j0b, t1b = built(ids, slots, p, t_star, arms)
    check_prefix(arms["Fixed-J0"]["rounds"], arms["Fixed-T1"]["rounds"], j0b, t1b, p, t_star, digest)
    assert sum(len(r["edits"]) for r in arms["Fixed-T1"]["rounds"]) == 1
    assert sum(len(r["edits"]) for r in arms["Fixed-J0"]["rounds"]) == 0
