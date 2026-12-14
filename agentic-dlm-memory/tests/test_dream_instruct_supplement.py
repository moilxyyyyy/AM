"""Dream Instruct supplement must not change the Dream Base path or mix sample ids."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from aggregate_memops_v2_supplement import paired_difference, summarize_loaded, write_supplement_lock  # noqa: E402
from prepare_memops_v2_smoke import select_smoke  # noqa: E402


def row(sample_id: str, task: str, score: float, noop: bool = False) -> dict:
    metrics = {
        "fact_f1": score,
        "evidence_f1": score,
        "strict_patch_exact_match": score,
        "final_state_exact_match": score,
        "unsupported_fact_rate": 0.0,
        "unsupported_edit_rate": 0.0,
        "unchanged_fact_retention": score,
        "stale_fact_rate": 0.0,
    }
    return {
        "sample_id": sample_id,
        "task": task,
        "json_ok": True,
        "schema_ok": True,
        "gold_noop": noop,
        "noop_correct": noop and score == 1.0,
        "metrics": metrics,
    }


def loaded(score_by_seed: dict[int, float]) -> dict[int, dict[str, dict]]:
    result = {}
    for seed, score in score_by_seed.items():
        rows = {
            "c1": row("c1", "CONSOLIDATE", score),
            "c2": row("c2", "CONSOLIDATE", score),
            "e1": row("e1", "EDIT", score, noop=True),
            "e2": row("e2", "EDIT", score),
        }
        result[seed] = rows
    return result


def test_dream_base_default_model_is_unchanged():
    text = (ROOT / "scripts/train_dream_v2.sh").read_text(encoding="utf-8")
    assert "MODEL=/data/lxy/agent_memory/models/Dream-v0-Base-7B" in text
    assert "--model) MODEL=" in text
    pipeline = (ROOT / "scripts/run_dream_instruct_supplement.sh").read_text(encoding="utf-8")
    assert "models/Dream-v0-Instruct-7B" in pipeline
    assert "outputs/v2_training/final/" not in pipeline
    assert "locked_config.json" in pipeline
    assert "locked_config_supplement_dream_instruct.json" in pipeline


def test_smoke_ids_match_original_manifest():
    samples = [
        json.loads(line)
        for line in (ROOT / "data/memops_train_v2/samples.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    chosen = select_smoke(samples, seed=42, n_per_task=96)
    manifest = json.loads((ROOT / "data/memops_train_v2_smoke/manifest.json").read_text(encoding="utf-8"))
    assert [sample["sample_id"] for sample in chosen] == manifest["sample_ids"]
    assert manifest["n"] == 192
    assert sum(sample["task"] == "CONSOLIDATE" for sample in chosen) == 96
    assert sum(sample["task"] == "EDIT" for sample in chosen) == 96


def test_bootstrap_uses_shared_draws_and_does_not_pool_seeds():
    left = summarize_loaded(loaded({42: 1.0, 123: 0.0}), n_boot=200, boot_seed=0)
    right = summarize_loaded(loaded({42: 1.0, 123: 0.0}), n_boot=200, boot_seed=0)
    delta = paired_difference(left, right, loaded({42: 1.0, 123: 0.0}), loaded({42: 1.0, 123: 0.0}))
    fact = delta["CONSOLIDATE"]["fact_f1"]
    assert fact["mean_difference"] == 0.0
    assert fact["ci"]["low"] == fact["ci"]["high"] == 0.0
    assert left["mean_std"]["CONSOLIDATE"]["fact_f1"]["mean"] == 0.5
    assert left["_draws"]["CONSOLIDATE"] == right["_draws"]["CONSOLIDATE"]


def test_bootstrap_refuses_unaligned_sample_ids():
    left = summarize_loaded(loaded({42: 1.0, 123: 1.0}), n_boot=20, boot_seed=0)
    other = loaded({42: 0.0, 123: 0.0})
    other[42]["c3"] = other[42].pop("c1")
    other[123]["c3"] = other[123].pop("c1")
    right = summarize_loaded(other, n_boot=20, boot_seed=0)
    with pytest.raises(RuntimeError, match="not aligned"):
        paired_difference(left, right, loaded({42: 1.0, 123: 1.0}), other)


def test_lock_writer_refuses_original_locked_config():
    original = ROOT / "outputs/v2_experiments/locked_config.json"
    before = original.read_bytes()
    with pytest.raises(SystemExit, match="refusing to overwrite"):
        write_supplement_lock(Path("missing"), Path("missing"), Path("missing"), original, "abc")
    assert original.read_bytes() == before
