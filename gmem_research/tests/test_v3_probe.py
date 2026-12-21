import ast
from pathlib import Path

from gmem.experiment.align_oracle_v3 import one_hot_sentinel

ROOT = Path(__file__).resolve().parents[1]
ORACLE = ROOT / "src" / "gmem" / "experiment" / "align_oracle_v3.py"
PROBE = ROOT / "scripts" / "v3_e1_probe.py"
MULTI = ROOT / "scripts" / "v3_multiwoz_probe.py"


def test_alignment_oracle_does_not_call_project_helpers():
    text = ORACLE.read_text(encoding="utf-8")
    tree = ast.parse(text)
    called = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            called.add(node.func.id)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            called.add(node.func.attr)
    assert "aligned_logits" not in called
    assert "manual_aligned" not in called


def test_one_hot_sentinel_uses_distinct_shift_rules():
    ar = one_hot_sentinel("ar")
    illada = one_hot_sentinel("illada")
    assert ar["ok"] and ar["rule"] == "p-1"
    assert illada["ok"] and illada["rule"] == "p"


def test_probe_source_rejects_eos_fill_and_mask_perturbation():
    text = PROBE.read_text(encoding="utf-8")
    assert "torch.full" not in text
    assert "changed_ids[-1] = backend.eos_id" not in text
    assert "right_context_changed_mask_or_eos" in text
    assert "reload_ok" in text


def test_no_eos_parser_keeps_raw_tokens():
    text = MULTI.read_text(encoding="utf-8")
    assert "raw_token_ids" in text
    assert "text_before_eos" in text
    assert 'return {"ok": False, "reason": "no_eos", "value": None}' not in text


def test_real_length_probe_forbids_eos_pad_fill():
    text = (ROOT / "scripts" / "v3_e1_real.py").read_text(encoding="utf-8")
    assert "filled_with_eos_or_pad" in text
    assert "torch.full" not in text
    assert "pad_token" in text or "PAD" in text
    real = (ROOT / "src" / "gmem" / "experiment" / "e1_real_v3.py").read_text(encoding="utf-8")
    assert "filled_with_eos_or_pad" in real
    assert "eos_token_id" not in real or "W = 96" in real
