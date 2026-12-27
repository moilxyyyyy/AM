"""Slot allocation, parser validity classes and the B_J boundary."""

from __future__ import annotations

from fractions import Fraction

import pytest

import pipeline
import synth
from gmem.ab_b13 import infer
from gmem.ab_b13.util import Hold, write_jsonl
from gmem.models.sampler_v3 import schedule


@pytest.mark.parametrize("n,expected", [(1, [64]), (2, [32, 32]), (3, [22, 21, 21]), (6, [11, 11, 11, 11, 10, 10])])
def test_serial_step_allocation(n, expected):
    assert [rounds for _active, rounds in schedule(n, 96, 64, "serial")] == expected


def _derive(texts, eos=True):
    tok = synth.TOKENIZERS["ar"]
    n = len(texts)
    record = {"request_id": "r", "O": [], "H": [], "N": [], "plan": {"drop": [], "n": n}}
    slots = [{"index": k, "status": "GENERATED", "token_ids": tok.encode(t) + ([synth.EOS] if eos else [])} for k, t in enumerate(texts)]
    return infer.derive(tok, record, {"slots": slots, "steps": None})


def test_validity_classes():
    good = '["tea","drinks",null]'
    ok = _derive([good])
    assert ok["legacy_valid"] and ok["strict_valid"] and ok["nonblank_value_slots"] == 1
    no_eos = _derive([good], eos=False)
    assert no_eos["legacy_valid"] and not no_eos["strict_valid"]
    blank = _derive(['["  ","drinks",null]'])
    assert blank["legacy_valid"] and not blank["all_nonblank"] and blank["nonblank_value_slots"] == 0
    for text in ('["","drinks",null]', "not json", '["a","b"]', ""):
        bad = _derive([text])
        assert not bad["legacy_valid"] and bad["parsed_items"] is None and bad["error_code"]
    mixed = _derive([good, "oops"])
    assert not mixed["legacy_valid"] and mixed["nonblank_value_slots"] == 0


def test_abort_after_invalid_slot_is_recorded():
    class Bad(pipeline.Writer):
        style = "invalid"

    backend = Bad("ar", "unused", "cpu").load()
    record = synth.eval_records()[0][-1]
    out = infer.ar_generate(backend, record)
    assert [s["status"] for s in out["slots"]] == ["GENERATED"] + ["NOT_ATTEMPTED_AFTER_INVALID"] * 3
    assert not infer.derive(backend.tokenizer, record, {**out, "steps": None})["legacy_valid"]


@pytest.mark.parametrize("valid,triggered", [(17, False), (18, True)])
def test_structural_threshold(tmp_path, monkeypatch, valid, triggered):
    ctx = synth.make_ctx(tmp_path)
    synth.write_eval(ctx)
    pipeline.run_b2(ctx, monkeypatch, {"AR": "good", "FIX-J": "invalid", "FIX-S": "good"})
    inputs = infer.load_inputs(ctx)
    monkeypatch.setattr(infer, "replay_dlm", lambda *a: None)
    real = infer.derived_row

    def fake(c, tok, record, raw):
        row = real(c, tok, record, raw)
        if raw["arm"] == "FIX-J":
            keep = int(record["request_id"], 16) < valid
            row.update(legacy_valid=keep, nonblank_value_slots=record["plan"]["n"] if keep else 0)
        return row

    monkeypatch.setattr(infer, "derived_row", fake)
    result = infer.structural_bound(ctx, synth.TOKENIZERS)
    assert Fraction(result["B_J"]["num"], result["B_J"]["den"]) == Fraction(valid, len(inputs))
    assert result["trigger_serial"] is triggered
    write_jsonl(infer.arm_paths(ctx, "FIX-J")["raw"], [])
    with pytest.raises(Hold, match="HOLD_INCOMPLETE"):
        infer.structural_bound(ctx, synth.TOKENIZERS)


def test_replay_rejects_a_tampered_trace(tmp_path, monkeypatch):
    ctx = synth.make_ctx(tmp_path)
    synth.write_eval(ctx)
    pipeline.run_b2(ctx, monkeypatch, {"AR": "good", "FIX-J": "good", "FIX-S": "good"})
    from gmem.ab_b13.util import read_jsonl

    record = infer.load_inputs(ctx)[1]
    raw = read_jsonl(infer.arm_paths(ctx, "FIX-J")["raw"])[1]
    infer.replay_dlm(synth.TOKENIZERS["illada"], record, raw)
    for tamper in (lambda r: r["trace"].pop(), lambda r: r["trace"][0]["commits"].pop(), lambda r: r["slots"][0]["token_ids"].__setitem__(0, 7)):
        broken = {**raw, "trace": [{"active": list(s["active"]), "commits": [list(c) for c in s["commits"]]} for s in raw["trace"]], "slots": [{**s, "token_ids": list(s["token_ids"])} for s in raw["slots"]]}
        tamper(broken)
        with pytest.raises((Hold, IndexError)):
            infer.replay_dlm(synth.TOKENIZERS["illada"], record, broken)
