"""Plan-file guard correction checks. Does not load the model."""

from pathlib import Path

ROOT = Path("/data/lxy/agent_memory")
FROZEN = ROOT / "gmem_research/src/gmem/fixv3_fo/worker.py"
FIXED = Path(__file__).resolve().parent / "worker_fixed.py"


def test_frozen_worker_omits_plan_files():
    text = FROZEN.read_text(encoding="utf-8")
    assert "panel" not in text
    assert "MIX.jsonl" not in text and "FO.jsonl" not in text


def test_corrected_worker_allows_only_own_plan():
    text = FIXED.read_text(encoding="utf-8")
    assert 'panel" / f"{ticket[\'arm\']}.jsonl"' in text
    assert "gold.jsonl" not in text


def test_original_hold_train_evidence_unchanged():
    status = (ROOT / "gmem_research/runs/fixv3_fo_matched_01/status.json").read_text(encoding="utf-8")
    assert "HOLD_TRAIN" in status
    err = (ROOT / "gmem_research/runs/fixv3_fo_matched_01/runtime/MIX-train-pilot-e3ae59/error.txt").read_text(encoding="utf-8")
    assert "panel/MIX.jsonl" in err
