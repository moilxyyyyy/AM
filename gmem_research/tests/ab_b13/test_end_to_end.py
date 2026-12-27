"""Blind inference -> seal -> file review -> score -> decision -> report -> delivery, two and three arms."""

from __future__ import annotations

import json
import zipfile

import pytest

import pipeline
import synth
from gmem.ab_b13 import decision, delivery, freeze, infer, report, review, score, state
from gmem.ab_b13.util import Hold, Wait, read_json, read_jsonl, write_json, write_jsonl


def world(tmp_path, monkeypatch, styles):
    ctx = synth.make_ctx(tmp_path)
    synth.write_eval(ctx)
    structural = pipeline.run_b2(ctx, monkeypatch, styles)
    pipeline.review_key(ctx)
    state.update(ctx)
    monkeypatch.setattr(freeze, "check_code_lock", lambda c: {})
    monkeypatch.setattr(freeze, "check_parent", lambda c: {})
    return ctx, structural


def test_three_arm_flow(tmp_path, monkeypatch):
    ctx, structural = world(tmp_path, monkeypatch, {"AR": "partial", "FIX-J": "good", "FIX-S": "duplicate"})
    assert structural["trigger_serial"] and structural["B_J"]["num"] == structural["B_J"]["den"] == 1
    seal = pipeline.seal_all(ctx)
    assert seal["requests"] == 171 and seal["single_slot_joint_serial_identical"] == 1
    assert infer.verify_pred(ctx, synth.TOKENIZERS)["status"] == "PRED_OK"
    with pytest.raises(Wait):
        score.score(ctx)

    state.update(ctx, execution="WAIT_CAL_RETURNS")
    open_package = delivery.deliver(ctx)
    assert open_package["review_open"] and open_package["zip"].endswith("progress_01.zip")
    with zipfile.ZipFile(ctx.root / open_package["zip"]) as handle:
        names = handle.namelist()
    assert not any("/pred/" in n or "/maps/" in n or "/score/" in n or n.endswith("structural.json") for n in names)
    rows = [line.split("\t") for line in (ctx.root / open_package["inventory"]).read_text(encoding="utf-8").splitlines()[1:]]
    assert any(r[5] == "DEFER_UNTIL_SEALED" and "/pred/" in r[0] for r in rows)
    assert any(r[5] == "EXCLUDE" and r[0].endswith(".safetensors") for r in rows)
    assert not any("pred/" in line for line in (ctx.root / open_package["manifest"]).read_text(encoding="utf-8").splitlines())

    operator = pipeline.full_review(ctx)
    metrics = score.score(ctx)
    assert score.score(ctx) == metrics
    fix = metrics["arms"]["FIX-J"]["E+"]
    assert fix["f_lo"] == fix["f_hi"] == 1.0 and 0.4 < metrics["arms"]["AR"]["E+"]["f_hi"] < 0.6
    assert metrics["comparisons"]["FIX-J_vs_FIX-S"]["n"] == 56 and metrics["reliability"]["global"]["status"] == "OK"
    result = decision.decide(ctx)
    assert result["execution"] == "COMPLETE"
    assert (result["delivery"], result["capability"], result["coordination"]) == ("PASS_DELIVERY", "CAPABLE_SIGNAL", "JOINT_SIGNAL")
    assert result["next_allowed"] == "DISCUSS_INDEPENDENT_REPLICATION" and result["formal"] is False and result["e2v_allowed"] is False
    assert set(result) == {"revision", "run_id", "source_lock_sha256", "execution", "arms", "comparisons", "delivery", "capability", "coordination", "review_quality", "robustness", "reason_codes", "next_allowed", "formal", "e2v_allowed"}
    assert set(result["arms"]) == {"AR", "FIX-J", "FIX-S"} and set(result["comparisons"]) == {"FIX-J_vs_AR", "FIX-J_vs_FIX-S"}
    assert operator.sessions <= 70

    state.update(ctx, execution="COMPLETE")
    report.write_report(ctx)
    final = report.verify_final(ctx)
    assert final["ok"], [c for c in final["checks"] if not c["ok"]]
    package = delivery.deliver(ctx)
    assert not package["review_open"] and package["zip"].endswith("B13_Review_Package.zip") and "DEFER_UNTIL_SEALED" not in package["counts"]
    manifest = (ctx.root / package["manifest"]).read_text(encoding="utf-8")
    assert "pred/seal.json" in manifest and "manifest" not in [line.split()[1].rsplit("/", 1)[-1] for line in manifest.splitlines()]


def test_low_information_in_one_arm_blocks_only_its_comparisons(tmp_path, monkeypatch):
    ctx, _ = world(tmp_path, monkeypatch, {"AR": "wrong", "FIX-J": "good", "FIX-S": "duplicate"})
    pipeline.seal_all(ctx)
    pipeline.full_review(ctx)
    score.score(ctx)
    result = decision.decide(ctx)
    assert "LOW_INFORMATION:AR" in result["reason_codes"] and result["capability"] == "LOW_INFORMATION"
    assert result["delivery"] == "PASS_DELIVERY" and result["next_allowed"] == "REPORT_ONLY"


def test_two_arm_flow_skips_serial(tmp_path, monkeypatch):
    ctx, structural = world(tmp_path, monkeypatch, {"AR": "good", "FIX-J": "invalid", "FIX-S": "good"})
    assert not structural["trigger_serial"] and structural["B_J"]["num"] == 0
    assert not (ctx.data / "pred" / "raw" / "FIX-S.jsonl").exists()
    seal = pipeline.seal_all(ctx)
    assert seal["requests"] == 114
    pipeline.full_review(ctx)
    metrics = score.score(ctx)
    assert metrics["comparisons"]["FIX-J_vs_FIX-S"]["status"] == "NOT_ESTIMABLE"
    assert metrics["arms"]["FIX-J"]["E+"]["n_invalid"] == 57 and metrics["arms"]["FIX-J"]["E+"]["f_hi"] == 0.0
    result = decision.decide(ctx)
    assert (result["delivery"], result["capability"], result["coordination"]) == ("STOP_DELIVERY", "NOT_ASSESSED", "NOT_ESTIMABLE")
    assert result["arms"]["FIX-S"]["status"] == "SKIP_UPPER_BOUND" and result["next_allowed"] == "REPORT_ONLY"
    report.write_report(ctx)
    assert "SKIP_UPPER_BOUND" in (ctx.out / "B13_REPORT.md").read_text(encoding="utf-8")


def test_no_reviewable_output(tmp_path, monkeypatch):
    ctx, _ = world(tmp_path, monkeypatch, {"AR": "invalid", "FIX-J": "invalid", "FIX-S": "good"})
    pipeline.seal_all(ctx)
    assert review.plan(ctx, pipeline.count_tokens)["status"] == "NO_REVIEWABLE"
    score.score(ctx)
    assert decision.decide(ctx)["review_quality"] == "NO_REVIEWABLE"


def test_provenance_and_completeness_are_enforced(tmp_path, monkeypatch):
    ctx, _ = world(tmp_path, monkeypatch, {"AR": "good", "FIX-J": "good", "FIX-S": "good"})
    path = ctx.data / "pred" / "raw" / "FIX-J.jsonl"
    rows = read_jsonl(path)
    for change in (lambda r: r.update(run_id="other-run"), lambda r: r.update(checkpoint_sha256="0" * 64), lambda r: r.update(arm="BUG4"),
                   lambda r: r["slots"][0]["token_ids"].__setitem__(0, 9), lambda r: r.update(request_input_digest="0" * 64)):
        broken = json.loads(json.dumps(rows))
        change(broken[3])
        write_jsonl(path, broken)
        with pytest.raises(Hold):
            pipeline.seal_all(ctx)
    write_jsonl(path, rows[:-1])
    with pytest.raises(Hold, match="HOLD_INCOMPLETE"):
        pipeline.seal_all(ctx)
    write_jsonl(path, rows)
    pipeline.seal_all(ctx)
    # Predictions edited after the seal are refused everywhere downstream.
    derived = ctx.data / "pred" / "FIX-J.jsonl"
    edited = read_jsonl(derived)
    edited[0]["strict_valid"] = not edited[0]["strict_valid"]
    write_jsonl(derived, edited)
    with pytest.raises(Hold):
        review.candidate_pool(ctx)
    with pytest.raises(Hold):
        infer.verify_pred(ctx, synth.TOKENIZERS)


def test_serial_output_without_trigger_is_refused(tmp_path, monkeypatch):
    ctx, _ = world(tmp_path, monkeypatch, {"AR": "good", "FIX-J": "invalid", "FIX-S": "good"})
    write_jsonl(ctx.data / "pred" / "raw" / "FIX-S.jsonl", [{"request_id": "x"}])
    with pytest.raises(Hold):
        pipeline.seal_all(ctx)
    with pytest.raises(Hold):
        infer.run_infer(ctx, "FIX-S", {"attempt_id": "a", "wall_before": 0.0}, pipeline.Writer)


def test_inference_resumes_only_missing_requests(tmp_path, monkeypatch):
    ctx, _ = world(tmp_path, monkeypatch, {"AR": "good", "FIX-J": "invalid", "FIX-S": "good"})
    path = ctx.data / "pred" / "raw" / "AR.jsonl"
    rows = read_jsonl(path)
    write_jsonl(path, rows[:40])
    out = infer.run_infer(ctx, "AR", {"attempt_id": "a02", "wall_before": 0.0}, pipeline.Writer)
    again = read_jsonl(path)
    assert out["generated"] == 17 and len({r["request_id"] for r in again}) == 57 == len(again)
    assert again[:40] == rows[:40]
    write_jsonl(path, again + [again[0]])
    with pytest.raises(Hold):
        infer.done_requests(ctx, "AR")


def test_cli_wait_and_reporting_commands(tmp_path, monkeypatch, capsys):
    from gmem.ab_b13 import __main__ as cli

    ctx, _ = world(tmp_path, monkeypatch, {"AR": "good", "FIX-J": "good", "FIX-S": "good"})
    monkeypatch.setattr(cli, "load_context", lambda config, data: ctx)
    write_json(ctx.lock("source"), {"synthetic": True})
    pipeline.seal_all(ctx)
    monkeypatch.setattr(review, "qwen_counter", lambda c: pipeline.count_tokens)
    base = ["--config", "x", "--data-root", "y"]
    assert cli.main(base + ["review", "plan"]) == 0
    assert cli.main(base + ["review", "register"]) == 10
    assert read_json(ctx.out / "status.json")["execution"] == "WAIT_CHANNEL"
    assert (ctx.data / "reviewer_registry.template.json").is_file()
    assert cli.main(base + ["review", "pack", "--phase", "CAL"]) == 20
    pipeline.register(ctx)
    assert cli.main(base + ["review", "pack", "--phase", "CAL"]) == 10
    assert cli.main(base + ["score"]) == 10
    for command in (["report"], ["verify", "--scope", "progress"], ["status"], ["deliver"]):
        assert cli.main(base + command) == 0, capsys.readouterr().out
    logs = sorted((ctx.out / "logs").iterdir())
    assert len(logs) == 9 and all((d / "command.json").is_file() and (d / "stdout.log").is_file() for d in logs)


def test_blind_inputs_do_not_depend_on_reference_text(tmp_path, monkeypatch):
    ctx = synth.make_ctx(tmp_path)
    inner = []
    for index, n in enumerate(synth.SLOT_COUNTS):
        inner.append({"uid": f"inner-source-{index:04d}", "group_key": f"inner-group-{index:04d}", "task": "T2", "split": "dev", "placement": "inner_dev",
                      "old_items": [[f"old {index}", "home", None]], "old_dialogue": [], "new_dialogue": [synth.turn("user", f"news {index}", 0)]})
    write_json(ctx.adata / "freeze" / "eval_panel.json", {"E_plus": [s["uid"] for s in inner], "E": [s["uid"] for s in inner], "E2": [s["uid"] for s, n in zip(inner, synth.SLOT_COUNTS) if n >= 2]})

    def gold(suffix):
        return {s["uid"]: {"items": s["old_items"] + [[f"new {i} {k}{suffix}", "hobby", None] for k in range(n)]} for i, (s, n) in enumerate(zip(inner, synth.SLOT_COUNTS))}

    with pytest.raises(Hold, match="double-review"):
        freeze.build_eval_files(ctx, inner, gold(""), synth.TOKENIZERS)
    import hashlib

    from gmem.ab_b13.util import csha

    ordered = sorted(inner, key=lambda r: (hashlib.sha256(f"ab11-eval|{r['group_key']}".encode()).digest(), r["group_key"]))
    uids = [r["uid"] for r in sorted(ordered, key=lambda r: (hashlib.sha256(f"ab11-r2|{r['group_key']}".encode()).digest(), r["group_key"]))[:16]]
    monkeypatch.setattr(freeze, "DOUBLE_REVIEW_SHA", csha(uids))
    sizes = sorted(synth.SLOT_COUNTS[int(u.rsplit("-", 1)[1])] for u in uids)
    if sizes != [2] * 14 + [3] * 2:
        with pytest.raises(Hold, match="double-review slot sizes"):
            freeze.build_eval_files(ctx, inner, gold(""), synth.TOKENIZERS)
    else:
        freeze.build_eval_files(ctx, inner, gold(""), synth.TOKENIZERS)
    first = (ctx.data / "infer" / "inputs.jsonl").read_bytes()
    try:
        freeze.build_eval_files(ctx, inner, gold(" changed"), synth.TOKENIZERS)
    except Hold as exc:
        assert "double-review slot sizes" in str(exc)
    assert (ctx.data / "infer" / "inputs.jsonl").read_bytes() == first
    text = first.decode("utf-8")
    assert "inner-source" not in text and "inner-group" not in text and "new " not in text
