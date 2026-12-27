"""CPU tests for FIXV3_TAIL19_01. No model weights and no writes into historical directories."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import torch

from gmem.fixv3_tail19 import audit, engine, guard, metrics
from gmem.fixv3_tail19.util import Hold, load_config, require
from gmem.models.sampler_v3 import run_infill

ROOT = Path(__file__).resolve().parents[2]
CFG = ROOT / "configs" / "ab" / "fixv3_tail19.yaml"


def digest(ids):
    return str(len(ids)) + ":" + ",".join(map(str, ids[:4]))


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


def make_aligned(vocab=32):
    calls = {"n": 0, "seen": []}

    def aligned(x):
        calls["n"] += 1
        calls["seen"].append(list(x))
        rows = []
        for i, tok in enumerate(x):
            row = torch.zeros(vocab)
            # Prefer a deterministic non-special token derived from position and current canvas.
            choice = 7 + ((i + sum(x[:3])) % 5)
            row[choice] = 4.0
            row[2] = 1.0
            if tok != 5:
                row[tok] = 8.0
            rows.append(row)
        return Logits(rows)

    return aligned, calls


def choose_factory(banned):
    def choose(row):
        scores = row.detach().float().clone()
        for token in banned:
            if token != 2 and 0 <= token < scores.numel():
                scores[token] = float("-inf")
        log_probs = torch.log_softmax(scores, dim=-1)
        probs = log_probs.exp()
        finite = torch.isfinite(log_probs)
        entropy = float(-(probs[finite] * log_probs[finite]).sum().item())
        best = int(torch.argmax(scores).item())
        return entropy, best

    return choose


def canvas():
    ids = [9] * 8 + [5] * 96 + [8] + [5] * 96
    slots = [list(range(8, 104)), list(range(105, 201))]
    return ids, slots


def test_config_rejects_unknown_and_changed_values(tmp_path):
    cfg = load_config(CFG)
    assert cfg["seed"] == 42 and cfg["arms"] == ["J0", "T1"]
    bad = tmp_path / "bad.yaml"
    bad.write_text(CFG.read_text(encoding="utf-8") + "extra: 1\n", encoding="utf-8")
    with pytest.raises(Hold):
        load_config(bad)
    changed = tmp_path / "changed.yaml"
    changed.write_text(CFG.read_text(encoding="utf-8").replace("seed: 42", "seed: 7"), encoding="utf-8")
    with pytest.raises(Hold):
        load_config(changed)


def test_j0_matches_run_infill_for_64_rounds():
    ids, slots = canvas()
    banned = {0, 1, 5}
    p = slots[0][95]
    calls = {"n": 0}

    def aligned(x):
        calls["n"] += 1
        rows = []
        for i, tok in enumerate(x):
            row = torch.full((256,), -8.0)
            if i == p and tok == 5:
                row[220] = 12.0
            else:
                row[7 + (i % 3)] = 4.0
            rows.append(row)
        return Logits(rows)

    choose = choose_factory(banned)
    x = list(ids)
    t_star = None
    for t in range(1, 65):
        free = [q for s in slots for q in s if x[q] == 5]
        ranked = sorted([(*choose(aligned(x)[q]), q) for q in free], key=lambda a: (a[0], a[2]))
        commits = [[q, v] for _h, v, q in ranked[:3]]
        if [p, 220] in commits:
            t_star = t
            break
        for q, v in commits:
            x[q] = v
    assert t_star is not None
    calls["n"] = 0
    got = engine.decode_arm(ids, slots, "J0", p, t_star, aligned, choose, banned, digest)
    calls2 = {"n": 0}

    def aligned2(x):
        calls2["n"] += 1
        return aligned(x)

    out, trace = run_infill(ids, slots, 5, 64, "joint", aligned2, choose)
    assert got["forwards"] == 64 and calls2["n"] == 64
    assert got["forwards"] == 64 and got["edits"] == 0
    assert [got["final"][p] for s in slots for p in s] == [out[p] for s in slots for p in s]
    assert [ [q for q, _v in r["commits"]] for r in got["rounds"]] == [list(changed) for _a, changed in trace]
    assert sum(len(r["rank"]) for r in got["rounds"]) == 6240


def test_t1_edits_once_and_next_forward_sees_z():
    ids, slots = canvas()
    banned = {0, 1, 5}
    p = slots[0][95]
    calls = {"n": 0, "seen": []}

    def aligned_p(x):
        calls["n"] += 1
        calls["seen"].append(list(x))
        rows = []
        for i, tok in enumerate(x):
            row = torch.full((256,), -8.0)
            # Position p is the lowest-entropy free position and prefers 220 until it is written.
            if i == p and tok == 5:
                row[220] = 12.0
            else:
                row[7 + (i % 3)] = 4.0
            row[2] = -2.0
            rows.append(row)
        return Logits(rows)

    def choose_real(row):
        scores = row.detach().float().clone()
        log_probs = torch.log_softmax(scores, dim=-1)
        probs = log_probs.exp()
        finite = torch.isfinite(log_probs)
        entropy = float(-(probs[finite] * log_probs[finite]).sum().item())
        return entropy, int(torch.argmax(scores).item())

    # Discover the natural round on which p is committed as 220, then edit on that round.
    x = list(ids)
    t_star = None
    for t in range(1, 65):
        free = [q for s in slots for q in s if x[q] == 5]
        ranked = sorted([(*choose_real(aligned_p(x)[q]), q) for q in free], key=lambda a: (a[0], a[2]))
        commits = [[q, v] for _h, v, q in ranked[:3]]
        if [p, 220] in commits:
            t_star = t
            break
        for q, v in commits:
            x[q] = v
    assert t_star is not None
    calls["n"], calls["seen"] = 0, []
    got = engine.decode_arm(ids, slots, "T1", p, t_star, aligned_p, choose_real, {5}, digest)
    assert got["edits"] == 1
    assert [p, 220] in got["rounds"][t_star - 1]["commits"]
    assert got["rounds"][t_star - 1]["edits"] == [[p, 220, 2]]
    assert all(r["edits"] == [] for r in got["rounds"] if r["t"] != t_star)
    assert calls["seen"][t_star][p] == 2
    assert got["final"][p] == 2
    j0 = engine.decode_arm(ids, slots, "J0", p, t_star, aligned_p, choose_real, {5}, digest)
    assert j0["rounds"][t_star - 1]["y_sha256"] == got["rounds"][t_star - 1]["y_sha256"]
    assert j0["final"][p] == 220


def test_edit_rejects_wrong_round_and_missing_commit():
    ids, slots = canvas()
    aligned, _ = make_aligned()
    choose = choose_factory({5})
    with pytest.raises(Hold):
        engine.decode_arm(ids, slots, "T1", slots[0][94], 5, aligned, choose, {5}, digest)
    with pytest.raises(Hold):
        engine.decode_arm(ids, slots, "T1", slots[0][95], 5, aligned, choose, {5}, digest)


def test_close_regex_empty_scope_and_first_string():
    pattern = r'\["(?:[^"\\\x00-\x1F]|\\["\\/bfnrt]|\\u[0-9a-fA-F]{4})+","(?:[^"\\\x00-\x1F]|\\["\\/bfnrt]|\\u[0-9a-fA-F]{4})+",(null|"(?:[^"\\\x00-\x1F]|\\["\\/bfnrt]|\\u[0-9a-fA-F]{4})+")\]'
    text = '["Walk","habit",""]'
    item, err = audit.parse_slot(text)
    assert item == ["Walk", "habit", ""] and err is None
    import re
    assert re.fullmatch(pattern, text) is None
    assert metrics.first_string('["a\\"b","lab",null]') == 'a"b'
    assert metrics.first_string('["unterminated') is None
    assert metrics.readable('["User"]') == "SHORT"
    assert metrics.readable("nope") == "MISSING"
    assert metrics.classify('["alpha","l",null]', '["beta","l",null]') == "CHANGE"
    assert metrics.classify('["alpha","l",null]', "xx") == "LOSS"
    assert metrics.classify("xx", '["alpha","l",null]') == "GAIN"
    assert metrics.classify("xx", "yy") == "UNKNOWN"
    assert metrics.classify('["alpha","l",null]', '["alpha","m",null]') == "SAME"


def test_decision_thresholds():
    assert metrics.decide(False, 9, 0, 0, 0, 19, 19, 0, 0) == "HOLD"
    assert metrics.decide(True, 5, 0, 0, 0, 19, 19, 0, 0) == "CROSS_SLOT_VALUE_SENSITIVE"
    assert metrics.decide(True, 4, 0, 0, 0, 19, 19, 0, 0) == "MIXED_OR_UNRESOLVED"
    assert metrics.decide(True, 1, 5, 0, 0, 19, 19, 0, 0) == "LOCAL_OR_READABILITY_SENSITIVE"
    assert metrics.decide(True, 0, 0, 0, 0, 12, 12, 3, 3) == "WEAK_VISIBLE_EFFECT"
    assert metrics.decide(True, 0, 0, 0, 0, 11, 12, 0, 0) == "MIXED_OR_UNRESOLVED"
    assert metrics.decide(True, 2, 0, 0, 0, 19, 19, 0, 0) == "MIXED_OR_UNRESOLVED"
    assert metrics.decide(True, 1, 0, 0, 0, 19, 19, 0, 0) == "WEAK_VISIBLE_EFFECT"


def test_guard_separates_write_from_read_and_blocks_gold(tmp_path):
    allowed = tmp_path / "allowed"
    secret = tmp_path / "gold.jsonl"
    write_only = tmp_path / "write_only"
    allowed.mkdir()
    write_only.mkdir()
    secret.write_text("{}\n", encoding="utf-8")
    (allowed / "own.txt").write_text("x", encoding="utf-8")
    guard.install(read=[allowed], write=[allowed, write_only], guarded=[tmp_path])
    try:
        (allowed / "own.txt").read_text(encoding="utf-8")
        with pytest.raises(PermissionError):
            secret.read_text(encoding="utf-8")
        (write_only / "out.txt").write_text("y", encoding="utf-8")
        with pytest.raises(PermissionError):
            (write_only / "out.txt").read_text(encoding="utf-8")
    finally:
        guard.disable()


def test_real_panel_matches_locked_csv():
    from gmem.fixv3_tail19.panel import CSV_SHA
    from gmem.fixv3_tail19.util import sha_file

    csv_path = ROOT / "configs" / "ab" / "tail19.csv"
    assert sha_file(csv_path) == CSV_SHA
    lines = csv_path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "seq,request_id,p,t_star,j_cut0,t_second" and len(lines) == 20


def test_missing_stage_is_rejected(tmp_path):
    from gmem.fixv3_tail19.__main__ import need
    from gmem.fixv3_tail19.util import Ctx, REGISTERED

    ctx = Ctx(tmp_path, REGISTERED)
    ctx.o.mkdir(parents=True)
    with pytest.raises(Hold):
        need(ctx, "freeze")
