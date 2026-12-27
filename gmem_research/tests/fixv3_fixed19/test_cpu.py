"""CPU tests for fixed-position decoding."""

from __future__ import annotations

import json

import pytest
import torch

from gmem.fixv3_fixed19 import engine, extract, guard
from gmem.fixv3_fixed19.metrics import route
from gmem.fixv3_fixed19.util import Hold, load_config
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class Logits:
    def __init__(self, rows):
        self.rows = rows
        self.ndim = 2
        self.shape = (len(rows), len(rows[0]))

    def __getitem__(self, idx):
        if isinstance(idx, list):
            return Logits([self.rows[i] for i in idx])
        return self.rows[idx]

    def float(self):
        return self

    def isfinite(self):
        return self

    def all(self):
        return self

    def item(self):
        return True


def canvas():
    ids = [9] * 4 + [5] * 96 + [8] + [5] * 96
    slots = [list(range(4, 100)), list(range(101, 197))]
    return ids, slots


def natural_positions(ids, slots, aligned, choose):
    x = list(ids)
    positions = []
    for t in range(1, 65):
        free = [q for s in slots for q in s if x[q] == 5]
        ranked = sorted([(*choose(aligned(x)[q]), q) for q in free], key=lambda a: (a[0], a[2]))
        commits = [[q, v] for _h, v, q in ranked[:3]]
        positions.append([q for q, _v in commits])
        for q, v in commits:
            x[q] = v
    return positions


def make(p, token_at_p=220):
    calls = {"n": 0, "seen": []}

    def aligned(x):
        calls["n"] += 1
        calls["seen"].append(list(x))
        rows = []
        for i, tok in enumerate(x):
            row = torch.full((256,), -8.0)
            if i == p and tok == 5:
                row[token_at_p] = 12.0
            else:
                row[7 + (i % 3)] = 4.0
            rows.append(row)
        return Logits(rows)

    def choose(row):
        scores = row.detach().float().clone()
        log_probs = torch.log_softmax(scores, dim=-1)
        probs = log_probs.exp()
        finite = torch.isfinite(log_probs)
        entropy = float(-(probs[finite] * log_probs[finite]).sum().item())
        return entropy, int(torch.argmax(scores).item())

    return aligned, choose, calls


def test_config_and_route():
    cfg = load_config(ROOT / "configs/ab/fixv3_fixed19.yaml")
    assert cfg["arms"] == ["Fixed-J0", "Fixed-T1"]
    assert route(9, 4, 1) == "POSITION_DEPENDENCE"
    assert route(9, 5, 0) == "MIXED_REPORT_ONLY"
    assert route(10, 4, 0) == "POSITION_DEPENDENCE"
    assert route(4, 10, 0) == "PERSISTENT_UNDER_FIXED_POSITIONS"
    assert route(4, 9, 1) == "MIXED_REPORT_ONLY"
    assert route(12, 0, 2) == "READABILITY_LIMITED"
    assert route(0, 0, 14) == "READABILITY_LIMITED"
    with pytest.raises(Hold):
        route(1, 1, 1)


def test_fixed_j0_reproduces_natural_and_t1_edits_once():
    ids, slots = canvas()
    p = slots[0][95]
    aligned, choose, calls = make(p)
    positions = natural_positions(ids, slots, aligned, choose)
    t_star = next(t for t, trip in enumerate(positions, 1) if p in trip)
    digest = lambda xs: str(xs[p])
    calls["n"], calls["seen"] = 0, []
    j0 = engine.decode_arm(ids, slots, "Fixed-J0", p, t_star, positions, aligned, choose, {5}, digest)
    assert j0["forwards"] == 64 and calls["n"] == 64
    assert all(r["shadow_commits"] == r["commits"] for r in j0["rounds"])
    t1 = engine.decode_arm(ids, slots, "Fixed-T1", p, t_star, positions, aligned, choose, {5}, digest)
    assert sum(len(r["edits"]) for r in t1["rounds"]) == 1
    assert t1["rounds"][t_star - 1]["edits"] == [[p, 220, 2]]
    assert t1["final"][p] == 2 and j0["final"][p] == 220
    if t_star < 64:
        assert calls["seen"][64 + t_star][p] == 2


def test_changed_logits_change_written_id_without_changing_positions():
    ids, slots = canvas()
    p = slots[0][95]
    aligned, choose, _ = make(p, 220)
    positions = natural_positions(ids, slots, aligned, choose)
    t_star = next(t for t, trip in enumerate(positions, 1) if p in trip)
    aligned2, choose2, _ = make(p, 221)
    with pytest.raises(Hold):
        engine.decode_arm(ids, slots, "Fixed-J0", p, t_star, positions, aligned2, choose2, {5}, lambda xs: "x")
    # A non-edit position can change its written id when only the logits change.
    other = next(q for q in positions[0] if q != p)
    def aligned3(x):
        rows = []
        for i, tok in enumerate(x):
            row = torch.full((256,), -8.0)
            if i == p and tok == 5:
                row[220] = 12.0
            elif i == other and tok == 5:
                row[33] = 12.0
            else:
                row[7 + (i % 3)] = 4.0
            rows.append(row)
        return Logits(rows)
    got = engine.decode_arm(ids, slots, "Fixed-J0", p, t_star, positions, aligned3, choose, {5}, lambda xs: "x")
    written = [v for r in got["rounds"] for q, v in r["commits"] if q == other]
    assert written == [33]


def test_position_line_ignores_token_column():
    rec = {"seq": 2, "arms": {"J0": {"rounds": [{"commits": [[10, 7], [11, 8], [12, 9]]}] * 64}}}
    a = extract.position_line(rec)
    rec["arms"]["J0"]["rounds"][0]["commits"][0][1] = 99
    assert extract.position_line(rec) == a
    assert set(json.loads(a)) == {"seq", "positions"}


def test_missing_natural_220_fails():
    ids, slots = canvas()
    p = slots[0][95]
    aligned, choose, _ = make(p, 220)
    positions = natural_positions(ids, slots, aligned, choose)
    t_star = next(t for t, trip in enumerate(positions, 1) if p in trip)
    aligned2, choose2, _ = make(p, 7)
    with pytest.raises(Hold):
        engine.decode_arm(ids, slots, "Fixed-T1", p, t_star, positions, aligned2, choose2, {5}, lambda xs: "x")


def test_guard_blocks_history_and_write_only_read(tmp_path):
    allowed = tmp_path / "allowed"
    hist = tmp_path / "requests"
    allowed.mkdir()
    hist.mkdir()
    (hist / "002.json").write_text("{}", encoding="utf-8")
    (allowed / "ok.txt").write_text("x", encoding="utf-8")
    guard.install(read=[allowed], write=[allowed], guarded=[tmp_path])
    try:
        (allowed / "ok.txt").read_text(encoding="utf-8")
        with pytest.raises(PermissionError):
            (hist / "002.json").read_text(encoding="utf-8")
    finally:
        guard._S["on"] = False


def test_explicit_empty_visible_is_not_unset(monkeypatch):
    from gmem.fixv3_fixed19 import dispatch
    monkeypatch.setattr(dispatch.subprocess, "run", lambda *a, **k: type("R", (), {"stdout": "0, GPU-a, 80000, NVIDIA A100\n1, GPU-b, 70000, NVIDIA A100\n"})())
    assert [d["uuid"] for d in dispatch.devices("__UNSET__")] == ["GPU-a", "GPU-b"]
    assert dispatch.devices("") == []
