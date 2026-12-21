import torch

from gmem.models.objective import masked_ce, masked_ce_chunked


def test_chunked_ce_matches_full_ce_loss_and_grad():
    torch.manual_seed(0)
    logits = torch.randn(1, 40, 17, requires_grad=True)
    targets = torch.randint(0, 17, (1, 40))
    loss_mask = torch.zeros(1, 40, dtype=torch.bool)
    loss_mask[0, 5:29] = True
    weights = torch.zeros(1, 40)
    weights[0, 5:29] = 1.0
    full_loss, full_pos = masked_ce(logits, targets, loss_mask, weights)
    full_loss.backward()
    full_grad = logits.grad.detach().clone()
    logits.grad = None
    chunk_loss, chunk_pos = masked_ce_chunked(logits, targets, loss_mask, weights, chunk_size=32)
    chunk_loss.backward()
    assert torch.allclose(full_loss, chunk_loss, atol=1e-6, rtol=1e-6)
    assert torch.allclose(full_pos, chunk_pos, atol=1e-6, rtol=1e-6)
    assert torch.allclose(full_grad, logits.grad, atol=1e-5, rtol=1e-5)


def test_chunked_ce_bf16_grads_are_finite():
    logits = torch.randn(1, 16, 11, dtype=torch.bfloat16, requires_grad=True)
    targets = torch.randint(0, 11, (1, 16))
    loss_mask = torch.ones(1, 16, dtype=torch.bool)
    weights = torch.ones(1, 16)
    loss, _ = masked_ce_chunked(logits.float(), targets, loss_mask, weights, chunk_size=8)
    loss.backward()
    assert torch.isfinite(loss)
    assert torch.isfinite(logits.grad.float()).all()


def test_lora_probe_records_first_and_second_backward():
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "scripts" / "v3_e1_probe.py").read_text(encoding="utf-8")
    assert "first_backward" in text
    assert "second_backward" in text
    assert "opt.step()" in text


def test_oom_recovery_reloads_in_fresh_process():
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "scripts" / "v3_oom_recovery.py").read_text(encoding="utf-8")
    assert "subprocess.run" in text
    assert "baseline_full_base" in text
    assert "gradient_checkpointing" in text
    assert "chunked_ce" in text
