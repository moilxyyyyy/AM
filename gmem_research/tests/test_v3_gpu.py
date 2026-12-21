import os
from pathlib import Path

import pytest
import torch

pytestmark = pytest.mark.gpu

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA is required")
def test_qwen_real_forward_is_finite():
    from gmem.models.adapters import Backend

    model = Path("/data/lxy/agent_memory/models/Qwen2.5-7B-Instruct")
    if not (model / "config.json").is_file():
        pytest.skip("Qwen weights are absent")
    device = "cuda:0" if torch.cuda.is_available() else "cpu"
    backend = Backend("ar", str(model), device).load()
    ids = backend.tokenizer.encode("GPU admission forward.", add_special_tokens=True)
    logits = backend.raw_logits(torch.tensor(ids, dtype=torch.long))
    assert torch.isfinite(logits.float()).all()
    assert getattr(backend.tokenizer, "truncation", False) is False


@pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA is required")
def test_illada_mask_id_and_forward_are_locked():
    from gmem.models.adapters import Backend

    model = Path("/data/lxy/agent_memory/models/iLLaDA-8B-Instruct")
    if not (model / "config.json").is_file():
        pytest.skip("iLLaDA weights are absent")
    backend = Backend("illada", str(model), "cuda:0").load()
    assert backend.mask_id == 5
    ids = backend.tokenizer.encode("GPU admission forward.", add_special_tokens=True)
    logits = backend.raw_logits(torch.tensor(ids, dtype=torch.long))
    assert torch.isfinite(logits.float()).all()
