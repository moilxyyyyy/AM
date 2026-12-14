"""Qwen Base supplement must not replace the Instruct training entry."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from aggregate_memops_v2_qwen_base import write_lock  # noqa: E402


def test_qwen_instruct_default_model_is_unchanged():
    text = (ROOT / "scripts/train_qwen_v2.sh").read_text(encoding="utf-8")
    python = (ROOT / "scripts/train_qwen_sft_v2.py").read_text(encoding="utf-8")
    assert "MODEL=/data/lxy/agent_memory/models/Qwen2.5-7B-Instruct" in text
    assert 'default="/data/lxy/agent_memory/models/Qwen2.5-7B-Instruct"' in python
    pipeline = (ROOT / "scripts/run_qwen_base_supplement.sh").read_text(encoding="utf-8")
    assert "MODEL=/data/lxy/agent_memory/models/Qwen2.5-7B\n" in pipeline
    assert "outputs/v2_training/final/qwen" not in pipeline
    assert "outputs/v2_training/tuning/qwen/" not in pipeline
    assert "locked_config_supplement_qwen_base.json" in pipeline


def test_lock_writer_refuses_original_locked_config():
    original = ROOT / "outputs/v2_experiments/locked_config.json"
    before = original.read_bytes()
    with pytest.raises(SystemExit, match="refusing to overwrite"):
        write_lock(Path("missing"), Path("missing"), Path("missing"), original, "abc")
    assert original.read_bytes() == before
