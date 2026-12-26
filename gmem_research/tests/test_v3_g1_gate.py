import json
from pathlib import Path

from gmem.report.decision_v3 import decide_g1
from gmem.report.g1_trace import check_lengths, verify_canvas_trace


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _length_row(target: int, backward_ok: bool = True, oom: bool = False) -> dict:
    return {
        "target": target,
        "token_count": min(target, 8192) - 10,
        "ok": True,
        "finite": True,
        "oom": False,
        "filled_with_eos_or_pad": False,
        "backward_ok": backward_ok,
        "backward_oom": oom,
        "backwards": 0 if oom or not backward_ok else 1,
        "input_sha256": "abc",
        "loss_finite": True,
        "grads": {"finite": True, "nonzero": True},
    }


def _lengths(ar_8k_backward=True, illada_8k_backward=True, drop_8k=False, dream=True) -> dict:
    def rows(ok_8k):
        items = [_length_row(target) for target in (1024, 2048, 4096)]
        if not drop_8k:
            items.append(_length_row(8192, backward_ok=ok_8k, oom=not ok_8k))
        return items

    models = {
        "ar": {"ok": True, "real_fit": True, "rows": rows(ar_8k_backward)},
        "illada": {"ok": True, "real_fit": True, "rows": rows(illada_8k_backward)},
    }
    if dream:
        models["dream"] = {
            "ok": True,
            "rows": [_length_row(1024), _length_row(2048), {"target": 8192, "reason": "exceeds_model_cap", "ok": True, "required_for_role": False}],
        }
    return {"ok": True, "real_fit": True, "technical_only": False, "models": models}


def test_top_level_ok_cannot_hide_ar_8k_backward_oom():
    reasons = check_lengths(_lengths(ar_8k_backward=False))
    assert any(item.startswith("lengths_ar_8192_backward") for item in reasons)


def test_top_level_ok_cannot_hide_illada_8k_backward_oom():
    reasons = check_lengths(_lengths(illada_8k_backward=False))
    assert any(item.startswith("lengths_illada_8192_backward") for item in reasons)


def test_missing_8k_backward_row_is_rejected():
    reasons = check_lengths(_lengths(drop_8k=True))
    assert "lengths_ar_8192_missing" in reasons
    assert "lengths_illada_8192_missing" in reasons


def test_dream_missing_does_not_veto_primary_lengths():
    reasons = check_lengths(_lengths(dream=False))
    assert reasons == []


def test_canvas_overflow_is_not_silent():
    public = {
        "models": {
            "illada": {
                "ok": False,
                "n_groups": 1,
                "groups": [{"rows": [{"reason": "overflow", "token_count": 14612}]}],
            }
        }
    }
    trace = {
        "canvas": [
            {
                "uid": "u1",
                "group_key": "g1",
                "result": {"rows": [{"n_slots": 6, "reason": "overflow", "token_count": 14612}], "raw": []},
            }
        ]
    }
    reasons = verify_canvas_trace(trace, public)
    assert "canvas_overflow" in reasons


def _g1_fixture(tmp_path: Path, **overrides) -> tuple[Path, dict]:
    run_dir = tmp_path / "runx"
    project = tmp_path
    private = project / "experiment_artifacts" / "runx"
    private.mkdir(parents=True)
    (private / "e1").mkdir()
    import os

    os.chmod(project / "experiment_artifacts", 0o700)
    os.chmod(private, 0o700)
    config = {"paths": {"project_root": str(project), "private_reviews_root": str(project / "experiment_artifacts")}}
    _write(run_dir / "decisions" / "G0.json", {"status": overrides.get("g0", "HOLD")})
    _write(run_dir / "E1" / "summary.json", {"primary_status": "PASS", "smoke_status": "PASS"})
    _write(run_dir / "E1" / "alignment_ar.json", {"ok": True})
    _write(run_dir / "E1" / "alignment_illada.json", {"ok": True})
    _write(run_dir / "E1" / "sentinel.json", {"ok": True})
    _write(run_dir / "E1" / "lora.json", {"ok": True, "technical_only": True})
    _write(run_dir / "E1" / "reload.json", {"ok": True, "technical_only": True})
    _write(run_dir / "E1" / "multiwoz_summary.json", {"ok": True})
    _write(run_dir / "E1" / "smoke.json", {"status": overrides.get("smoke", "HOLD"), "technical_only": False})
    canvas = {
        "ok": True,
        "real_fit": True,
        "technical_only": False,
        "models": {"ar": {"ok": True}, "illada": {"ok": True, "n_groups": 0, "groups": []}},
    }
    lengths = _lengths()
    _write(run_dir / "E1" / "canvas.json", canvas)
    _write(run_dir / "E1" / "lengths.json", lengths)
    _write(run_dir / "E1" / "oom_recovery.json", {"ok": True, "recovery_exhausted": True, "models": {"ar": {"recovered_8k": True}, "illada": {"recovered_8k": True}}})
    if overrides.get("missing_trace"):
        return run_dir, config
    canvas_trace = private / "e1" / "canvas_trace_illada.json"
    length_trace = private / "e1" / "length_trace_illada.json"
    canvas_trace.write_text(json.dumps({"canvas": []}), encoding="utf-8")
    length_trace.write_text(json.dumps({"lengths": []}), encoding="utf-8")
    (private / "e1" / "canvas_trace_ar.json").write_text("{}", encoding="utf-8")
    (private / "e1" / "length_trace_ar.json").write_text("{}", encoding="utf-8")
    import hashlib

    canvas_sha = hashlib.sha256(canvas_trace.read_bytes()).hexdigest()
    length_sha = hashlib.sha256(length_trace.read_bytes()).hexdigest()
    if overrides.get("bad_hash"):
        canvas_sha = "0" * 64
    _write(run_dir / "E1" / "real_illada.json", {"canvas_trace_sha256": canvas_sha, "length_trace_sha256": length_sha})
    _write(
        run_dir / "E1" / "real_ar.json",
        {
            "canvas_trace_sha256": hashlib.sha256((private / "e1" / "canvas_trace_ar.json").read_bytes()).hexdigest(),
            "length_trace_sha256": hashlib.sha256((private / "e1" / "length_trace_ar.json").read_bytes()).hexdigest(),
        },
    )
    canvas["models"]["illada"]["canvas_trace_sha256"] = canvas_sha
    lengths["models"]["illada"]["length_trace_sha256"] = length_sha
    _write(run_dir / "E1" / "canvas.json", canvas)
    _write(run_dir / "E1" / "lengths.json", lengths)
    return run_dir, config


def test_missing_raw_trace_rejects_g1(tmp_path):
    run_dir, config = _g1_fixture(tmp_path, missing_trace=True, g0="PASS", smoke="PASS")
    decision = decide_g1(run_dir, config)
    assert decision["status"] != "PASS"
    assert "canvas_trace_illada" in decision["reason_code"] or "length_trace_illada" in decision["reason_code"]


def test_trace_hash_mismatch_rejects_g1(tmp_path):
    run_dir, config = _g1_fixture(tmp_path, bad_hash=True, g0="PASS", smoke="PASS")
    decision = decide_g1(run_dir, config)
    assert decision["status"] != "PASS"
    assert "hash" in decision["reason_code"]


def test_g0_hold_blocks_g1_pass(tmp_path):
    run_dir, config = _g1_fixture(tmp_path, g0="HOLD", smoke="PASS")
    decision = decide_g1(run_dir, config)
    assert decision["status"] != "PASS"
    assert "G0" in decision["reason_code"]


def test_incomplete_smoke_blocks_g1_pass(tmp_path):
    run_dir, config = _g1_fixture(tmp_path, g0="PASS", smoke="HOLD")
    decision = decide_g1(run_dir, config)
    assert decision["status"] != "PASS"
    assert "smoke" in decision["reason_code"]


def test_summary_pass_cannot_override_g1(tmp_path):
    run_dir, config = _g1_fixture(tmp_path, g0="HOLD", smoke="HOLD")
    decision = decide_g1(run_dir, config)
    assert decision["status"] != "PASS"
    assert decision["measured"]["summary_ignored_for_pass"] is True
    assert "--run runx" in decision["resume_command"]
