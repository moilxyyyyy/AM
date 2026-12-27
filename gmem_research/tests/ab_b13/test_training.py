"""B0 -> B1 through the real training code with a tiny CPU model and synthetic rows."""

from __future__ import annotations

import math

import pytest
import torch

import synth
from gmem.ab.noise import apply_dlm_noise_fixed
from gmem.ab.panel import digest, shared_training_rows
from gmem.ab_b13 import canvases, train
from gmem.ab_b13.util import Hold, read_json, read_jsonl, write_json, write_jsonl
from gmem.experiment.h_explore_loss import apply_dlm_noise, row_rng
from gmem.models.views_v3 import build_h

NOISE = {"serial_p": 0.25, "full_mask_p": 0.25, "mask_floor": 0.05, "tail_weight": 0.05, "tail_cap": 0.20}


def fit_sources():
    sources, gold = [], {}
    for i in range(309):
        uid = f"fit-source-{i:04d}"
        old = [[f"o{i}", "a", None]]
        new = [] if i == 308 else [[f"p{i}", "b", None], [f"q{i}", "c", None]]
        sources.append({"uid": uid, "group_key": f"fit-group-{i:04d}", "task": "T2", "split": "dev", "placement": "fit", "old_items": old, "old_dialogue": [], "new_dialogue": [synth.turn("user", f"p{i} q{i}", 0)]})
        gold[uid] = {"items": old + new}
    return sources, gold


def build_world(ctx):
    sources, gold = fit_sources()
    table = [{"uid": s["uid"], "view_hash": build_h(s)["visible_hash"], "keep": True} for s in sources]
    rows = shared_training_rows(sources, gold, table)
    assert len(rows) == 926
    keys = ("uid", "group_key", "task", "old_items", "old_dialogue", "new_dialogue")
    write_jsonl(ctx.data / "freeze" / "train.jsonl", rows)
    write_jsonl(ctx.data / "freeze" / "fit_inputs.jsonl", [{k: s[k] for k in keys} for s in sources])
    by_uid = {s["uid"]: s for s in sources}
    tok = synth.TOKENIZERS["illada"]
    examples, masks, active_illada = {}, [], []
    orders = train.epoch_orders(len(rows))
    for epoch, order in enumerate(orders):
        total = 0
        for position, index in enumerate(order):
            row = rows[index]
            if index not in examples:
                examples[index] = canvases.example_for(tok, by_uid[row["uid"]], row, "illada")
            example = examples[index]
            draw = lambda: row_rng(42, epoch, row["uid"], "H", row["mode"], 0)  # noqa: E731
            old, new = apply_dlm_noise(example, synth.MASK, draw(), NOISE), apply_dlm_noise_fixed(example, synth.MASK, draw(), NOISE)
            total += new["n_active"]
            masks.append({"epoch": epoch, "order_in_epoch": position, "row_index": index, "uid": row["uid"], "mode": row["mode"],
                          "serial": new["serial"], "current_slot": new["current_slot"], "forced_full": new["forced_full"], "n_active": new["n_active"],
                          "truth_sha256": digest(example["truth"]), "active_sha256": digest([int(x) for x in new["active"]]),
                          "old_ids_sha256": digest(old["ids"]), "fixed_ids_sha256": digest(new["ids"]), "expected_ids_sha256": digest(new["ids"]),
                          "n_diff": sum(a != b for a, b in zip(old["ids"], new["ids"]))})
        active_illada.append(total)
    ar_total = 0
    for row in rows:
        ar_total += sum(canvases.example_for(synth.TOKENIZERS["ar"], by_uid[row["uid"]], row, "ar")["writable"])
    write_jsonl(ctx.adata / "audit" / "masks.jsonl", masks)
    first64 = sum(m["n_diff"] > 0 for m in masks[:64])
    write_json(ctx.lock("methods"), {"expected": {"first64_changed": first64, "active_per_epoch": {"illada": active_illada, "ar": [ar_total] * 3}}})
    write_json(ctx.data / "probe" / "probes.json", {"uids": canvases.probe_uids(rows, orders)})
    write_json(ctx.lock("parent"), {"checks": {(ctx.aout / "env" / "model_fingerprints.json").relative_to(ctx.root).as_posix(): {"observed_sha256": "f" * 64}}})
    return rows


def meta(arm):
    return {"attempt_id": f"{arm}-a01", "session_id": "s", "device_uuid": "GPU-fake", "run_id": "b13-test", "wall_before": 0.0, "code_lock_sha256": "c", "config_sha256": "d"}


@pytest.fixture
def patched(monkeypatch):
    monkeypatch.setattr(train, "wrap_lora", synth.fake_wrap_lora)
    monkeypatch.setattr(train, "enable_checkpointing", lambda model: {"enabled": True})
    monkeypatch.setattr(train, "enable_sdpa", lambda model: {"applied": False})
    synth.patch_peft(monkeypatch)


def test_schedule_and_learning_rate():
    plan = train.step_schedule(926)
    assert len(plan) == 174 and [p["step"] for p in plan] == list(range(1, 175))
    assert sum(len(p["rows"]) for p in plan) == 2778
    assert [len(p["rows"]) for p in plan if p["epoch"] == 0][-1] == 14
    assert train.lr_at(1) == pytest.approx(5e-5 / 9) and train.lr_at(9) == pytest.approx(5e-5) and train.lr_at(174) == 0.0
    assert train.lr_at(10) < train.lr_at(9)


def test_full_b0_and_b1_pipeline_with_resume(tmp_path, patched, monkeypatch):
    ctx = synth.make_ctx(tmp_path)
    rows = build_world(ctx)
    write_json(ctx.lock("source"), {"synthetic": True})

    train.run_b0(ctx, meta("B0"), synth.FakeBackend)
    result = train.verify_b0(ctx)
    assert result["status"] == "TRAINABLE" and all(result["checks"].values())
    assert len(read_jsonl(ctx.out / "b0_forward_check.jsonl")) == 64

    # FIX: interrupt after step 25, then resume from the last committed checkpoint.
    real = train.ArmRun.step_writer

    def crashing(self, model, optimizer, steps):
        inner = real(self, model, optimizer, steps)

        def on_step(record):
            inner(record)
            if record["step"] == 25:
                raise RuntimeError("synthetic CUDA out of memory")

        return on_step

    monkeypatch.setattr(train.ArmRun, "step_writer", crashing)
    with pytest.raises(RuntimeError, match="synthetic"):
        train.run_arm(ctx, "FIX", meta("FIX"), synth.FakeBackend)
    monkeypatch.setattr(train.ArmRun, "step_writer", real)
    fix = train.run_arm(ctx, "FIX", meta("FIX"), synth.FakeBackend)
    assert fix["status"] == "ADAPTER_OK"
    logged = read_jsonl(ctx.data / "train" / "FIX" / "exposures.jsonl")
    assert len(logged) == 2778 == len({(r["epoch"], r["order_in_epoch"]) for r in logged})
    assert [m["step"] for m in read_jsonl(ctx.data / "train" / "FIX" / "metrics.jsonl")] == list(range(1, 175))
    assert any((ctx.data / "orphans" / "train" / "FIX").rglob("metrics.jsonl"))

    ar = train.run_arm(ctx, "AR", meta("AR"), synth.FakeBackend)
    assert ar["status"] == "ADAPTER_OK" and read_json(ctx.data / "train" / "AR" / "ar_alignment.json")["allclose"]

    lock = train.verify_b1(ctx)
    assert all(lock["checks"].values()) and set(lock["endpoints"]) == {"FIX", "AR"}
    assert train.verify_b1(ctx) == lock

    # A tampered schedule or a BUG4 endpoint must not pair.
    path = ctx.data / "train" / "AR" / "exposures.jsonl"
    records = read_jsonl(path)
    records[100]["weight"] += 1e-6
    write_jsonl(path, records)
    with pytest.raises(Hold, match="HOLD_PARITY|pairing"):
        train.verify_b1(ctx)

    # A checkpoint written by other code is refused.
    blob = train.load_checkpoint(ctx.data / "train" / "FIX" / "ckpt")
    model = synth.fake_wrap_lora(synth.TinyModel())
    with pytest.raises(Hold):
        train.restore(model, train.optimizer_for(model, ctx.cfg["training"]), blob, {**meta("FIX"), "code_lock_sha256": "other"})
    target = ctx.data / "train" / "FIX" / "ckpt" / read_json(ctx.data / "train" / "FIX" / "ckpt" / "latest.json")["file"]
    target.write_bytes(target.read_bytes() + b"x")
    with pytest.raises(Hold):
        train.load_checkpoint(ctx.data / "train" / "FIX" / "ckpt")


def test_forward_input_mismatch_and_nonfinite_are_rejected(tmp_path, patched):
    ctx = synth.make_ctx(tmp_path)
    rows = build_world(ctx)
    masks = train.expected_masks(ctx)
    first = train.step_schedule(len(rows))[0]["rows"][0]
    masks[(0, 0)] = {**masks[(0, 0)], "fixed_ids_sha256": "0" * 64, "expected_ids_sha256": "0" * 64}
    _rows, sources = train.load_train_inputs(ctx)
    backend, model, _info = train.build_model(synth.FakeBackend, "illada", "unused", "cpu")
    exposures = train.Exposures("FIX4", rows, sources, backend.tokenizer, synth.MASK, NOISE, masks)
    holder: dict = {}
    model.register_forward_pre_hook(train.capture_hook(holder), with_kwargs=True)
    with pytest.raises(Hold, match="forward input differs"):
        train.run_steps(model, train.optimizer_for(model, ctx.cfg["training"]), exposures, train.step_schedule(len(rows))[:1], holder, ctx.cfg["training"], lambda r: None, lambda r: None)
    assert first == masks[(0, 0)]["row_index"]

    with torch.no_grad():
        model.lora_A.fill_(math.nan)
    exposures = train.Exposures("FIX4", rows, sources, backend.tokenizer, synth.MASK, NOISE, train.expected_masks(ctx))
    with pytest.raises(Hold, match="non-finite"):
        train.run_steps(model, train.optimizer_for(model, ctx.cfg["training"]), exposures, train.step_schedule(len(rows))[:1], holder, ctx.cfg["training"], lambda r: None, lambda r: None)


def test_serial_future_slot_and_probe_inputs():
    sources, gold = fit_sources()
    table = [{"uid": s["uid"], "view_hash": build_h(s)["visible_hash"], "keep": True} for s in sources[:3]]
    row = next(r for r in shared_training_rows(sources[:3], gold, table) if r["mode"] == "FILL")
    example = canvases.example_for(synth.TOKENIZERS["illada"], sources[0], row, "illada")

    class Draws:
        def __init__(self):
            self.values = [0.0, 0.0]

        def random(self):
            return self.values.pop(0) if self.values else 0.0

        def randrange(self, n):
            return 0

    noisy = apply_dlm_noise_fixed(example, synth.MASK, Draws(), NOISE)
    assert noisy["serial"] and all(noisy["ids"][p] == synth.MASK for p in example["holes"][1])
    assert not any(noisy["active"][p] for p in example["holes"][1])
    probes = canvases.probe_inputs(example, synth.MASK)
    positions = sorted(p for hole in example["holes"] for p in hole)
    assert probes["partial"]["masked"] == positions[0::2] and probes["full"]["masked"] == positions
