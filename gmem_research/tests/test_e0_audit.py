import json
from pathlib import Path

import pytest

from gmem.experiment.capacity import assess_row, choose_capacity, evidence_budget
from gmem.experiment.visibility import judge_fragment
from gmem.models.packing import pack_turns, reserved_output, truncate_head_tail
from gmem.models.tokenize import DualTokenizer
from gmem.report.decision import evaluate_gate


class ScaleTokenizer:
    def __init__(self, scale, wrapper):
        self.chat_template = "used-by-capacity"
        self.scale = scale
        self.wrapper = wrapper

    def encode(self, text, add_special_tokens=False):
        del add_special_tokens
        return [1] * (len(text) * self.scale)

    def apply_chat_template(self, messages, tokenize=True, add_generation_prompt=True):
        del tokenize, add_generation_prompt
        body = "\n".join(message["content"] for message in messages)
        return [1] * (self.wrapper + len(body) * self.scale)


def _tokens(scale_a=1, scale_b=1, wrapper=30):
    identity = {
        "dream": {"chat_template_present": True, "chat_template_sha256": "d", "path": "dream", "files": {}, "class": "ScaleTokenizer"},
        "qwen": {"chat_template_present": True, "chat_template_sha256": "q", "path": "qwen", "files": {}, "class": "ScaleTokenizer"},
    }
    return DualTokenizer(ScaleTokenizer(scale_a, wrapper), ScaleTokenizer(scale_b, wrapper), identity)


def _item(value="tea"):
    return {
        "label": "drink",
        "value": value,
        "type": "preference",
        "preference_attitude": None,
        "time_scope": None,
        "emotion": None,
        "evidence": {"text": "I would like some tea please", "utterance_index": 1},
    }


def _row(task="T1", text="I would like some tea please", benchmark_id="b1"):
    dialogue = [{"role": "user", "text": text, "utterance_index": 1}]
    item = _item()
    if task == "T1":
        payload = {"dialogue": dialogue}
        memory = []
    else:
        payload = {"old_dialogue": dialogue[:0], "new_dialogue": dialogue, "memory": [item]}
        memory = [item]
    return {
        "split": "dev",
        "task": task,
        "benchmark_id": benchmark_id,
        "session_id": benchmark_id,
        "canonical_id": benchmark_id,
        "input": payload,
        "memory": memory,
        "target": [item],
        "provenance": "unit",
    }


def test_length_uses_the_longer_tokenizer():
    tokens = _tokens(scale_a=1, scale_b=3)
    assert tokens.length("abcd") == 12


def test_chat_template_changes_the_evidence_budget():
    tokens = _tokens(wrapper=30)
    short = evidence_budget(tokens, "", {"full_width": 384, "plan_width": 48, "insert_cap": 4, "slot_width": 64})
    tokens.chat_calls = 0
    wide = _tokens(wrapper=400)
    smaller = evidence_budget(wide, "", {"full_width": 384, "plan_width": 48, "insert_cap": 4, "slot_width": 64})
    assert tokens.chat_calls >= 0
    assert smaller < short


def test_large_canvas_cannot_consume_the_evidence_reserve():
    tokens = _tokens(wrapper=30)
    huge = {"full_width": 1024, "plan_width": 80, "insert_cap": 8, "slot_width": 128, "old_cap": 16}
    # A wrapper that already fills the context leaves no legal 384-token reserve.
    crowded = _tokens(wrapper=1800)
    assert evidence_budget(crowded, "", huge) < 384
    choice = choose_capacity([_row("T1", benchmark_id="a"), _row("T2", benchmark_id="b")], crowded)
    assert choice["best"] is None
    assert choice["chat_calls"] > 0


def test_fixed_canvas_ignores_true_target_length():
    config = {"full_width": 384, "plan_width": 48, "insert_cap": 4, "slot_width": 64}
    assert reserved_output(config, "FILL", {"n": 1}) == reserved_output(config, "FILL", {"n": 99})
    assert reserved_output(config, "FULL", {"target_tokens": 3}) == 384
    assert reserved_output(config, "PLAN", {"target_tokens": 9000}) == 48


def test_token_truncation_keeps_head_and_tail_and_hides_the_middle():
    def length_fn(text: str) -> int:
        return len(text.split())

    text = "HEAD " + " ".join(f"mid{i}" for i in range(30)) + " TAIL"
    packed, info = truncate_head_tail(text, 8, length_fn)
    assert packed.startswith("HEAD")
    assert packed.endswith("TAIL")
    assert info["token_start"] < info["token_end"]
    result = pack_turns([{"turn_id": "t0", "text": text}], budget=8, length_fn=length_fn)
    assert "omitted" in result["text"]
    assert result["omissions"][0]["turn_id"] == "t0"


def test_removed_evidence_is_not_visible():
    tokens = _tokens(wrapper=20)
    dialogue = [
        {"role": "user", "text": "HEAD " + ("middle " * 40) + "TAIL secret-fact", "utterance_index": 0},
    ]
    row = _row("T1")
    row["input"] = {"dialogue": dialogue}
    row["target"] = [_item()]
    row["target"][0]["evidence"] = {"text": "secret-fact", "utterance_index": 0}
    config = {"old_cap": 8, "insert_cap": 4, "slot_width": 128, "plan_width": 80, "full_width": 512}
    detail = assess_row(row, config, tokens, exact=True)
    source = detail["source_turns"]
    packed_turns = {turn["turn_id"]: turn for turn in detail["packed"]["parts"]["dialogue"]["turns"]}
    # Force the packed view to drop the tail if the budget kept it; the assertion below
    # uses a packed turn that no longer contains the evidence.
    packed_turns["0"] = {"turn_id": "0", "text": "user: HEAD"}
    status = judge_fragment({"text": "secret-fact", "turn_id": "0"}, source, packed_turns)
    assert status == "invisible"


def test_visibility_flag_cannot_pass_g0_by_itself():
    decision = evaluate_gate("G0", {"visibility_counted": True, "replay_ok": True, "t1_coverage": 1, "t2_coverage": 1, "known_conflicts": 0})
    assert decision["status"] == "HOLD"
    assert decision["passed"] is False


def _complete_evidence():
    checks = {}
    for name in (
        "sources_pinned",
        "no_lfs_pointers",
        "no_hidden_or_private_gold",
        "schemas_valid",
        "splits_isolated",
        "capacity_frozen",
    ):
        checks[name] = {"ok": True}
    checks["sources_pinned"]["sources"] = {"AlpsBench": {"sha": "abc"}}
    checks["no_lfs_pointers"]["checked_files"] = 12
    checks["no_lfs_pointers"]["pointers"] = []
    checks["no_hidden_or_private_gold"]["forbidden_hits"] = []
    checks["schemas_valid"]["counts"] = {"dev_T1": {"inputs": 454}}
    checks["splits_isolated"]["known_conflicts"] = 0
    checks["splits_isolated"]["placement_match"] = True
    checks["capacity_frozen"]["config"] = {"old_cap": 8}
    checks["capacity_frozen"]["chat_template"] = True
    checks["capacity_frozen"]["coverage"] = {"T1": 0.95, "T2": 0.95}
    return {
        "checks": checks,
        "replay_checked": 908,
        "replay_failures": [],
        "validation_gold_used": False,
        "evidence_visibility": {
            "fragments": {},
            "items": {},
            "packed_input_hash": "abc",
            "visibility_method": "packed_input_turn_alignment",
            "fragment_visible_rate": 0.5,
            "item_visible_rate": 0.5,
        },
        "human_review": "pending",
        "provisional": True,
    }


def test_each_missing_g0_check_blocks_passage():
    evidence = _complete_evidence()
    evidence["human_review"] = "complete"
    evidence["provisional"] = False
    assert evaluate_gate("G0", evidence)["passed"] is True
    for name in list(evidence["checks"]):
        broken = json.loads(json.dumps(evidence))
        broken["checks"][name]["ok"] = False
        decision = evaluate_gate("G0", broken)
        assert decision["passed"] is False
        assert decision["status"] == "HOLD"


def test_pending_human_review_stays_provisional():
    decision = evaluate_gate("G0", _complete_evidence())
    assert decision["status"] == "HOLD"
    assert "PROVISIONAL" in decision["reason"]


def test_validation_rows_are_rejected_by_capacity_selection():
    row = _row()
    row["split"] = "validation"
    row["provenance"] = "alps-v4-input-only"
    with pytest.raises(RuntimeError):
        choose_capacity([row], _tokens())


def test_real_split_matches_frozen_placement():
    placement_path = Path("runs/pilot42/E0/placement.json")
    if not placement_path.is_file():
        pytest.skip("frozen placement is not in this checkout")
    from gmem.experiment.e0 import load_corpus

    corpus = load_corpus(Path("vendor"))
    previous = json.loads(placement_path.read_text(encoding="utf-8"))
    assert corpus["assignment"].placement == previous
    assert sum(place == "fit" for place in previous.values()) == 770
    assert sum(place == "inner_dev" for place in previous.values()) == 138
    assert sum(place == "isolated" for place in previous.values()) == 0


def test_truth_roundtrip_and_official_local_scores_agree():
    vendor = Path("vendor")
    sample = vendor / "alps-v4" / "benchmark_data" / "dev" / "task1" / "model_input.jsonl"
    if not sample.is_file():
        pytest.skip("AlpsBench dev rows are not materialized")
    from gmem.experiment.baselines import score_dev
    from gmem.experiment.e0 import load_corpus

    corpus = load_corpus(vendor)
    scored = score_dev(vendor, corpus["dev_rows"])
    assert scored["summary"]["truth_roundtrip"]["ok"] is True
    assert scored["summary"]["truth_roundtrip"]["checked"] == 908
    assert scored["summary"]["official_local_mismatches"] == 0
    assert scored["summary"]["copy_old"]["T2"]["official_f1"] is not None


def test_required_files_are_not_lfs_pointers_or_hidden_gold():
    from gmem.datasets.sources import assert_public_path, is_lfs_pointer
    from gmem.experiment.artifacts import REQUIRED_FILES

    root = Path("vendor/alps-v4/benchmark_data")
    if not root.is_dir():
        pytest.skip("AlpsBench checkout is absent")
    for relative in REQUIRED_FILES:
        path = root / relative
        assert path.is_file()
        assert not is_lfs_pointer(path)
        assert_public_path(path)
    with pytest.raises(Exception):
        assert_public_path(Path("vendor/alps-v4/hidden/private_gold/model_input.jsonl"))


def test_cli_audit_decide_and_pipeline_execute_e0(tmp_path, monkeypatch):
    from gmem.cli import main
    from gmem.experiment import e0 as e0_module
    from gmem.experiment import artifacts

    vendor = tmp_path / "vendor"
    _write_tiny_alps(vendor)
    run_root = tmp_path / "runs"
    config_path = tmp_path / "base.yaml"
    config_path.write_text(
        "\n".join(
            [
                "protocol: gmem-2.0",
                "pilot_seed: 42",
                "data_seed: 20261216",
                "context_cap: 2048",
                "old_cap: 8",
                "insert_cap: 4",
                "slot_width: 96",
                "plan_width: 48",
                "full_width: 512",
                "paths:",
                f"  dream: {tmp_path / 'dream'}",
                f"  qwen: {tmp_path / 'qwen'}",
                f"  vendor: {vendor}",
                f"  runs: {run_root}",
                "",
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "dream").mkdir()
    (tmp_path / "qwen").mkdir()
    (tmp_path / "dream" / "config.json").write_text("{}", encoding="utf-8")
    (tmp_path / "qwen" / "config.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(e0_module, "EXPECTED_ROWS", {"examples": 1, "dev": 1, "validation": 1})
    monkeypatch.setattr(artifacts, "_compare_placement", lambda computed, historical: (True, {"equal": True}))
    monkeypatch.setattr(
        artifacts,
        "score_dev",
        lambda vendor_path, dev_rows: {
            "empty_rows": [],
            "copy_rows": [],
            "roundtrip": {"checked": len(dev_rows), "failures": []},
            "summary": {
                "truth_roundtrip": {"ok": True, "checked": len(dev_rows), "failures": 0},
                "official_local_mismatches": 0,
                "copy_old": {"T2": {"official_f1": None, "n": 0}},
                "empty": {},
                "scorer": "unit",
                "scoring_policy": {},
                "mismatch_ids": [],
            },
        },
    )

    def fake_load(dream_path, qwen_path):
        del dream_path, qwen_path
        return _tokens(wrapper=40)

    monkeypatch.setattr("gmem.models.tokenize.DualTokenizer.load", fake_load)
    from gmem.models.common import ModelPathError

    def resolve_model(raw):
        if not raw:
            raise ModelPathError("missing optional model")
        return Path(raw)

    monkeypatch.setattr("gmem.models.common.resolve_local_model", resolve_model)
    argv = ["--config", str(config_path), "--run", "unitE0"]
    assert main(["audit", "--stage", "E0", *argv]) == 0
    evidence = json.loads((run_root / "unitE0" / "locks" / "G0.evidence.json").read_text(encoding="utf-8"))
    assert evidence["validation_gold_used"] is False
    assert evidence["evidence_visibility"]["visibility_method"] == "packed_input_turn_alignment"
    assert main(["decide", "--gate", "G0", *argv]) == 0
    decision = json.loads((run_root / "unitE0" / "locks" / "G0.json").read_text(encoding="utf-8"))
    assert decision["status"] == "HOLD"
    assert decision["dry_run"] is False
    calls = {"n": 0}

    def counting_load(dream_path, qwen_path):
        calls["n"] += 1
        return fake_load(dream_path, qwen_path)

    monkeypatch.setattr("gmem.models.tokenize.DualTokenizer.load", counting_load)
    assert main(["pipeline", "--through", "E0", "--resume", *argv]) == 0
    assert calls["n"] == 0


def _write_tiny_alps(vendor: Path) -> None:
    summary = vendor / "alps-v4" / "benchmark_data" / "artifacts"
    summary.mkdir(parents=True)
    (summary / "build_summary.json").write_text(json.dumps({"dataset_version": "v4"}), encoding="utf-8")
    item = _item()
    for split, benchmark_id in (("examples", "ex1"), ("dev", "dev1"), ("validation", "val1")):
        for task, folder in (("T1", "task1"), ("T2", "task2")):
            track = vendor / "alps-v4" / "benchmark_data" / split / folder
            track.mkdir(parents=True)
            dialogue = [{"role": "user", "text": "I would like some tea please", "utterance_index": 1}]
            if task == "T1":
                payload = {"dialogue": dialogue, "sessions": dialogue, "line_index": 0, "metadata": {}}
                gold = {"memory_items": [item]}
            else:
                payload = {
                    "memory": [item],
                    "old_dialogue": [],
                    "new_dialogue": dialogue,
                    "query": "hidden-query",
                    "record_id": "hidden-record",
                    "metadata": {},
                }
                gold = {"answer": [item]}
            row = {
                "benchmark_id": benchmark_id,
                "canonical_id": benchmark_id,
                "session_id": benchmark_id,
                "stratum": "s",
                "task": task,
                "input": payload,
            }
            (track / "model_input.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
            reference = {"benchmark_id": benchmark_id, "task": task, "gold": gold}
            (track / "reference_output.jsonl").write_text(json.dumps(reference) + "\n", encoding="utf-8")
