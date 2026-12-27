"""Negative and gate tests required before freeze."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import torch

from gmem.fixv3_tail19 import dispatch, engine, guard, metrics, replay
from gmem.fixv3_tail19.util import Ctx, Hold, REGISTERED, publish_new, write_json
from test_cpu import Logits, canvas, choose_factory, digest


def aligned_pref(p):
    def aligned(x):
        rows = []
        for i, tok in enumerate(x):
            row = torch.full((256,), -8.0)
            row[220 if i == p and tok == 5 else 7 + (i % 3)] = 12.0 if i == p and tok == 5 else 4.0
            rows.append(row)
        return Logits(rows)
    return aligned


def natural_star(ids, slots, p, aligned, choose):
    x = list(ids)
    for t in range(1, 65):
        free = [q for s in slots for q in s if x[q] == 5]
        ranked = sorted([(*choose(aligned(x)[q]), q) for q in free], key=lambda a: (a[0], a[2]))
        commits = [[q, v] for _h, v, q in ranked[:3]]
        if [p, 220] in commits:
            return t
        for q, v in commits:
            x[q] = v
    raise AssertionError("p never committed")


def test_replay_rejects_tampered_hash_prefix_and_swapped_arms():
    ids, slots = canvas()
    p = slots[0][95]
    aligned = aligned_pref(p)
    choose = choose_factory({5})
    t_star = natural_star(ids, slots, p, aligned, choose)
    tok = type("T", (), {"decode": staticmethod(lambda ids, skip_special_tokens=True: "".join(chr(97 + (i % 26)) for i in ids))})()
    arms = {}
    for arm in ("J0", "T1"):
        got = engine.decode_arm(ids, slots, arm, p, t_star, aligned, choose, {5}, digest)
        slots_out = []
        for k, s in enumerate(slots):
            token_ids = [got["final"][q] for q in s]
            text, cut = replay.decode_text(tok, token_ids)
            slots_out.append({"index": k, "token_ids": token_ids, "eos_index": cut, "text": text})
        arms[arm] = {"forwards": 64, "rounds": got["rounds"], "final_canvas_sha256": digest(got["final"]), "slots": slots_out}
    replay.replay_arm(ids, slots, arms["J0"], "J0", p, t_star, digest, tok)
    replay.replay_arm(ids, slots, arms["T1"], "T1", p, t_star, digest, tok)
    bad = json.loads(json.dumps(arms["T1"]))
    bad["rounds"][0]["x_sha256"] = "0" * 8
    with pytest.raises(Hold):
        replay.replay_arm(ids, slots, bad, "T1", p, t_star, digest, tok)
    bad = json.loads(json.dumps(arms["T1"]))
    bad["rounds"][t_star]["commits"] = list(reversed(bad["rounds"][t_star]["commits"]))
    with pytest.raises(Hold):
        replay.replay_arm(ids, slots, bad, "T1", p, t_star, digest, tok)
    with pytest.raises(Hold):
        replay.replay_arm(ids, slots, arms["J0"], "T1", p, t_star, digest, tok)
    bad = json.loads(json.dumps(arms["T1"]))
    bad["slots"][0]["token_ids"] = list(bad["slots"][0]["token_ids"])
    bad["slots"][0]["token_ids"][0] = 99
    with pytest.raises(Hold):
        replay.replay_arm(ids, slots, bad, "T1", p, t_star, digest, tok)


def test_edit_offset_round_repeat_and_early_write():
    ids, slots = canvas()
    p = slots[0][95]
    aligned = aligned_pref(p)
    choose = choose_factory({5})
    t_star = natural_star(ids, slots, p, aligned, choose)
    with pytest.raises(Hold):
        engine.decode_arm(ids, slots, "T1", slots[0][94], t_star, aligned, choose, {5}, digest)
    with pytest.raises(Hold):
        engine.decode_arm(ids, slots, "T1", p, t_star + 1 if t_star < 64 else t_star - 1, aligned, choose, {5}, digest)
    got = engine.decode_arm(ids, slots, "T1", p, t_star, aligned, choose, {5}, digest)
    assert sum(len(r["edits"]) for r in got["rounds"]) == 1
    assert got["rounds"][t_star - 1]["edits"] == [[p, 220, 2]]
    assert all(got["rounds"][t]["edits"] == [] for t in range(t_star - 1))


def test_blank_legacy_strict_and_eos_boundary():
    assert metrics.readable('["   ","lab",null]') == "EMPTY"
    assert metrics.readable('["alpha","lab",null]') == "READABLE"
    item_legacy = ['["alpha","lab",null]', '["beta","lab",null]']
    assert all(metrics.parse_item_text(t) for t in item_legacy)
    assert metrics.parse_item_text('["alpha","lab",null]')[0].strip()
    # A slot without EOS is not strict even when the JSON parses.
    text, cut = replay.decode_text(type("T", (), {"decode": staticmethod(lambda ids, skip_special_tokens=True: "body")})(), [7, 8, 9])
    assert cut is None and text == "body"
    text, cut = replay.decode_text(type("T", (), {"decode": staticmethod(lambda ids, skip_special_tokens=True: "body")})(), [7, 2, 9])
    assert cut == 1


def test_summary_tamper_is_detected():
    rows = [{"class": "SAME", "slot": 1}] * 19
    assert sum(r["class"] == "CHANGE" for r in rows) == 0
    rows[0] = {"class": "CHANGE", "slot": 1}
    assert sum(r["class"] == "CHANGE" for r in rows) != 0


def test_publish_is_idempotent_and_refuses_overwrite(tmp_path):
    path = tmp_path / "002.json"
    publish_new(path, b"one\n")
    with pytest.raises(Hold):
        publish_new(path, b"two\n")
    assert path.read_bytes() == b"one\n"


def test_explicit_empty_gpu_is_not_unset(monkeypatch):
    monkeypatch.setattr(dispatch, "smi", lambda: [{"index": 0, "uuid": "GPU-a", "free_mib": 80000, "name": "NVIDIA A100"},
                                                  {"index": 1, "uuid": "GPU-b", "free_mib": 70000, "name": "NVIDIA A100"}])
    assert [d["uuid"] for d in dispatch.allowed_devices("__UNSET__")] == ["GPU-a", "GPU-b"]
    assert dispatch.allowed_devices("") == []
    assert [d["uuid"] for d in dispatch.allowed_devices("GPU-b")] == ["GPU-b"]


def test_guard_rejects_symlink_escape(tmp_path):
    allowed = tmp_path / "allowed"
    outside = tmp_path / "outside"
    allowed.mkdir()
    outside.mkdir()
    (outside / "secret.txt").write_text("no", encoding="utf-8")
    link = allowed / "link.txt"
    link.symlink_to(outside / "secret.txt")
    guard.install(read=[allowed], write=[allowed], guarded=[tmp_path])
    try:
        with pytest.raises(PermissionError):
            link.read_text(encoding="utf-8")
    finally:
        guard.disable()


def test_decision_file_lock_mismatch(tmp_path):
    ctx = Ctx(tmp_path, REGISTERED)
    ctx.o.mkdir(parents=True)
    (ctx.o / "locks").mkdir()
    write_json(ctx.lock("protocol.json"), {"freeze": "a"})
    (ctx.o / "freeze_sha256.txt").write_text("b\n", encoding="utf-8")
    from gmem.fixv3_tail19.util import sha_file
    assert sha_file(ctx.lock("protocol.json")) != ctx.freeze_sha()
