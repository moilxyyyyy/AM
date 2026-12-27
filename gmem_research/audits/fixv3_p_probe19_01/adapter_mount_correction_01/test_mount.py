"""Mount-path correction checks. Does not load the model."""

from pathlib import Path

ROOT = Path("/data/lxy/agent_memory")
FROZEN = ROOT / "gmem_research/src/gmem/fixv3_pprobe19/worker.py"
FIXED = Path(__file__).resolve().parent / "worker_fixed.py"


def test_frozen_worker_keeps_relative_adapter_and_wrong_key():
    text = FROZEN.read_text(encoding="utf-8")
    assert 'PeftModel.from_pretrained(backend.model, endpoint["adapter_dir"]' in text
    assert 'endpoint["adapter_tensors_digest"]' in text
    assert "root / endpoint[\"adapter_dir\"]" not in text


def test_corrected_worker_resolves_root_and_lock_key():
    text = FIXED.read_text(encoding="utf-8")
    assert 'adapter = root / endpoint["adapter_dir"]' in text
    assert 'endpoint["tensors_digest"]' in text
    assert 'endpoint["adapter_tensors_digest"]' not in text.split("event =")[0]


def test_relative_adapter_is_missing_from_package_cwd():
    rel = Path("experiment_artifacts/ab_maskfix_b13/train/FIX/adapter/adapter_config.json")
    assert not (ROOT / "gmem_research" / rel).exists()
    assert (ROOT / rel).is_file()


def test_original_hold_evidence_unchanged():
    status = (ROOT / "gmem_research/runs/fixv3_p_probe19_01/status.json").read_text(encoding="utf-8")
    assert "HOLD_IMPL" in status
    assert "w-5c10200c" in status and "w-e20e93de" in status
