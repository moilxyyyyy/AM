"""Tests for MemOps V2 smoke data, Qwen masking, eval wiring, and aggregation."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from aggregate_memops_v2_runs import aggregate, choose_learning_rate, choose_steps, smoke_improved
from audit_memops_v2_tokens import PrefixMismatch, SequenceTooLong, encode_messages, recommend_max_new_tokens
from evaluation.generative import score_generation, summarize
from ingestion.synthesize_v2 import SCENARIOS, generate_dataset_v2
from prepare_memops_v2_smoke import select_smoke


QWEN = Path("/data/lxy/agent_memory/models/Qwen2.5-7B-Instruct")


def _sample(split, task, scenario, sample_id):
    return {
        "split": split,
        "task": task,
        "scenario_type": scenario,
        "sample_id": sample_id,
        "prompt": f"prompt {sample_id}",
        "target": "{}",
    }


def _pool():
    rows = []
    for index in range(120):
        rows.append(_sample("train", "CONSOLIDATE", "replace_single", f"train_CONSOLIDATE_{index:04d}"))
    for scenario in SCENARIOS:
        for index in range(30):
            rows.append(_sample("train", "EDIT", scenario, f"train_EDIT_{scenario}_{index:04d}"))
    rows.append(_sample("dev", "CONSOLIDATE", "replace_single", "dev_CONSOLIDATE_0001"))
    rows.append(_sample("test", "EDIT", "add_only", "test_EDIT_add_only_0001"))
    return rows


def test_smoke_subset_is_deterministic_and_balanced():
    first = select_smoke(_pool(), seed=42, n_per_task=96)
    second = select_smoke(_pool(), seed=42, n_per_task=96)
    assert [row["sample_id"] for row in first] == [row["sample_id"] for row in second]
    assert len(first) == 192
    assert sum(row["task"] == "CONSOLIDATE" for row in first) == 96
    assert sum(row["task"] == "EDIT" for row in first) == 96
    for scenario in SCENARIOS:
        assert sum(row["task"] == "EDIT" and row["scenario_type"] == scenario for row in first) == 16
    assert {row["split"] for row in first} == {"train"}


def test_qwen_labels_mask_prompt_and_keep_assistant_tokens():
    if not QWEN.exists():
        pytest.skip("local Qwen tokenizer is not available")
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(QWEN, trust_remote_code=True)
    messages = [
        {"role": "user", "content": "Remember that the user likes tea."},
        {"role": "assistant", "content": '{"operations": []}'},
    ]
    encoded = encode_messages(tokenizer, messages, max_length=2048, sample_id="unit")
    prompt_len = encoded["prompt_len"]
    assert encoded["labels"][:prompt_len] == [-100] * prompt_len
    assert encoded["labels"][prompt_len:] == encoded["input_ids"][prompt_len:]
    assert -100 not in encoded["labels"][prompt_len:]
    assert encoded["labels"][-1] != -100


def test_qwen_overlong_sequence_raises_instead_of_truncating():
    if not QWEN.exists():
        pytest.skip("local Qwen tokenizer is not available")
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(QWEN, trust_remote_code=True)
    messages = [
        {"role": "user", "content": "Remember a long preference."},
        {"role": "assistant", "content": '{"operations": []}'},
    ]
    with pytest.raises(SequenceTooLong):
        encode_messages(tokenizer, messages, max_length=8, sample_id="too-long")


def test_generation_budget_uses_the_shared_rule():
    assert recommend_max_new_tokens(100) == 512
    assert recommend_max_new_tokens(512) == 512
    assert recommend_max_new_tokens(513) == 640
    with pytest.raises(SystemExit):
        recommend_max_new_tokens(700)


def test_qwen_writer_adapter_loading(monkeypatch):
    import peft
    import transformers

    calls = {"peft": [], "device_map": []}

    class Tokenizer:
        pad_token_id = 1
        pad_token = "<pad>"
        padding_side = "right"

        @classmethod
        def from_pretrained(cls, path):
            return cls()

    class Model:
        def eval(self):
            return self

        @classmethod
        def from_pretrained(cls, path, **kwargs):
            calls["device_map"].append(kwargs.get("device_map"))
            return cls()

    def load_adapter(model, path):
        calls["peft"].append(path)
        return model

    monkeypatch.setattr(transformers.AutoTokenizer, "from_pretrained", Tokenizer.from_pretrained)
    monkeypatch.setattr(transformers.AutoModelForCausalLM, "from_pretrained", Model.from_pretrained)
    monkeypatch.setattr(peft.PeftModel, "from_pretrained", load_adapter)
    from models.writers import QwenWriter

    bare = QwenWriter("base")
    assert bare.adapter_path is None
    assert calls["peft"] == []
    adapted = QwenWriter("base", adapter_path="adapter-dir")
    assert adapted.adapter_path == "adapter-dir"
    assert calls["peft"] == ["adapter-dir"]
    assert calls["device_map"] == ["auto", "auto"]


def test_eval_builder_passes_qwen_adapter(monkeypatch):
    import run_generative_eval as runner

    captured = {}

    class FakeWriter:
        def __init__(self, model_path, adapter_path=None):
            captured["model_path"] = model_path
            captured["adapter_path"] = adapter_path

    monkeypatch.setattr("models.writers.QwenWriter", FakeWriter)
    writer = runner.build_writer("qwen", "model", "adapter")
    assert isinstance(writer, FakeWriter)
    assert captured == {"model_path": "model", "adapter_path": "adapter"}


def test_v2_scorer_keeps_failures_and_accepts_gold():
    dataset = generate_dataset_v2(n_trajectories=8, seed=3, train_quota={"CONSOLIDATE": 1, "EDIT": 1})
    consolidate = next(sample for sample in dataset["samples"] if sample["task"] == "CONSOLIDATE")
    edit = next(sample for sample in dataset["samples"] if sample["task"] == "EDIT")
    gold = score_generation(consolidate, consolidate["target"])
    assert gold["json_ok"] and gold["schema_ok"]
    assert gold["metrics"]["fact_f1"] == 1
    broken = score_generation(consolidate, "this is not json")
    assert not broken["json_ok"]
    assert "metrics" in broken
    schema_fail = score_generation(consolidate, '{"memories": [{"type": "fact"}]}')
    assert schema_fail["json_ok"] and not schema_fail["schema_ok"]
    assert schema_fail["schema_errors"]
    source = next(event for event in consolidate["events"] if event.get("action") == "assert_fact")
    observation = source["observation"]
    draft = {
        "type": observation["type"],
        "subject": observation["subject"],
        "relation": observation["relation"],
        "object": observation["object"] + " (unsupported)",
        "source_event_ids": [source["event_id"]],
    }
    evidence_fail = score_generation(consolidate, json.dumps({"memories": [draft]}))
    assert evidence_fail["evidence_errors"]
    assert not evidence_fail["schema_ok"]
    summary = summarize([gold, broken], {})
    assert summary["by_task"]["CONSOLIDATE"]["n"] == 2
    assert summary["by_task"]["CONSOLIDATE"]["json_ok_rate"] == 0.5
    assert score_generation(edit, edit["target"])["schema_ok"]


def _prediction(sample_id, task, value, gold_noop=False):
    metrics = {
        "fact_f1": value,
        "evidence_f1": value,
        "unsupported_fact_rate": 0.0,
        "strict_patch_exact_match": value,
        "final_state_exact_match": value,
        "unsupported_edit_rate": 0.0,
        "unchanged_fact_retention": 1.0,
        "stale_fact_rate": 0.0,
    }
    return {
        "sample_id": sample_id,
        "task": task,
        "json_ok": True,
        "schema_ok": True,
        "gold_noop": gold_noop,
        "noop_correct": gold_noop,
        "metrics": metrics,
    }


def _write_run(root: Path, family: str, seed: int, rows: list[dict]) -> None:
    path = root / family / f"seed_{seed}"
    path.mkdir(parents=True)
    (path / "predictions.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
    )


def _rows(value: float):
    return [
        _prediction("c1", "CONSOLIDATE", value),
        _prediction("e1", "EDIT", value, gold_noop=True),
    ]


def test_aggregator_reports_three_seeds_and_paired_difference(tmp_path):
    for seed in (42, 123, 3407):
        _write_run(tmp_path, "dream", seed, _rows(1.0))
        _write_run(tmp_path, "qwen", seed, _rows(0.0))
    payload = aggregate(tmp_path, n_boot=20, boot_seed=0)
    dream = payload["models"]["dream"]["mean_std"]["CONSOLIDATE"]["fact_f1"]
    assert dream["mean"] == 1
    assert dream["std"] == 0
    difference = payload["difference"]["CONSOLIDATE"]["fact_f1"]
    assert difference["mean_difference"] == 1
    assert difference["ci"]["low"] == 1
    assert difference["ci"]["high"] == 1


def test_aggregator_rejects_missing_and_duplicate_results(tmp_path):
    _write_run(tmp_path, "dream", 42, _rows(1))
    _write_run(tmp_path, "dream", 123, _rows(1))
    with pytest.raises(FileNotFoundError):
        aggregate(tmp_path, n_boot=5, boot_seed=0)
    missing = tmp_path / "dream" / "seed_3407"
    missing.mkdir()
    duplicated = _rows(1) + [_prediction("c1", "CONSOLIDATE", 1)]
    (missing / "predictions.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in duplicated), encoding="utf-8"
    )
    for seed in (42, 123, 3407):
        _write_run(tmp_path, "qwen", seed, _rows(0))
    with pytest.raises(RuntimeError, match="duplicate"):
        aggregate(tmp_path, n_boot=5, boot_seed=0)


def test_selection_tie_breaks_toward_smaller_budget():
    chosen = choose_learning_rate(
        [
            {"learning_rate": 5e-5, "macro_score": 0.5},
            {"learning_rate": 1e-5, "macro_score": 0.5},
            {"learning_rate": 2e-5, "macro_score": 0.4},
        ]
    )
    assert chosen["learning_rate"] == 1e-5
    steps = choose_steps(
        [
            {"steps": 256, "macro_score": 0.2},
            {"steps": 64, "macro_score": 0.2},
        ]
    )
    assert steps["steps"] == 64


def test_smoke_improvement_requires_a_real_increase():
    flat = {"by_task": {"CONSOLIDATE": {"fact_f1": 0, "evidence_f1": 0, "json_ok_rate": 0, "schema_ok_rate": 0}, "EDIT": {"strict_patch_exact_match": 0, "final_state_exact_match": 0, "json_ok_rate": 0, "schema_ok_rate": 0}}}
    better = {"by_task": {"CONSOLIDATE": {"fact_f1": 0, "evidence_f1": 0, "json_ok_rate": 0.2, "schema_ok_rate": 0}, "EDIT": {"strict_patch_exact_match": 0, "final_state_exact_match": 0, "json_ok_rate": 0.2, "schema_ok_rate": 0}}}
    assert not smoke_improved(flat, flat)
    assert smoke_improved(flat, better)


def test_v1_training_entry_is_unchanged():
    text = (ROOT / "scripts/train_dlm.sh").read_text(encoding="utf-8")
    assert "data/memops_train/sft" in text
    assert "memops_train_v2" not in text
    assert "examples/dream/sft.py" in text


def test_edit_metrics_accept_nested_payload_values():
    from evaluation.metrics import edit_metrics_v2

    old = [{
        "memory_id": "mem_user_lives_in",
        "version": 1,
        "status": "active",
        "type": "fact",
        "subject": "user",
        "relation": "lives_in",
        "object": "Beijing",
        "valid_from": "2024-01-01T00:00:00",
        "valid_to": None,
        "source_event_ids": ["e1"],
    }]
    predicted = [{
        "op": "add",
        "target_memory_id": None,
        "source_event_ids": ["e2"],
        "payload": {"type": "fact", "subject": "user", "relation": "likes", "object": ["tea", "coffee"]},
    }]
    scores = edit_metrics_v2(old, predicted, [], old, old, {"e2"})
    assert scores["strict_patch_exact_match"] == 0
    assert 0 <= scores["operation_f1"] <= 1


def test_prefix_mismatch_is_reported():
    class Tokenizer:
        def apply_chat_template(self, messages, tokenize, add_generation_prompt):
            if add_generation_prompt:
                return [1, 2, 9]
            return [1, 2, 3]

    with pytest.raises(PrefixMismatch):
        encode_messages(Tokenizer(), [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}], 20, "bad")
